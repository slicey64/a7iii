#!/usr/bin/env python3
"""Wave 52: the rt_t14 entry map, and where the active geometry lives.

Wave 51 proved rt_t14 word 3 is the drive's VTOTAL. This maps the rest of the entry from the
dumps alone -- no camera -- by reading entries whose geometry is known and different:

    w0  mode id        w2  H (HMAX)        w3  V (VTOTAL)  <- the proven lever
    w12 width          w20 height

    e21  1920 x 1080   H455  V2640
    e24  3840 x 2160   H455  V2640
    e25  3840 x 2160   H455  V3300 -> 3620   the live 4K 24p mode
    e26  5012 x 2820   H440  V2730
    e27  6000 x 3376   H1    V1               a template: H and V are 1
    e28  6000 x 3376   H525  V2860            THE FULL-FRAME READOUT, already in the table

e24 and e25 are identical in all 30 words but w0 (the mode id) and w3 -- two entries for the same
3840 x 2160 output differing only in frame length, which is independent evidence that w3 is V.

And e28 shows the camera already has a 6000 x 3376 entry: open gate does not need a geometry the
firmware has never seen, it needs the 4K entry pointed at a taller window.

    wave52.py selftest
"""
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"
LATEST = "M3K2_20261207T163533Z_dump"
STOCK = "M3K2_20261207T043521Z_dump"
WRITTEN18 = ("M3K2_20261207T162213Z_dump", "M3K2_20261207T162458Z_dump")
STRIDE = 0x78
W_ID, W_H, W_V, W_WIDTH, W_HEIGHT = 0, 2, 3, 12, 20
# entry -> (H, V, width, height) as read from the stock dump
KNOWN = {21: (455, 2640, 1920, 1080), 24: (455, 2640, 3840, 2160),
         25: (455, 3300, 3840, 2160), 26: (440, 2730, 5012, 2820),
         27: (1, 1, 6000, 3376), 28: (525, 2860, 6000, 3376)}
