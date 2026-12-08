# Task: pin what consumes `rt_t14` w27, then build the levels that write it

Two parts, in order. Part 1 is disassembly and is the reason this is yours.
Part 2 is a helper build whose design is already fixed below — build it as
specified; if Part 1 contradicts the design, say so and stop before building.

## Verified facts — do not re-derive these

All checked against `av-cam.bin` and against live camera dumps, and gated in
`research/deep_analysis/scripts/trace_rt_t14_selector.py` (33/33 green):

- `rt_t14` is at `0x64200000`, 47 entries of `0x78`. BSS, rebuilt each boot by
  the installer at `0x637b2dc0`.
- The timing source record is `0x63e20f58 + n*0x18`: `u32 hmax` at `+0x00`,
  `u32 vmax` at `+0x04`, `u32 hmax2` at `+0x0c`, **`u32` readout line count at
  `+0x10`**. Geometry source is `0x63e21840 + n*0x4c` (W `+0x1c`, H `+0x3c`).
- The installer copies more of that record than the earlier trace found. For
  **46 of 47 rows** (row 27 is the H1/V1 sentinel, where it writes 1 not 0):
  `timing +0x0c -> rt_t14 w26`, and `timing +0x10 -> rt_t14 w27`.
- Row 19 is the live timing row, proven on the camera in Wave 56: writing e19's
  V moves `sgc1_param +0x3c` one-for-one, while e22 and e25 do not, and
  `rt_t18`/`rt_t40` are not causal at all (Wave 50).
- e19 stock: w2 455, w3 3300, w12 2000, w20 1124, w26 910, **w27 1154**.
- Sensor clock is 72 MHz (`0x63e4e79c` = `72,72,2173,2350`); the descriptor at
  `0x63e22724 + n*0x24` has `u8 +1 = 2`, two lines per stored unit. So mode 19
  runs `455*3300/72MHz` = 47.952 Hz, which is 2 x 23.976.
- Addresses you will need: e19 base `0x642008e8`; w3 `0x642008f4`,
  w20 `0x64200938`, w27 `0x64200954`. Source for e19's w27 is `0x63e21130`.

Suggestive but **not proven**, and Part 1 exists to settle it: that w27 is the
line count the readout actually consumes. Evidence is only its values — for the
2000- and 1920-wide rows it is the geometry height plus a small margin (e19
1154 vs 1124, e22 1120 vs 1080), and row 30's w27 is 4064 for a 4000-line
window — plus bionz-x-research's independent reading of the same field.

## Dead ends already gated — do not re-walk

- `rt_t18` (`0x641fece8`) / `rt_t40` (`0x641ff674`): written, camera-confirmed
  non-causal for the drive. Not a lever on the sensor side.
- The four `add.w rX,rX,#0x1000` receiver V-total sites (`0x63b65f48`,
  `0x63b65f5e`, `0x63b66126`, `0x63b6613c`), which this kit dumps as
  `vtotal_bias`: written as bias 320, no effect on the drive. Receiver side.
- `0x1296`/3734 as a VTOTAL: it is a line *period* in 1/256 us, not a line
  count. Numeric coincidence. Do not build anything on it.
- `avc_row4` (`0x63e341ea`) and `create_ch_23976` (`0x63e38a92`) hold their own
  baked u16 3840x2160 that no `rt_t14` write reaches.
- A naive PIC scan over literal-pool words is nearly pure noise: pair each
  `add rX,pc` with the `ldr rX,[pc,#imm]` feeding the **same** register.

## Part 1 — what reads w27, i.e. `rt_t14 + n*0x78 + 0x6c`

Find the consumers of that field and report, for each: the function, how it
reaches `rt_t14` (the GOT slot is `0x64758200`, sole image-wide occurrence of
`0x64200000`; the hot PIC anchor is `0x647538b4`), and what it does with the
value — sensor register programming, a DMA or buffer size, a receiver window, or
arithmetic into another field. Compare against the consumers of w20 (`+0x50`)
and w3 (`+0x0c`), which are the two fields we already write.

The question to answer: **is w27 on the sensor readout path, and is a taller
readout expressible without it?** State plainly if static evidence cannot
decide — that is an acceptable and useful answer, and it is the answer the
staging-block task correctly returned.

Also worth checking, if it falls out cheaply: whether the front-end sensor
window records need an agreeing change for a taller readout, and whether
anything reads w26.

## Part 2 — two levels in `windows/tools/camera_tests/K2_open_gate/helper/`

Design is fixed: **single variable first**, because that is what made Wave 56
conclusive and what made Wave 55 ambiguous.

- **Level 74, `--ve19w27`**: write e19 w27 only, `1154 -> 1362`. Everything else
  stock. Refuse if w27 is not 1154 or if w3 is not 3300 or w20 is not 1124.
  This asks whether w27 alone changes anything, with no other field moving.
- **Level 75, `--ve19tall`**: write all three together — w3 `3300 -> 3911`,
  w20 `1124 -> 1332`, w27 `1154 -> 1362`. Refuse unless all three read stock.
  This is the real tall-window attempt and supersedes levels 72/73.
- An off/undo path for each that restores 3300 / 1124 / 1154 exactly, in the
  shape the existing `--ve19h-off` uses.

1362 is 1332 + 30, keeping e19's stock margin. 3911 is `3300 * 1332/1124`
rounded, which holds the line period and drops the frame rate to ~40.4 Hz
(= 2 x 20.2). Note in the report that the resulting rate is not 2 x 23.976 and
that this may itself be refused downstream — that is expected and is information.

Follow the existing level conventions exactly: the `VHEIGHT_ONLY` /
`T14_SINGLE_ONLY` style guards, the dry-run path, the stock-value refusals, and
widen the `#if` guard the same way levels 70-73 did. Re-pin hashes. Do not run
the camera; the operator does that.

## Output

Write `research/deep_analysis/W27_TRACE.md`: Part 1 findings with evidence
labels, then the Part 2 level table with every address and before/after value,
then what the levels cannot show. Report the full gate suite results.
