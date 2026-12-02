#!/usr/bin/env python3
"""Wave 7 — table reachability (L1) and per-command state-struct offsets (L2/L3).

Replaces an earlier draft that disassembled all 59,615 mapped functions before doing any work and
did not finish. Two scope fixes make this tractable:
  * L1b searches for MOVW/MOVT *encodings* of the address halves as exact byte patterns, so no
    disassembly sweep is needed. This covers DIFFERENT destination registers and unmapped code,
    both of which the Wave 6 same-register/mapped-code scan missed.
  * L2 decodes only the 644 handler/checker targets, not the whole image.

Usage: python wave7.py [deep_analysis_dir]   ($FW = the verified av-cam.bin)
Outputs av_command_offsets.json (local/ignored). Prints a summary for FINDINGS.md.
"""
import sys, json, os, struct
from collections import Counter, defaultdict

BASE = 0x635C6000
AVCMD, AVCMD_END = 0x64739ca0, 0x6473B0C0
SFMC = 0x646D719C

R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..")
fw = os.environ.get("FW")
if not fw or not os.path.exists(fw):
    sys.exit("set $FW to the verified av-cam.bin")
img = open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


def rd_u32(va):
    off = va - BASE
    return struct.unpack_from("<I", img, off)[0] if 0 <= off <= len(img) - 4 else None


# ---------------------------------------------------------------- L1b: immediate construction
def movw_movt_patterns(imm16, movt):
    """Every Thumb-2 T3 MOVW / T1 MOVT encoding of imm16, for each destination register r0-r12.

    imm16 = imm4:i:imm3:imm8; hw1 = 0xF240 (MOVW) or 0xF2C0 (MOVT) | i<<10 | imm4.
    """
    imm4, i, imm3, imm8 = imm16 >> 12, (imm16 >> 11) & 1, (imm16 >> 8) & 7, imm16 & 0xFF
    hw1 = (0xF2C0 if movt else 0xF240) | (i << 10) | imm4
    return {rd: struct.pack("<HH", hw1, (imm3 << 12) | (rd << 8) | imm8) for rd in range(13)}


def find_all(pat):
    out, i = [], img.find(pat)
    while i != -1:
        out.append(BASE + i)
        i = img.find(pat, i + 1)
    return out


def selftest_encoder():
    """A zero hit count is only meaningful if the encoder is right: reproduce the exact bytes of
    real MOVW instructions found in the image. Returns (matched, mismatched)."""
    from capstone import Cs as _C, CS_ARCH_ARM as _A, CS_MODE_THUMB as _T, CS_MODE_LITTLE_ENDIAN as _L
    from capstone.arm import ARM_OP_IMM as _I
    m = _C(_A, _T | _L)
    m.detail = True
    ok = bad = 0
    for start in (0x63800000, 0x63C00000):
        off = start - BASE
        for x in m.disasm(img[off:off + 0x20000], start):
            mn = x.mnemonic.lower()
            if mn in ("movw", "movt") and len(x.operands) > 1 and x.operands[1].type == _I:
                reg = m.reg_name(x.operands[0].reg)
                if not reg[1:].isdigit() or int(reg[1:]) > 12:
                    continue
                raw = img[x.address - BASE: x.address - BASE + 4]
                mine = movw_movt_patterns(x.operands[1].imm, mn == "movt")[int(reg[1:])]
                ok, bad = (ok + 1, bad) if mine == raw else (ok, bad + 1)
                if ok + bad >= 12:
                    return ok, bad
    return ok, bad


enc_ok, enc_bad = selftest_encoder()

l1b = {"_encoder_selftest": {"matched": enc_ok, "mismatched": enc_bad,
                             "valid": enc_bad == 0 and enc_ok > 0}}
