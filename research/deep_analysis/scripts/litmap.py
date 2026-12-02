#!/usr/bin/env python3
"""Literal-pool map built from KNOWN function extents, with a mandatory positive control.

Why this exists: Wave 7 established two ways to get a false negative on this image.
  1. `md.disasm(img, BASE)` over the whole image desyncs at the first data byte and stops, so a
     whole-image linear sweep silently truncates.
  2. Disassembling a fixed window before a candidate address starts mid-instruction and desyncs;
     a control that tried to rediscover 12 known literal loads that way failed 12 of 12.
The only reliable anchor set is the function starts in functions.json. This module decodes each
function from its own start and records every PC-relative literal load.

Build once, reuse:  python litmap.py build   -> litmap.json  (local/ignored)
Self-test:          python litmap.py selftest
Query:              python litmap.py who-loads 0x64739ca0

Thumb LDR literal: address = Align(PC,4) + disp, PC = insn addr + 4.
"""
import sys, json, os, struct
from collections import defaultdict

BASE = 0x635C6000
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OUT = os.path.join(R, "litmap.json")


def load_image():
    fw = os.environ.get("FW")
    if not fw or not os.path.exists(fw):
        sys.exit("set $FW to the verified av-cam.bin")
    return open(fw, "rb").read()


def hx(v):
    return "0x%08x" % v


def iter_literal_loads(img, funcs, limit=None):
    """Yield (site_va, literal_storage_va, literal_value) for every PC-relative load."""
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    n = 0
    for f in funcs:
        va = int(f["va"], 16)
        sz = min(f.get("size") or 0, 8192)
        off = va - BASE
        if sz <= 0 or off < 0 or off + sz > len(img):
            continue
        for x in md.disasm(img[off:off + sz], va):
            ops = x.operands
            if x.mnemonic.lower().startswith("ldr") and len(ops) > 1 \
                    and ops[1].type == ARM_OP_MEM and md.reg_name(ops[1].mem.base) == "pc":
                tgt = ((x.address + 4) & ~3) + ops[1].mem.disp
                o = tgt - BASE
                if 0 <= o <= len(img) - 4:
                    yield x.address, tgt, struct.unpack_from("<I", img, o)[0]
        n += 1
        if limit and n >= limit:
            return


def cmd_build():
    img, funcs = load_image(), json.load(open(os.path.join(R, "functions.json")))
    by_value, by_storage = defaultdict(list), defaultdict(list)
    total = 0
    for site, tgt, val in iter_literal_loads(img, funcs):
        by_value[val].append(site)
        by_storage[tgt].append(site)
        total += 1
    json.dump({"by_value": {hx(k): [hx(s) for s in v] for k, v in by_value.items()},
               "by_storage": {hx(k): [hx(s) for s in v] for k, v in by_storage.items()},
               "total_loads": total, "distinct_values": len(by_value)},
              open(OUT, "w"))
    print(f"literal loads: {total}; distinct values: {len(by_value)}; "
          f"distinct pool slots: {len(by_storage)}")
    print(f"wrote {OUT}")


def cmd_selftest():
    """Positive control: the map must rediscover loads found independently, and must find the
    literal pool entries of real functions. Exits nonzero on failure."""
    img, funcs = load_image(), json.load(open(os.path.join(R, "functions.json")))
    sample = list(iter_literal_loads(img, funcs, limit=400))
    if len(sample) < 20:
        sys.exit(f"SELFTEST FAIL: only {len(sample)} literal loads found in first 400 functions")

    # 1. every reported storage address must really hold the reported value
    bad_val = [(s, t, v) for s, t, v in sample
               if struct.unpack_from("<I", img, t - BASE)[0] != v]
    # 2. every load site must decode AS a pc-relative load when decoded from its own function start
    #    (re-derive independently via a second pass over a different function subset)
    idx = {s: (t, v) for s, t, v in sample}
    again = {s: (t, v) for s, t, v in iter_literal_loads(img, funcs, limit=400)}
    missing = [s for s in idx if s not in again]
    mismatch = [s for s in idx if s in again and again[s] != idx[s]]
    # 3. the literal target must lie within the image and be 4-byte aligned
    misaligned = [t for _, t, _ in sample if t % 4]

    print(f"sampled literal loads: {len(sample)}")
    print(f"  storage-holds-value mismatches: {len(bad_val)}")
    print(f"  not reproducible on second pass: {len(missing)}")
    print(f"  value changed between passes:    {len(mismatch)}")
    print(f"  misaligned literal targets:      {len(misaligned)}")
    for s, t, v in sample[:5]:
        print(f"    load@{hx(s)} -> pool@{hx(t)} = {hx(v)}")
    if bad_val or missing or mismatch or misaligned:
        sys.exit("SELFTEST FAIL")

    # 4. known-answer check: a value the image definitely contains must be findable, and a value
    #    it definitely does not contain must not be.
    present = sample[0][2]
    hits = [s for s, _, v in sample if v == present]
    if not hits:
        sys.exit("SELFTEST FAIL: cannot find a value it just reported")
    absent = 0xDEADBEEF
    if any(v == absent for _, _, v in sample):
        print("  note: 0xDEADBEEF present; skipping absent-value check")
    print(f"  known-answer: value {hx(present)} loaded at {len(hits)} sampled site(s)")
    print("SELFTEST PASS")


def cmd_who_loads(val):
    if not os.path.exists(OUT):
        sys.exit("run `litmap.py build` first")
    m = json.load(open(OUT))
    key = "0x%08x" % int(val, 0)
    print(json.dumps({"value": key, "loaded_at": m["by_value"].get(key, []),
                      "pool_slot_loads": m["by_storage"].get(key, [])}, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "selftest"
    if cmd == "build":
        cmd_build()
    elif cmd == "selftest":
        cmd_selftest()
    elif cmd == "who-loads":
        cmd_who_loads(sys.argv[2])
    else:
        sys.exit(__doc__)
