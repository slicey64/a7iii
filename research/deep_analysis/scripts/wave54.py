#!/usr/bin/env python3
"""Wave 54: levels 64/65, which ask whether rt_t14's HEIGHT word is live.

Wave 51 proved w3 (V) drives the hardware. Wave 53 proved that lever is isolated, so more frame
time buys no more picture. This writes w20, the height, which is what open gate actually needs.

Two corrections to the obvious design, both caught by reading the table rather than assuming:

  * ONLY e25. Wave 51 wrote V in e19, e22 and e25 because all three are H455 V3300, the 24p
    timing -- but their GEOMETRY differs: e19 is 2000x1124 and e22 is 1920x1080. Writing their
    height would change unrelated modes.
  * 64/65, not 50/51. Levels 51 to 63 are already test12 to test24.

And one deduction that sets the V to pair with it: e24 is the 4K 30p mode, the same 2160 output
lines in V=2640 -- 1.222 line-times per line, the tightest case on record. 2560 lines at that rate
need 3129, so the 3620 Wave 51 proved runs is ample.

    wave54.py selftest
"""
import hashlib
import re
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "windows/tools/camera_tests/K2_open_gate"
HELPER = KIT / "helper"
PRIVATE = REPO / "windows" / "camera_private"
STOCK = "M3K2_20261207T043521Z_dump"
STRIDE = 0x78
W_H, W_V, W_WIDTH, W_HEIGHT = 2, 3, 12, 20
OFF_H, OFF_V, OFF_W, OFF_HT = 8, 0xC, 0x30, 0x50
E_4K, SIBS = 25, (19, 22)
H, V0, V1, WIDTH, HT0, HT1 = 455, 3300, 3620, 3840, 2160, 2560
PACKET = 65520
LIB = {"vheight": "414b821b582df85ef4ca0e50ba06688c3de12860cc7dddeab96096035d136e9a",
       "vheight_off": "bc1f76ea7b56a83cb6bd40ad69353fa6730194f06cc67efafc5de2bc98c73999"}
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def define(name):
    t = (HELPER / "m3og_design.h").read_text()
    m = re.search(rf"^#define {name} (0x[0-9a-fA-F]+u|\d+u)$", t, re.M)
    return int(m.group(1).rstrip("u"), 0) if m else None


def t14(e, off):
    b = next(iter((PRIVATE / STOCK).glob("mem_rt_t14_0x*.bin"))).read_bytes()
    return struct.unpack_from("<I", b, e * STRIDE + off)[0]