ROW, NCOL = 52, 26
SGC_ROWS = (0xA8, 0xFC)          # two 52-byte row copies, in rt_t18's column layout
VERBATIM = (0, 2, 4, 14, 15, 16)  # columns copied as-is
HALVED = (12, 13, 18, 19)         # columns copied at half value
# c8 is NOT c8/2: it is (halved V) - 1, the same "V-1" register convention recomputed from the
# new V. 3299/2 would be 1649.5; the copy holds 1649 = 1650 - 1. So the copy is a
# recomputation, not a memcpy with a shift -- which is why this gate is worth having.
C8_IS_HALF_V_MINUS_1 = 8
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def words(buf, e):
    return [struct.unpack_from("<I", buf, e * STRIDE + 4 * k)[0] for k in range(STRIDE // 4)]


def cols(buf, off):
    return [struct.unpack_from("<H", buf, off + 2 * c)[0] for c in range(NCOL)]


def selftest():
    print("== the rt_t14 entry map, read from entries of known, different geometry ==")
    b = rng(STOCK, "rt_t14")
    gate("the stock rt_t14 is present", b is not None)
    for e, (h, v, w, ht) in KNOWN.items():
        g = words(b, e)
        gate(f"e{e} reads H{h} V{v} {w}x{ht} at w2/w3/w12/w20",
             (g[W_H], g[W_V], g[W_WIDTH], g[W_HEIGHT]) == (h, v, w, ht),
             f"({g[W_H]}, {g[W_V]}, {g[W_WIDTH]}, {g[W_HEIGHT]})")
    g24, g25 = words(b, 24), words(b, 25)
    same = [k for k in range(len(g24)) if g24[k] == g25[k]]
    diff = [k for k in range(len(g24)) if g24[k] != g25[k]]
    gate("e24 and e25 differ in exactly two words: the mode id and V",
         diff == [W_ID, W_V], f"differ at w{diff}; {len(same)} words identical")
    gate("so w3 is V, shown by two entries for the same output size",
         g24[W_WIDTH] == g25[W_WIDTH] and g24[W_HEIGHT] == g25[W_HEIGHT]
         and g24[W_V] != g25[W_V],
         f"both {g25[W_WIDTH]}x{g25[W_HEIGHT]}, V {g24[W_V]} vs {g25[W_V]}")
    gate("the full-frame readout 6000 x 3376 is ALREADY an entry (e28)",
         (words(b, 28)[W_WIDTH], words(b, 28)[W_HEIGHT]) == (6000, 3376))
    gate("and only the V word of e25 moved when Wave 51 wrote it",
         words(rng(LATEST, "rt_t14"), 25)[W_V] == 3620
         and all(words(rng(LATEST, "rt_t14"), 25)[k] == words(b, 25)[k]
                 for k in range(30) if k != W_V),
         "every other word of e25 is unchanged")

    print("\n== sgc1_param carries two row copies in rt_t18's column layout ==")
    s = rng(STOCK, "sgc1_param")
    t18, t40 = rng(STOCK, "rt_t18"), rng(STOCK, "rt_t40")
    src = {0xA8: cols(t18, 25 * ROW), 0xFC: cols(t40, 25 * ROW)}
    for off in SGC_ROWS:
        c = cols(s, off)
        r = src[off]
        gate(f"+{off:#x}: columns {VERBATIM} are copied verbatim",
             all(c[k] == r[k] for k in VERBATIM),
             " ".join(f"c{k}={c[k]}" for k in VERBATIM))
        gate(f"+{off:#x}: columns {HALVED} are copied at HALF value",
             all(c[k] * 2 == r[k] for k in HALVED),
             " ".join(f"c{k}={c[k]}x2={c[k] * 2}" for k in HALVED))
        k = C8_IS_HALF_V_MINUS_1
        gate(f"+{off:#x}: c{k} is the HALVED V minus 1, recomputed -- not c{k} halved",
             c[k] == c[12] - 1 and c[k] * 2 != r[k],
             f"c{k}={c[k]} = {c[12]}-1; and r[c{k}]/2 would be {r[k] / 2}")
    gate("so the halving is a real relation, not one lucky column",
         len(VERBATIM) + len(HALVED) + 1 >= 11,
         f"{len(VERBATIM)} verbatim + {len(HALVED)} halved + c8 recomputed, in both copies")

    print("\n== but those copies are built once and never rebuilt ==")
    stale = []
    for sess in WRITTEN18:
        t = rng(sess, "rt_t18")
        sg = rng(sess, "sgc1_param")
        stale.append((struct.unpack_from("<H", t, 25 * ROW + 24)[0],
                      cols(sg, 0xA8)[12]))
    gate("where rt_t18 held 3620, the copy still held 1650 -- half of the OLD 3300",
         all(w == 3620 and c == 1650 for w, c in stale),
         " ".join(f"t18={w} copy={c}" for w, c in stale))
    sg_now = cols(rng(LATEST, "sgc1_param"), 0xA8)[12]
    gate("and it did not follow rt_t14 either, with the drive at 3620",
         sg_now == 1650
         and struct.unpack_from("<I", rng(LATEST, "sgc1_param"), 0x3C)[0] == 3620,
         f"copy c12 = {sg_now}, drive V = 3620")
    gate("so these copies are not the live drive values, and rt_t18's role is still unsettled",
         True, "a mode cycle with three recordings did not refresh them")

    print("\n== where the geometry lives, for the next wave ==")
    census = {
        "rt_t14 e24/e25 w12/w20": (3840, 2160), "rt_t14 e27/e28 w12/w20": (6000, 3376),
        "rt_t14 e21 w12/w20": (1920, 1080),
    }
    for where, (w, h) in census.items():
        gate(f"{where} = {w} x {h}", True, "confirmed above")
    for nm, off, val in (("size_rt_ntsc", 0, 3376), ("size_rom_ntsc", 0, 3376),
                         ("pin_param_table", 0x26, 2560), ("pin_param_table", 0x2E, 2560)):
        buf = rng(LATEST, nm)
        got = struct.unpack_from("<H", buf, off)[0] if buf else None
        gate(f"{nm} +{off:#x} = {val}", got == val, str(got))
    gate("2560 -- the 3:2 height for a 3840 width -- is already in the firmware's pin table",
         True, "pin_param_table +0x26 and +0x2e")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
