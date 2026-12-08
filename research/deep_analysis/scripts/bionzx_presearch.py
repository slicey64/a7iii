#!/usr/bin/env python3
"""
Pre-search helper for Wave 26 BIONZ X mod targets (`hd_bitrate`, `movie_nr`, `rcraw`)
on Sony A7 III (ILCE-7M3) FW 4.04 `av-cam.bin`.

Reduces RE exploration cost by combining string search, `picmap.json`, `litmap.json`,
`functions.json`, GOT slot dereferencing (base `0x647538b4`), and bitrate table diffs
into a single deterministic report with suggested Ghidra decompilation targets.

Usage:
    python3 -I scripts/bionzx_presearch.py selftest
    python3 -I scripts/bionzx_presearch.py --target hd_bitrate
    python3 -I scripts/bionzx_presearch.py --target movie_nr
    python3 -I scripts/bionzx_presearch.py --target rcraw
"""
import argparse
import bisect
import json
import os
import re
import struct
import sys

BASE = 0x635C6000
GOT = 0x647538B4
DEFAULT_FW = os.path.expanduser("~/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin")
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
DA_DIR = os.path.dirname(SCRIPTS_DIR)

ANCHORS = {
    "hd_bitrate": [
        b"config_start_param_avc",
        b"CheckSetMovieFormat",
        b"SET_MOVIE_FORMAT",
        b"[ENCHANDLER]TargetBitRate",
        b"Conv TargetBitRate",
        b"create_ch",
    ],
    "movie_nr": [
        b"CheckSetNRLevel",
        b"SET_NR_LEVEL",
        b"[nr_level]",
        b"[kknr_level]",
        b"GetExNrLevel",
        b"GetPbxNrLv",
        b"CAMNRSTL",
        b"CheckSetKKNRLevel",
    ],
    "rcraw": [
        b"CheckSetStillFormat",
        b"SET_STILL_FORMAT",
        b"stl_raw_format",
        b"RCRAW",
        b"ENC4 when RAW",
        b"SetRawBitNum",
        b"SetParamInRaw",
        b"RawAdditionalData",
    ],
}


def load_context():
    fw_path = os.environ.get("FW", DEFAULT_FW)
    with open(fw_path, "rb") as f:
        fw = f.read()
    with open(os.path.join(DA_DIR, "picmap.json"), "r") as f:
        pic = json.load(f)
    with open(os.path.join(DA_DIR, "litmap.json"), "r") as f:
        lit = json.load(f)
    with open(os.path.join(DA_DIR, "functions.json"), "r") as f:
        fns = json.load(f)
    fn_starts = [int(x["va"], 16) for x in fns]
    fn_map = {int(x["va"], 16): x for x in fns}
    return fw, pic, lit, fn_starts, fn_map


def find_fn(fn_starts, fn_map, va):
    i = bisect.bisect_right(fn_starts, va) - 1
    if i >= 0:
        s = fn_starts[i]
        if s <= va < s + fn_map[s]["size"]:
            return f"0x{s:08x}"
    return None


def u32(fw, va):
    off = va - BASE
    if 0 <= off <= len(fw) - 4:
        return struct.unpack_from("<I", fw, off)[0]
    return None


def ascii_string_at(fw, off):
    s = off
    while s > 0 and 0x20 <= fw[s - 1] < 0x7F:
        s -= 1
    e = off
    while e < len(fw) and 0x20 <= fw[e] < 0x7F:
        e += 1
    return BASE + s, fw[s:e].decode("ascii", "replace")


