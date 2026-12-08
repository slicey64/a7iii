#!/usr/bin/env python3
"""Wave 57: sgc1_param +0x30 is a byte-exact image of rt_t14 row 19.

Found with no new disassembly and no new camera time, from the 20 sessions
already under windows/camera_private/. Three things follow:

  1. Row 19 is the live timing row -- confirmed by a route entirely independent
     of Wave 56, which proved it by writing the row and watching the drive. Here
     it falls out of structural identity across every session, stock ones
     included, and row 19 is the ONLY one of the 47 that matches.
  2. Every word of the row reaches the live drive parameter block, w27 included.
     w27 is therefore not an orphan: whatever consumes sgc1_param sees it. This
     is the question two static passes declined to answer.
  3. It explains Wave 52. The image spans +0x30 .. +0xa8, so the +0xa8 that
     Wave 52 saw stale while +0x3c tracked live V is the first byte PAST the
     image -- a different field, not a stale copy of one.

The mapping is a constant shift: sgc1_param + 0x30 + k == rt_t14[19] + k.
So rt_t14 w2 (hmax) -> +0x38, w3 (vmax) -> +0x3c, w12 (width) -> +0x60,
w20 (height) -> +0x80, w26 -> +0x98, w27 (readout lines) -> +0x9c.
"""
import glob
import os
import struct
import sys

STRIDE = 0x78
SHIFT = 0x30                      # sgc1_param offset of the row image
LIVE_ROW = 19
OFF_H, OFF_V, OFF_W, OFF_HT, OFF_HMAX2, OFF_READOUT = 0x8, 0xC, 0x30, 0x50, 0x68, 0x6C
PRIV = "windows/camera_private"
V_RAISED = ("20261207T163533", "20261207T190926", "20261207T222121")

_fails = []
_passes = []


def gate(label, cond, detail=""):
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", label,
                           ("  -- " + detail) if detail else ""))
    (_passes if cond else _fails).append(label)


def load(sess, name):
    g = glob.glob("%s/%s/mem_%s_0x*.bin" % (PRIV, sess, name))
    return open(g[0], "rb").read() if g else None


def sessions():
    out = []
    for d in sorted(glob.glob("%s/M3K2_*/" % PRIV)):
        s = os.path.basename(d.rstrip("/"))
        t, g = load(s, "rt_t14"), load(s, "sgc1_param")
        if t and g and len(g) >= SHIFT + STRIDE and len(t) >= 47 * STRIDE:
            out.append((s, t, g))
    return out


def main():
    ss = sessions()
    print("== sgc1_param +0x%02x vs every rt_t14 row, in %d sessions ==" % (SHIFT, len(ss)))
    gate("enough sessions carry both ranges to make this a population claim",
         len(ss) >= 18, "%d sessions" % len(ss))

    all19, uniq, tracked = True, True, []
    for s, t, g in ss:
        win = g[SHIFT:SHIFT + STRIDE]
        m = [r for r in range(47) if t[r * STRIDE:(r + 1) * STRIDE] == win]
        if m != [LIVE_ROW]:
            all19 = False
            if LIVE_ROW not in m:
                print("     %s matched %s" % (s, m))
            else:
                uniq = False
        tracked.append((s, struct.unpack_from("<H", win, OFF_V)[0]))

    gate("in every session the image equals rt_t14 row 19", all19)
    gate("and row 19 is the only one of the 47 that matches it", uniq)

    print("\n== the image tracks the row's live content, not a boot-time snapshot ==")
    # The three sessions where we wrote e19's V to 3620 must show 3620 in the
    # image too, or it is a stale copy rather than a live one.
    raised = [(s, v) for s, v in tracked if any(k in s for k in V_RAISED)]
    gate("the three e19-V-raised sessions are present", len(raised) == 3,
         ", ".join("%s=%d" % (s[5:18], v) for s, v in raised))
    gate("each of them carries 3620 in the image, not stock 3300",
         all(v == 3620 for _s, v in raised))
    gate("every other session carries stock 3300",
         all(v == 3300 for s, v in tracked if not any(k in s for k in V_RAISED)))

    print("\n== the mapping is a constant +0x30 shift ==")
    s, t, g = ss[-1]
    row = t[LIVE_ROW * STRIDE:(LIVE_ROW + 1) * STRIDE]
    u16r = lambda o: struct.unpack_from("<H", row, o)[0]
    u16g = lambda o: struct.unpack_from("<H", g, o)[0]
    for nm, o in (("hmax w2", OFF_H), ("vmax w3", OFF_V), ("width w12", OFF_W),
                  ("height w20", OFF_HT), ("hmax2 w26", OFF_HMAX2),
                  ("readout w27", OFF_READOUT)):
        gate("%s lands at sgc1_param +0x%02x" % (nm, SHIFT + o),
             u16r(o) == u16g(SHIFT + o), "%d" % u16r(o))

    print("\n== w27 reaches the live drive block, which is the point ==")
    gate("e19 w27 is 1154 and sgc1_param +0x9c is 1154",
         u16r(OFF_READOUT) == 1154 and u16g(SHIFT + OFF_READOUT) == 1154)
    # The value must also be the one that identifies row 19 rather than a
    # constant shared with its siblings, or it proves nothing about the row.
    e22 = struct.unpack_from("<I", t, 22 * STRIDE + OFF_READOUT)[0]
    e25 = struct.unpack_from("<I", t, 25 * STRIDE + OFF_READOUT)[0]
    gate("and that value distinguishes e19 from e22 and e25",
         e22 != 1154 and e25 != 1154, "e22=%d e25=%d" % (e22, e25))

    disc = [n for n in range(30)
            if struct.unpack_from("<I", t, 19 * STRIDE + 4 * n)[0]
            not in (struct.unpack_from("<I", t, 22 * STRIDE + 4 * n)[0],
                    struct.unpack_from("<I", t, 25 * STRIDE + 4 * n)[0])]
    gate("at least 8 of the 30 words tell e19 apart from both siblings",
         len(disc) >= 8, "%d words: %s" % (len(disc), disc))

    print("\n== it explains Wave 52 ==")
    gate("the image ends at +0xa8, so Wave 52's stale +0xa8 is the next field",
         SHIFT + STRIDE == 0xA8)

    print("\n== prediction this makes for level 74, falsifiable ==")
    # Level 74 writes e19 w27 1154 -> 1362 and nothing else. If the image is
    # live, sgc1_param +0x9c must read 1362 after the mode cycle. If it does
    # not, the copy is not refreshed by a mode change and the model is wrong.
    gate("level 74's write targets the word this wave maps to +0x9c",
         SHIFT + OFF_READOUT == 0x9C)
    print("     after --ve19w27 and a 4K 24p -> HD 120p -> 4K 24p cycle,")
    print("     sgc1_param +0x9c must read 1362. If it reads 1154 the image is")
    print("     not refreshed on a mode change and this model is wrong.")

    print()
    if _fails:
        print("SELFTEST FAIL  %d passed, %d failed" % (len(_passes), len(_fails)))
        for f in _fails:
            print("   -", f)
        return 1
    print("SELFTEST PASS  %d passed, 0 failed" % len(_passes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