for name, addr in (("avcmd", AVCMD), ("sfmc", SFMC)):
    lo, hi = addr & 0xFFFF, addr >> 16
    movw = {rd: find_all(p) for rd, p in movw_movt_patterns(lo, False).items()}
    movt = {rd: find_all(p) for rd, p in movw_movt_patterns(hi, True).items()}
    movw_hits = {rd: v for rd, v in movw.items() if v}
    movt_hits = {rd: v for rd, v in movt.items() if v}
    # a same-register pair is a direct construction; a cross-register pair needs a later combine
    pairs = []
    for rdw, ws in movw_hits.items():
        for w in ws:
            for rdt, ts in movt_hits.items():
                for t in ts:
                    if abs(t - w) <= 64:  # same basic block window
                        pairs.append({"movw_va": hx(w), "movw_rd": rdw, "movt_va": hx(t),
                                      "movt_rd": rdt, "same_reg": rdw == rdt, "delta": t - w})
    l1b[name] = {
        "low_half": hex(lo), "high_half": hex(hi),
        "movw_sites": {f"r{k}": [hx(x) for x in v] for k, v in movw_hits.items()},
        "movt_sites": {f"r{k}": [hx(x) for x in v] for k, v in movt_hits.items()},
        "movw_total": sum(len(v) for v in movw_hits.values()),
        "movt_total": sum(len(v) for v in movt_hits.values()),
        "nearby_pairs": pairs,
    }

# ---------------------------------------------------------------- L1a: WITHDRAWN
# An earlier L1a tried to decide "is this anchor a literal-pool entry?" by disassembling a 4KB
# window before each candidate. A positive control (rediscover 12 known pc-relative literal loads)
# failed 12/12: a window starting at an arbitrary address desyncs or stops at the first data byte,
# so the scan reported a false negative. Any revived L1a must build its literal map from the known
# function extents in functions.json, never from windowed or whole-image linear sweeps.
_L1A_WITHDRAWN = ("windowed literal scan failed its positive control (0/12); "
                  "needs a function-extent-based literal map")

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
from capstone.arm import ARM_OP_REG, ARM_OP_MEM, ARM_OP_IMM

# ---------------------------------------------------------------- L1c: dispatcher shape via table reads
# A 16-byte-stride consumer must read an id at +0 and a handler at +4. Look for any aligned word in
# the image equal to the record COUNT or the end pointer, which a bounded loop would use as a limit.
l1c = {
    "count_0x142_words": [hx(BASE + o) for o in range(0, len(img) - 3, 4)
                          if struct.unpack_from("<I", img, o)[0] == 322],
    "end_ptr_words": [hx(BASE + o) for o in range(0, len(img) - 3, 4)
                      if struct.unpack_from("<I", img, o)[0] == AVCMD_END],
}
l1c["count_0x142_words"] = l1c["count_0x142_words"][:40]

# ---------------------------------------------------------------- L2: per-command offsets
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
md.detail = True

funcs = {int(x["va"], 16): x for x in json.load(open(os.path.join(R, "functions.json")))}
cmds = json.load(open(os.path.join(R, "av_command_table.json")))

WIDTH = {"strb": "byte", "strh": "halfword", "str": "word"}
records, written, stats = [], defaultdict(set), Counter()
detail = {}

