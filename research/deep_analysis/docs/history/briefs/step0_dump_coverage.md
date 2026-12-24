# Task: widen read-only dump coverage (HOOK_PLAN.md Step 0)

**Read-only work. No writes to the camera, no hook, no injected code.** Every
step you add must open `/dev/mem` read-only and must refuse if asked to write.
The operator runs the camera; you deliver built, pinned, gated code and a note.

Step 0 of `research/deep_analysis/HOOK_PLAN.md` is now the entire critical path:
two separate questions both reduce to "we do not dump that region."

## Verified facts — do not re-derive

- `PA = VA - 0x60000000`. Already in the helper as `PHYS_DELTA 0x60000000`,
  `AVCAM_PHYS 0x035c6000`. `mem_rd` / `mem_wr` at `m3og.c:434` / `:436` use
  `pread64` / `pwrite64` on `/dev/mem`, no `mmap`, no library imports.
- `av-cam.bin` spans `0x635c6000`..`0x6475e578`.
- Our dumps currently top out at `0x64745e40` (`staging`, `0x64745700`), across
  1,097 addressed ranges in 41 folders. Nothing above that is dumped.
- `rt_t14` `0x64200000`, 47 rows of `0x78`. e19 is the live row (Wave 56, and
  again structurally in Wave 57).
- Wave 57: `sgc1_param + 0x30 + k == rt_t14[19] + k` for the full `0x78`, in all
  21 dumps, row 19 uniquely. So `sgc1_param` `+0x38` hmax, `+0x3c` vmax,
  `+0x60` width, `+0x80` height, `+0x98` hmax2, `+0x9c` readout lines.
- `FUN_637b4920` returns `[r0+0x14] + 0x78 * r1`, bound-checked against
  `[r0+4]`, with `movs r0,#0x78` inline. Two vtable words, `0x646bb260` and
  `0x646bb3b0`, hold `0x637b4921`. Verified.
- In the whole image, `0x64200000` occurs exactly once: the GOT slot
  `0x64758200`. In all our dumps it occurs **zero** times.

## The two gaps

### A. The proposed free-RAM window is entirely undumped

The operator's film-sim pack writes injected code into what it calls the free
LIRO tail: SHM `0x64860000`, code `0x64864000`, with runtime tail `0x6481b300`
and limit `0x648c5ffc`. All of that is past the image end, so it is runtime-only
RAM, and **we have never looked at it**. We are currently taking "free" on the
pack's word, which is not our standard for a region we would put code into.

Add read-only ranges covering at least `0x6481b300`..`0x648c5ffc`. If one range
that size is impractical for the kit's packet budget, split it and say how.

### B. The accessor's object is undumped, and finding it would confirm the hook

If `FUN_637b4920` serves `rt_t14`, some runtime object holds `0x64200000` at
`+0x14` and a bound (47 / `0x2f`) at `+0x4`. Finding it would tie the accessor
to `rt_t14` and turn those two vtable slots into a confirmed hook point — a far
smaller surface than any trampoline.

We cannot name the object's address, so this needs a **search**, not a named
range. Add a read-only **sweep** step: read a caller-specified region in
chunks and either write it out, or — better for the kit's transport budget —
scan it in the helper for a caller-specified 32-bit word and report every hit's
address. A word-search step that prints `0x64200000` hits across a wide RAM
range answers this in one run without moving megabytes over USB.

Make the sweep's region and needle parameters, not constants, so later questions
can reuse it. Keep a sane cap on how much it will read in one run and print the
range and the needle it used.

## Constraints specific to this task

- Read-only. The step must fail closed if `WRITES` is set.
- Reuse the existing dump/manifest conventions so `extract_result.py` and
  `diff_dump.py` keep working on the output; if a new range breaks either
  selftest, fix the tool, and say what you changed and why.
- Re-pin hashes in `m3og.py`'s `STEPS` and add simulator branches, or
  `--selftest` fails.
- Say plainly what a stalled run would cost here: a sweep that stalls loses its
  tail, and `extract_result.py` salvage drops ranges the hole touched.

## Dead ends already gated — do not re-walk

- `rt_t18` `0x641fece8` / `rt_t40` `0x641ff674`: camera-confirmed non-causal.
- The four receiver V-total `add.w rX,rX,#0x1000` sites (`0x63b65f48`,
  `0x63b65f5e`, `0x63b66126`, `0x63b6613c`): bias 320 moved nothing.
- `0x1296` / 3734 as a VTOTAL: a line period in 1/256 us, not a line count.
- `avc_row4` `0x63e341ea`, `create_ch_23976` `0x63e38a92`: independent baked
  u16 3840x2160.
- Thumb-pointer searches for `0x637b2dc0`, `0x63ced824`, `0x638e4814`,
  `0x635ca230`, `0x63b652d0`, `0x63b74f28`, `0x63ced8da`, `0x6394fc24`,
  `0x6394f350`, `0x63936584`: all zero. Do not repeat them.
- Trampoline windows: accessor entry and writer prologue are both disqualified
  (in-window targets). Only `[0x638e482e,0x638e4832)` survives, and Wave 57
  made its question less interesting. Not part of this task.

## Output

`research/deep_analysis/STEP0_COVERAGE.md`: the new ranges and the sweep step
with their exact addresses and sizes, the hashes, what each run will print, and
what a stall costs. Label claims [Proven-from-firmware] or [Inferred]. Run the
§6 suite — now 18 commands, including `wave57.py` — and report each. Add no
gates and no wave file: there is no camera result here yet.
