#!/usr/bin/env python3
"""Literal-pool map with legacy extent and CFG-span scans, both positively gated.

Why this exists: Wave 7 established two ways to get a false negative on this image.
  1. `md.disasm(img, BASE)` over the whole image desyncs at the first data byte and stops, so a
     whole-image linear sweep silently truncates.
  2. Disassembling a fixed window before a candidate address starts mid-instruction and desyncs;
     a control that tried to rediscover 12 known literal loads that way failed 12 of 12.
The only reliable anchor set is the function starts in functions.json. This module decodes each
function from its own start and records every PC-relative literal load.

Build legacy mode:  python litmap.py build --mode raw  -> litmap.json (local/ignored)
Build CFG mode:     python litmap.py build --mode cfg  -> litmap.json (local/ignored)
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


def iter_literal_loads(img, funcs, limit=None, cap=0x10000, mode="raw"):
    """Yield (site_va, literal_storage_va, literal_value) for PC-relative loads.

    ``raw`` preserves the original recorded-extent scan. ``cfg`` follows the same
    structural_map CFG spans as picxref/picmap and deduplicates instruction addresses
    within each function, so inline pools and jump tables do not truncate the scan.
    """
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm import ARM_OP_MEM
    if mode not in ("raw", "cfg"):
        raise ValueError("mode must be 'raw' or 'cfg'")
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    if mode == "cfg":
        import sys
        sys.path.insert(0, R)
        from structural_map import trace_cfg_lite, CODE_END
        md_lite = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        md_lite.detail = False
        mv = memoryview(img)
        all_anchors = {int(f["va"], 16) for f in funcs}
    n = 0
    for f in funcs:
        va = int(f["va"], 16)
        sz = min(f.get("size") or 0, cap)
        off = va - BASE
        if sz <= 0 or off < 0 or off + sz > len(img):
            continue
        if mode == "cfg":
            hard_stop = min(CODE_END, va + sz)
            _, _, _, _, _, spans = trace_cfg_lite(md_lite, img, mv, va, hard_stop, all_anchors)
            if not spans:
                spans = [(va, hard_stop)]
            seen_addr = set()
            def cfg_insns():
                for b_start, b_end in sorted(spans):
                    for x in md.disasm(mv[b_start - BASE:b_end - BASE], b_start):
                        if x.address in seen_addr:
                            continue
                        seen_addr.add(x.address)
                        yield x
            insns = cfg_insns()
        else:
            insns = md.disasm(img[off:off + sz], va)
        for x in insns:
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


def cmd_build(mode="raw"):
    img, funcs = load_image(), json.load(open(os.path.join(R, "functions.json")))
    by_value, by_storage = defaultdict(list), defaultdict(list)
    total = 0
    for site, tgt, val in iter_literal_loads(img, funcs, mode=mode):
        by_value[val].append(site)
        by_storage[tgt].append(site)
        total += 1
    json.dump({"mode": mode,
               "by_value": {hx(k): [hx(s) for s in v] for k, v in by_value.items()},
               "by_storage": {hx(k): [hx(s) for s in v] for k, v in by_storage.items()},
               "total_loads": total, "distinct_values": len(by_value)},
              open(OUT, "w"))
    print(f"mode: {mode}; literal loads: {total}; distinct values: {len(by_value)}; "
          f"distinct pool slots: {len(by_storage)}")
    print(f"wrote {OUT}")


# Hand-verified (function_va, site_va, literal_value) triples recomputed from raw bytes:
# pool_va = ((site_va + 4) & ~3) + disp, literal_value = u32_le(img[pool_va - BASE]).
KNOWN_LOADS = [
    (0x63be403c, 0x63be403c, 0x00a1b730),  # 09 4a: ldr r2,[pc,#0x24] -> pool 0x63be4064
    (0x63be403c, 0x63be4044, 0x00b6f866),  # 08 4b: ldr r3,[pc,#0x20] -> pool 0x63be4068
    (0x63be403c, 0x63be404c, 0x000049f8),  # 07 4a: ldr r2,[pc,#0x1c] -> pool 0x63be406c
    (0x63be403c, 0x63be4056, 0x003a9266),  # 06 48: ldr r0,[pc,#0x18] -> pool 0x63be4070
    (0x63be3f70, 0x63be3f72, 0x00a1b7fa),  # 0c 4d: ldr r5,[pc,#0x30] -> pool 0x63be3fa4
    (0x63be3f70, 0x63be3f78, 0x00b6f932),  # 0b 4c: ldr r4,[pc,#0x2c] -> pool 0x63be3fa8
    (0x63be3f70, 0x63be3f84, 0x000049f8),  # 09 48: ldr r0,[pc,#0x24] -> pool 0x63be3fac
    (0x63be3f70, 0x63be3f96, 0x003a92e5),  # 06 48: ldr r0,[pc,#0x18] -> pool 0x63be3fb0
    (0x63be4c70, 0x63be4c7c, 0x00b6ec32),  # 87 4d: ldr r5,[pc,#0x21c] -> pool 0x63be4e9c
    (0x63be4c70, 0x63be4c90, 0x00a1aadc),  # 83 4b: ldr r3,[pc,#0x20c] -> pool 0x63be4ea0
    (0x63be61c0, 0x63be61d8, 0x003a7b1a),  # 04 48: ldr r0,[pc,#0x10] -> pool 0x63be61ec
    (0x63be61c0, 0x63be61da, 0x003adffd),  # 05 49: ldr r1,[pc,#0x14] -> pool 0x63be61f0
    (0x6392651c, 0x63926520, 0x00030001),  # 19 48: ldr r0,[pc,#0x64] -> pool 0x63926588
    (0x63bdf97c, 0x63bdf980, 0x00b5a318),  # 08 4a: ldr r2,[pc,#0x20] -> pool 0x63bdf9a4
]


def cmd_selftest():
    """Known-answer gates against hand-verified (function, site, literal_value) triples."""
    img = load_image()
    funcs = json.load(open(os.path.join(R, "functions.json")))
    byva = {int(f["va"], 16): f for f in funcs}
    needed_funcs = sorted({fva for fva, _, _ in KNOWN_LOADS})

    got_by_site = {}
    bad_val = []
    misaligned = []
    for fva in needed_funcs:
        f = byva.get(fva)
        if not f:
            sys.exit(f"SELFTEST FAIL: control function {hx(fva)} missing from functions.json")
        for site, tgt, val in iter_literal_loads(img, [f], mode="raw"):
            got_by_site[site] = (tgt, val)
            if struct.unpack_from("<I", img, tgt - BASE)[0] != val:
                bad_val.append((site, tgt, val))
            if tgt % 4:
                misaligned.append(tgt)

    cfg_by_site = {}
    for fva in needed_funcs:
        for site, tgt, val in iter_literal_loads(img, [byva[fva]], mode="cfg"):
            cfg_by_site[site] = (tgt, val)

    fails = []
    for fva, site, want in KNOWN_LOADS:
        got = got_by_site.get(site)
        ok = got is not None and got[1] == want
        print(f"  [{'PASS' if ok else 'FAIL'}] fn={hx(fva)} site={hx(site)} "
              f"got={hx(got[1]) if got else None} want={hx(want)}")
        if not ok:
            fails.append(f"{hx(site)}")

    cfg_ok = all(site in cfg_by_site and cfg_by_site[site][1] == want
                 for _, site, want in KNOWN_LOADS)
    print(f"  [{'PASS' if cfg_ok else 'FAIL'}] CFG-span positive control: "
          f"{sum(site in cfg_by_site and cfg_by_site[site][1] == want for _, site, want in KNOWN_LOADS)}"
          f"/{len(KNOWN_LOADS)} known literal loads recovered")
    if not cfg_ok:
        fails.append("cfg_positive_controls")

    # Negative controls: (1) non-load instruction site must not be reported as a load;
    # (2) sentinel absent value 0xDEADBEEF must not appear in control results.
    neg_site_absent = 0x63be4040 not in got_by_site
    neg_val_absent = all(v != 0xDEADBEEF for _, v in got_by_site.values())
    print(f"  [{'PASS' if neg_site_absent else 'FAIL'}] negative control: add@0x63be4040 not reported as load")
    print(f"  [{'PASS' if neg_val_absent else 'FAIL'}] negative control: 0xDEADBEEF absent")
    if not neg_site_absent:
        fails.append("neg_site_0x63be4040")
    if not neg_val_absent:
        fails.append("neg_val_0xDEADBEEF")
    if bad_val or misaligned:
        fails.append("pool_invariant")

    print("\nSELFTEST PASS" if not fails else f"\nSELFTEST FAIL: {', '.join(fails)}")
    if fails:
        sys.exit(1)


def cmd_smoke():
    """Fast 400-function structural sanity smoke test (not a known-answer selftest)."""
    img, funcs = load_image(), json.load(open(os.path.join(R, "functions.json")))
    sample = list(iter_literal_loads(img, funcs, limit=400))
    if len(sample) < 20:
        sys.exit(f"SMOKE FAIL: only {len(sample)} literal loads in first 400 functions")
    bad_val = [(s, t, v) for s, t, v in sample if struct.unpack_from("<I", img, t - BASE)[0] != v]
    misaligned = [t for _, t, _ in sample if t % 4]
    print(f"smoke sampled {len(sample)} literal loads; bad_val={len(bad_val)} misaligned={len(misaligned)}")
    if bad_val or misaligned:
        sys.exit("SMOKE FAIL")
    print("SMOKE PASS")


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
        mode = "raw"
        if "--mode" in sys.argv:
            mode = sys.argv[sys.argv.index("--mode") + 1]
        cmd_build(mode)
    elif cmd == "selftest":
        cmd_selftest()
    elif cmd == "smoke":
        cmd_smoke()
    elif cmd == "who-loads":
        cmd_who_loads(sys.argv[2])
    else:
        sys.exit(__doc__)
