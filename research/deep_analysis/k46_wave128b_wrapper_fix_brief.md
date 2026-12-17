# Task: Wave 128b (`k46`) — Fix `tst r8, r10` & `r0` bitshift bugs in `wall_b1_wrapper_trace_trampoline.S`, tighten `.S` to fit `<= 0x140` B (max `0x150` B leaving `>= 0x10` B slack), Unicorn-verify, repack `MLV2.TAR`, and pass all §6 gates

## Status: Code fix + build + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Exact Fixes Required in `research/deep_analysis/wall_b1_wrapper_trace_mod/`

Audit of `k45`'s `wall_b1_wrapper_trace_trampoline.S` found two critical bugs plus simple size optimizations that solve the `364 B` limit cleanly without removing `ldrex/strex` atomics or burst/active latches:

1. **Fix `tst r8, r10` tuple-entry bug (lines 93–94):**
   - `tst r8, r10; bne .Lrestore` skips `.Ltuple` whenever `(r8 & r10) != 0` (e.g., `r8 == 1 && r10 == 1`!).
   - Replace with exact unsigned slot bounds:
     ```arm
     cmp     r8, #4
     blo     .Ltuple
     cmp     r10, #4
     bhs     .Lrestore
     ```

2. **Fix `packed_r0_r1_r2` bit-position bug (lines 97–99):**
   - `ubfx r3, r0, #0, #13` places `r0` at bits `0..12`, so `bfi r3, r1, #8, #8; bfi r3, r2, #0, #8` overwrote `r0`!
   - Replace with:
     ```arm
     ubfx    r3, r0, #0, #13
     lsls    r3, r3, #16
     bfi     r3, r1, #8, #8
     bfi     r3, r2, #0, #8
     str     r3, [sp, #4]
     ```

3. **Keep 100% self-contained `.S` trampoline cleanly inside `<= 0x140` B (`320` B; or `<= 0x150` B / `336` B with `>= 0x10` B slack only if still > `320` B):**
   - **Header layout (`0x64695f00..0x64695f1f`, 8 words):** drop redundant `cnt_r1_9_all` and keep the essential Gemini-specified counters:
     - word 0: `magic` = `0x54574257` (`"WBWT"`)
     - word 1: `total_calls` (`ldrex`/`strex`)
     - word 2 (`+8`): `cnt_r1_9_active_t01` (`active_r1_9` with `r0 == 0 || r0 == 1`)
     - word 3 (`+12`): `cnt_r1_9_active_t2` (`active_r1_9` with `r0 == 2`)
     - word 4 (`+16`): `cnt_r1_1d` (`r1 == 0x1d`)
     - word 5 (`+20`): `0` (`reserved`)
     - word 6 (`+24`): `active9_latched` (`0..4`, `ldrex`/`strex`)
     - word 7 (`+28`): `burst_latched` (`0..4`, `ldrex`/`strex`)
   - **Size tightenings inside `wall_b1_wrapper_trace_trampoline.S`:**
     - Remove `INC_WORD 8` (`cnt_r1_9_all`) and merge `cnt_r1_9_active_t01`/`t2` into one shared increment (`add r6, r9, #8; cmp r0, #2; it eq; adds r6, #4; ldr r3, [r6]; adds r3, #1; str r3, [r6]` after `ldrb` != 0 check).
     - Deduplicate the 8-word copy (`mov r11, sp; ldmia.w r11, {r0-r7}` ONCE into `{r0-r7}`, then `stmia.w` to `0x20 + (r8 << 5)` if `r8 < 4`, and `stmia.w` to `0xa0 + (r10 << 5)` if `r10 < 4`).
     - Replace wide `lsl.w r4, r4, #8` / `lsl.w r4, r4, #16` with narrow 16-bit `lsls r4, r4, #8` / `lsls r4, r4, #16`, and omit the redundant `.balign 4` before `push.w {r3..r8, sb, lr}` if unneeded (keeping `wall_b1_wrapper_tramp_tail_c4` `.balign 4` before `.word 0`).
   - Update `TRAMP_CAPACITY` / `TRAILING_SLACK` check in `build_wall_b1_wrapper_trace.py` (`<= 0x140`, or at most `0x150` leaving `>= 0x10` B verified zero slack inside `0x64695f00..0x6469617f`), and update `wall_b1_wrapper_trace.c` header comments/field labels for word 2=`cnt_r1_9_active_t01`, word 3=`cnt_r1_9_active_t2`, word 4=`cnt_r1_1d`, word 5=`reserved`.

4. **Unchanged Protected Modules (`6` total — do NOT modify):**
   - `RouteFYuvProbe.mod` (`2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
   - `WallB1GateTrace.mod` (`dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
   - `WallB1FunnelTrace.mod` (`f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
   - `WallB1Shrink2048MinusH1.mod` (`f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
   - `WallB1TeardownTrace.mod` (`f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)
   - `WallB1MaskTrace.mod` (`05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`)

5. **Full Unicorn Verification (`verify_wall_b1_wrapper_trace.py --selftest`), Repack, & Gates:**
   - Explicitly test:
     - **Simultaneous `r8 == r10` (`(1, 1)`, `(2, 2)`, `(3, 3)`)** where BOTH `active_r1_9` latch AND `burst` latch advance together (`tst r8, r10` regression guard!).
     - **`r0` bitshift preservation (`((r0 & 0x1fff) << 16) | ((r1 & 0xff) << 8) | (r2 & 0xff)`)** across `r0 ∈ {0, 1, 2, 0x1001, 0x1005}`, `r1 ∈ {7, 9, 0x18, 0x1d}`, `r2 ∈ {0, 0xa5}`.
     - Inactive `row[+5] == 0` skips & `r0 = 0x1001` rejections leaving `active9_latched` and Slots `0..3` zero; `p0 < 3` / non-`0x0101` leaving `burst_latched` and Slots `4..7` zero; then 4-call burst capture and 5th-call saturation.
     - Helper frames (`0x63d44026..0x63d440ea` with `sp14 == 0x63d44113` -> `sp24`, tail `table 1` -> `sp24 == 0`, `0x638e6353` -> `[sp+0x1c]`, non-helper `lr` -> `sp14 == 0, sp24 == 0`), register/stack/return `0x638e62c4` preservation (`sp_exit == sp_entry - 0x20`), ON + clean & timeout OFF drain paths.
   - Copy `WallB1WrapperTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1WrapperTrace.mod`, repack via `build_custom_pack.py`, verify `MLV2.TAR` / `libJit.so` / `manifest.json` / `run_a7m3_ram_test.py` pins and all 6 protected modules unchanged, verify `/tmp_bt/wall_b1_wrapper_trace.log` in `fetch_mod_log.py`.
   - Run ALL 15 literal `HANDOFF §6` gates + `wave56` + `trace_rt_t14_selector` + `decode_yuv_probe --selftest` + `verify_wall_b1_wrapper_trace --selftest` (`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`), write `research/deep_analysis/WAVE128B_REPORT.md`, append Wave 128b to `research/deep_analysis/WALL_B_TRACE.md`, and run `git diff --check`.
