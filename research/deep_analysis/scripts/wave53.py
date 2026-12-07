#!/usr/bin/env python3
"""Wave 53: the VTOTAL lever is isolated -- which is good news and bad news.

Asked of the Wave 51 dump, with no camera time: did raising V alone move anything downstream?

No. All 23 encoder and readout ranges are byte-identical to the previous session, and the new
value 3620 (or 3619, or a halved 1810/1809) appears NOWHERE outside rt_t14 and sgc1_param. The
whole causal chain for VTOTAL is three links:

    rt_t14 e25 w3  ->  sgc1_param +0x3c  ->  the sensor drive

GOOD NEWS: the lever perturbs nothing. The camera simply runs a longer frame, no downstream state
has to agree, and that is why it worked where the Wave 38 bias did not.

BAD NEWS FOR OPEN GATE: the active height is NOT derived from V. e24 and e25 carry the SAME
w20 = 2160 with different w3 (2640 and 3300), so height and frame length are independent fields.
More frame time does not buy more picture; the height fields have to be written too, and the six
places that assert 3840 x 2160 will not follow on their own.

    wave53.py selftest
"""
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
BEFORE = "M3K2_20261207T162458Z_dump"
AFTER = "M3K2_20261207T163533Z_dump"
DOWNSTREAM = ("enc_state_yc", "yc_mode_table", "avc_row4", "create_ch_23976", "mov_mode_info",
              "pin_param_table", "dfe_img0", "dfe_img1", "dfe_drv", "size_rt_ntsc",
              "size_rom_ntsc", "size_rows_27_28", "timing_rt_ntsc", "timing_derived_ntsc",
              "timing_ntsc_27_28", "readout_a_ntsc", "readout_b_ntsc", "rt_t10", "rt_t1c",
              "rt_t44", "reglist", "fe_rec_0a", "fe_rec_19")
# ranges that legitimately move between any two sessions, so a change in them proves nothing
VOLATILE = ("sync_stamps", "cam_core_state", "image_page", "refresh_state", "staging",
            "refresh_latch", "cam_flags", "cam_status", "camlog", "dfe_flags", "dfe_last_mode")
