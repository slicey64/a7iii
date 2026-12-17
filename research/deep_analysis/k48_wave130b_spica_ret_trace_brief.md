# Task: Wave 130b (`k48`) — Build `WallB1SpicaRetTrace.mod` at `0x63a45850`, Unicorn-verify, repack `MLV2.TAR`, and pass all §6 gates

## Status: Code + build + Unicorn + Offline Repack + Gate Suite + Runbook ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

---

## Mandatory Architectural Rule (Same Self-Contained Envelope as `k45`/`k47`)
- **100% of trampoline execution MUST stay self-contained in Thumb-2 `.S` inside `0x64696020..0x6469615f` (`<= 0x140` B = `320` B, leaving `>= 0x20` B trailing zero slack inside `0x64695f00..0x6469617f`), with ZERO external calls (`blx`/`bl`/`callback_ptr`) and ZERO `callback_ptr` patching in `.c` or `build_*.py`.**
- **Mandatory `r3` safety rule from Wave 130a (`WAVE130A_REPORT.md`):** At `0x63a45850`, `r3` is an **integer handle** (`0x0000000x`/`0x1000000x`), NOT a pointer! **DO NOT dereference `r3` anywhere in the trampoline.** Log raw `r3` verbatim, and read live Spica manager flags safely from the verified static `.bss` address **`spica_mgr = 0x64391090`** (from `0x63a44cc4`: `0x63a44cf8 + 0x0094c398`).

---

## Exact Build Specification (`research/deep_analysis/wall_b1_spica_ret_trace_mod/`)

1. **Hook Site & Critical PC-Relative Tail Replay (`av-cam.bin` `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`):**
   - Site: `0x63a45850` (`mod4 = 0`, `HOOK_STOCK = 0x4c0eb57f`, stock raw bytes `7f b5 0e 4c`: `push {r0-r6, lr}; ldr r4, [pc, #0x38]`, followed at `0x63a45854` by `add r4, pc` computing `0x63a45858 + 0x00c45672 = 0x6468aeca`; zero interior branches in `0x63a45850..0x63a45853`, zero stored pointers).
   - `B.W` displacement from `0x63a45850` to `0x64696020` fits cleanly (`+0x00c507cc` = `12.31 MiB` inside `±16 MiB`; verify `make_bw_word(0x63a45850, 0x64696020)`).
   - **DO NOT copy raw `0e 4c` into the trampoline.** After restoring entry registers (`add sp, #32; pop.w {r0-r12, lr}` or `r2 == 0` fast-exit `pop.w {r0-r12, lr}`), replay stock `0x63a45850..0x63a45853` cleanly right before returning:
     ```arm
     push    {r0-r6, lr}
     ldr     r4, =0x00c45672
     .word   0                       /* patched to B.W 0x63a45854 */
     ```
     Executing `0x63a45854: add r4, pc` yields `0x6468aeca`, `sp_exit == sp_entry - 0x20`, pushed `{r0-r6, lr}` match original entry values, and `0x63a45854..0x63a4588a` runs identically to stock.

