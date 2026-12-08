#!/usr/bin/env python3
"""Wave 56: e19 is the live 4K 24p timing row, and it is the ONLY one.

Three single-entry writes, each with its own before/after pair, each with the drive
confirmed to have run in between. Together they close the question Wave 51 opened and
Waves 53/55 narrowed:

    write            pair                     table after        live V      verdict
    e25 V+height     182648Z -> 182816Z       3620 / Ht 2560     3300        NOT live
    e19 V (undo)     222121Z -> 222434Z       3620 -> 3300       3620->3300  LIVE
    e22 V            222434Z -> 222952Z       3620               3300        NOT live

So Wave 51's three-entry write moved the hardware because of e19 alone. The 4K geometry
row e25 does not supply the drive's timing, and neither does e22.

The e19 pair is SINGLE-VARIABLE, which the morning's run was not. On 190556Z -> 190926Z
the VTOTAL bias also changed 320 -> 0, so attribution had an open confound. By 222121Z
the bias was already 0 and stayed 0, so the undo changed exactly one 32-bit word.

Why the two nulls are real nulls and not unlatched writes. A table write does nothing
until a mode change, so a null proves nothing unless the drive actually ran. Both
stalled dumps lost the transcript's encoder summary and klog, which is where that
evidence normally lives. It survives in refresh_state instead: +0x14 and +0x48 are a
(n, n+1) pair that climbs with drive activity inside a boot and RESETS at boot. It
advanced by 4954 across the e25 pair and 15320 across the e22 pair, so in both the
drive ran between the write and the dump. In the e19 pair it advanced 37314, and the
live V changed -- which by itself proves a re-latch, since the drive only re-reads the
table on a mode change.

The same counter answers what diff_dump.py reports as "cannot tell" when a session has
no klog: a DECREASE between two dumps means the camera restarted. It is 16-bit, so a
wrap would also read as a decrease; 222952Z sits at 63304, close to that edge.

One correction to diff_dump.py's output: it reports `staging` as signal, but staging
differs by a handful of scattered single bytes between unrelated pairs as well, with
repeating offsets. It is volatile bookkeeping and should not be read as signal.

    wave56.py selftest
"""
import glob
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PRIVATE = REPO / "windows" / "camera_private"

# the three controls, oldest first
E25_A, E25_B = "M3K2_20261207T182648Z_dump", "M3K2_20261207T182816Z_dump"
E19_A, E19_B = "M3K2_20261207T222121Z_dump", "M3K2_20261207T222434Z_dump"
E22_A, E22_B = "M3K2_20261207T222434Z_dump", "M3K2_20261207T222952Z_dump"
MORNING_A, MORNING_B = "M3K2_20261207T190556Z_dump", "M3K2_20261207T190926Z_dump"

STRIDE, OFF_H, OFF_V, OFF_W, OFF_HT = 0x78, 0x8, 0xC, 0x30, 0x50
LIVE_H, LIVE_V = 0x38, 0x3C
ACT_A, ACT_B = 0x14, 0x48
BIAS_OFF = 0xB0          # the .bss VTOTAL bias halfword, as Wave 55 reads it
V0, V1, HT0, HT1 = 3300, 3620, 2160, 2560
OK, BAD = [0], [0]


def gate(what, ok, detail=""):
    (OK if ok else BAD)[0] += 1
    print(f"  [{'PASS' if ok else 'FAIL'}] {what}  {detail}")


def rng(sess, nm):
    p = next(iter((PRIVATE / sess).glob(f"mem_{nm}_0x*.bin")), None)
    return p.read_bytes() if p else None


def t14(sess, e, off):
    return struct.unpack_from("<I", rng(sess, "rt_t14"), e * STRIDE + off)[0]


def live(sess, off=LIVE_V):
    return struct.unpack_from("<H", rng(sess, "sgc1_param"), off)[0]


def act(sess):
    r = rng(sess, "refresh_state")
    return None if not r or len(r) < ACT_B + 2 else struct.unpack_from("<H", r, ACT_A)[0]


def bias(sess):
    b = rng(sess, "vt_bias_obj")
    return None if not b or len(b) < BIAS_OFF + 2 else \
        struct.unpack_from("<H", b, BIAS_OFF)[0]


def diff_offsets(a, b, nm):
    x, y = rng(a, nm), rng(b, nm)
    if x is None or y is None:
        return None
    return [o for o in range(min(len(x), len(y))) if x[o] != y[o]]


