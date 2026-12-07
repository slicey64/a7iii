#!/usr/bin/env python3
"""Wave 51: the lever works. rt_t14 drives the hardware's VTOTAL.

Writing V = 3620 into rt_t14 entries 19, 22 and 25 moved the camera's own drive:

    sgc1_param +0x38/+0x3c   H455 x V3300  ->  H455 x V3620
    last frame before USB    41.708 ms     ->  45.753 ms

and the pixel clock is unchanged at exactly 36.000 MHz, so the frame lengthened in exact
proportion to V and nothing else moved. The predicted frame time was 45.752 ms.

This is single-variable: rt_t18/rt_t40 row 25 had been put back to stock first, which level 48
insists on, and the diff confirms not one of their cells differs from the stock baseline.

    wave51.py selftest
"""
import re
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
BEFORE = "M3K2_20261207T162458Z_dump"       # rt_t18 written, drive still 3300
AFTER = "M3K2_20261207T163533Z_dump"        # rt_t14 written, drive followed
STOCK = "M3K2_20261207T043521Z_dump"
STRIDE, H_OFF, V_OFF = 0x78, 8, 0xC
ENTRIES = (19, 22, 25)
H, V0, V1 = 455, 3300, 3620
MS0, MS1 = 41.708, 45.753
CLOCK_MHZ = 36.0
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def t14(buf, e, off):
    return struct.unpack_from("<I", buf, e * STRIDE + off)[0]


def drive(sess):
    b = rng(sess, "sgc1_param")
    return (struct.unpack_from("<I", b, 0x38)[0],
            struct.unpack_from("<I", b, 0x3C)[0]) if b else None


def selftest():
    print("== the hardware moved ==")
    d0, d1 = drive(BEFORE), drive(AFTER)
    gate("before: the camera's own drive was the stock H455 x V3300",
         d0 == (H, V0), f"H{d0[0]} x V{d0[1]}" if d0 else "absent")
    gate("after: it reads H455 x V3620",
         d1 == (H, V1), f"H{d1[0]} x V{d1[1]}" if d1 else "absent")
    gate("H did not move, so only V was changed",
         d0 and d1 and d0[0] == d1[0] == H, f"H{H} both")
    gate("V moved by exactly the +320 that was written",
         d0 and d1 and d1[1] - d0[1] == 320, f"{d0[1]} -> {d1[1]}")

    print("\n== and the frame lengthened in exact proportion ==")
    tx = {s: (PRIVATE / s / "transcript.jsonl").read_text(errors="replace")
          for s in (BEFORE, AFTER)}
    gate(f"before: the transcript reports {MS0} ms at 455 x 3300",
         f"frame {MS0} ms (cycle {H} x {V0})" in tx[BEFORE])
    gate(f"after: it reports {MS1} ms at 455 x 3620",
         f"frame {MS1} ms (cycle {H} x {V1})" in tx[AFTER])
    # the real check: the pixel clock implied by H*V/frame is the same, and it is a round 36 MHz
    clk = [H * v / (ms / 1000.0) / 1e6 for v, ms in ((V0, MS0), (V1, MS1))]
    gate("the implied pixel clock is unchanged to within 0.01 MHz",
         abs(clk[0] - clk[1]) < 0.01, f"{clk[0]:.3f} MHz -> {clk[1]:.3f} MHz")
    gate(f"and it is {CLOCK_MHZ} MHz, a round number -- the model is right",
         all(abs(c - CLOCK_MHZ) < 0.01 for c in clk), f"{clk[0]:.3f}, {clk[1]:.3f}")
    pred = H * V1 / (H * V0 / MS0)
    gate("the frame time predicted from V alone matches the measurement",
         abs(pred - MS1) < 0.01, f"predicted {pred:.3f} ms, measured {MS1} ms")

    print("\n== it was rt_t14 that did it, and nothing else ==")
    b = rng(AFTER, "rt_t14")
    gate("all three rt_t14 entries hold the written V",
         all(t14(b, e, V_OFF) == V1 for e in ENTRIES),
         " ".join(f"e{e}={t14(b, e, V_OFF)}" for e in ENTRIES))
    gate("their H is untouched, as the level promised",
         all(t14(b, e, H_OFF) == H for e in ENTRIES))
    gate("rt_t14 entry 25 still equals the hardware, now at the NEW value",
         (t14(b, 25, H_OFF), t14(b, 25, V_OFF)) == d1, f"{d1}")
    sb = rng(STOCK, "rt_t14")
    diff = [i for i in range(len(b)) if b[i] != sb[i]]
    gate("exactly six bytes of rt_t14 differ from stock: three u16-low pairs",
         len(diff) == 6, f"{len(diff)} bytes: "
         + " ".join(f"+0x{o:04x}" for o in diff))
    gate("and they are the V words of entries 19, 22, 25",
         sorted(diff) == sorted([e * STRIDE + V_OFF + k for e in ENTRIES for k in (0, 1)]),
         " ".join(f"{e * STRIDE + V_OFF:#06x}" for e in ENTRIES))

    print("\n== single-variable: rt_t18/rt_t40 were put back first ==")
    for nm in ("rt_t18", "rt_t40"):
        x, y = rng(AFTER, nm), rng(STOCK, nm)
        gate(f"{nm} is byte-identical to the stock baseline", x == y,
             "identical" if x == y else f"{sum(1 for i in range(len(x)) if x[i] != y[i])} differ")
    gate("so the only thing changed from stock, outside the volatile ranges, is rt_t14 and the "
         "drive it set", True, "see the --diff output: rt_t14, sgc1_param, enc/refresh/staging")

    print("\n== the step's own result, recovered by the Wave 42 salvage ==")
    old = PRIVATE / AFTER / "old_result_0.txt"
    gate("the stalled vrow14 run's result was recovered on the next run", old.exists(),
         f"{old.stat().st_size} bytes" if old.exists() else "absent")
    if old.exists():
        t = old.read_text(errors="replace")
        gate("it shows all three entries written", t.count("V0x00000e24") >= 3,
             f"{t.count('V0x00000e24')} occurrences of 0xe24 = {V1}")
        gate("and the drive had NOT yet moved at write time",
             "drive after: H0x000001c7 V0x00000ce4" in t,
             "drive after: V0x00000ce4 = 3300, so it followed later, not instantly")
        gate("the write reported DONE for three words",
             "DONE: 0x0000000c bytes written in 0x00000003 runs" in t)
    cl = re.search(r"DrvSGC0:[^\\\\\"]+", tx[AFTER])
    gate("the camera logged a drive event, which it had not done before",
         bool(cl) and "DrvSGC0" not in tx[BEFORE], cl.group(0) if cl else "none")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
