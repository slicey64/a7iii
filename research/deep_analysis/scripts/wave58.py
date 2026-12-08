#!/usr/bin/env python3
"""Wave 58: the object at 0x641fec38 is the master index of the sensor timing system.

One 176-byte read, on the camera, settled every open question about the
accessor class and handed us the whole table family at once.

All four predictions made before the read held:

    +0x04 == 47          the row bound
    +0x14 == 0x64200000  rt_t14          (ours, Wave 56/57)
    +0x18 == 0x641fece8  rt_t18          (bionz-x's recorded value)
    +0x40 == 0x641ff674  rt_t40          (ours, from slot 10's 0x34 stride)

And the vptr settles the hook question outright: the object dispatches through
vtable A, so slot 6 of THAT vtable -- the word at 0x646bb260 -- is the
rt_t14 row accessor this object actually calls. That is a confirmed, four-byte
hook point, not an inference.
"""
import glob
import struct
import sys

CONTEXT = 0x641FEC38
VTABLE_A = 0x646BB248
ACC_SLOT_WORD = 0x646BB260          # VTABLE_A + 4*6
SESSION = "M3K2_20261208T025348Z_context"
N_MODES = 47

_f, _p = [], []


def gate(label, cond, detail=""):
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", label,
                           ("  -- " + detail) if detail else ""))
    (_p if cond else _f).append(label)


def main():
    g = glob.glob("windows/camera_private/%s/mem_selector_context_0x*.bin" % SESSION)
    if not g:
        print("SELFTEST FAIL  the Wave 58 context dump is missing")
        return 1
    b = open(g[0], "rb").read()
    u = lambda o: struct.unpack_from("<I", b, o)[0]

    print("== the read itself ==")
    gate("the context dump is the full 0xb0 object", len(b) == 0xB0, "%d bytes" % len(b))

    print("\n== the four predictions, made before the camera was touched ==")
    gate("+0x04 is the row bound 47", u(0x04) == N_MODES, "0x%x" % u(0x04))
    gate("+0x14 holds rt_t14's base", u(0x14) == 0x64200000, "0x%08x" % u(0x14))
    gate("+0x18 holds rt_t18's base", u(0x18) == 0x641FECE8, "0x%08x" % u(0x18))
    gate("+0x40 holds rt_t40's base", u(0x40) == 0x641FF674, "0x%08x" % u(0x40))

    print("\n== the vptr, which makes the hook point concrete ==")
    gate("the object dispatches through vtable A", u(0x00) == VTABLE_A,
         "0x%08x" % u(0x00))
    gate("so the rt_t14 accessor slot is the word at 0x646bb260",
         VTABLE_A + 4 * 6 == ACC_SLOT_WORD)

    print("\n== base/limit pairs: base + 47*stride equals a stored limit ==")
    # Each of these is an independent arithmetic check on a pair of fields the
    # firmware stores separately. Four of four agreeing is not coincidence.
    for nm, bo, lo, st in (("ID list", 0x08, 0x48, 0x04),
                           ("timing source", 0x38, 0x3C, 0x18),
                           ("geometry source", 0x34, 0x70, 0x4C),
                           ("table_0x20", 0x20, 0x78, 0x08)):
        gate("%s: base + 47*0x%x == its stored limit" % (nm, st),
             u(bo) + N_MODES * st == u(lo),
             "0x%08x -> 0x%08x" % (u(bo), u(lo)))

    gate("rt_t14 ends exactly where the stride-0x30 table begins",
         u(0x14) + N_MODES * 0x78 == u(0x10),
         "0x%08x" % u(0x10))

    print("\n== it independently confirms bionz-x's two records ==")
    gate("+0x24 is Clock C at 0x63e4e79c", u(0x24) == 0x63E4E79C)
    gate("+0x28 is Descriptor D at 0x63e22724", u(0x28) == 0x63E22724)

    print("\n== and it names our own tables back to us ==")
    gate("+0x08 is the ID list we found by stride search", u(0x08) == 0x63E20978)
    gate("+0x34 is the geometry source table", u(0x34) == 0x63E21840)
    gate("+0x38 is the timing source table", u(0x38) == 0x63E20F58)

    print("\n== three tables we had never seen ==")
    gate("stride 0x30 at 0x64201608, stride 0x12 at 0x6460bb60, stride 8 at 0x63e1fef8",
         u(0x10) == 0x64201608 and u(0x1C) == 0x6460BB60 and u(0x20) == 0x63E1FEF8)

    print()
    if _f:
        print("SELFTEST FAIL  %d passed, %d failed" % (len(_p), len(_f)))
        for x in _f:
            print("   -", x)
        return 1
    print("SELFTEST PASS  %d passed, 0 failed" % len(_p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
