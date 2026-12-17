# Task: Wave 129 (`k47`) — Build `WallB1ErrTrace.mod` at `0x639383a4`, Unicorn-verify, repack `MLV2.TAR`, and pass all §6 gates

## Status: Code + build + Unicorn + Offline Repack + Gate Suite + Runbook ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

---

## Mandatory Architectural Rule (Same Self-Contained Envelope as `k45`/`k46`)
- **100% of trampoline execution MUST stay self-contained in Thumb-2 `.S` inside `0x64696020..0x6469615f` (`<= 0x140` B = `320` B, leaving `>= 0x20` B trailing zero slack inside `0x64695f00..0x6469617f`), with ZERO external calls (`blx`/`bl`/`callback_ptr`) and ZERO `callback_ptr` patching in `.c` or `build_*.py`.**

---

## Verified Pre-Build Check Results (`av-cam.bin` `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`)

1. **`r6` is unconditionally a valid `seq` pointer at both `0x63958adc` and `0x63958c9e`:**
   `FUN_63958a18` (`0x63958a22: mov r6, r0`) saves incoming `seq` in callee-saved `r6`, dereferences `[r6, #0x24]` (`0x63958a52`) and `[r6, #0x141]` (`0x63958a88`), and preserves `r6` across every call up to both `0x63958adc` (`lr_even = 0x63958ae0`) and `0x63958c9e` (`lr_even = 0x63958ca2`).
2. **`SPC_ERR` does NOT survive `bl 0x6396abc0` at `0x63958adc` / `0x63958c9e`:**
   - At `0x63958acc: bl 0x63a430ac` (`SpicaApiExpandParam`) and `0x63958c8e: bl 0x63a4310c` (`SpicaApiExecute`), return `r0` is copied only to caller-saved `r1` (`mov r1, r0`) before `bl 0x6396abc0`, which clobbers `r0..r3`.
   - At `0x63939648` (`lr_even = 0x6393964c`, `job_RCV_dataset_main`), callee-saved `r5` (`7` from `0x63d76414`) survives `0x63939640: bl 0x6396abc0`.
   - Therefore log **`r5`** verbatim (returns `7` on `0x6393964d`, incoming `r2` on `FUN_63958a18`) alongside caller-specific stack words (`[sp_entry + 0x18]` vs. `[sp_entry + 0x34]/[sp_entry + 0x38]` vs. `[sp_entry + 0x1c4]`) so all three sites are completely diagnosed in one boot.
3. **Caller stack frame bounds are static & safe:**
   - `job_RCV_dataset_main` (`0x63939178`): `0x6393917c: sub sp, #0x34` (`0x34 >= 0x1c` B, zero `sp` shifts up to `0x63939648`); `[sp_entry + 0x18]` holds `r0` (`0x63939184`).
   - `FUN_63958a18` (`0x63958a18`): `0x63958a1c: sub.w sp, sp, #0x22c` (zero `sp` shifts up to `0x63958ca2`):
     - On `SpicaApiExecute` (`0x63958ca3`), `[sp_entry + 0x34]` and `[sp_entry + 0x38]` are `+0x28` and `+0x2c` of the `[sp_entry + 0x0c]` parameter struct actually checked by `0x63a4371c` / `0x63a43924`.
     - On `SpicaApiExpandParam` (`0x63958ae1`), `[sp_entry + 0x1c4]` is word 0 of `[sp_entry + 0x1c4..0x1dc]`.

---

## Exact Build Specification (`research/deep_analysis/wall_b1_err_trace_mod/`)

1. **Hook Site & Critical PC-Relative Tail Replay:**
   - Site: `0x639383a4` (`mod4 = 0`, `HOOK_STOCK = 0x22014b02`, stock raw bytes `02 4b 01 22`: `ldr r3, [pc, #8]; movs r2, #1`; zero interior branches in `0x639383a0..0x639383b4`, zero stored pointers).
   - Branch displacement from `0x639383a8` to `0x64696020`: `+0x00d5dc78` (`13.37 MiB`, safely within Thumb-2 `±16 MiB`).
   - **DO NOT copy raw `02 4b` (`ldr r3, [pc, #8]`) into the trampoline.** After restoring all saved working registers (`add sp, #32; pop.w {r0-r12, lr}` — restoring entry `r0..r12`, `lr`, and `sp == sp_entry`), set `r3` and `r2` right before the return branch (since `0x639383a4` is a leaf entry where `r2` and `r3` are dead-written before `strb r2, [r3]; bx lr`):
     ```arm
     ldr   r3, =0x00d5070c
     movs  r2, #1
     .word 0               @ overwritten by build script with B.W 0x639383a8
     ```
     Executing `0x639383a8: add r3, pc; strb r2, [r3]; bx lr` then computes `0x639383ac + 0x00d5070c = 0x64688ab8` and sets `byte[0x64688ab8] = 1` identically to stock.

