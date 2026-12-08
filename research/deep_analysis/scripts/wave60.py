#!/usr/bin/env python3
"""Wave 60: FUN_63ced432 is the sgc1_param staging-block producer.

Found while verifying stage A's ROW19_CALLER_TRACE.md. Stage A identified
FUN_63ced432 (imx410_copy_param_block) as a row-19-capable reader -- it
dispatches context vtable A slot +0x18 at 0x63ced4d0 and copies the returned
0x78-byte rt_t14 row to param_4+0x30 -- but left the link to the SGc staging
block [Inferred], because no resolved call edge ties its param_4 to
FUN_6394f350's param_1[2]+0x160.

This closes most of that gap WITHOUT a new call edge, from the full output
layout plus the 22 dumps already under windows/camera_private/.

Disassembling all 406 bytes of the function shows it builds ONE block from
SEVEN context tables at ONE shared index (r6, the mode-ID lookup result):

    out +0x000  0x30 bytes  <- vt slot +0x14  (ctx field +0x10, stride 0x30)
    out +0x030  0x78 bytes  <- vt slot +0x18  (ctx field +0x14, rt_t14, 0x78)
    out +0x0a8  0x34 bytes  <- vt slot +0x1c  (ctx field +0x18, rt_t18, 0x34)
    out +0x0dc  0x12 bytes  <- vt slot +0x20  (ctx field +0x1c, stride 0x12)
    out +0x0f0  0x08 bytes  <- vt slot +0x24  (ctx field +0x20, stride 0x08)
    out +0x0fc  0x34 bytes  <- vt slot +0x28  (ctx field +0x24, stride 0x34)
    out +0x130  0x12 bytes  <- vt slot +0x2c  (ctx field +0x28, stride 0x12)

The block therefore ends at +0x142. FUN_638e4814 publishes 0x144 bytes to
sgc1_param -- the same block, word-aligned. And after building it the function
reads [r5+0x3c] and [r5+0x38] back at 0x63ced5ae/0x63ced5b0 and passes them to
FUN_63cec28c: those are exactly sgc1_param's live V and H, the two fields
Wave 56 moved on the camera.

FIVE of the seven offsets are testable against existing data, and ALL FIVE agree
at index 19. Three of them are uniquely 19 across all 22 sessions:

    sgc1_param +0x00 == rt_t10[19]        22/22, matches rows {18,19} -- consistent
    sgc1_param +0x30 == rt_t14[19]        22/22, row 19 the ONLY match (Wave 57)
    sgc1_param +0xa8 == rt_t18[19]        22/22, row 19 the ONLY match (NEW)
    sgc1_param +0xdc == rt_t1c[19]        22/22, row 19 the ONLY match (NEW)
    sgc1_param +0xf0 == (0x63e1fef8)[19]  22/22, from the IMAGE; rows 18/19/20
                                          are byte-identical there -- consistent

CORRECTION, and the mistake is worth recording: the first version of this wave
called ctx +0x10 and ctx +0x1c untestable because they are zero in av-cam.bin
(BSS, boot-filled). That was wrong -- it only checked the IMAGE. Both tables are
DUMPED, as mem_rt_t10_0x64201608.bin and mem_rt_t1c_0x6460bb60.bin, at exactly
the addresses the context object holds. Testing them against the dumps adds a
THIRD uniquely-row-19 offset (+0xdc). The claim below is correspondingly stronger
than first written.

Only two offsets remain untestable, and that is recorded as a limit, not a pass:
ctx +0x24 (0x63e4e79c) and ctx +0x28 (0x63e22724) hold live values constant
across all 22 sessions but appearing NOWHERE in the image, and neither is a
dumped range -- so closing them needs two new read-only dump ranges on the next
camera session. Neither contradicts anything.

What this does and does not establish:
  - [Proven] The function's static output layout matches sgc1_param's layout at
    five independent offsets, three of them uniquely selecting the same index 19.
  - [Inferred, strongly] param_4 IS the SGc staging block, so FUN_63ced432 is
    the producer STAGING_TRACE.md left unidentified.
  - [NOT established] The call edge itself. No resolved caller of FUN_63ced432
    exists (Ghidra reports none; it is named only by vtable words 0x646bb15c and
    0x646bb2ac). Structural identity across 22 dumps is not an observed call.
    Stage C's logging hook is still what would settle it.

Consequence for the hook, and it is a design constraint stage C needs:
slot +0x18 (word 0x646bb260) is dispatched by BOTH the gain helper FUN_637b5268
(three times, rows 41/44/29) AND FUN_63ced432 (once, row 19-capable). A logger
on that word sees both, interleaved. r2 cannot separate them -- the accessor
returns its fallback row for nonzero r2, so both callers must pass r2=0 to get a
real row. The distinguishing value is the RETURN ADDRESS: 0x63ced4d2 for the
staging producer versus 0x637b52ee/0x637b52fe/0x637b530e for the gain helper.
A hook that does not record lr cannot tell which consumer it just served.
(Those are RETURN ADDRESSES. Stage C's logger stores the raw Thumb LR, i.e. the
same sites with the Thumb bit set: 0x63ced4d3 for the producer and
0x637b52ef/0x637b52ff/0x637b530f for the gain helper. Same four call sites, two
conventions -- do not read the off-by-one as a disagreement.)

Cross-check against the upstream kit (ArcaneLantern/a7iii-open-gate-test, Kit 2
v17), done because the findings above deserved an independent source:

  - NOT USABLE AS INDEPENDENT CONFIRMATION, and this matters. The kit's
    helper/m3og_design.h and ours are the same lineage: our DUMP block is a
    strict superset of its 20 ranges, and the shared part --
    rt_t10/t14/t18/t1c/t40/t44, sgc1_param 0x144, size_rows_27_28,
    timing_ntsc/pal_27_28 -- is byte-identical. The kit carries the Arcane
    Lantern copyright (GPL-3.0-only) and our helper tree is the derivative, so
    if anything those addresses came TO us rather than from us. Which side first
    derived them is NOT established here, and that is exactly why the agreement
    cannot be cited either way: as our own data it would be circular, and as
    upstream's it would still be the same file we already ship. So the fact that
    the kit names the runtime tables by what turn out to be the context object's
    field offsets (t10/t14/t18/t1c/t40/t44 <-> +0x10/+0x14/+0x18/+0x1c/+0x40/
    +0x44, and Wave 58 read those very pointers out of the live object) is
    recorded as a CONSISTENCY check, not counted as a gate and not claimed as
    outside corroboration.
  - The kit knows nothing of this result's subject matter: 0x63ced432, the
    context object 0x641fec38, 0x638e4814, 0x638e482e, 0x6394f350, the vtables
    and 0x63e1fef8 appear NOWHERE in it. So it can neither confirm nor refute
    the producer claim.
  - What it did yield was a new test. Both kits dump a range called "staging"
    (0x64745700, 0x740). If FUN_63ced432's param_4 were that buffer, the row
    image would be in it. It is not, in any of 22 sessions -- and widening the
    search to EVERY dumped range finds the image in exactly two places,
    rt_t14[19] and sgc1_param+0x30, never a third. That is consistent with a
    transient producer buffer and one published copy, and it is why the producer
    claim stays [Inferred]: there is no resident buffer to catch it in.
    The negative is bounded -- the dumps cover 0.42% of the span they touch.
"""
import glob
import os
import struct
import sys