2. **Scratch Window Layout (`0x64695f00..0x6469617f`, `0x280` B):**
   - **Fast `r2 == 0` path:** Because `0x63a45850` fires on every Stock `SpicaApi*` return too, keep `r2 == 0` to a single atomic `total_calls` increment (`[r9, #4]`), then immediately pop saved registers and jump to the replay tail without reading `.bss` globals or building/copying a tuple.
   - **Header (`0x64695f00..0x64695f1f`, 8 × `u32`):**
     0. `magic` = `0x54534257` (`"WBST"`)
     1. `total_calls` (all calls, `r2 == 0` and `r2 != 0`)
     2. `cnt_err_set_tane` (`r1 == 0x0207ff00 && r2 != 0`)
     3. `cnt_err_expand` (`r1 == 0x0203ff00 && r2 != 0`)
     4. `cnt_err_exec` (`r1 == 0x0204ff00 && r2 != 0`)
     5. `cnt_err_other` (`r2 != 0` and `r1` not in those three)
     6. `latched` (`0..4`, first-4 nonzero-`r2` write-once latch count)
     7. `ring_seq` (total nonzero-`r2` ring advances; slot `4 + (idx & 3)`)
   - **8 Tuples (`0x64695f20..0x6469601f`, `0x100` B — written only when `r2 != 0`):**
     - Slots `0..3` (`0x20..0x9f`): First-4 nonzero-`r2` write-once latch (`idx < 4`).
     - Slots `4..7` (`0xa0..0x11f`): Last-4 nonzero-`r2` rolling ring (`4 + (ring_idx & 3)`).
     - Each tuple (`8` × `u32`):
       0. `call_idx` (pre-increment `total_calls`)
       1. `lr_caller` (entry `lr`)
       2. `r1_tag` (entry `r1`, e.g. `0x0207ff00` / `0x0203ff00` / `0x0204ff00`)
       3. `r2_spc_err` (entry `r2`, the exact `SPC_ERR` return code)
       4. `r3_handle` (raw entry `r3`, NO dereference)
       5. `spica_flags` (safe fixed read from static `.bss` `spica_mgr = 0x64391090`: `((byte[0x64391124] & 0xff) << 24) | ((byte[0x64391139] & 0xff) << 16) | ((byte[0x64391138] & 0xff) << 8) | (word[0x64391098] & 0xff)`, i.e. `(+0x94 << 24) | (+0xa9 << 16) | (+0xa8 << 8) | (slot0[+0x08] & 0xff)`)
       6. `state_64653a78` = `[0x64653a78]`
       7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`

3. **Unchanged Protected Modules (`8` total — do NOT modify):**
   - `RouteFYuvProbe.mod` (`2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
   - `WallB1GateTrace.mod` (`dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
   - `WallB1FunnelTrace.mod` (`f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
   - `WallB1Shrink2048MinusH1.mod` (`f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
   - `WallB1TeardownTrace.mod` (`f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)
   - `WallB1MaskTrace.mod` (`05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`)
   - `WallB1WrapperTrace.mod` (`88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9`)
   - `WallB1ErrTrace.mod` (`dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42`)

4. **Safety Envelope, Unicorn (`verify_wall_b1_spica_ret_trace.py --selftest`), Repack, & Full §6 Gates:**
   - Enforce arm-time all-zero check on `0x280` window, `HOOK_STOCK = 0x4c0eb57f` precheck, single aligned 32-bit `str` + `dmb sy` on ON/OFF, live `0x63a45850` readback before restore, bounded 3-equal-read `50 ms` quiescence OFF drain (`<= 30` polls / `1500 ms`), `zero_window=SKIPPED_DRAIN_FAIL` guard, full trampoline & unused-slack readback, log path `/tmp_bt/wall_b1_spica_ret_trace.log`, and add `/tmp_bt/wall_b1_spica_ret_trace.log` to `scripts/fetch_mod_log.py` `DEFAULT_PATHS` + `manifest.json` + `run_a7m3_ram_test.py`.
   - Unicorn test matrix: exercise `r2 = 0` fast-path (confirming tuples remain untouched while `total_calls` increments), `r2 ∈ {3, 4, 5, 6}` across `0x0207ff00`, `0x0203ff00`, `0x0204ff00`, and an unknown tag, `r3 = 0` (no data abort!), exact `sp_exit == sp_entry - 0x20` + pushed `{r0-r6, lr}` words + `r4 == 0x00c45672` at `0x63a45854`, latch saturation + 4-slot rolling ring wrap, and clean + timeout OFF drain paths.
   - Repack `MLV2.TAR` into `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`, run all 15 HANDOFF §6 gates + `wave56` + `trace_rt_t14_selector` + `decode_yuv_probe --selftest` + `verify_wall_b1_spica_ret_trace.py --selftest`, update `WALL_B_OPERATOR_RUNBOOK.md` (Wave 130b two-clip runbook) and `WAVE130B_REPORT.md`, and run `git diff --check`.
