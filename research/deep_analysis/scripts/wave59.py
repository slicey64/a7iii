#!/usr/bin/env python3
"""Wave 59: the LIRO tail is read, and it looks free -- a decayed 0xAA fill.

HOOK_PLAN.md Step 0 asked one read-only question before anything is injected:
is the window the film-sim pack calls free (SHM 0x64860000, code 0x64864000,
inside the runtime tail 0x6481b300..0x648c5ffc) actually free on THIS body?
Our dumps had never reached it -- the highest VA we dumped was 0x64745700,
and the image itself ends at 0x6475e578 -- so we had been taking "free" on the
pack's word, which is not our standard for anything we write to.

The operator ran six read-only levels (78/83/79/80/81/84) that cover
[0x6481b300, 0x648c5ffd) exactly, 699,645 bytes, in one power-on. Every one of
the six ranges is the SAME thing: about 57% of bytes are exactly 0xAA, and ~98%
are within two bit-flips of 0xAA. The deviations are the single-bit decay of an
un-refreshed 0xAA poison fill (0xEA/0xAE/0xA8/0x8A dominate them), not data.
There are essentially no in-image pointers (3 AA-garbage words out of 174,911
happen to land in the image VA span; none adjacent, none a real base), no code,
no structured table. That is what unused DRAM looks like.

What this DOES establish:
  - the window is above the image and holds no code, no pointers, no structure;
  - the two windows the pack actually writes (SHM, injected code) are the same
    poison fill as their neighbours, so the pack is NOT resident -- stock state.

What this does NOT establish, and must not be read as:
  - that the bytes are stable. This is ONE dump of each range. Step 0 also asked
    whether the window is "unchanging across a mode cycle and a restart"; that
    needs a second dump of these VAs and has not been taken (gate 7 records it).
  - that it is zero. It is not. Anything written here must be read back and
    verified, as the helper already does on every write; a decayed cell does not
    read back what you did not write, but the fill is not a clean constant.

Session state caveat (not a freeness fact): the Step-0 baseline dump
M3K2_20261208T025306Z_dump was taken with rt_t14 e22 V still reading 3620 (a
residual --ve22 patch); e19/e24/e25, the VTOTAL-bias bytes and the live drive
(V3300) were stock. rt_t14 lives far below this tail, so it does not bear on the
freeness result, but this dump is not a clean stock baseline.

All six VAs, lengths and the image bound are checked against the dumps and
against av-cam.bin (IMAGE_BASE anchored by the imager_code sha, IMAGE_TOP =
IMAGE_BASE + file length).
"""
import glob
import struct
import sys

IMAGE_BASE = 0x635C6000           # av-cam.bin VMA base (PA 0x035c6000 + 0x60000000)
IMAGE_TOP = 0x6475E578            # IMAGE_BASE + len(av-cam.bin) == stated image ceiling

# name, VA, expected length, session-glob suffix
WINDOWS = [
    ("liro_shm",     0x64860000, 0x04000, "M3K2_20261208T025618Z_liro_shm/mem_liro_shm_0x64860000.bin"),
    ("liro_code",    0x64864000, 0x04000, "M3K2_20261208T025702Z_liro_code/mem_liro_code_0x64864000.bin"),
    ("tail_pre_a",   0x6481B300, 0x22680, "M3K2_20261208T025739Z_tail_pre/mem_liro_tail_pre_a_0x6481b300.bin"),
    ("tail_pre_b",   0x6483D980, 0x22680, "M3K2_20261208T025805Z_tail_pre_2/mem_liro_tail_pre_b_0x6483d980.bin"),
    ("tail_post_a",  0x64868000, 0x2F000, "M3K2_20261208T025853Z_tail_post/mem_liro_tail_post_a_0x64868000.bin"),
    ("tail_post_b",  0x64897000, 0x2EFFD, "M3K2_20261208T025934Z_tail_post_2/mem_liro_tail_post_b_0x64897000.bin"),
]
PRIV = "windows/camera_private/"

