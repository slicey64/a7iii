# Task: Wave 127b — Build `WallB1MaskTrace.mod` (`0x639301c8` inside `FUN_6393018c`), add bounded OFF drain + fail-safe wipe guard, Unicorn-verify, repack `MLV2.TAR`, and run all §6 gates

## Status: Build + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Ground Truth & Verified Pre-Build Static Checks (`av-cam.bin`)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`).
- **Pre-build verification already confirmed against `av-cam.bin`:**
  1. **Hook site `0x639301c8`** (`mod4 = 0`, file offset `0x36a1c8`): raw bytes `30 b1 2e b9` = LE `u32` **`0xb92eb130`** (`cbz r0, #0x639301d8; cbnz r6, #0x639301d8`), with **zero** incoming branch targets in `0x639301c8..0x639301cb`.
  2. **Registers & stack at `0x639301c8`:**
     - `r4` = `selector` (`0x63930190: mov r4, r0`)
     - `r6` = `entry_r1` (`0x6393019a: mov r6, r1`)
     - `r0` = return of `FUN_63d40c14` (`0x639301c4: bl #0x63d40c14`; `0` = dependency bit absent -> branch to `0x639301d8`, nonzero = bit present -> fall through to `0x639301cc` if `r6 == 0`).
     - `saved_lr` of `FUN_6393018c`: prologue `0x6393018c: push.w {r4, r5, r6, r7, r8, lr}` saves `lr` at `+0x14`, followed by `0x63930196: sub.w sp, sp, #0x440` -> **`saved_lr` sits at `[sp_hook_entry + 0x454]`** (`0x440 + 0x14 = 0x454`).
  3. **`row[+5]` check & APSR independence:** `row[+5] == 0` is already checked BEFORE `0x639301c8` (`0x639301b6..0x639301ba`), so `packed_meta` high byte `[31:24]` is `0`. Neither `0x639301cc` (`adds r6, #1; cmp r7, #0; beq.w 0x63930880`) nor `0x639301d8` (`cmp r4, #0x29; bhi.w 0x6393083e`) reads pre-existing APSR flags.
  4. **64-bit runtime mask:** `*0x6475873c == 0x640dc0f0`; `FUN_6392febc` executes `ldm.w r3, {r0, r1}` from `0x640dc0f0`/`0x640dc0f4`.
  5. **Direct callers already logged for Wave 128:** `FUN_6392fc88` callers = `['0x63930ac8', '0x63d40b8a']`; `FUN_63d44104` callers = `['0x63935dd6', '0x63935de4', '0x639401b8', '0x639412cc', '0x639437a6', '0x63949042', '0x63d4284e']`.
- **Unchanged modules (do NOT modify or rebuild):**
  - `RouteFYuvProbe.mod` (`9,388` B, SHA-256 `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`)
  - `WallB1GateTrace.mod` (`4,404` B, SHA-256 `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`)
  - `WallB1FunnelTrace.mod` (`4,524` B, SHA-256 `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`)
  - `WallB1Shrink2048MinusH1.mod` (`2,460` B, SHA-256 `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`)
  - `WallB1TeardownTrace.mod` (`4,624` B, SHA-256 `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`)

---

## Required Specification for `WallB1MaskTrace.mod`

Create `research/deep_analysis/wall_b1_mask_trace_mod/` containing:
- `wall_b1_mask_trace_trampoline.S`
- `wall_b1_mask_trace.c`
- `build_wall_b1_mask_trace.py`
- `verify_wall_b1_mask_trace.py`

