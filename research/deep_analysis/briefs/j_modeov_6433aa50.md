TASK: add three pinned helper levels that exercise the verified 0x6433aa50
driver-mode override, build them, and wire them into m3og.py. This is the first
RAM-only open-gate lever (FINDINGS Waves 66-68). No camera; built+pinned+gated
code and a report only.

## The mechanism (all [Proven-from-firmware], already verified by Claude -- do not re-litigate, but you MAY re-confirm)

- FUN_63937a30 is a 4K-movie driver-mode selector. At 0x63937abc..0x63937ac4 it
  loads GOT[0x64757b4c]=0x6433aa40 (cam_status), reads *(0x6433aa50) (= +0x10),
  and if nonzero does `str r3,[r1]` -- overriding the mode code the selector
  would otherwise emit. Stock *(0x6433aa50) == 0x0 in both camera dumps (dormant).
- Sole BL caller: 0x63953cfa (`bl 0x63937a30`). The override lands BEFORE the
  APS-C/S35 remap FUN_63d42290, which 0x63933290 calls only when the APS-C flag
  [sp,#0x48] is set.
- The override value is the PRE-remap mode code. Remap leaves (S35 only):
  0x13->0x4c, 0x89->0x4c, 0x1f->0x4d, 0x44->0x45, 0x46->0x59; 0x4c->0x4c identity.
  In full-frame the remap does not run and the written code passes through.
- Write width is a 32-bit word (ldr/str word at [r1]).

## What to build -- three levels

Pick level numbers 88 (modeov4c), 89 (modeov13), 90 (modeov_off), consistent with
the existing per-level .so + SHA pin scheme. Follow the ve19ht family
(LEVEL 72/73) as the structural template: strict stock-state interlock, write via
the existing mmap/poke path, read-back verify, descriptive output, recipe print.

Add to m3og_design.h:
    #define MODEOV_VA     0x6433aa50u
    #define MODEOV_STOCK  0x0u
    #define MODEOV_CTRL   0x4cu
    #define MODEOV_PROBE  0x13u

Level 88 `modeov4c` (CONTROL): refuse unless *(MODEOV_VA) == MODEOV_STOCK (0).
Write u32 MODEOV_CTRL (0x4c). Read back; confirm == 0x4c or report mismatch and
undo. 0x4c is remap-identity, output height 2160, sensor <=3376 -> freeze-safe
and Stage-H-safe in any FOV. Print recipe: "In 4K movie, cycle 4K 24p -> HD 120p
-> 4K 24p, record a short clip in each, then dump. This proves the override hook
takes effect (the dump will show which drive the forced 0x4c selected) without
risking geometry. Undo with modeov_off."

Level 89 `modeov13` (PROBE): refuse unless *(MODEOV_VA) == MODEOV_STOCK (0) --
require running modeov_off first if a prior value is present, as the refusal text
should say. Write u32 MODEOV_PROBE (0x13). Read back; confirm. Print recipe and a
HARD precondition in the text: "MUST be shot in FULL-FRAME (APS-C/S35 OFF). In
Super35 the remap collapses 0x13 to 0x4c and the test is void. 0x13 is the
5012x2820 drive (2820<=3376, freeze-safe). Cycle 4K 24p -> HD 120p -> 4K 24p
full-frame, record each, dump. Undo with modeov_off." Do not promise a taller
file; output assertions downstream are untouched -- this tests whether the
override redirects the 4K movie drive.

Level 90 `modeov_off` (UNDO): refuse unless *(MODEOV_VA) is a known written value
(0x4c or 0x13). Write u32 MODEOV_STOCK (0). Read back; confirm == 0. The undo for
both 88 and 89.

## Integration + build + verify

1. Register 88/89/90 in the m3og.c compile-time guards (the LEVEL set at line
   ~122 and any writing-level macro) so they build as WRITING levels (not
   read-only). Keep -O1 (writing-level profile).
2. Add `88:modeov4c 89:modeov13 90:modeov_off` to the build_m3og.sh pair list.
3. Build with the existing zig pipeline. Run emu_m3og.py over the three new .so
   (no FP/SIMD, structure/marker checks) and report its output.
4. Add three STEP entries + SHA-256 pins to m3og.py, writes=True, with the recipe
   text above (keep the full-frame caveat verbatim for modeov13).
5. Run the FULL gate suite (HANDOFF.md section 6, incl. wave56.py and
   scripts/trace_rt_t14_selector.py). Report each result; turn nothing red.

## Report (RAM_MODEOV_BUILD.md in research/deep_analysis/)

The three SHA-256 pins; the emu_m3og.py results; the gate-suite results; the
exact bytes each level writes and where; and a one-line statement of what the
control vs probe can and cannot show. Mark claims [Proven-from-firmware] or
[Inferred]. Do not commit; do not touch the camera. Claude verifies the write
addresses/values and SHAs against av-cam.bin before any camera run.
