# Task: Wave 128b (`k45`) — Replace `k44` callback with 100% self-contained `.S` trampoline at `0x638e62c0`, Unicorn-verify, repack `MLV2.TAR`, and pass all §6 gates

## Status: Code fix + build + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Critical Architectural Rule (Why `k44` was halted before staging)
- In `k44`, `wall_b1_wrapper_trace_trampoline.S` jumped via `blx r3` to `wall_b1_wrapper_capture` inside the loaded `.mod` (`0x0c81xxxx`). That **MUST NOT BE USED**: `.mod` text lives in Linux `libJit` user-process memory, NOT RTOS-accessible executable memory, so `0x638e62c0` (`av-cam.bin` RTOS context) calling `.mod` text will crash the camera.
- **100% of trampoline execution MUST stay self-contained in Thumb-2 `.S` inside `0x64696020..0x6469615f` (`<= 0x140` B = `320` B, leaving `>= 0x20` B trailing zero slack inside `0x64695f00..0x6469617f`), with ZERO external calls (`blx`/`bl`/`callback_ptr`) and ZERO `callback_ptr` patching in `.c` or `build_*.py`.**

---

## Ground Truth & Exact Specification (`research/deep_analysis/wall_b1_wrapper_trace_mod/`)

1. **Hook & Window (`av-cam.bin` `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`):**
   - Hook site: `0x638e62c0` (`mod4 = 0`, `HOOK_STOCK = 0x43f8e92d`, `push.w {r3, r4, r5, r6, r7, r8, sb, lr}`). Replays exact `push.w {r3, r4, r5, r6, r7, r8, sb, lr}` then `B.W 0x638e62c4` (note `.word 0` `.balign 4` before literals!).
   - Window: `0x64695f00..0x6469617f` (`0x280` B):
     - Header `0x64695f00..0x64695f1f`: `magic=0x54574257` (`"WBWT"`), `total_calls`, `cnt_r1_9_all`, `cnt_r1_9_active_t01`, `cnt_r1_9_active_t2`, `cnt_r1_1d`, `active9_latched`, `burst_latched`.
     - Slots `0..3` (`0x20..0x9f`): First-4 `active_r1_9` write-once latch (`r1 == 9 && ((r0 == 2 && byte[0x6434759d] != 0) || ((r0 == 0 || r0 == 1) && byte[0x64347569] != 0))`).
     - Slots `4..7` (`0xa0..0x11f`): First-4 consecutive burst latch once `(burst_latched != 0 && burst_latched < 4) || (([0x64653a78] & 0xffff) == 0x0101 && ([0x641ef4f4] & 0xffff) >= 3)` (use `ldrex`/`strex` cleanly; if `burst_latched == 0` re-verify `state_lo16 == 0x0101 && p0_lo16 >= 3`, else `clrex`).
     - Tuple words (`8` × `u32`, written into `[sp, #0..#28]` so registers never clobber each other!):
       0. `call_idx` (pre-increment `total_calls`)
       1. `packed_r0_r1_r2` = `((r0 & 0x1fff) << 16) | ((r1 & 0xff) << 8) | (r2 & 0xff)`
       2. `lr_caller` (`[r11, #52]`)
       3. `sp14_or_rec_lr` (`[r11, #0x4c]` if `0x63d44026 <= (lr & ~1) <= 0x63d440ea`; `[r11, #0x54]` if `(lr & ~1) == 0x638e6352`; else `0`)
       4. `sp24_outer_lr` (`[r11, #0x5c]` ONLY if `0x63d44026 <= (lr & ~1) <= 0x63d440ea` AND `(sp14_or_rec_lr & ~1) == 0x63d44112`; else `0`)
       5. `packed_row5_bytes` = `((byte[0x64347569] & 0xff) << 8) | (byte[0x6434759d] & 0xff)`
       6. `state_64653a78` = `[0x64653a78]`
       7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`

2. **How to Keep Self-Contained `.S` Trampoline `<= 0x140` B (`320` B) Cleanly (NO Register Clobbering!):**
   - `push.w {r0-r12, lr}`; `mov r11, sp`; `sub sp, #32`; `ldr r9, =0x64695f00`.
   - Pre-initialize **`movs r8, #4`** and **`movs r10, #4`** right up front (so standby/rejected calls NEVER use uninitialized slot indices!).
   - Atomically increment `total_calls` (`[r9, #4]`), store `call_idx` into `[sp, #0]`.
   - Share **only 6 32-bit pool literals** (all `.ltorg` aligned `.balign 4` after `wall_b1_wrapper_tramp_tail_c4`):
     1. `=0x64695f00` (`r9`, window base)
     2. `=0x64347569` (`row14+5`; `row15+5` is `[reg, #0x34]`)
     3. `=0x63d44026` (`subs diff, lr_even, r3; cmp diff, #0xc4; bhi` checks `[0x63d44026..0x63d440ea]`, and `add.w r3, r3, #0xec` yields `0x63d44112` without another literal!)
     4. `=0x638e6352` (internal recursion `lr & ~1`)
     5. `=0x64653a78` (`state_64653a78`)
     6. `=0x641ef4f4` (`p0` at `[reg, #0]`, `p1` at `[reg, #12]`)
   - Early skip when both `r8 >= 4` AND `r10 >= 4` (`cmp r8, #4; blo ...; cmp r10, #4; bhs .Lrestore`), bypassing tuple construction + copy!
   - Write each word `1..7` straight to **`[sp, #4] .. [sp, #28]`** (`str`), then copy `[sp, #0..#28]` via `ldmia`/`stmia` to `r9 + 0x20 + (r8 << 5)` if `r8 < 4`, and to `r9 + 0xa0 + (r10 << 5)` if `r10 < 4`.
   - Restore `add sp, #32; pop.w {r0-r12, lr}`, replay `push.w {r3, r4, r5, r6, r7, r8, sb, lr}`, and `.word 0` (`B.W 0x638e62c4`). Check trampoline bytes `<= 0x140` B (`320` B) so `>= 0x20` B trailing zero slack remains.

