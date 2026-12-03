#!/usr/bin/env python3
"""Resolve PC-relative (position-independent) address references.

THE KEY MECHANISM IN THIS IMAGE. Code does not hold absolute data addresses. It does:

    ldr r2, [pc, #0x24]   ; literal = 0x00a1b730   (an OFFSET, not an address)
    add r2, pc            ; r2 = 0x00a1b730 + (add_site + 4) = 0x64609774

This is why Waves 6-8 found the command table's address nowhere: it is never a stored word, never a
literal-pool value, and never built by MOVW/MOVT, because absolute addresses are never materialised
at all. Any search for a data reference in this firmware MUST resolve literal + PC.

Resolution rule: for `add rD, pc` at site A following `ldr rD,[pc,#imm]` with value V,
    resolved = (V + A + 4) & 0xFFFFFFFF
LDR-literal itself aligns PC (Align(PC,4)); the ADD does not.

Usage ($FW = verified av-cam.bin):
    python picmap.py selftest              # must print SELFTEST PASS
    python picmap.py build                 # writes picmap.json (gitignored)
    python picmap.py resolves 0x64739ca0   # who references this address
    python picmap.py strings-for-commands  # per-command debug strings -> real names
"""
import sys, json, os, struct
from collections import defaultdict

BASE = 0x635C6000
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(R, "picmap.json")
CAP = 0x10000
CALLER_SAVED = ("r0", "r1", "r2", "r3", "r12", "ip")


def load():
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


def funcs_index():
    """Load functions.json, collapsing any overlapping +2/+4/+6 duplicate entries."""
    fl = json.load(open(os.path.join(R, "functions.json")))
    byva = {int(f["va"], 16): f for f in fl}
    keep, dropped = [], 0
    for va in sorted(byva):
        if any((va - d) in byva and byva[va - d].get("size", 0) > d for d in (2, 4, 6)):
            dropped += 1
            continue
        keep.append(byva[va])
    return keep, byva, dropped


def cstr(img, va, limit=96):
    o = va - BASE
    if not (0 <= o < len(img)):
        return None
    out = bytearray()
    while o < len(img) and len(out) < limit:
        c = img[o]
        if c == 0:
            break
        if not (9 <= c < 127):
            return None
        out.append(c)
        o += 1
    s = out.decode("ascii", "replace")
    return s if len(s) >= 3 else None


def scan(img, funcs, limit=None):
    """Yield (func_va, add_site, resolved, literal_value) for each PC-relative resolution.

    Uses CFG block spans (via structural_map.trace_cfg_lite) so inline literal pools and
    tbb/tbh jump tables do not truncate disassembly mid-function, and invalidates pend[reg]
    on every register write and across bl/bx/blx.
    """
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG
    sys.path.insert(0, R)
    from structural_map import trace_cfg_lite, CODE_END

    md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md_lite.detail = False
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    mv = memoryview(img)
    all_anchors = {int(f["va"], 16) for f in funcs}
    n = 0
    for f in funcs:
        va, sz = int(f["va"], 16), min(f.get("size") or 0, CAP)
        off = va - BASE
        if sz <= 0 or off < 0 or off + sz > len(img):
            continue
        hard_stop = min(CODE_END, va + sz)
        _, _, _, _, _, spans = trace_cfg_lite(md_lite, img, mv, va, hard_stop, all_anchors)
        if not spans:
            spans = [(va, hard_stop)]
        seen_addr = set()
        for b_start, b_end in spans:
            pend = {}  # reg -> literal value awaiting an `add rD, pc` within the block
            for x in md.disasm(mv[b_start - BASE:b_end - BASE], b_start):
                if x.address in seen_addr:
                    continue
                seen_addr.add(x.address)
                m, ops = x.mnemonic.lower(), x.operands
                try:
                    written = {md.reg_name(r) for r in x.regs_access()[1]}
                except Exception:
                    written = set()

                new_pend = None
                resolved = None
                if m.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                        and md.reg_name(ops[1].mem.base) == "pc":
                    t = ((x.address + 4) & ~3) + ops[1].mem.disp
                    o2 = t - BASE
                    if 0 <= o2 <= len(img) - 4:
                        new_pend = (md.reg_name(ops[0].reg), struct.unpack_from("<I", img, o2)[0])
                elif m.startswith("add") and ops and len(ops) >= 2 \
                        and any(o3.type == ARM_OP_REG and md.reg_name(o3.reg) == "pc" for o3 in ops):
                    rd = md.reg_name(ops[0].reg)
                    if rd in pend:
                        resolved = (pend[rd] + x.address + 4) & 0xFFFFFFFF

                for w in written:
                    pend.pop(w, None)
                if m.startswith(("bl", "bx", "blx")):
                    for w in CALLER_SAVED:
                        pend.pop(w, None)
                if new_pend is not None:
                    pend[new_pend[0]] = new_pend[1]
                if resolved is not None:
                    yield va, x.address, resolved, None
        n += 1
        if limit and n >= limit:
            return


