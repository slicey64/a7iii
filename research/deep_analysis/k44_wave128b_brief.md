# Task: Wave 128b (`k44`) — Build `WallB1WrapperTrace.mod` (`0x638e62c0`), Unicorn-verify, repack `MLV2.TAR`, and run all §6 gates

## Status: Build + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Ground Truth & Verified Wave 128a Pre-Build Checks (`av-cam.bin`)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **Pre-build verification already confirmed in `research/deep_analysis/WAVE128A_REPORT.md`:**
  1. **Hook site `0x638e62c0`** (`mod4 = 0`, file offset `0x3202c0`): raw bytes `2d e9 f8 43` = LE `u32` **`0x43f8e92d`** (`push.w {r3, r4, r5, r6, r7, r8, sb, lr}`), with **zero** incoming interior branch targets in `0x638e62c1..0x638e62c3` and zero data/vtable pointers. `B.W` displacement from `0x638e62c4` to `0x64696020` is `+0x00dafd5c` (~13.69 MiB, well inside `±16 MiB`).
  2. **`FUN_638e5fe8` table check:** `0x638e5ffa` computes `0x1002 - 1 = 0x1001`, so `r0 == 0` and `r0 == 1` both return `0x646bc698` (row `9 = 01/0x14`), `r0 == 2` returns `0x646bca18` (row `9 = 01/0x15`), and `r0 == 0x1001` returns `0x646bd1d8`.
  3. **Helper stack frames (verified zero `sub sp` in `FUN_63d44026`, `FUN_63d44104`, and `FUN_638e62c0`):**
     - When `0x63d44026 <= (lr & ~1) <= 0x63d440ea` (`FUN_63d44026` saved `{r4-r8, lr}` = `0x18` B), **`[sp_entry + 0x14]`** holds `sp14_lr` (`FUN_63d44026`'s saved LR).
     - ONLY when that `sp14_lr` is **`0x63d44113`** (`(sp14_lr & ~1) == 0x63d44112`, i.e., `FUN_63d44104`'s `table 2` BL at `0x63d4410e`, where `FUN_63d44104` saved `{r4-r6, lr}` = `0x10` B), **`[sp_entry + 0x24]`** (`0x18 + 0x0c`) holds `FUN_63d44104`'s outer caller LR (`sp24_lr`). On `table 1`'s tail-branch (`0x63d4411e`), `FUN_63d44104` has already popped its frame, so `sp14_lr` is already the outer caller LR and `sp24_lr` must be stored as `0`.
     - When `(lr & ~1) == 0x638e634e` (`0x638e6352`/`0x638e6353` internal `r1 == 0x1d` recursion inside `FUN_638e62c0`, which saved `{r3-r8, sb, lr}` = `0x20` B), store `sp14_lr = [sp_entry + 0x1c]` (`FUN_638e62c0`'s saved LR) and `sp24_lr = 0`. Otherwise store `0` for both `sp14_lr` and `sp24_lr`.
  4. **Specific `row[+5]` active filter (from Reply 67 §3):**
     - `manager_row_14[+5]` byte address = `0x64347569` (`0x64347154 + 0x14*0x34 + 5`)
     - `manager_row_15[+5]` byte address = `0x6434759d` (`0x64347154 + 0x15*0x34 + 5`)
     - A call is **`active_r1_9`** iff **`r1 == 9 && ((r0 == 2 && byte[0x6434759d] != 0) || ((r0 == 0 || r0 == 1) && byte[0x64347569] != 0))`**.
- **Unchanged modules (do NOT modify or rebuild ANY of these 6 protected modules):**
  - `RouteFYuvProbe.mod` (`9,388` B, SHA-256 `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
  - `WallB1GateTrace.mod` (`4,404` B, SHA-256 `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
  - `WallB1FunnelTrace.mod` (`4,524` B, SHA-256 `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
  - `WallB1Shrink2048MinusH1.mod` (`2,460` B, SHA-256 `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
  - `WallB1TeardownTrace.mod` (`4,624` B, SHA-256 `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)
  - `WallB1MaskTrace.mod` (`4,764` B, SHA-256 `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`)

---

## Required Specification for `WallB1WrapperTrace.mod`

Create `research/deep_analysis/wall_b1_wrapper_trace_mod/` (modelling cleanly on `research/deep_analysis/wall_b1_mask_trace_mod/`) containing:
- `wall_b1_wrapper_trace_trampoline.S`
- `wall_b1_wrapper_trace.c`
- `build_wall_b1_wrapper_trace.py`
- `verify_wall_b1_wrapper_trace.py`

1. **Window & Layout (`0x64695f00..0x6469617f`, `0x280` B exact):**
   - Mutually exclusive with `WallB1GateTrace`, `WallB1FunnelTrace`, `WallB1TeardownTrace`, `WallB1MaskTrace`, and the three Wall-A modules; strictly disjoint from `RouteFYuvProbe` (`0x64696300..0x646964ff`) and guard gap (`0x64696180..0x6469619f`).
   - **Header (`0x64695f00..0x64695f1f`, `0x20` B, 8 words):**
     - word 0: `magic` = `0x54574257` (`"WBWT"`)
     - word 1: `total_calls` (all calls reaching `0x638e62c0`)
     - word 2: `cnt_r1_9_all` (all calls with `r1 == 9`, including inactive/rejected)
     - word 3: `cnt_r1_9_active_t01` (`active_r1_9` with `r0 == 0 || r0 == 1`)
     - word 4: `cnt_r1_9_active_t2` (`active_r1_9` with `r0 == 2`)
     - word 5: `cnt_r1_1d` (calls with `r1 == 0x1d`)
     - word 6: `active9_latched` (`0..4` write-once latch count for Slots `0..3`)
     - word 7: `burst_latched` (`0..4` write-once latch count for Slots `4..7`)
   - **8 × 32-byte tuples (`0x64695f20..0x6469601f`, `0x100` B):**
     - **Slots `0..3` (`0x20..0x9f`): First-4 `active_r1_9` write-once latch** — captures ONLY calls matching `active_r1_9` (`r1 == 9 && ((r0 == 2 && byte[0x6434759d] != 0) || ((r0 == 0 || r0 == 1) && byte[0x64347569] != 0))`). Never burns on inactive standby polls or `r0 == 0x1001`.
     - **Slots `4..7` (`0xa0..0x11f`): First-4 burst write-once latch once `state == 0x00020101` (or `[1, 1]` with `p0 >= 3`)** — once `(([0x64653a78] & 0xffff) == 0x0101) && (([0x641ef4f4] & 0xffff) >= 3)` becomes true (or once `burst_latched` is `1..3` mid-burst — i.e., trigger when `(burst_latched != 0 && burst_latched < 4) || (([0x64653a78] & 0xffff) == 0x0101 && ([0x641ef4f4] & 0xffff) >= 3)`!), atomically claim slots `0..3` in `4..7` for the **first 4 consecutive calls of the burst**! Note: use a clean atomic claim on `burst_latched` (remember to `ldrex`/`strex` so two cores/re-entry can't double-claim, and do NOT capture a call when `burst_latched == 0` unless `state_lo16 == 0x0101 && p0_lo16 >= 3`!). Also make sure `r1 == 0` standby/rejected calls with `burst_latched == 0` initialize the slot register safely (`movs` before branch, never leaving incoming callee register uninitialized!).
     - **8 words per tuple:**
       0. `call_idx` (pre-increment `total_calls`)
       1. `packed_r0_r1_r2` = `((r0 & 0x1fff) << 16) | ((r1 & 0xff) << 8) | (r2 & 0xff)`
       2. `lr_caller` (`lr` at `0x638e62c0` entry)
       3. `sp14_or_rec_lr` (guarded: `[sp_entry + 0x14]` when `0x63d44026 <= (lr & ~1) <= 0x63d440ea`, `[sp_entry + 0x1c]` when `(lr & ~1) == 0x638e6352`, else `0`)
       4. `sp24_outer_lr` (guarded: `[sp_entry + 0x24]` ONLY when `sp14_or_rec_lr == 0x63d44113` (`(sp14_or_rec_lr & ~1) == 0x63d44112`), else `0`)
       5. `packed_row5_bytes` = `((byte[0x64347569] & 0xff) << 8) | (byte[0x6434759d] & 0xff)`
       6. `state_64653a78` = `[0x64653a78]`
       7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`
   - **Trampoline (`0x64696020..0x6469617f`, `<= 0x140` B so `>= 0x20` B trailing zero slack remains inside `0x280`):**
     - Save `r0..r12, lr` (`push.w {r0-r12, lr}` -> `56` B, keeping `sp_entry = sp_after_push + 56`). Note NO syscalls in trampoline.
     - Preserve `r0..r12, lr` and `sp_entry` verbatim before executing the replaced instruction and branching back:
       ```arm
       pop.w   {r0-r12, lr}
       push.w  {r3, r4, r5, r6, r7, r8, sb, lr}
       wall_b1_wrapper_tramp_tail_c4:
       .word   0   /* builder encodes B.W 0x638e62c4 */
       ```
       (Confirm `sp_exit == sp_entry - 0x20` and stack words `[sp_exit .. sp_exit + 0x1c]` equal `{r3, r4, r5, r6, r7, r8, sb, lr}`!)

2. **Helper C & Safety Envelope (`wall_b1_wrapper_trace.c`):**
   - Display name: `"Wall B1 Wrapper Trace"`, log path `/tmp_bt/wall_b1_wrapper_trace.log` (`bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_wrapper_trace_life`).
   - Add `"/tmp_bt/wall_b1_wrapper_trace.log"` to `research/deep_analysis/scripts/fetch_mod_log.py` `DEFAULT_PATHS`.
   - Reuse the exact Wave 127b ON precheck (`zero_0x280`, `HOOK_STOCK == 0x43f8e92d`, single aligned 32-bit `str` + `dmb sy`) and OFF safety envelope:
     - Read `off_hook_raw`, restore `0x43f8e92d` (`dmb sy`, confirm `off_hook_after=0x43f8e92d`).
     - Bounded `50 ms` quiescence poll (`<= 30` sleeps / `1500 ms` max) until 3 consecutive `total_calls` reads match, logging `drain_polls`, `drain_first`, `drain_final`, `drain_ok=PASS/FAIL`.
     - Verify `trampoline_readback`, `unused_slack`, dump `header`, `active_r1_9` (`0..3`), `burst_calls` (`0..3`), `header_magic=PASS/FAIL`.
     - **Fail-safe wipe guard:** NEVER call `zero_window()` if `!drain_ok` (`zero_window=SKIPPED_DRAIN_FAIL`, `status=FAIL stock_restored diagnostics_failed`). Log `wall_b1_wrapper_trace status=PASS stock_restored` only when all checks pass.

3. **Unicorn Verification (`verify_wall_b1_wrapper_trace.py --selftest`):**
   - Exercise:
     - `r0 ∈ {0, 1, 2, 0x1001}`, `r1 ∈ {7, 9, 0x18, 0x1d}`
     - Inactive `row[+5] == 0` skips for `r1 == 9` AND rejected `r0 == 0x1001` calls with `row[+5] != 0` — confirming header counts `cnt_r1_9_all`, while `active9_latched` and Slots `0..3` remain untouched (`0`)!
     - `r0 ∈ {0, 1, 2}` with matching `row[+5] != 0` confirming `active9_latched` increments `0..4`, saturates cleanly at `4`, and ignores extra calls.
     - Both `FUN_63d44026` stack frames (`lr ∈ [0x63d44095..0x63d440c5]`, `[sp_entry + 0x14] == 0x63d44113` with outer caller in `sp24_outer_lr`, vs tail-call pass `[sp_entry + 0x14] == outer_lr` forcing `sp24_outer_lr == 0`), plus internal `0x638e6353` recursion (`[sp_entry + 0x1c]` -> `sp14_or_rec_lr`, `sp24_outer_lr == 0`), plus non-helper caller (`lr = 0x639589a1` -> `sp14 == 0, sp24 == 0`).
     - Burst capture (`Slots 4..7`): verify calls with `p0 < 3` do NOT consume `Slots 4..7`, then `4` consecutive calls starting when `state_lo16 == 0x0101 && p0_lo16 >= 3` populate `Slots 4..7` cleanly even as `state` changes from `0x00020101` -> `0x00020001`, and a 5th call does NOT overwrite `Slots 4..7`.
     - Exact preservation of all incoming `r0..r12, lr`, caller stack below/above `sp_entry`, `sp_exit == sp_entry - 0x20`, `{r3-r8, sb, lr}` pushed at `[sp_exit .. sp_exit + 0x1c]`, exact return to `0x638e62c4`, and ON + clean/timeout OFF drain lifecycle paths.

4. **Private Kit Repack, Gates, & Report:**
   - Copy built `WallB1WrapperTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1WrapperTrace.mod`, repack via `build_custom_pack.py`, verify `MLV2.TAR` members byte-match `components/`, verify `manifest.json` & `PINNED_FILES`, and verify all 6 protected modules above are unchanged.
   - Run ALL 15 literal `HANDOFF §6` gates + `wave56.py` + `trace_rt_t14_selector.py` + `decode_yuv_probe.py --selftest` + `verify_wall_b1_wrapper_trace.py --selftest` + builder gates (`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`).
   - Write `research/deep_analysis/WAVE128B_REPORT.md` and append **Wave 128b** to `research/deep_analysis/WALL_B_TRACE.md` (no `waveNN.py` or `FINDINGS.md` edit). Verify `git diff --check`.
