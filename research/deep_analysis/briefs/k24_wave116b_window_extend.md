# Wave 116b — Extend the probe scratch window, then build the Wave 116 pair

Resumes Wave 116, which correctly stopped at the capacity check. **Build and
stage only — do not arm anything, do not run any camera script, do not record.**

## The layout decision (made, do not re-litigate)

Wave 116 found the 18-word snapshot needs `0x48` bytes, pushing `TRAMP_OFFSET`
to `0xe8` and leaving `TRAMP_CAPACITY = 0x98` against a `0xa0` trampoline — short
by 8 bytes. **The fix is to grow the window, not to shrink any dump.**

Change `WINDOW_SIZE` from `0x180` to `0x200`, keeping `SCRATCH_OFF = 0x300`.
Resulting layout in the window at VA `0x64696300`:

```text
0x00..0x3f    telemetry        (TELEMETRY_SIZE 0x40)
0x40..0x9f    packet snapshot  (PACKET_SNAPSHOT_OFFSET 0x40, len 0x60)
0xa0..0xe7    midrec snapshot  (18 words, 0x48)
0xe8..0x187   trampoline       (0xa0, TRAMP_CAPACITY 0x118)
0x188..0x1ff  slack
```

Why this is safe, for the record in the module README:

- The probe window becomes `0x64696300..0x646964ff`. Against
  `OVERLAY_RANGES` — `RouteFStage3B1b` `0x64695f00..0x6469607f`, `VcdPatch2304`
  `0x64696100..0x6469617f`, `RouteFStage3B2` `0x64696200..0x646962ff` — the
  extension into `0x64696480..0x646964ff` overlaps nothing. The scratch gate must
  still be run and must pass; if it reports an overlap, **stop and report**.
- The whole window lies inside the firmware zero-fill range
  `0x64045400..0x64696c00`.
- ON already refuses to arm unless every byte of `WINDOW_SIZE` reads zero, and
  reports the first dirty byte. Keep that check covering the full `0x200`, and
  keep `zero_window()` and `window_is_zero()` sized from `WINDOW_SIZE` so they
  cover the extension too.

`TRAMP_VA` becomes `0x646963e8`, so the armed hook reads `0x646963e9`. Note that
in the README and the operator lines — the operator has been told to expect
`0x646963e1`.

## Then build both Wave 116 artifacts as briefed

Everything else is unchanged from `k23_wave116_icache_canary_and_text_immediates.md`;
re-read it and carry out both builds:

- **Build 1:** probe with mid-REC words 16 and 17 = `0x641f0738` and
  `0x641f07e4`, existing 16 words at unchanged indices, plus OFF dumps of the
  full cached rows `0x641f06cc` and `0x641f0778` (`0xac` each). Update
  `scripts/decode_yuv_probe.py` in step, selftest included.
- **Build 2:** `WallB1TextImm.mod` — the three single-byte `.text` edits at
  `0x63779132` (`07 -> 00`), `0x6377916a` (`87 -> 80`), `0x637779a8`
  (`87 -> 80`), all-or-nothing stock precheck on the exact 4 bytes at each site,
  full 4-byte logging on ON and OFF, exact restore on OFF, no cache maintenance,
  log path `/tmp_bt/wall_b1_text_imm.log`.

Stage both into `MLV2.TAR`. Report per-module SHA-256, the new `MLV2.TAR` and
`libJit.so` SHA-256, the probe's mid-REC address list in index order, the final
`TRAMP_OFFSET`/`TRAMP_CAPACITY` headroom, the scratch-gate output line, and the
single-clip operator sequence with each module's expected precheck lines. Flag
any gap you could not verify.