def cmd_build():
    img = load()
    funcs, _, dropped = funcs_index()
    by_res, per_func = defaultdict(list), defaultdict(list)
    tot = 0
    for fva, site, res, _ in scan(img, funcs):
        by_res[res].append(site)
        per_func[fva].append([hx(site), hx(res)])
        tot += 1
    json.dump({"by_resolved": {hx(k): [hx(s) for s in v] for k, v in by_res.items()},
               "by_function": {hx(k): v for k, v in per_func.items()},
               "total": tot, "distinct": len(by_res)}, open(OUT, "w"))
    print(f"pc-relative resolutions: {tot}; distinct targets: {len(by_res)} (collapsed {dropped})")
    print(f"wrote {OUT}")


def cmd_selftest():
    """Known-answer gates across hand-verified PIC sites, CFG spans, strings, and negatives."""
    img = load()
    funcs, byva, dropped = funcs_index()
    # Hand-verified (function_va, add_site_va, resolved_va) triples:
    known = [
        (0x63be403c, 0x63be4040, 0x645FF774),  # ldr r2,[pc,#0x24] (0xa1b730) + add r2,pc
        (0x63be3f70, 0x63be3f76, 0x645FF774),  # ldr r5,[pc,#0x30] (0xa1b7fa) + add r5,pc
        (0x63be3f70, 0x63be3f7e, 0x647538B4),  # ldr r4,[pc,#0x2c] (0xb6f932) + add r4,pc (GOT)
        (0x63be3f70, 0x63be3f98, 0x63F8D281),  # ldr r0,[pc,#0x18] (0x3a92e5) + add r0,pc
        (0x63bed528, 0x63bed5a2, 0x63F950DB),  # Env:THERMAL_SHUTDOWN:(%d - %d) > %d
        (0x63bed528, 0x63bed5d2, 0x63F950FF),  # Env:THERMAL_CAUTION:(%d - %d) > %d
        (0x63bed924, 0x63bedac0, 0x63F951DC),  # Abs:THERMAL_SHUTDOWN: %d > %d
        (0x63bed924, 0x63bedae6, 0x63F951FA),  # Abs:THERMAL_CAUTION:%d > %d
        (0x6366f1f4, 0x6366fc2e, 0x63EB4AC6),  # [%s]pi.chapterInfo.clipDurationPtm64_low =0x%08X
        (0x6366f1f4, 0x6366fc62, 0x63EB4AF7),  # [%s]pi.chapterInfo.clipDurationPtm64_high=0x%08X
        (0x63955c24, 0x63955d08, 0x64356E58),  # SyncYCOut array base (muls/adds path)
        (0x63955c24, 0x63955ea2, 0x64356E58),  # SyncYCOut array base (mla path)
        (0x639526ac, 0x63952f18, 0x640E0998),  # CFG span past 0x63952e18 inline literal pool
    ]
    needed = sorted({fn for fn, _, _ in known})
    got = {}
    for fn in needed:
        if fn not in byva:
            sys.exit(f"SELFTEST FAIL: control function {hx(fn)} missing from functions.json")
        for _, site, res, _ in scan(img, [byva[fn]]):
            got[site] = res

    strings = []
    for _, site, res, _ in scan(img, funcs, limit=3000):
        s = cstr(img, res)
        if s:
            strings.append((site, res, s))

    # Synthetic negative control for stale-pending overwrite:
    # ldr r2,[pc,#4]; movs r2,#0; add r2,pc; bx lr; .word 0x12345678
    syn_code = bytes([0x01, 0x4A, 0x00, 0x22, 0x7A, 0x44, 0x70, 0x47, 0x78, 0x56, 0x34, 0x12])
    syn_img = bytearray(len(img))
    syn_img[0:len(syn_code)] = syn_code
    syn_res = list(scan(bytes(syn_img), [{"va": hx(BASE), "size": 8}]))

    fails = []

    def gate(name, ok, detail=""):
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{'  ' + detail if detail else ''}")
        if not ok:
            fails.append(name)

    print(f"picmap selftest (collapsed {dropped} overlapping dups)")
    for fn, site, want in known:
        have = got.get(site)
        gate(f"fn={hx(fn)} add@{hx(site)} -> {hx(want)}",
             have == want, f"got={hx(have) if have else None}")

    gate("printable C strings >= 1,000 in first 3,000 functions",
         len(strings) >= 1000, f"count={len(strings)}")
    gate("negative: ldr@0x63be403c not reported as add-pc resolution, 0x12345678 absent",
         0x63be403c not in got and all(v != 0x12345678 for v in got.values()))
    gate("negative: overwritten pending literal before add r2,pc produces 0 hits",
         len(syn_res) == 0, f"hits={syn_res}")

    print(f"\n{'SELFTEST PASS' if not fails else 'SELFTEST FAIL: ' + ', '.join(fails)}")
    sys.exit(1 if fails else 0)