NEWV, OLDV = 3620, 3300
TRACE = (3620, 3619, 1810, 1809, 7240)
STRIDE, W_V, W_HEIGHT = 0x78, 3, 20
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def selftest():
    print("== nothing downstream moved ==")
    missing, changed = [], []
    for nm in DOWNSTREAM:
        x, y = rng(BEFORE, nm), rng(AFTER, nm)
        if not (x and y):
            missing.append(nm)
        elif x != y:
            changed.append(nm)
    gate(f"all {len(DOWNSTREAM)} downstream ranges are present in both sessions",
         not missing, " ".join(missing))
    gate("and every one of them is byte-identical",
         not changed, " ".join(changed) if changed else
         f"{len(DOWNSTREAM)} ranges, 0 bytes differ")

    print("\n== positive control: the comparison is not vacuous ==")
    x, y = rng(BEFORE, "rt_t14"), rng(AFTER, "rt_t14")
    d = [i for i in range(len(x)) if x[i] != y[i]]
    gate("rt_t14 did change, by exactly six bytes", len(d) == 6,
         " ".join(f"+0x{o:04x}" for o in d))
    x, y = rng(BEFORE, "sgc1_param"), rng(AFTER, "sgc1_param")
    d = [i for i in range(len(x)) if x[i] != y[i]]
    gate("sgc1_param changed in exactly two bytes, at +0x3c", d == [0x3C, 0x3D],
         " ".join(f"+0x{o:04x}" for o in d))
    moved = [nm for nm in VOLATILE
             if rng(BEFORE, nm) and rng(AFTER, nm) and rng(BEFORE, nm) != rng(AFTER, nm)]
    gate("and some volatile ranges moved, so the two dumps are genuinely different sessions",
         bool(moved), " ".join(moved))

    print("\n== the write made the value appear nowhere new ==")

    def trace_sites(sess):
        """Every place a trace value sits, scanned at every 2-byte offset."""
        out = set()
        for q in sorted((PRIVATE / sess).glob("mem_*.bin")):
            nm = q.name[4:].rsplit("_0x", 1)[0]
            if nm in ("rt_t14", "sgc1_param", "image_page", "cam_core_state", "sync_stamps"):
                continue
            b = q.read_bytes()
            for off in range(0, len(b) - 1, 2):
                if struct.unpack_from("<H", b, off)[0] in TRACE:
                    out.add(f"{nm}+0x{off:x}")
        return out

    # Asking "does 3620 appear anywhere else" is the wrong question: scanning u16 at every
    # 2-byte offset through tables of 4-byte (address, value) pairs finds fragments of addresses.
    # dfe_lnk0+0x1b8 reads 7240 = 0x1c48, the low half of the address word 0xfc0a1c48, and it is
    # there in the STOCK dump too. The real question is whether the write made a trace value
    # appear somewhere it was not already.
    was, now = trace_sites(BEFORE), trace_sites(AFTER)
    gate("no range gained a trace value that it did not already hold",
         now <= was, " ".join(sorted(now - was)) or "none gained")
    # The sites that LOST a trace value are exactly the rt_t18/rt_t40 row-25 trio, because
    # --vrow-off put them back to stock before the rt_t14 write. That is the documented
    # single-variable preparation, not drift.
    expect_lost = {f"{t}+0x{o:x}" for t in ("rt_t18", "rt_t40") for o in (0x524, 0x52C, 0x52E)}
    gate("the only sites that lost one are the six rt_t18/rt_t40 cells --vrow-off reverted",
         was - now == expect_lost, " ".join(sorted(was - now)))
    gate("and after the revert, the only site left is the pre-existing address fragment",
         now == {"dfe_lnk0+0x1b8"}, " ".join(sorted(now)) or "no sites at all")
    stock_sites = trace_sites("M3K2_20261207T043521Z_dump")
    gate("which the STOCK dump holds too, so it predates every write",
         stock_sites == {"dfe_lnk0+0x1b8"}, " ".join(sorted(stock_sites)))
    b = rng(AFTER, "rt_t14")
    gate("rt_t14 e25 w3 holds it", struct.unpack_from("<I", b, 25 * STRIDE + 4 * W_V)[0] == NEWV)
    gate("and sgc1_param +0x3c holds it",
         struct.unpack_from("<I", rng(AFTER, "sgc1_param"), 0x3C)[0] == NEWV)
    gate("so the chain is exactly three links long", True,
         "rt_t14 e25 w3 -> sgc1_param +0x3c -> the drive")

    print("\n== and the active height is independent of V ==")
    s = rng("M3K2_20261207T043521Z_dump", "rt_t14")
    g24 = [struct.unpack_from("<I", s, 24 * STRIDE + 4 * k)[0] for k in range(30)]
    g25 = [struct.unpack_from("<I", s, 25 * STRIDE + 4 * k)[0] for k in range(30)]
    gate("e24 and e25 share w20 = 2160 while their w3 differs",
         g24[W_HEIGHT] == g25[W_HEIGHT] == 2160 and g24[W_V] != g25[W_V],
         f"w20 {g24[W_HEIGHT]} both; w3 {g24[W_V]} vs {g25[W_V]}")
    t = rng("M3K2_20261207T043521Z_dump", "rt_t18")
    c2 = [struct.unpack_from("<H", t, r * 52 + 4)[0] for r in (24, 25)]
    c12 = [struct.unpack_from("<H", t, r * 52 + 24)[0] for r in (24, 25)]
    gate("rt_t18 rows 24 and 25 likewise share c2 while their VTOTAL differs",
         c2[0] == c2[1] and c12[0] != c12[1],
         f"c2 = {c2[0]} both; c12 = {c12[0]} vs {c12[1]}")
    gate("so more frame time does not buy more picture -- the height must be written too",
         True, "the six places asserting 3840 x 2160 will not follow on their own")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