def analyze_target(target, fw, pic, lit, fn_starts, fn_map):
    by_res = pic["by_resolved"]
    by_fn = pic["by_function"]
    lit_val = lit["by_value"]

    print(f"\n==================== TARGET: {target} ====================")
    owner_fns = set()
    seen_str_vas = set()

    for pat in ANCHORS[target]:
        flags = 0 if pat in (b"Raw", b"RAW", b"Comp", b"MNR") else re.I
        hits = [m.start() for m in re.finditer(re.escape(pat), fw, flags)]
        print(f"\n[anchor {pat.decode()}] {len(hits)} match(es)")
        shown = 0
        for off in hits:
            sva, txt = ascii_string_at(fw, off)
            if sva in seen_str_vas:
                continue
            seen_str_vas.add(sva)
            # Filter noisy substring matches for short keywords
            if target == "movie_nr" and pat == b"ParamCheckErr" and "nr" not in txt.lower():
                continue
            if target == "rcraw" and pat in (b"Comp", b"RAW") and len(txt) < 6:
                continue
            k = f"0x{sva:08x}"
            phits = by_res.get(k, [])
            lhits = lit_val.get(k, [])
            if not phits and not lhits and shown >= 5:
                continue
            pfns = sorted({find_fn(fn_starts, fn_map, int(x, 16)) or f"?{x}" for x in phits})
            lfns = sorted({find_fn(fn_starts, fn_map, int(x, 16)) or f"?{x}" for x in lhits})
            print(f"  0x{sva:08x} {txt[:96]!r}")
            print(f"    PIC={len(phits)} {pfns[:6]} | LIT={len(lhits)} {lfns[:6]}")
            for fn in pfns + lfns:
                if not fn.startswith("?"):
                    owner_fns.add(fn)
            shown += 1
            if shown >= 15:
                break

    print(f"\n--- Candidate Owner Functions ({len(owner_fns)}) ---")
    ghidra_addrs = []
    for fn in sorted(owner_fns):
        fobj = fn_map[int(fn, 16)]
        ghidra_addrs.append(fn)
        pics = by_fn.get(fn, [])
        got_refs = []
        data_refs = []
        for insn, targ in pics:
            tval = int(targ, 16)
            if 0x63DCE15C <= tval <= 0x6475E578:
                data_refs.append((insn, targ))
        print(f"  {fn} (sz={fobj['size']}, callers={fobj['callers'][:4]}, callees={fobj['callees'][:5]})")
        if data_refs:
            print(f"    PIC data/str refs: {data_refs[:8]}")
        # Check literal GOT offsets inside function extent
        fva = int(fn, 16)
        fend = fva + fobj["size"]
        if "0x647538b4" in [t for _, t in pics]:
            for disp_hex, sites in lit_val.items():
                d = int(disp_hex, 16)
                if 0x100 <= d < 0x10000:
                    if any(fva <= int(s, 16) < fend for s in sites):
                        slot = GOT + d
                        target_va = u32(fw, slot)
                        got_refs.append((disp_hex, f"0x{slot:08x}", f"0x{target_va:08x}" if target_va else "None"))
            if got_refs:
                print(f"    GOT slots loaded inside fn: {got_refs[:10]}")

    if target == "hd_bitrate":
        dump_bitrate_table_summary(fw)

    print("\n--- Suggested Ghidra Decompile Command ---")
    if ghidra_addrs:
        out_name = f"/tmp/decomp_{target}.c"
        print(f"bash research/deep_analysis/scripts/ghidra_decomp.sh {out_name} " + " ".join(ghidra_addrs[:20]))


def dump_bitrate_table_summary(fw):
    """Inspect config_start_param_avc (0x63e34054, stride 0x64, st=4 XAVCS_MP4 rows)."""
    tbl = 0x63E34054
    stride = 0x64
    print("\n--- config_start_param_avc (0x63e34054, stride 0x64) st=4 rows ---")
    # Scan up to 148 rows (per FINDINGS Wave 20/25: 148 rows at 0x63e34054)
    for idx in range(148):
        va = tbl + idx * stride
        off = va - BASE
        words = struct.unpack_from("<25I", fw, off)
        st = words[0]
        if st != 4:
            continue
        print(f"  row[{idx:3d}] 0x{va:08x}: st={st} w1..w15={[hex(x) for x in words[1:16]]} tail={words[16:25]}")


def selftest(fw, pic, lit, fn_starts, fn_map):
    print("bionzx_presearch selftest")
    # Positive control: AVC bitrate table 0x63e34054 resolves to 0x639f1e78
    avc_hits = pic["by_resolved"].get("0x63e34054", [])
    assert len(avc_hits) == 5, f"expected 5 PIC hits for 0x63e34054, got {len(avc_hits)}"
    avc_fn = find_fn(fn_starts, fn_map, int(avc_hits[0], 16))
    assert avc_fn == "0x639f1e78", f"expected owner 0x639f1e78, got {avc_fn}"
    print("  [PASS] positive control 0x63e34054 -> 0x639f1e78 (5 PIC sites)")

    # Positive control: GOT+0x6e24 -> S-Log3 0x63e7d90c
    slot_val = u32(fw, GOT + 0x6E24)
    assert slot_val == 0x647293A0, f"expected 0x647293a0, got 0x{slot_val:08x}"
    lut_ptr = u32(fw, slot_val + (0x1F * 2 + 1) * 4)
    assert lut_ptr == 0x63E7D90C, f"expected 0x63e7d90c, got 0x{lut_ptr:08x}"
    print("  [PASS] positive control GOT+0x6e24 -> 0x647293a0[0x3f] -> 0x63e7d90c")

    # Anchor sanity: ensure CheckSetNRLevel & CheckSetStillFormat resolve cleanly
    for label, sva in [("CheckSetNRLevel", "0x63f94ab3"), ("CheckSetStillFormat", "0x63f94718")]:
        hits = pic["by_resolved"].get(sva, [])
        assert hits, f"expected PIC hits for {label} {sva}"
        print(f"  [PASS] {label} {sva} -> {len(hits)} PIC hits")

    # Negative control
    assert pic["by_resolved"].get("0x63dead00", []) == []
    print("  [PASS] negative control 0x63dead00 -> 0 hits")
    print("SELFTEST PASS")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["selftest"])
    ap.add_argument("--target", choices=["hd_bitrate", "movie_nr", "rcraw", "all"])
    args = ap.parse_args()

    fw, pic, lit, fn_starts, fn_map = load_context()
    if args.cmd == "selftest":
        selftest(fw, pic, lit, fn_starts, fn_map)
        return
    if not args.target:
        ap.error("pass 'selftest' or '--target {hd_bitrate,movie_nr,rcraw,all}'")
    targets = ["hd_bitrate", "movie_nr", "rcraw"] if args.target == "all" else [args.target]
    for t in targets:
        analyze_target(t, fw, pic, lit, fn_starts, fn_map)


if __name__ == "__main__":
    main()
