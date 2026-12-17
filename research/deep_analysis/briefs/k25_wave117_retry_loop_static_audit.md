# Wave 117 — Static audit of the APL0 retry loop

**Read-only. Build nothing, stage nothing, arm nothing, run no camera script.**
The deliverable is a disassembly report, not an artifact. Authorised by the
external reviewer in its reply-48 arbitration, whose recommended next action is
exactly this audit.

## Why

Wave 116b ran two clips in one cold boot, Movie / Full Frame / XAVC S 4K 24p
100M.

- **Clip 1, probe only, stock, flowing:** `state = [2,2]`, `desc_cnt = [2,2]`,
  `selector = [0, 0x13]`, both ports `+0x28` non-zero, and
  **`0x641ef4f4 = 0x00000002`**.
- **Clip 2, same boot, 28-target shrink + three `.text` immediate edits,
  stalled:** `state = [0,0]`, `desc_cnt = [2,0]`, `selector[1] = -1`, both ports
  `+0x28 = 0`, and **`0x641ef4f4 = 0x000000dd`**.

Two conclusions are settled and must not be re-derived:

1. **Live `.text` edits take effect on the RTOS core with no cache
   maintenance.** `0x641f07e4` read `0x00000400` in clip 2 against `0x00004380`
   stock in clip 1, proving `0x637779a8` fired and the patched immediate was
   fetched.
2. **The three `state == 0` immediates are not the blocker**, and `2 x sub_h` is
   the intended bootstrap value rather than a defect: `0x63779078`'s matching
   `state == 0` switch writes `0x21c` (`1 x 540`) for ID `0` and `0x438`
   (`2 x 540`) for ID `0x13`, so stock itself boots through `0x438` and
   succeeds. **Do not propose or build a `0x4000` variant.**

The live lead is `0x641ef4f4`. Across every stalled clip it reads a large and
varying value — `0x38`, `0xdd`, `0x159`, `0x2e8`, `0x6ef` — against
`0x00000002` when flowing. Bit 31 appears to carry `profile`: the reply-45 pair
reads `0x000002e8` for profile 0 against `0x800002e7` for profile 1, and
`0x80000159` appears elsewhere. The hypothesis to test statically is that
something tears down and re-opens APL0 hundreds of times per stalled clip,
resetting `state` to `[0,0]` each cycle.

## Tasks

All read-only against the pinned image. Note the working image path on this
machine is
`/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`
— the path hardcoded in `research/bitrate_table/map_bitrate_table.py` is a stale
macOS path and should be corrected in passing if you touch that script.

1. **Disassemble `0x6377601c`.** What does it do with `0x641ef4f4`? Confirm or
   refute that it increments a handle or session counter there, and state
   whether bit 31 is written as `profile` or is part of the counted value.
2. **Trace every caller of `0x6377601c` and of `0x63776c18` (teardown).** For
   each call site give the address, the enclosing function, and the condition
   guarding the call. The goal is to name the error, timeout, or mismatch path
   that could drive the counter from `0x02` to `0xdd` in one six-second clip.
   Report whether any such path contains a direct height, line-count, or status
   comparison.
3. **Resolve the `0x637760d8` contradiction.** `WALL_B_TRACE.md` describes its
   pass condition two incompatible ways — "1 for profile 0, 3 for profile 1"
   at line 2280, and "equal to the saved input `r7`" in the Wave 113 section —
   and the live reads (`0x00000002` flowing, `0x000000dd` stalled) match
   neither. Disassemble it, and `0x63776eb0` across `0x63776ec0..0x63776ef0`,
   and state the actual condition. Correct `WALL_B_TRACE.md` in place, removing
   whichever description is wrong.
4. **Inspect the `.rodata` limits at `0x63e0513e` and `0x63e05146`.** Report
   their values, their width, what reads them, and whether either bounds a
   height, a line count, or a strip total.
5. **Report, do not build:** for each of the two candidate Option (a) hook sites
   below, state whether a 4-byte-aligned 32-bit `B.W`/`BL` patch site exists, and
   give the exact VA, the stock bytes, and whether any branch target in the
   function lands on `VA + 2`:
   - the exit/return path of `0x63776eb0`, which would capture the `r0` return
     code and all four gate results in one hook;
   - the entry of `0x6377601c` and of `0x63776c18`, which would capture `LR` and
     `r0..r3` and so name which recovery path is spinning.
   State which of the two has more discriminating power on the evidence, but do
   not implement either.

## Constraints

- Read-only. No `.mod` builds, no staging, no `MLV2.TAR` changes, no hash
  pinning this wave.
- Do not place, design past the report, or arm any hook.
- If a claim cannot be established from static disassembly, say so explicitly
  rather than inferring; the reviewer will weigh a stated gap but not a guess.
- Write the report to `research/deep_analysis/WAVE117_REPORT.md`.