3. **Unchanged Protected Modules (`6` total — do NOT modify):**
   - `RouteFYuvProbe.mod` (`2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
   - `WallB1GateTrace.mod` (`dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
   - `WallB1FunnelTrace.mod` (`f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
   - `WallB1Shrink2048MinusH1.mod` (`f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
   - `WallB1TeardownTrace.mod` (`f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)
   - `WallB1MaskTrace.mod` (`05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`)

4. **Safety Envelope, Unicorn (`verify_wall_b1_wrapper_trace.py --selftest`), Repack, & Full §6 Gates:**
   - Remove all `callback_ptr` / `wall_b1_wrapper_capture` remnants from `.c` and `build_*.py`; keep bounded 3-equal-read `50 ms` quiescence OFF drain (`<= 30` polls / `1500 ms`), `zero_window=SKIPPED_DRAIN_FAIL` guard, `/tmp_bt/wall_b1_wrapper_trace.log` in `scripts/fetch_mod_log.py` `DEFAULT_PATHS`, full Unicorn matrix (including `r0 ∈ {0, 1, 2, 0x1001}`, `r1 ∈ {7, 9, 0x18, 0x1d}`, inactive `row[+5]==0` & `r0=0x1001` skips, both `FUN_63d44026` frames + `0x638e6353` recursion + non-helper caller, burst `p0 < 3` skip vs `state=0x0101 && p0>=3` 4-call capture, exact `{r0-r12, lr}`, `sp_exit == sp_entry - 0x20`, clean & timeout OFF drain), private kit repack into `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`, ALL 15 `HANDOFF §6` gates + `wave56` + `trace_rt_t14_selector` + `decode_yuv_probe --selftest`, `WAVE128B_REPORT.md`, and `WALL_B_TRACE.md` Wave 128b entry + `git diff --check`.