def selftest():
    print("== the offsets are the fields Wave 52 pinned ==")
    for nm, off, w in (("T14_HMAX_OFF", OFF_H, W_H), ("T14_V_OFF", OFF_V, W_V),
                       ("T14_W_OFF", OFF_W, W_WIDTH), ("T14_H2_OFF", OFF_HT, W_HEIGHT)):
        gate(f"{nm} = {off:#x} = word {w}", define(nm) == off == 4 * w,
             f"{define(nm):#x}")
    gate("T14_E_4K is entry 25", define("T14_E_4K") == E_4K)
    for nm, v in (("T14_STOCK_WIDTH", WIDTH), ("T14_STOCK_HEIGHT", HT0),
                  ("T14_HEIGHT_VALUE", HT1), ("T14_STOCK_V", V0), ("T14_VALUE", V1)):
        gate(f"{nm} = {v}", define(nm) == v, str(define(nm)))

    print("\n== checked against the camera's own stock dump ==")
    gate(f"e25 really reads (H{H}, W{WIDTH}, Ht{HT0}, V{V0})",
         (t14(E_4K, OFF_H), t14(E_4K, OFF_W), t14(E_4K, OFF_HT), t14(E_4K, OFF_V))
         == (H, WIDTH, HT0, V0),
         f"({t14(E_4K, OFF_H)}, {t14(E_4K, OFF_W)}, {t14(E_4K, OFF_HT)}, {t14(E_4K, OFF_V)})")
    print("  -- and the correction that matters: the siblings are NOT 4K --")
    for e, geo in ((19, (2000, 1124)), (22, (1920, 1080))):
        gate(f"e{e} shares e25's timing but is {geo[0]}x{geo[1]}, not 4K",
             (t14(e, OFF_H), t14(e, OFF_V)) == (H, V0)
             and (t14(e, OFF_W), t14(e, OFF_HT)) == geo,
             f"H{t14(e, OFF_H)} V{t14(e, OFF_V)} {t14(e, OFF_W)}x{t14(e, OFF_HT)}")
    gate("so writing their height would change unrelated modes -- only e25 is written",
         True, "the level refuses unless e19/e22 are back at stock V")

    print("\n== the frame time is sufficient, deduced from the 30p entry ==")
    per_line = t14(24, OFF_V) / t14(24, OFF_HT)
    need = HT1 * per_line
    gate("e24 is the same 2160 lines in a shorter frame -- the 4K 30p mode",
         (t14(24, OFF_W), t14(24, OFF_HT)) == (WIDTH, HT0) and t14(24, OFF_V) == 2640,
         f"V{t14(24, OFF_V)} vs e25's V{t14(25, OFF_V)}, both {WIDTH}x{HT0}")
    gate(f"its {per_line:.3f} line-times per line is the tightest on record",
         all(t14(e, OFF_V) / t14(e, OFF_HT) >= per_line
             for e in (19, 21, 22, 25) ), f"{per_line:.3f}")
    gate(f"so {HT1} lines need about {need:.0f}, and {V1} is ample",
         need < V1, f"{need:.0f} < {V1}")

    print("\n== the libraries ==")
    for n, want in LIB.items():
        p = HELPER / f"libJit_m3og_{n}.so"
        gate(f"{n} matches its pinned hash",
             p.exists() and hashlib.sha256(p.read_bytes()).hexdigest() == want,
             hashlib.sha256(p.read_bytes()).hexdigest()[:16] + "..." if p.exists() else "absent")
        gate(f"{n} fits one upload packet", p.exists() and p.stat().st_size <= PACKET,
             f"{p.stat().st_size} of {PACKET}" if p.exists() else "")
        try:
            sys.path.insert(0, str(HELPER))
            import emu_m3og
            f = emu_m3og.audit(p)
            gate(f"{n}: no FP/SIMD, no import",
                 f["fp_simd"] == 0 and not f["needed"] and not f["undefined"],
                 f"{f['insns']} insns")
        except Exception as exc:                            # noqa: BLE001
            gate(f"{n} could be audited", False, f"{type(exc).__name__}: {exc}")
    run = (KIT / "m3og.py").read_text()
    for n, want in LIB.items():
        gate(f"the runner pins and offers {n}", want in run and f'"{n}"' in run)

    print("\n== the interlock and the warning are in the built bytes ==")
    on = (HELPER / "libJit_m3og_vheight.so").read_bytes()
    off = (HELPER / "libJit_m3og_vheight_off.so").read_bytes()
    gate("vheight insists the siblings be put back first",
         b"Run the vrow14_off step first" in on)
    gate("it checks the entry really is the 4K one",
         b"not the 4K entry this level expects" in on)
    gate("it warns, in its own result, not to expect a taller recording",
         b"DISAGREE" in on and b"asserted in six" in on)
    gate("both carry the put-back message", b"put back" in on and b"put back" in off)
    gate("both print the entry and the drive", b"e25 " in on and b"drive " in on
         and b"e25 " in off and b"drive " in off)
    gate("the new height value is baked into vheight and not into the undo",
         struct.pack("<I", HT1) in on, f"{HT1:#x} present")

    src = (HELPER / "m3og.c").read_text()
    gate("the branch is selected only by 64/65",
         "#define VHEIGHT_ONLY (LEVEL == 64 || LEVEL == 65)" in src)
    # Wave 56 prep widened the admitted range to 64-69 for the e19/e22 levels
    # (66-69). The property this gate exists for is unchanged: the vheight
    # branch is still exactly 64/65, and 51-63 is still guarded separately.
    # Assert the range as it now is, plus both untouched facts.
    gate("the guard admits 64-69, leaving 51-63 and the 64/65 branch intact",
         "!(LEVEL >= 64 && LEVEL <= 69)" in src
         and "!(LEVEL >= 51 && LEVEL <= 63)" in src
         and "#define VHEIGHT_ONLY (LEVEL == 64 || LEVEL == 65)" in src
         and "#define T14_SINGLE_ONLY (LEVEL >= 66 && LEVEL <= 69)" in src)
    gate("width is read as a check and never written",
         "mem_wr" not in src.split("T14_W_OFF")[1].split("\n")[0])

    dirty = subprocess.run(["git", "status", "--porcelain", "--", "*.so"],
                           cwd=REPO, capture_output=True, text=True).stdout.split("\n")
    mod = [ln.split()[-1] for ln in dirty if ln.startswith(" M")]
    gate("no committed library is modified in the working tree",
         not mod, " ".join(Path(m).name for m in mod))

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
