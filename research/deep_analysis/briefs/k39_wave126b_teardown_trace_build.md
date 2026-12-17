# Task: Wave 126b — Build `WallB1TeardownTrace.mod` (`0x6393018c` `FUN_6393018c`), Unicorn-verify, repack `MLV2.TAR`, and run all §6 gates

## Status: Build + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Ground Truth & Verified Pre-Build Invariants (Wave 126a + Direct Firmware Check)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **Pre-build static checks already verified against `av-cam.bin`:**
  1. Hook site `0x6393018c` (`FUN_6393018c`, file offset `0x36a18c`) is 4-byte aligned with stock raw bytes `2d e9 f0 41` (LE u32 `0x41f0e92d`, `push.w {r4, r5, r6, r7, r8, lr}`), continuation `0x63930190`, and **zero interior branch or stored-word targets** inside `0x6393018c..0x6393018f`.
  2. At `FUN_63930bc4`'s three `BL 0x6393018c` sites (`0x63930c66`, `0x63930dd4`, `0x63930e7c`), **`r6` holds the outer selector** (`0x63930bda: mov r6, r0`). At `FUN_6393018c`'s three recursive sites (`0x639305d4` `0x16`, `0x639305f6` `0x17`, `0x63930618` `0x19`), the preceding fast-path `r0 != 0x14 && r0 != 0x15` records `(last_other_sel, last_other_lr)` on entry before recursion.
