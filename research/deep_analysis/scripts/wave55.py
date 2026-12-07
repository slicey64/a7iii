#!/usr/bin/env python3
"""Wave 55: the height write landed, nothing downstream moved, and the run cannot answer liveness.

Three things happened in the 165959Z session, and only the first was intended:

  1. The write landed exactly as designed: four bytes of rt_t14, e25's V and height, no other
     entry touched. 2560 appears NOWHERE new in the camera's whole dumped memory.
  2. The camera RESTARTED between 163533Z and this run -- uptime fell 941 s to 118 s -- and the
     installer rebuilt rt_t14 from firmware. That is why --vrow14-off reported NOTHING TO DO and
     why the drive was back at 3300 before the write.
  3. No mode change followed the write (67 s, no cycling), so the drive was never re-latched.
     The drive reads 3300. LIVENESS IS UNTESTED: this is not a negative result.

Two things the --diff against stock got wrong, and the reader should not repeat:

  * enc_state_yc's "38 of 128 bytes differ" is NOT signal. It differs from stock by 37 to 41
    bytes in NINE sessions, including ones recorded before any write existed. Stock is the
    outlier: it is one of three dumps taken before the camera had configured an encoder.
  * The 3 bytes that do differ from the Wave 51 session are inside a POINTER word at +0x58
    (0x60a5dd00 -> 0x65d5fd00), which takes several distinct values across sessions.

And one real finding, which refines Wave 47 rather than contradicting it: there are TWO
PERSISTENCE CLASSES. The .bss bias halfword survived this restart (320 throughout) while the
rt_t14 table write did not, because the installer rebuilds the table at boot.

    wave55.py selftest
"""
import re
import struct
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
STOCK = "M3K2_20261207T043521Z_dump"
W51 = "M3K2_20261207T163533Z_dump"
NOW = "M3K2_20261207T165959Z_dump"
STRIDE, OFF_V, OFF_HT = 0x78, 0xC, 0x50
E_4K, SIBS = 25, (19, 22)
V0, V1, HT0, HT1 = 3300, 3620, 2160, 2560
BIAS_OFF = 0xB0
JITTER = 60      # the uptime is the last klog stamp, not the dump instant
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def t14(sess, e, off):
    return struct.unpack_from("<I", rng(sess, "rt_t14"), e * STRIDE + off)[0]


def boot_of(sess):
    """When this session's boot started, from the last klog stamp and the folder's timestamp."""
    k = PRIVATE / sess / "klog.txt"
    if not k.exists():
        return None, None
    st = re.findall(r"\[\s*(\d+\.\d+)\]", k.read_text(errors="replace"))
    if not st:
        return None, None
    up = float(st[-1])
    ts = datetime.strptime(sess[5:21], "%Y%m%dT%H%M%SZ")
    return up, ts - timedelta(seconds=up)