1. **Window & Layout (`0x64695f00..0x6469617f`, `0x280` B exact):**
   - Mutually exclusive with `WallB1GateTrace`, `WallB1FunnelTrace`, `WallB1TeardownTrace`, and the three Wall-A modules; strictly disjoint from `RouteFYuvProbe` (`0x64696300..0x646964ff`) and guard gap (`0x64696180..0x6469619f`).
   - Header (`0x64695f00..0x64695f1f`, `0x20` B, 8 words):
     - word 0: `magic` = `0x544d4257` (`"WBMT"`)
     - word 1: `total_calls`
     - word 2: `cnt_14_skip` (`r4 == 0x14 && r0 != 0 && r6 == 0`)
     - word 3: `cnt_14_enter` (`r4 == 0x14 && (r0 == 0 || r6 != 0)`)
     - word 4: `cnt_15_skip` (`r4 == 0x15 && r0 != 0 && r6 == 0`)
     - word 5: `cnt_15_enter` (`r4 == 0x15 && (r0 == 0 || r6 != 0)`)
     - word 6: `enter_latched` (`0..4`)
     - word 7: `ring_14_15_seq`
   - 8 × 32-byte tuples (`0x64695f20..0x6469601f`, `0x100` B):
     - Slots `0..3` (`0x20..0x9f`): **First-4 `enter_14_15` write-once latch** (fires ONLY when `(r4 == 0x14 || r4 == 0x15) && (r0 == 0 || r6 != 0)`).
     - Slots `4..7` (`0xa0..0x11f`): **Last-4 `any_14_15` rolling ring (`ring_14_15_seq & 3`)** (records both skips and enters for `r4 ∈ {0x14, 0x15}`).
   - Trampoline (`0x64696020..0x6469617f`, `<= 0x140` B so `>= 0x20` B trailing zero slack remains inside `0x280`).
   - Single aligned 32-bit `str` + `dmb sy` on ON and OFF at `0x639301c8` (`HOOK_STOCK = 0xb92eb130`).

2. **Trampoline Assembly Contract (CRITICAL):**
   - Save entry `r0..r12, lr` (`push.w {r0-r12, lr}` -> `56` B; note `saved_lr` of `FUN_6393018c` sits at `[sp_after_push + 56 + 0x454]`). No syscalls in trampoline.
   - Use `ldrex`/`strex` atomics for `total_calls` (retaining pre-increment value as `call_idx`), `cnt_14_skip`/`cnt_14_enter`/`cnt_15_skip`/`cnt_15_enter`, `enter_latched`, and `ring_14_15_seq`.
   - **Strict fast path (`r4 != 0x14 && r4 != 0x15`):** Check `(r4 - 0x14) > 1` unsigned (`subs / cmp #1 / bhi`) and branch straight to restore — NEVER write `cnt_14_*`/`cnt_15_*`, `enter_latched`, `ring_14_15_seq`, or any tuple slot for non-`0x14/0x15` selectors (including `0x16`–`0x19`).
   - **8-word tuple (`r4 ∈ {0x14, 0x15}`):**
     0. `call_idx` (pre-increment `total_calls`)
     1. `packed_meta` = `(0u << 24) | ((r4 & 0xff) << 16) | ((r0 & 0xff) << 8) | (r6 & 0xff)`
     2. `mask_lo_640dc0f0` = `[0x640dc0f0]`
     3. `mask_hi_640dc0f4` = `[0x640dc0f4]`
     4. `saved_lr` = `[sp_hook_entry + 0x454]`
     5. `state_64653a78` = `[0x64653a78]`
     6. `sel1_641f0830` = `[0x641f0830]`
     7. `p0_p1_packed` = `(([0x641ef4f4] & 0xffff) << 16) | ([0x641ef500] & 0xffff)`
   - **PC-relative replay at exit (DO NOT copy raw `30 b1 2e b9`!):**
     After restoring `r0..r12, lr` and `sp_hook_entry` verbatim, replay exact control flow:
     ```arm
     cbz  r0, .Ltake_1d8
     cbnz r6, .Ltake_1d8
     wall_b1_mask_tramp_tail_cc:
     .word 0    /* builder encodes B.W 0x639301cc */
     .Ltake_1d8:
     wall_b1_mask_tramp_tail_1d8:
     .word 0    /* builder encodes B.W 0x639301d8 */
     ```