- **Unchanged modules (do NOT modify or rebuild):**
  - `RouteFYuvProbe.mod` (`9,388` B, SHA-256 `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
  - `WallB1GateTrace.mod` (`4,404` B, SHA-256 `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
  - `WallB1FunnelTrace.mod` (`4,524` B, SHA-256 `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
  - `WallB1Shrink2048MinusH1.mod` (`2,460` B, SHA-256 `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)

---

## Required Specification for `WallB1TeardownTrace.mod` (Cleared Wave 126b Spec)

Create `research/deep_analysis/wall_b1_teardown_trace_mod/` (paralleling `wall_b1_funnel_trace_mod/`) containing:
- `wall_b1_teardown_trace_trampoline.S`
- `wall_b1_teardown_trace.c`
- `build_wall_b1_teardown_trace.py`
- `verify_wall_b1_teardown_trace.py`

1. **Hook & Scratch Window (`0x64695f00..0x6469617f`, `0x280` B exact):**
   - Exclusivity / disjointness: assert zero bytes touched outside `0x64695f00..0x6469617f`; strictly exclusive with `WallB1GateTrace`, `WallB1FunnelTrace`, and the three Wall-A modules (`RouteFStage3B1b`, `VcdPatch2304`, `RouteFStage3B2`); strictly disjoint from `RouteFYuvProbe` (`0x64696300..0x646964ff`) and the guard gap (`0x64696180..0x6469619f`).
   - Layout:
     - `0x64695f00..0x64695f1f` (`0x20` B, 8 words): header:
       - word 0: `magic` = `0x54444257` (`"WBDT"`)
       - word 1: `total_calls`
       - word 2: `cnt_sel14`
       - word 3: `cnt_sel15`
       - word 4: `cnt_other`
       - word 5: `latched_and_last_other_sel` = `((last_other_sel & 0xffff) << 16) | (latched_14_15 & 0xffff)`
       - word 6: `last_other_lr`
       - word 7: `ring_14_15_seq`
     - `0x64695f20..0x6469601f` (`0x100` B): 8 × 32-byte (8-word) tuples:
       - `0x20..0x9f`: 4 first-`0x14`/`0x15` write-once latches (`first_14_15[0..3]`)
       - `0xa0..0x11f`: 4 rolling-ring slots (`rolling_ring[ring_14_15_seq & 3]`)
     - `0x64696020..0x6469617f` (`0x160` B capacity): Thumb-2 trampoline on executable page `0x64696000` (`B.W` displacement from `0x63930190` = `+0x00d65e90` from `site+4`) with trailing zero slack (`>= 0x20` B slack verified at build & OFF time).
   - Hook write: single aligned 32-bit `str` + `dmb sy` at `0x6393018c` (LE precheck `0x41f0e92d`); tail return via `B.W 0x63930190`.

2. **Trampoline Register/Stack Contract & Telemetry Semantics:**
   - Save entry registers cleanly on stack (e.g., `push {r0-r4, r12}` or equivalent), snapshot entry `r0`, `r1`, `r2`, `r6`, `lr` (and do NOT execute any syscalls inside the trampoline).
   - **Fast path (`r0 != 0x14 && r0 != 0x15`):** Atomically (`ldrex`/`strex` for shared counters/header fields) increment `total_calls` and `cnt_other`, update `(last_other_sel)` into header word 5 bits `[31:16]` and `lr` into header word 6 `last_other_lr`, then restore entry registers/stack, replay `push.w {r4, r5, r6, r7, r8, lr}`, and `b.w 0x63930190`. Do NOT write any tuple slots on the fast path.
   - **`0x14`/`0x15` path:** Increment `total_calls`, `cnt_sel14` or `cnt_sel15`, allocate latch index if `(latched_14_15 < 4)` (word 5 bits `[15:0]`) and rolling ring index (`ring_14_15_seq & 3`, incrementing word 7), and store the 8-word tuple into each active slot:
     0. `call_idx` (total_calls before/at this call, consistent with `WallB1FunnelTrace`)
     1. `r0_sel` (`0x14` or `0x15`)
     2. `lr_caller` (entry `LR`)
     3. `r1_r2_packed` = `((r1 & 0xffff) << 16) | (r2 & 0xffff)`
     4. `caller_ctx` = `((entry_r6 & 0xffff) << 16) | (last_other_sel & 0xffff)`
     5. `state_64653a78` = `[0x64653a78]`
     6. `sel1_641f0830` = `[0x641f0830]`
     7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`
   - Exit cleanly: restore all entry registers (`r0..r12, lr`) and `sp_entry` verbatim, execute `push.w {r4, r5, r6, r7, r8, lr}` (`sp_exit == sp_entry - 0x18`), and tail branch `b.w 0x63930190`.

3. **SMOD v2 Loader (`wall_b1_teardown_trace.c`), Log Path & Safety Envelope:**
   - Display name: `"Wall B1 Teardown Trace"`; default log `/tmp_bt/wall_b1_teardown_trace.log` (`bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_teardown_trace_life`).
   - Add `/tmp_bt/wall_b1_teardown_trace.log` to `research/deep_analysis/scripts/fetch_mod_log.py` `DEFAULT_PATHS`.
   - Preserve the full `WallB1FunnelTrace` ON/OFF safety envelope and log token structure: `precheck_hook_raw`, `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw`, `trampoline_bytes`, `armed=PASS telemetry_only`, `off_hook_raw`, `off_hook_after=0x41f0e92d`, two `50 ms` quiescence drains (`total_calls_drain1 == total_calls_drain2`), `trampoline_readback=PASS`, `unused_slack=PASS`, dump `header` + `first_14_15` + `rolling_ring`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`, then `zero_window()`.

4. **Unicorn Verification (`verify_wall_b1_teardown_trace.py --selftest`):**
   - Test across `r0 ∈ {0x14, 0x15, 0x03, 0x06}` including:
     - Direct callers (`FUN_63930bc4` simulated with distinct `r6` outer selectors, external caller with arbitrary `r1/r2`),
     - Cascaded `other` (`r0=0x03`, `lr=0x6393096b`) followed immediately by `0x14` (`lr=0x639305d9` and `lr=0x63930e81`) proving `last_other_sel`/`last_other_lr` and `caller_ctx` update accurately,
     - Exact preservation of `r0..r12`, `lr`, caller stack words, `sp_exit == sp_entry - 0x18`, pushed stack words, return to `0x63930190`,
     - Latch saturation at `4`, rolling ring wrap, fast-path tuple non-interference, and full ON/OFF lifecycle in Unicorn.

5. **Private Kit Repack & Gate Suite:**
   - Copy built `WallB1TeardownTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1TeardownTrace.mod` and standalone `research/deep_analysis/WallB1TeardownTrace.mod`.
   - Add `WallB1TeardownTrace.mod` to the pack builder/manifest/`run_a7m3_ram_test.py` pin list and repack `MLV2.TAR` + `libJit.so` offline (without disturbing `RouteFYuvProbe.mod`, `WallB1GateTrace.mod`, `WallB1FunnelTrace.mod`, or `WallB1Shrink2048MinusH1.mod`). Verify every `.mod` member in `MLV2.TAR` byte-matches its component file.
   - Run ALL 17 `HANDOFF.md §6` gates (`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`) + `wave56.py` + `trace_rt_t14_selector.py selftest` + `decode_yuv_probe.py --selftest` + `verify_wall_b1_teardown_trace.py --selftest` + builder gates.
   - Write `research/deep_analysis/WAVE126B_REPORT.md` and append a **Wave 126b** entry to `research/deep_analysis/WALL_B_TRACE.md` (no `waveNN.py` or `FINDINGS.md` edit). Check `git diff --check`. Output concise summary with exact sizes and SHA-256 hashes.