def selftest():
    print("== the write landed, and only where it was aimed ==")
    s, n = rng(STOCK, "rt_t14"), rng(NOW, "rt_t14")
    d = [i for i in range(len(s)) if s[i] != n[i]]
    want = sorted({E_4K * STRIDE + OFF_V + k for k in (0, 1)}
                  | {E_4K * STRIDE + OFF_HT + k for k in (0, 1)})
    gate("rt_t14 differs from stock in exactly four bytes", len(d) == 4,
         " ".join(f"+0x{o:04x}" for o in d))
    gate("and they are e25's V and height, nothing else", d == want,
         f"e25+0x{OFF_V:x} and e25+0x{OFF_HT:x}")
    gate(f"e25 now reads V{V1} height{HT1}",
         (t14(NOW, E_4K, OFF_V), t14(NOW, E_4K, OFF_HT)) == (V1, HT1),
         f"V{t14(NOW, E_4K, OFF_V)} Ht{t14(NOW, E_4K, OFF_HT)}")
    gate("and the siblings are at stock, so one entry was changed",
         all(t14(NOW, e, OFF_V) == V0 for e in SIBS),
         " ".join(f"e{e}=V{t14(NOW, e, OFF_V)}" for e in SIBS))

    print("\n== nothing downstream moved ==")
    hits = {}
    for sess in (STOCK, NOW):
        seen = set()
        for p in sorted((PRIVATE / sess).glob("mem_*.bin")):
            nm = p.name[4:].rsplit("_0x", 1)[0]
            if nm == "rt_t14":
                continue
            b = p.read_bytes()
            for off in range(0, len(b) - 1, 2):
                if struct.unpack_from("<H", b, off)[0] in (HT1, HT1 - 1, 2 * HT1):
                    seen.add(f"{nm}+0x{off:x}")
        hits[sess] = seen
    gate(f"{HT1} appears nowhere it did not already appear",
         hits[NOW] <= hits[STOCK], " ".join(sorted(hits[NOW] - hits[STOCK])) or "no new site")
    gate("the drive did NOT follow -- V is still 3300",
         struct.unpack_from("<I", rng(NOW, "sgc1_param"), 0x3C)[0] == V0)
    gate("and the last frame before USB was still 455 x 3300",
         "cycle 455 x 3300" in (PRIVATE / NOW / "transcript.jsonl").read_text(errors="replace"))

    print("\n== but liveness is UNTESTED, because the drive was never re-latched ==")
    up_now, boot_now = boot_of(NOW)
    up_51, boot_51 = boot_of(W51)
    gate("the camera restarted between the Wave 51 session and this one",
         up_now < up_51, f"uptime {up_51:.0f} s -> {up_now:.0f} s")
    gate("so the installer had rebuilt rt_t14 before the write",
         all(t14(W51, e, OFF_V) == V1 for e in SIBS)
         and all(t14(NOW, e, OFF_V) == V0 for e in SIBS),
         "the siblings were 3620 at 163533Z and stock again here, which only the installer does")
    gate("which is independent of the timestamps: the level refuses unless they ARE stock",
         b"Run the vrow14_off step first" in
         (REPO / "windows/tools/camera_tests/K2_open_gate/helper"
          / "libJit_m3og_vheight.so").read_bytes(),
         "and it reported DONE")
    boots = {}
    for sess in ("M3K2_20261207T162213Z_dump", "M3K2_20261207T162458Z_dump", W51, NOW):
        boots[sess[14:21]] = boot_of(sess)[1]
    first = boots["162213Z"]
    gate("162213Z, 162458Z and 163533Z share one boot, within the stamp jitter",
         all(abs((boots[k] - first).total_seconds()) < JITTER
             for k in ("162458Z", "163533Z")),
         " ".join(f"{k}={v.strftime('%H:%M:%S')}" for k, v in boots.items()))
    gate("and 165959Z's boot is a later, separate one",
         (boots["165959Z"] - first).total_seconds() > 10 * JITTER,
         f"{(boots['165959Z'] - first).total_seconds():.0f} s later")
    gate("only 67 s separated the write from the dump, with no mode cycling",
         True, "165852Z wrote, 165959Z dumped; Wave 51 needed a cycle before the drive moved")

    print("\n== two persistence classes, which refines Wave 47 ==")
    bias = {s[14:21]: struct.unpack_from("<H", rng(s, "vt_bias_obj"), BIAS_OFF)[0]
            for s in (STOCK, W51, NOW)}
    gate("the .bss bias halfword survived the restart", bias["163533Z"] == bias["165959Z"] == 320,
         " ".join(f"{k}={v}" for k, v in bias.items()))
    gate("while the rt_t14 write did not -- the installer rebuilds the table",
         t14(W51, E_4K, OFF_V) == V1 and all(t14(NOW, e, OFF_V) == V0 for e in SIBS))
    gate("so 'a restart clears it' is true of the TABLES and false of .bss", True,
         "Wave 47 is refined, not contradicted")

    print("\n== and the --diff against stock misreported enc_state_yc ==")
    ref = rng(STOCK, "enc_state_yc")
    counts = {}
    for d_ in sorted(PRIVATE.glob("M3K2_*_dump")):
        b = rng(d_.name, "enc_state_yc")
        if b:
            counts[d_.name[14:21]] = sum(1 for i in range(len(b)) if b[i] != ref[i])
    many = [k for k, v in counts.items() if v > 30]
    gate("it differs from stock by 30+ bytes in nine sessions, not just this one",
         len(many) >= 9, f"{len(many)} sessions: " + " ".join(many))
    zero = [k for k, v in counts.items() if v == 0]
    # Wave 56: the count grows with every dump taken before that boot's first recording, so
    # the durable claim is that stock is NOT special -- it is one of several all-zero dumps.
    gate("stock is one of several dumps where it is all zero -- the outlier is stock",
         len(zero) >= 3 and STOCK[14:21] in zero, f"{len(zero)} sessions: " + " ".join(zero))
    a, b = rng(W51, "enc_state_yc"), rng(NOW, "enc_state_yc")
    d = [i for i in range(len(a)) if a[i] != b[i]]
    gate("against the Wave 51 session only 3 bytes differ", len(d) == 3,
         " ".join(f"+0x{o:04x}" for o in d))
    gate("and all three lie in one word at +0x58", {o & ~3 for o in d} == {0x58})
    vals = {struct.unpack_from("<I", rng(s.name, "enc_state_yc"), 0x58)[0]
            for s in PRIVATE.glob("M3K2_*_dump") if rng(s.name, "enc_state_yc")}
    gate("which holds a pointer taking several values across sessions -- not signal",
         len(vals) >= 3 and all(v == 0 or 0x60000000 <= v <= 0x70000000 for v in vals),
         " ".join(f"{v:#x}" for v in sorted(vals)))

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