2. **Scratch Window Layout (`0x64695f00..0x6469617f`, `0x280` B):**
   - **Header (`0x64695f00..0x64695f1f`, 8 × `u32`):**
     0. `magic` = `0x54454257` (`"WBET"`)
     1. `total_calls`
     2. `cnt_rcv` (`(lr & ~1) == 0x6393964c`)
     3. `cnt_spica_exp` (`(lr & ~1) == 0x63958ae0`)
     4. `cnt_spica_exec` (`(lr & ~1) == 0x63958ca2`)
     5. `cnt_other`
     6. `latched` (`0..4`, first-4 write-once latch count)
     7. `ring_seq` (`total` ring advances; slot `4 + (idx & 3)`)
   - **8 Tuples (`0x64695f20..0x6469601f`, `0x100` B):**
     - Slots `0..3` (`0x20..0x9f`): First-4 write-once latch (`idx < 4`).
     - Slots `4..7` (`0xa0..0x11f`): Last-4 rolling ring (`4 + (ring_idx & 3)`).
     - Each tuple (`8` × `u32`, built into `[sp, #0..#28]` on trampoline stack, where `caller_sp = r11 + 56 + 32` if `{r0-r12, lr}` + `32 B` local buffer):
       0. `call_idx` (pre-increment `total_calls`)
       1. `lr_caller` (entry `lr`, unmasked so bit 0 is visible)
       2. `r4`
       3. `r5` (`7` on `0x6393964d`)
       4. `reg_or_dims`:
          - if `(lr & ~1) == 0x6393964c`: `[caller_sp + 0x18]`
          - if `(lr & ~1) == 0x63958ae0` or `(lr & ~1) == 0x63958ca2`: `(ldrh [r6, #0x14e] << 16) | ldrh [r6, #0x150]`
          - else: `0`
       5. `ctx_w0`:
          - if `(lr & ~1) == 0x63958ae0`: `[caller_sp + 0x1c4]` (`SpicaApiExpandParam` word 0)
          - if `(lr & ~1) == 0x63958ca2`: `(( [caller_sp + 0x34] & 0xffff ) << 16) | ( [caller_sp + 0x38] & 0xffff )` (`SpicaApiExecute` `+0x28`/`+0x2c` checked dims)
          - else: `0`
       6. `state_64653a78` = `[0x64653a78]`
       7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`

3. **Unchanged Protected Modules (`7` total — do NOT modify):**
   - `RouteFYuvProbe.mod` (`2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
   - `WallB1GateTrace.mod` (`dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
   - `WallB1FunnelTrace.mod` (`f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
   - `WallB1Shrink2048MinusH1.mod` (`f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
   - `WallB1TeardownTrace.mod` (`f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)
   - `WallB1MaskTrace.mod` (`05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`)
   - `WallB1WrapperTrace.mod` (`88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9`)

4. **Safety Envelope, Unicorn (`verify_wall_b1_err_trace.py --selftest`), Repack, & Full §6 Gates:**
   - Enforce arm-time all-zero check on `0x280` window, `HOOK_STOCK = 0x22014b02` precheck, single aligned 32-bit `str` + `dmb sy` on ON/OFF, live `0x639383a4` readback before restore, bounded 3-equal-read `50 ms` quiescence OFF drain (`<= 30` polls / `1500 ms`), `zero_window=SKIPPED_DRAIN_FAIL` guard, full trampoline & unused-slack readback, log path `/tmp_bt/wall_b1_err_trace.log`, and register `/tmp_bt/wall_b1_err_trace.log` in `scripts/fetch_mod_log.py` `DEFAULT_PATHS` + `manifest.json` + `run_a7m3_ram_test.py`!
   - Unicorn test matrix: exercise all 4 caller LRs (`0x6393964d`, `0x63958ae1`, `0x63958ca3`, `0x12345679`), check `[0x64688ab8]` becomes `1` after executing `0x639383a8..0x639383ac` (`add r3, pc; strb r2, [r3]; bx lr`), verify exact preservation of `{r0, r1, r4-r12, lr, sp}`, verify latch saturation at 4 and rolling ring wrap (`idx 4..7` overwrite), and verify clean + timeout OFF drain paths.
   - Repack `MLV2.TAR` into `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`, verify all 15 HANDOFF §6 gates + `wave56` + `trace_rt_t14_selector` + `decode_yuv_probe --selftest` + `verify_wall_b1_err_trace.py --selftest`, update `WALL_B_OPERATOR_RUNBOOK.md` (Wave 129 two-clip runbook) and `WAVE129_REPORT.md`, and verify `git diff --check`.