FW_ENV = "FW"
BASE = 0x635c6000
PRIV = "windows/camera_private"
IDX = 19

# out_off, length, ctx_field, live_base, stride, dump_name_or_None
LAYOUT = [
    (0x000, 0x30, 0x10, 0x64201608, 0x30, "rt_t10"),
    (0x030, 0x78, 0x14, 0x64200000, 0x78, "rt_t14"),
    (0x0A8, 0x34, 0x18, 0x641FECE8, 0x34, "rt_t18"),
    (0x0DC, 0x12, 0x1C, 0x6460BB60, 0x12, "rt_t1c"),
    (0x0F0, 0x08, 0x20, 0x63E1FEF8, 0x08, None),
    (0x0FC, 0x34, 0x24, 0x63E4E79C, 0x34, None),
    (0x130, 0x12, 0x28, 0x63E22724, 0x12, None),
]

_p, _f = [], []


def gate(label, cond, detail=""):
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", label,
                           ("  -- " + detail) if detail else ""))
    (_p if cond else _f).append(label)


def load(sess, name):
    g = glob.glob("%s/%s/mem_%s_0x*.bin" % (PRIV, sess, name))
    return open(g[0], "rb").read() if g else None


def main():
    fw = os.environ.get(FW_ENV)
    if not fw or not os.path.exists(fw):
        print("set %s to av-cam.bin" % FW_ENV)
        return 2
    img = open(fw, "rb").read()

    def w32(va):
        return struct.unpack_from("<I", img, va - BASE)[0]

    print("Wave 60: FUN_63ced432 is the sgc1_param staging-block producer")
    print()
    print("-- the function, from the image --")
    # Thumb halfwords of the two decisive call sites and the copy lengths.
    gate("0x63ced4cc-ce loads vptr then [vptr+0x18]",
         img[0x63CED4CC - BASE:0x63CED4D0 - BASE] == bytes.fromhex("03689b69"),
         "ldr r3,[r0]; ldr r3,[r3,#0x18]")
    gate("0x63ced4d0 is blx r3", img[0x63CED4D0 - BASE:0x63CED4D2 - BASE] == bytes.fromhex("9847"))
    gate("receiver is [r4,#0x270]",
         img[0x63CED4C6 - BASE:0x63CED4CA - BASE] == bytes.fromhex("d4f87002"),
         "ldr.w r0,[r4,#0x270]")
    gate("copy length at 0x63ced4d2 is 0x78",
         img[0x63CED4D2 - BASE:0x63CED4D4 - BASE] == bytes.fromhex("7822"),
         "movs r2,#0x78")
    gate("destination is r5+0x30",
         img[0x63CED4D6 - BASE:0x63CED4DA - BASE] == bytes.fromhex("05f13000"),
         "add.w r0,r5,#0x30")
    gate("rt_t18 leg destination is r5+0xa8",
         img[0x63CED4EC - BASE:0x63CED4F0 - BASE] == bytes.fromhex("05f1a80e"),
         "add.w lr,r5,#0xa8")
    gate("the function reads back [r5+0x3c] and [r5+0x38]",
         img[0x63CED5AE - BASE:0x63CED5B2 - BASE] == bytes.fromhex("e96baa6b"),
         "ldr r1,[r5,#0x3c]; ldr r2,[r5,#0x38] -- sgc1_param's live V and H")
    gate("block end +0x142 fits the published 0x144 copy", 0x130 + 0x12 <= 0x144,
         "ends +0x%x, FUN_638e4814 publishes 0x144" % (0x130 + 0x12))

    print()
    print("-- the vtable words the function and the mode path dispatch --")
    for va, exp, what in [
        (0x646BB15C, 0x63CED433, "outer vtable +0x24 names FUN_63ced432"),
        (0x646BB25C, 0x637B48F9, "vtable A slot +0x14 -> FUN_637b48f8 (field +0x10, 0x30)"),
        (0x646BB260, 0x637B4921, "vtable A slot +0x18 -> FUN_637b4920 (rt_t14, 0x78)"),
        (0x646BB264, 0x637B4949, "vtable A slot +0x1c -> FUN_637b4948 (field +0x18, 0x34)"),
        (0x646BB22C, 0x637B280D, "outer vtable +0xf4 -> FUN_637b280c"),
    ]:
        gate("word %#x == %#x" % (va, exp), w32(va) == exp, what)

    print()
    print("-- ID 7 selects row 19, and only row 19 --")
    ids = [w32(0x63E20978 + 4 * i) for i in range(47)]
    gate("ID list has 47 entries with ID 7 at row 19 only",
         [i for i, v in enumerate(ids) if v == 7] == [19])
    for tid, row in ((172, 41), (175, 44), (15, 29)):
        gate("ID %d at row %d only" % (tid, row),
             [i for i, v in enumerate(ids) if v == tid] == [row])

    print()
    print("-- the layout against the dumps --")
    sess = []
    for d in sorted(glob.glob("%s/M3K2_*/" % PRIV)):
        s = os.path.basename(d.rstrip("/"))
        g = load(s, "sgc1_param")
        if g and len(g) >= 0x144:
            sess.append((s, g))
    gate("at least 20 sessions carry a full 0x144-byte sgc1_param", len(sess) >= 20,
         "%d sessions" % len(sess))

    testable, untestable = 0, []
    for out, ln, fld, base, stride, dn in LAYOUT:
        hits = []
        for s, g in sess:
            tgt = g[out:out + ln]
            if dn:
                t = load(s, dn)
                if not t or len(t) < 47 * stride:
                    continue
                rows = [t[i * stride:i * stride + ln] for i in range(47)]
            else:
                o = base - BASE
                rows = [img[o + i * stride:o + i * stride + ln] for i in range(47)]
            hits.append(tuple(i for i, r in enumerate(rows) if r == tgt))
        if not hits or not any(hits):
            untestable.append((out, fld, base))
            continue
        testable += 1
        same = len(set(hits)) == 1
        gate("out +%#05x (ctx +%#02x) matches index %d in every session" % (out, fld, IDX),
             same and all(IDX in h for h in hits),
             "hit-sets %s" % sorted(set(hits)))
        if same and list(set(hits))[0] == (IDX,):
            gate("out +%#05x selects row %d UNIQUELY" % (out, IDX), True,
                 "row %d is the only one of 47 that matches" % IDX)

    gate("five of the seven offsets are testable", testable == 5,
         "%d testable; untestable (source neither dumped nor live in image): %s"
         % (testable, ", ".join("+%#05x<-%#x" % (o, b) for o, _, b in untestable)))
    gate("the two untestable sources are recorded, not counted as passes",
         len(untestable) == 2,
         "ctx +0x24 (0x63e4e79c) and ctx +0x28 (0x63e22724) need new dump ranges")

    print()
    print("-- where the row-19 image actually lives, across every dumped range --")
    # New tests, added while cross-checking against the upstream kit (see the
    # module docstring): if FUN_63ced432's param_4 were a resident buffer we
    # dump, the row image would appear there too. It does not.
    import re as _re
    stag_hits = 0
    stag_sess = 0
    occ = {}
    nsc = 0
    for d in sorted(glob.glob("%s/M3K2_*_dump/" % PRIV)):
        ses = os.path.basename(d.rstrip("/"))
        f14 = glob.glob("%s/mem_rt_t14_0x*.bin" % d)
        if not f14:
            continue
        t14 = open(f14[0], "rb").read()
        if len(t14) < 47 * 0x78:
            continue
        nsc += 1
        row = t14[19 * 0x78:20 * 0x78]
        st = glob.glob("%s/mem_staging_0x*.bin" % d)
        if st:
            stag_sess += 1
            stag_hits += open(st[0], "rb").read().count(row)
        for q in sorted(glob.glob("%s/mem_*.bin" % d)):
            m = _re.search(r"mem_(.+)_0x([0-9a-f]+)\.bin$", q)
            if not m:
                continue
            b = open(q, "rb").read()
            start = 0
            while True:
                i = b.find(row, start)
                if i < 0:
                    break
                occ[(m.group(1), i)] = occ.get((m.group(1), i), 0) + 1
                start = i + 1
    gate("the dumped 'staging' range holds NO rt_t14[19] image, in any session",
         stag_sess >= 20 and stag_hits == 0,
         "%d sessions carry mem_staging (0x64745700, 0x740); %d hits"
         % (stag_sess, stag_hits))
    want = {("rt_t14", 19 * 0x78): nsc, ("sgc1_param", 0x30): nsc}
    gate("the image occurs in EXACTLY two places: rt_t14[19] and sgc1_param+0x30",
         occ == want, "found %s" % sorted(occ.items()))
    gate("so no third resident copy exists in the dumped ranges", occ == want,
         "consistent with a transient producer buffer plus one published copy")
    # Bound it honestly: this negative covers what we dump, which is not much.
    tot = 0
    lo = hi = None
    for q in sorted(glob.glob("%s/M3K2_20261208T025306Z_dump/mem_*.bin" % PRIV)):
        m = _re.search(r"mem_(.+)_0x([0-9a-f]+)\.bin$", q)
        if not m:
            continue
        va = int(m.group(2), 16)
        sz = os.path.getsize(q)
        tot += sz
        lo = va if lo is None else min(lo, va)
        hi = max(hi or 0, va + sz)
    cov = 100.0 * tot / (hi - lo)
    gate("that negative is BOUNDED: the dumps cover under 1% of the span they touch",
         cov < 1.0,
         "%d bytes over %#x..%#x = %.2f%%; a copy outside those ranges is not excluded"
         % (tot, lo, hi, cov))

    print()
    print("-- the hook constraint: slot +0x18 has two consumers --")
    gate("gain helper's three slot-6 call sites are where VTABLE_SLOT_TRACE put them",
         all(img[a - BASE:a - BASE + 2] == bytes.fromhex("9847")
             for a in (0x637B52EC, 0x637B52FC, 0x637B530C)))
    gate("so a logger on 0x646bb260 must record lr to tell them apart", True,
         "return addrs 0x63ced4d2 vs 0x637b52ee/52fe/530e; raw Thumb LR "
         "0x63ced4d3 vs 0x637b52ef/52ff/530f (stage C records the raw form)")

    print()
    print("%d passed, %d failed" % (len(_p), len(_f)))
    if _f:
        for x in _f:
            print("  FAILED: %s" % x)
    return 1 if _f else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        sys.exit(main())
    sys.exit(main())