for c in cmds:
    cid = int(c["command_id"], 16)
    for role in ("handler", "checker"):
        fn = int(c[f"{role}_va"], 16) & ~1
        f = funcs.get(fn)
        size = min(f["size"], 4096) if f else 256
        code = img[fn - BASE: fn - BASE + size]
        ins = list(md.disasm(code, fn))

        # track only what each register was loaded FROM, enough to name the store base
        src = {f"r{i}": f"arg{i}" for i in range(4)}
        accesses, compares = [], []
        for x in ins:
            m, ops = x.mnemonic.lower(), x.operands
            if m.startswith("ldr") and len(ops) > 1 and ops[1].type == ARM_OP_MEM:
                b = md.reg_name(ops[1].mem.base)
                if b == "pc":
                    # Thumb LDR literal: address = Align(PC,4) + disp, where PC = insn + 4.
                    v = rd_u32((((x.address + 4) & ~3) + ops[1].mem.disp))
                    src[md.reg_name(ops[0].reg)] = f"literal({hx(v)})" if v else "literal(?)"
                else:
                    d = ops[1].mem.disp
                    src[md.reg_name(ops[0].reg)] = f"load({src.get(b, b)}{'+' + hex(d) if d else ''})"
            elif m[:3] in ("str",) and len(ops) > 1 and ops[1].type == ARM_OP_MEM:
                b = md.reg_name(ops[1].mem.base)
                accesses.append({"op": m.upper(), "width": WIDTH.get(m[:4].rstrip("."), m),
                                 "offset": ops[1].mem.disp,
                                 "value_src": src.get(md.reg_name(ops[0].reg), "register"),
                                 "base_reg": b, "base_src": src.get(b, b), "site_va": hx(x.address)})
                written[ops[1].mem.disp].add(cid)
            elif m.startswith("cmp") and len(ops) > 1:
                against = (hex(ops[1].imm) if ops[1].type == ARM_OP_IMM
                           else src.get(md.reg_name(ops[1].reg), md.reg_name(ops[1].reg)))
                compares.append({"site_va": hx(x.address), "against": against, "op": x.op_str})

        summary = ((f or {}).get("summary") or "").lower()
        stub = "stub" in summary
        bases = Counter(a["base_src"] for a in accesses)
        rec = {"command_id": c["command_id"], "role": role, "fn_va": hx(fn), "flag": c["flag"],
               "state_base_src": (bases.most_common(1)[0][0] if bases else
                                  ("stub" if stub else "no_store_observed")),
               "accesses": accesses, "compares": compares,
               "insn_count": len(ins), "is_stub": stub}
        records.append(rec)
        detail[(cid, role)] = rec
        stats[f"{role}_{'stub' if stub else 'nonstub'}"] += 1
        for a in accesses:
            stats[f"{role}_write_{a['width']}"] += 1

json.dump({"commands": records}, open(os.path.join(R, "av_command_offsets.json"), "w"), indent=1)

# ---------------------------------------------------------------- L3: flag contingency
cross = Counter()
for c in cmds:
    cid, fl = int(c["command_id"], 16), c["flag"]
    h, ch = detail[(cid, "handler")], detail[(cid, "checker")]
    cross[(fl, "checker", "stub" if ch["is_stub"] else "nonstub")] += 1
    cross[(fl, "handler_stores", "yes" if h["accesses"] else "no")] += 1
    for w in sorted({a["width"] for a in h["accesses"]}) or ["none"]:
        cross[(fl, "width", w)] += 1
    offs = [a["offset"] for a in h["accesses"]]
    band = ("none" if not offs else "low<0x100" if max(offs) < 0x100
            else "mid<0x400" if max(offs) < 0x400 else "high>=0x400")
    cross[(fl, "offset_band", band)] += 1

shared = {hex(k): sorted(hex(x) for x in v) for k, v in written.items() if len(v) > 1}
def base_shape(s):
    """Collapse a concrete literal/offset into its shape, so bases can be counted."""
    import re
    return re.sub(r"0x[0-9a-f]+", "..", s)


out = {
    "L1a": {"status": "withdrawn", "reason": _L1A_WITHDRAWN},
    "L1b": l1b,
    "L1c": {k: (v if len(v) < 40 else v[:40]) for k, v in l1c.items()},
    "L2": {
        "records": len(records),
        "by_role": {k: v for k, v in sorted(stats.items())},
        "unique_offsets_written": len(written),
        "offset_range": [hex(min(written)), hex(max(written))] if written else None,
        "shared_offset_count": len(shared),
        "top_offsets": [(hex(k), len(v)) for k, v in
                        sorted(written.items(), key=lambda kv: -len(kv[1]))[:10]],
        "state_base_sources": Counter(base_shape(r["state_base_src"]) for r in records).most_common(10),
    },
    "L3": {f"flag{f}/{a}/{b}": n for (f, a, b), n in sorted(cross.items(), key=lambda x: str(x[0]))},
}
print(json.dumps(out, indent=1))