def cmd_resolves(val):
    if not os.path.exists(OUT):
        sys.exit("run `picmap.py build` first")
    m = json.load(open(OUT))
    v = int(val, 0)
    key = hx(v)
    print(json.dumps({"target": key, "referenced_at": m["by_resolved"].get(key, [])}, indent=1))
    # also report references landing inside a 16-byte-record table starting here
    near = {k: s for k, s in m["by_resolved"].items() if 0 <= int(k, 16) - v < 322 * 16}
    if near:
        print(f"references INTO the following {len(near)} addresses within v..v+0x1420:")
        for k in sorted(near)[:20]:
            print(f"  {k} (record {(int(k, 16) - v) // 16}) at {near[k]}")


def cmd_strings_for_commands():
    img = load()
    funcs = {int(f["va"], 16): f for f in json.load(open(os.path.join(R, "functions.json")))}
    tbl = json.load(open(os.path.join(R, "av_command_table.json")))
    rows = []
    for c in tbl:
        for role in ("handler", "checker"):
            fn = int(c[f"{role}_va"], 16) & ~1
            f = funcs.get(fn)
            if not f:
                continue
            found = []
            for _, site, res, _ in scan(img, [f]):
                s = cstr(img, res)
                if s:
                    found.append(s)
            if found:
                rows.append({"command_id": c["command_id"], "role": role,
                             "fn_va": hx(fn), "strings": found})
    json.dump(rows, open(os.path.join(R, "av_command_strings.json"), "w"), indent=1)
    print(f"commands with resolved strings: {len(rows)} / {len(tbl) * 2} targets")
    for r in rows[:25]:
        print(f"  {r['command_id']} {r['role']:7} {r['fn_va']}  {r['strings']}")


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    {"build": cmd_build, "selftest": cmd_selftest,
     "strings-for-commands": cmd_strings_for_commands}.get(
        c, lambda: cmd_resolves(sys.argv[2]) if c == "resolves" else sys.exit(__doc__))()