def selftest():
    print("== the e19 undo: one word, and the drive followed ==")
    gate("before, e19 carries the patch and the drive runs it",
         t14(E19_A, 19, OFF_V) == V1 and live(E19_A) == V1, f"e19 {V1}, live {V1}")
    gate("before, the siblings and the 4K row are stock",
         t14(E19_A, 22, OFF_V) == V0 and t14(E19_A, 25, OFF_V) == V0)
    gate("after, e19 is restored and the drive followed it down",
         t14(E19_B, 19, OFF_V) == V0 and live(E19_B) == V0, f"e19 {V0}, live {V0}")
    offs = diff_offsets(E19_A, E19_B, "rt_t14")
    gate("exactly two bytes of rt_t14 moved, and they are e19's V halfword",
         offs == [19 * STRIDE + OFF_V, 19 * STRIDE + OFF_V + 1],
         f"{[hex(o) for o in offs]}")
    offs = diff_offsets(E19_A, E19_B, "sgc1_param")
    gate("exactly two bytes of sgc1_param moved, and they are the live V",
         offs == [LIVE_V, LIVE_V + 1], f"{[hex(o) for o in offs]}")
    gate("SINGLE VARIABLE: the bias was already zero and stayed zero",
         bias(E19_A) == 0 and bias(E19_B) == 0,
         "unlike the morning pair, which also cleared 320 -> 0")
    gate("the morning pair really did carry that confound",
         bias(MORNING_A) != 0 and bias(MORNING_B) == 0,
         f"{bias(MORNING_A)} -> {bias(MORNING_B)}")
    gate("the live H never moved", live(E19_A, LIVE_H) == live(E19_B, LIVE_H) == 455)
    gate("the mode cycle is self-evidencing: the drive only re-reads on a mode change",
         live(E19_A) != live(E19_B))

    print("\n== nothing downstream moved: Wave 53's isolation holds a third time ==")
    for nm in ("enc_state_yc", "avc_row4", "create_ch_23976", "yc_mode_table",
               "rt_t18", "rt_t40"):
        d = diff_offsets(E19_A, E19_B, nm)
        gate(f"{nm} is byte-identical across the e19 pair", d == [], f"{len(d or [])} bytes")
    gate("enc_state_yc being identical also rules out a restart (Wave 55: a boot zeroes it)",
         diff_offsets(E19_A, E19_B, "enc_state_yc") == [])

    print("\n== the e22 control: the write landed, the drive ignored it ==")
    gate("e22 took the value and read it back", t14(E22_B, 22, OFF_V) == V1, f"{V1}")
    gate("e19 and e25 stayed stock through it",
         t14(E22_B, 19, OFF_V) == V0 and t14(E22_B, 25, OFF_V) == V0)
    offs = diff_offsets(E22_A, E22_B, "rt_t14")
    gate("exactly two bytes of rt_t14 moved, and they are e22's V halfword",
         offs == [22 * STRIDE + OFF_V, 22 * STRIDE + OFF_V + 1],
         f"{[hex(o) for o in offs]}")
    gate("the drive did NOT follow e22", live(E22_A) == live(E22_B) == V0, f"live {V0}")
    gate("sgc1_param did not move at all", diff_offsets(E22_A, E22_B, "sgc1_param") == [])
    gate("the bias stayed zero on both sides", bias(E22_A) == 0 and bias(E22_B) == 0)
    gate("rt_t18 and rt_t40 did not move either",
         diff_offsets(E22_A, E22_B, "rt_t18") == []
         and diff_offsets(E22_A, E22_B, "rt_t40") == [])

    print("\n== the e25 control, restated from named sessions ==")
    gate("e25 took both words: V and the 3:2 height",
         t14(E25_B, 25, OFF_V) == V1 and t14(E25_B, 25, OFF_HT) == HT1, f"{V1}/{HT1}")
    gate("its siblings stayed stock",
         t14(E25_B, 19, OFF_V) == V0 and t14(E25_B, 22, OFF_V) == V0)
    gate("the drive did NOT follow e25", live(E25_A) == live(E25_B) == V0)

    print("\n== each null had a drive that actually ran, so each is a real null ==")
    for nm, a, b, least in (("e25", E25_A, E25_B, 1000),
                            ("e19", E19_A, E19_B, 1000),
                            ("e22", E22_A, E22_B, 1000)):
        d = act(b) - act(a)
        gate(f"the {nm} pair advanced the activity counter", d >= least,
             f"+{d} ({act(a)} -> {act(b)})")

    print("\n== the instrument: refresh_state as an activity and restart marker ==")
    sess = sorted(Path(p).parent.name for p in glob.glob(
        str(PRIVATE / "M3K2_*" / "mem_refresh_state_0x*.bin")))
    pairs = [(s, struct.unpack_from("<H", rng(s, "refresh_state"), ACT_A)[0],
              struct.unpack_from("<H", rng(s, "refresh_state"), ACT_B)[0])
             for s in sess if act(s) is not None]
    gate("+0x48 is always +0x14 plus one, in every session carrying the range",
         all(c == a + 1 for _, a, c in pairs), f"{len(pairs)} sessions")
    gate("the counter is NOT globally monotonic, because it resets at boot",
         any(pairs[i + 1][1] < pairs[i][1] for i in range(len(pairs) - 1)),
         "a decrease between two dumps marks a restart")
    gate("neither of today's confirming pairs shows a decrease",
         act(E19_B) > act(E19_A) and act(E22_B) > act(E22_A), "same boot in both")
    gate("the e19 patch survived 3 idle hours with the counter standing still",
         act(MORNING_B) == act(E19_A) and t14(E19_A, 19, OFF_V) == V1,
         f"{act(MORNING_B)} == {act(E19_A)}: no restart, no activity")

    print("\n== diff_dump.py reports `staging` as signal; it is volatile ==")
    here = diff_offsets(E19_A, E19_B, "staging")
    other = diff_offsets(MORNING_A, MORNING_B, "staging")
    older = diff_offsets(E25_A, E25_B, "staging")
    gate("staging moves in unrelated pairs too, so it is not signal",
         bool(other) and bool(older) and len(here or []) < 32,
         f"e19 pair {len(here or [])}, morning {len(other or [])}, e25 {len(older or [])}")
    gate("and its offsets repeat across those unrelated pairs",
         bool(set(other or []) & set(older or [])),
         f"shared {[hex(o) for o in sorted(set(other or []) & set(older or []))][:6]}")

    print(f"\n{'SELFTEST PASS' if not BAD[0] else 'SELFTEST FAIL'}  "
          f"{OK[0]} passed, {BAD[0]} failed")
    return 1 if BAD[0] else 0


if __name__ == "__main__":
    sys.exit(selftest() if len(sys.argv) > 1 and sys.argv[1] == "selftest"
             else (print(__doc__) or 0))
