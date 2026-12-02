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


def load():
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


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
    """Yield (func_va, add_site, resolved, literal_value) for each PC-relative resolution."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM, ARM_OP_REG
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    n = 0
    for f in funcs:
        va, sz = int(f["va"], 16), min(f.get("size") or 0, 8192)
        off = va - BASE
        if sz <= 0 or off < 0 or off + sz > len(img):
            continue
        pend = {}          # reg -> literal value awaiting an `add rD, pc`
        for x in md.disasm(img[off:off + sz], va):
            m, ops = x.mnemonic.lower(), x.operands
            if m.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM \
                    and md.reg_name(ops[1].mem.base) == "pc":
                t = ((x.address + 4) & ~3) + ops[1].mem.disp
                o2 = t - BASE
                if 0 <= o2 <= len(img) - 4:
                    pend[md.reg_name(ops[0].reg)] = struct.unpack_from("<I", img, o2)[0]
            elif m.startswith("add") and ops and len(ops) >= 2 \
                    and any(o3.type == ARM_OP_REG and md.reg_name(o3.reg) == "pc" for o3 in ops):
                rd = md.reg_name(ops[0].reg)
                if rd in pend:
                    yield va, x.address, (pend.pop(rd) + x.address + 4) & 0xFFFFFFFF, None
            elif m.startswith(("bl", "bx", "blx")):
                pass
        n += 1
        if limit and n >= limit:
            return


def cmd_build():
    img = load()
    funcs = json.load(open(os.path.join(R, "functions.json")))
    by_res, per_func = defaultdict(list), defaultdict(list)
    tot = 0
    for fva, site, res, _ in scan(img, funcs):
        by_res[res].append(site)
        per_func[fva].append([hx(site), hx(res)])
        tot += 1
    json.dump({"by_resolved": {hx(k): [hx(s) for s in v] for k, v in by_res.items()},
               "by_function": {hx(k): v for k, v in per_func.items()},
               "total": tot, "distinct": len(by_res)}, open(OUT, "w"))
    print(f"pc-relative resolutions: {tot}; distinct targets: {len(by_res)}")
    print(f"wrote {OUT}")


def cmd_selftest():
    """Controls: (1) reproduce two hand-verified resolutions; (2) resolved debug-string pointers
    must yield printable ASCII, which an incorrect PC rule would not."""
    img = load()
    allf = json.load(open(os.path.join(R, "functions.json")))
    byva = {int(f["va"], 16): f for f in allf}
    # the two hand-verified sites live in these functions; scan them explicitly rather than
    # relying on them falling inside a truncated sample
    # Hand-recomputed digit by digit: literal 0xa1b730 + (add site 0x63be4040 + 4 = 0x63be4044)
    # -> 0x4044+0xb730 = 0xf774, 0x63be+0x00a1 = 0x645f, so 0x645ff774.
    known = {0x63be4040: 0x645FF774}
    got = {}
    for fn in (0x63be403c, 0x63be3f70):
        for fva, site, res, _ in scan(img, [byva[fn]]):
            got[site] = res
    strings = []
    for fva, site, res, _ in scan(img, allf, limit=3000):
        s = cstr(img, res)
        if s:
            strings.append((site, res, s))

    ok = True
    print("control 1 - hand-verified resolution:")
    for site, want in known.items():
        have = got.get(site)
        if want is None:
            print(f"  add@{hx(site)} -> {hx(have) if have else None}")
            if have is None:
                ok = False
        else:
            good = have == want
            print(f"  add@{hx(site)} -> {hx(have) if have else None} (want {hx(want)}): {good}")
            ok &= good

    print(f"\ncontrol 2 - resolved pointers that are printable C strings: {len(strings)}")
    for site, res, s in strings[:8]:
        print(f"  add@{hx(site)} -> {hx(res)}  {s!r}")
    if len(strings) < 10:
        print("  FAIL: too few string resolutions; the PC rule is probably wrong")
        ok = False

    print("\nSELFTEST PASS" if ok else "\nSELFTEST FAIL")
    sys.exit(0 if ok else 1)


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