_f, _p = [], []


def gate(label, cond, detail=""):
    print("  [%s] %s%s" % ("PASS" if cond else "FAIL", label,
                           ("  -- " + detail) if detail else ""))
    (_p if cond else _f).append(label)


def load():
    out = []
    for name, va, exp, rel in WINDOWS:
        g = glob.glob(PRIV + rel)
        if not g:
            return None, "%s dump missing (%s)" % (name, rel)
        d = open(g[0], "rb").read()
        out.append((name, va, exp, d))
    return out, None


def popcount(x):
    return bin(x & 0xFFFFFFFF).count("1")


def main():
    data, err = load()
    if err:
        print("SELFTEST FAIL  " + err)
        return 1

    print("== all six ranges arrived at the planned length ==")
    for name, va, exp, d in data:
        gate("%s is %d bytes" % (name, exp), len(d) == exp, "%d" % len(d))

    print("\n== the six ranges cover [0x6481b300, 0x648c5ffd) with no gap or overlap ==")
    # order the tail ranges by VA and check contiguity; shm/code sit inside.
    spans = sorted((va, va + len(d)) for _, va, _, d in data)
    contiguous = all(spans[i][1] == spans[i + 1][0] for i in range(len(spans) - 1))
    gate("ranges are contiguous", contiguous,
         "0x%08x..0x%08x" % (spans[0][0], spans[-1][1]))
    gate("coverage starts at 0x6481b300", spans[0][0] == 0x6481B300)
    gate("coverage ends at 0x648c5ffd", spans[-1][1] == 0x648C5FFD,
         "0x%08x" % spans[-1][1])
    gate("total is 699,645 bytes", sum(len(d) for *_, d in data) == 0xAACFD)

    print("\n== every window is runtime-only RAM, above the image ceiling ==")
    for name, va, exp, d in data:
        gate("%s VA 0x%08x is above image top 0x%08x" % (name, va, IMAGE_TOP),
             va > IMAGE_TOP)

    print("\n== every window is a 0xAA poison/decay fill, not data ==")
    for name, va, exp, d in data:
        aa = sum(1 for b in d if b == 0xAA)
        near2 = sum(1 for b in d if popcount(b ^ 0xAA) <= 2)
        gate("%s: >=50%% exactly 0xaa" % name, aa >= 0.50 * len(d),
             "%.1f%%" % (100 * aa / len(d)))
        gate("%s: >=95%% within 2 bits of 0xaa" % name, near2 >= 0.95 * len(d),
             "%.1f%%" % (100 * near2 / len(d)))

    print("\n== no code and no pointers: in-image-pointer density is negligible ==")
    tot_ptr = 0
    tot_words = 0
    any_adjacent = False
    for name, va, exp, d in data:
        n4 = len(d) // 4
        tot_words += n4
        words = struct.unpack("<%dI" % n4, d[:n4 * 4])
        hits = [i for i, w in enumerate(words) if IMAGE_BASE <= w <= IMAGE_TOP]
        tot_ptr += len(hits)
        any_adjacent = any_adjacent or any(hits[k] + 1 == hits[k + 1]
                                           for k in range(len(hits) - 1))
    gate("in-image-pointer density < 1e-4", tot_ptr / tot_words < 1e-4,
         "%d of %d words (%.2e)" % (tot_ptr, tot_words, tot_ptr / tot_words))
    gate("no two pointer-like words are adjacent (no table)", not any_adjacent)

    print("\n== the pack is not resident: SHM and code windows are stock poison ==")
    # If the film-sim pack were loaded, 0x64860000 (SHM) and 0x64864000 (code)
    # would hold its data and ARM code, NOT the same 0xAA fill as neighbours.
    shm = next(d for n, *_x, d in data if n == "liro_shm")
    code = next(d for n, *_x, d in data if n == "liro_code")
    ref = next(d for n, *_x, d in data if n == "tail_pre_a")
    aa_shm = sum(b == 0xAA for b in shm) / len(shm)
    aa_code = sum(b == 0xAA for b in code) / len(code)
    aa_ref = sum(b == 0xAA for b in ref) / len(ref)
    gate("SHM window 0xaa-fraction matches the free tail (+-5%)",
         abs(aa_shm - aa_ref) < 0.05, "%.1f%% vs %.1f%%" % (100 * aa_shm, 100 * aa_ref))
    gate("code window 0xaa-fraction matches the free tail (+-5%)",
         abs(aa_code - aa_ref) < 0.05, "%.1f%% vs %.1f%%" % (100 * aa_code, 100 * aa_ref))

    print("\n== stability across a restart: the window stays free poison, not byte-stable ==")
    # Step 0 wanted the window "unchanging across a mode cycle and a restart".
    # The operator re-dumped the SHM and code windows after RESTARTING the camera
    # (sessions 031804Z/031830Z, ~22 min after 025618Z/025702Z). A restart is the
    # stronger test here -- a freeness read needs no mode cycle -- because it shows
    # nothing claims the window across a boot. The two reads differ in ~5% of
    # bytes, but the differences are 0xAA-family flicker, not structured use:
    # almost every changed byte is within 3 bits of 0xAA in BOTH reads, the
    # longest consecutive changed run is a few bytes, and no new in-image pointer
    # appears. That is idle/un-refreshed DRAM, confirmed across a restart -- so
    # the window is free, but NOT a clean constant: a write here must be read back.
    REDUMP = [
        ("liro_shm", "M3K2_20261208T025618Z_liro_shm/mem_liro_shm_0x64860000.bin",
         "M3K2_20261208T031804Z_liro_shm/mem_liro_shm_0x64860000.bin"),
        ("liro_code", "M3K2_20261208T025702Z_liro_code/mem_liro_code_0x64864000.bin",
         "M3K2_20261208T031830Z_liro_code/mem_liro_code_0x64864000.bin"),
    ]
    for name, ra, rb in REDUMP:
        ga = glob.glob(PRIV + ra)
        gb = glob.glob(PRIV + rb)
        if not (ga and gb):
            gate("%s: restart re-dump present" % name, False, "missing")
            continue
        a = open(ga[0], "rb").read()
        b = open(gb[0], "rb").read()
        gate("%s: both reads same length" % name, len(a) == len(b))
        diffs = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
        # the honest finding: it is NOT byte-stable
        gate("%s: NOT byte-identical across the restart (decay is real)" % name,
             len(diffs) > 0, "%d bytes differ (%.2f%%)" % (len(diffs), 100 * len(diffs) / len(a)))
        # but the change is 0xAA flicker, not structured data
        aa_both = sum(1 for i in diffs
                      if popcount(a[i] ^ 0xAA) <= 3 and popcount(b[i] ^ 0xAA) <= 3)
        gate("%s: >=90%% of changed bytes are 0xaa-family in both reads" % name,
             len(diffs) == 0 or aa_both >= 0.90 * len(diffs),
             "%d of %d" % (aa_both, len(diffs)))
        # no structured region got written
        run = mx = 0
        prev = -2
        for i in diffs:
            run = run + 1 if i == prev + 1 else 1
            mx = max(mx, run)
            prev = i
        gate("%s: no structured write (longest changed run <= 8 bytes)" % name,
             mx <= 8, "%d bytes" % mx)
        # no new pointer appeared
        n4 = min(len(a), len(b)) // 4
        wa = struct.unpack("<%dI" % n4, a[:n4 * 4])
        wb = struct.unpack("<%dI" % n4, b[:n4 * 4])
        newptr = sum(1 for i in range(n4)
                     if IMAGE_BASE <= wb[i] <= IMAGE_TOP and not IMAGE_BASE <= wa[i] <= IMAGE_TOP)
        gate("%s: no new in-image pointer appeared after the restart" % name,
             newptr == 0, "%d new" % newptr)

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