3. **Mandatory OFF-Path Safety Fix (`wall_b1_mask_trace.c`):**
   - Display name: `"Wall B1 Mask Trace"`, log path `/tmp_bt/wall_b1_mask_trace.log` (`bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_mask_trace_life`). Add `/tmp_bt/wall_b1_mask_trace.log` to `research/deep_analysis/scripts/fetch_mod_log.py` `DEFAULT_PATHS`.
   - On OFF, after reading `off_hook_raw` and restoring `0xb92eb130` (`dmb sy`, confirming `off_hook_after=0xb92eb130`):
     - **Bounded quiescence poll loop:** Read `drain_first = window_words[1]`. Loop polling `window_words[1]` every `50 ms` up to a `1500 ms` ceiling (`<= 30` sleeps) until **three consecutive reads are equal** (`100 ms` continuous silence). Record `drain_polls` and `drain_final`, log `wall_b1_mask_trace drain_polls=...`, `wall_b1_mask_trace drain_first=...`, `wall_b1_mask_trace drain_final=...`, and `drain_ok=PASS` or `drain_ok=FAIL`.
     - Verify trampoline readback, unused slack, header dump (`header`, `enter_14_15`, `rolling_ring`), `header_magic=PASS/FAIL`.
     - **Fail-safe wipe guard:** **If `!drain_ok`, DO NOT call `zero_window()`**! Leave the trampoline intact in RAM and log `wall_b1_mask_trace zero_window=SKIPPED_DRAIN_FAIL` and `status=FAIL stock_restored diagnostics_failed`. Only when `drain_ok` is true call `zero_window()`, verify all-zero, and emit `status=PASS stock_restored` (if `trampoline_ok && slack_ok && header_ok && drain_ok && zero_ok`).

4. **Unicorn Verification (`verify_wall_b1_mask_trace.py --selftest`):**
   - Test ALL four `(r0, r6)` combinations: `(0, 0)`, `(0, 1)`, `(1, 0)`, `(1, 1)` across `r4 ∈ {0x14, 0x15, 0x13}` (plus boundary non-`0x14/0x15` selectors `0x16, 0x17, 0x18, 0x19` verifying fast path leaves `enter_latched`, `ring_14_15_seq`, and tuple slots untouched).
   - Verify exact branch exit PC (`0x639301d8` when `r0 == 0 || r6 != 0`; `0x639301cc` when `r0 != 0 && r6 == 0`), exact preservation of `r0..r12, lr, sp` and stack contents (including `[sp + 0x454]` read of `saved_lr`), `0x640dc0f0`/`0x640dc0f4` capture, `enter_14_15` latch filtering/saturation (ignores skips!), rolling ring wrap (captures skips + enters), ON lifecycle, **and BOTH OFF lifecycle paths in Unicorn** (clean drain → `zero_window()` runs, vs simulated rising `total_calls` hitting 1500 ms timeout → `drain_ok=FAIL`, `zero_window=SKIPPED_DRAIN_FAIL`, trampoline left intact!).

5. **Private Kit Repack & Gates:**
   - Stage & repack `WallB1MaskTrace.mod` cleanly in `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` (`build_custom_pack.py`, `manifest.json`, `PINNED_FILES`, all `.mod` members byte-matching `components/`, leaving the 5 existing protected `.mod`s untouched).
   - Run ALL 15 literal `HANDOFF §6` gates + `wave56` + `trace_rt_t14_selector` + `decode_yuv_probe --selftest` + `verify_wall_b1_mask_trace --selftest` + builder gates (`FW=.../av-cam.bin`).
   - Write `research/deep_analysis/WAVE127B_REPORT.md` and append **Wave 127b** to `research/deep_analysis/WALL_B_TRACE.md` (no `waveNN.py` or `FINDINGS.md` edit). Run `git diff --check`.
