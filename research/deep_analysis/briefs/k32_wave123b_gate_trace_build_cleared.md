# Task: Wave 123b — Cleared Re-Run: Build `WallB1GateTrace.mod` (first `.text` trampoline) + Fix `RouteFYuvProbe` (A7 III FW 4.04)

## Status: design + window reviewed and CLEARED by the external reviewer. Two sub-agent gates confirm, then build.

## Ground Truth (post-Wave 123 gate stop; reviewer reply integrated)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **Why this hook:** static is exhausted (Wave 122). The only runtime-answerable questions are which exit path `0x63776eb0` takes and whether `[seq+0xd64]` is stale. The hook at the common return tail reads `r5` (return code) and `r7` (= the validated handle on code-2/4).
- **Hook site (verified):** `0x63777824` = `mov r0,r5` (`4628`) + `add sp,#0x10` (`b004`), 4-byte aligned; **stock LE u32 = `0xb0044628`**. Next is `0x63777828 = pop {r4-r8,pc}`. `B.W` from a trampoline near `0x64696100` to the site is ~15.1 MiB, within Thumb-2 `B.W` range.
- **Wave 123 gate results:** Track 2 PASS (only `r5 ∈ {0,2,4}` reaches the hook; no branch target at `0x63777826`). Track 1 substance PASS (early code-2 `0x63776ecc` / code-4 `0x63776eda` branches bypass all code-0 `r7`/`r8` rewrites; the conditional `bl 0x63777820` → logger `0x6396abc0` preserves `r7`, leaves `r8` untouched; bit-clear path skips it). Track 3 the ORIGINAL window `0x64696500..0x646968ff` FAILED — it is live GOT data (62 referenced addresses, `0x646965c0` has 87 loaders). **That window is abandoned.**
- **Cleared window (reviewer Option A):** `0x64695f00..0x646962ff` — exactly `0x400` bytes, the band the three Wall-A modules already occupy (`RouteFStage3B1b` `0x64695f00..0x6469607f`, `VcdPatch2304` `0x64696100..0x6469617f`, `RouteFStage3B2` `0x64696200..0x646962ff`), hardware-proven cold AND RTOS-executable across C0251–C0261 and Reply 45. `WallB1GateTrace` is **mutually exclusive** with those three (never co-armed). It must stay strictly non-overlapping with `RouteFYuvProbe` (`0x64696300..0x646964ff`).
- **`RouteFYuvProbe` bug:** last 6 OFF dumps fail `map_errno=0x09` (EBADF); mid-REC line prints only 20 of 29 words. Fix: one `/dev/mem` fd, map each distinct page once and reuse; emit all 29 words.
- **Goal:** build (not arm) both modules after the two confirm-gates pass. Arming is the operator's separate decision.
- **DO NOT touch the camera, service mode, USB or sudo. Do NOT arm anything. Do NOT edit `.text` on any live system — offline build against the static image only.**

## Execution Rules
1. **Tracks 1–2 are read-only static confirm-gates.** **Step 3 builds two `.mod` files + Unicorn tests.** No camera, no staging to a live system, no arming.
2. Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.
3. **Spawn 2 parallel read-only sub-agents immediately** for Tracks 1–2. Wait for both; **if either FAILS, STOP and report — do not build.**
4. Sub-agent output budget: <= 30 lines each.

---

## Parallel Read-Only Confirm-Gates (both must pass to build)

### Sub-Agent 1 — Window `0x64695f00..0x646962ff` is fully cold
- **Questions:**
  1. Run `gotxref`/`picmap`/`picxref` over the ENTIRE span `0x64695f00..0x646962ff`, including the two `0x80`-byte gaps `0x64696080..0x646960ff` and `0x64696180..0x646961ff`. Report ANY referenced address. Expected: none. If any hit, STOP.
  2. Audit the nearest GOT/PIC-referenced symbol/object **below** `0x64695f00`: its loaders and maximum accessed offset/size. Confirm it ends before `0x64695f00` (does not span in).
  3. Sanity baseline: confirm `RouteFYuvProbe`'s window `0x64696300..0x646964ff` also has zero GOT/PIC hits. Confirm all `0x400` bytes of the chosen window are zero in the image and the range is inside `0x64045400..0x64696c00`.

### Sub-Agent 2 — `r7`/`r8`/`r6` preserved on the code-2/4 paths (corrected Track 1)
- **Corrected condition:** `r7`/`r8` preserved from `0x63776eb8` to `0x63777824` **on the code-2 and code-4 paths specifically**, including across the conditional `bl 0x63777820`.
- **Questions:**
  1. Confirm the code-2 (`0x63776ecc`) and code-4 (`0x63776eda`) branches bypass every code-0 `r7`/`r8` rewrite (`0x63776ef4`, `0x63776f02`, `0x6377774a/4c`; `0x63777068/70`, `0x637771ca`, `0x63777302`, `0x6377773c/3e`). So `r7` arrives at the hook as the validated handle when `r5 ∈ {2,4}`.
  2. Confirm the conditional `bl 0x63777820` → `0x6396abc0` preserves `r7` and leaves `r8` untouched (re-confirm from Wave 123).
  3. **New:** confirm `r6` (AAPCS callee-saved) is also untouched across that `bl`, so `r6` stays trustworthy in the tuple on the code-0 path.

---

## Step 3 — Build (after both gates pass; build only, do NOT arm)

### 3a. Fix `RouteFYuvProbe.mod`
- One `/dev/mem` fd; map each distinct physical page once and reuse (eliminate `map_errno=0x09`). Verify all dumps map (`manager_row_14/15/1a`, `cached_mode_row_profile1`, `apl_dma_ports`).
- Emit all 29 mid-REC words; keep `MIDREC_SOURCE_ADDRESSES[0..28]` unchanged. No `.text` writes. Update `scripts/decode_yuv_probe.py`; selftest.

### 3b. Build `WallB1GateTrace.mod` — first `.text` trampoline
- **Window:** `0x64695f00..0x646962ff` (accumulator at `0x64695f00`, trampoline placed so its `B.W` target is within range; keep ≥ the sizes below). **Overlap gate: mark `WallB1GateTrace` MUTUALLY EXCLUSIVE with `RouteFStage3B1b`/`VcdPatch2304`/`RouteFStage3B2`, strictly NON-OVERLAPPING with `RouteFYuvProbe`.**
- **Precheck (refuse to arm unless all hold):** LE u32 at `0x63777824` == `0xb0044628`; every byte of the `0x400` window reads zero.
- **Arm:** single aligned 32-bit `str` + `dmb sy` writing `B.W 0x63777824 -> trampoline` over the 4 stock bytes.
- **Trampoline:** save `{r0-r3, r12, lr}` (do NOT disturb `sp`/`r4-r11` before the replayed `add sp,#0x10`); read `r5,r6,r7,r8,[0x64653a78],[0x641ef4f4],[0x641ef500]`; update accumulator via `ldrex`/`strex` on the claim index; restore; execute replayed `mov r0,r5` then `add sp,#0x10`; `B.W 0x63777828`.
- **Accumulator (`ldrex`/`strex` protected):** 5-word histogram (`total_calls, cnt_code0, cnt_code2, cnt_code4, cnt_other`); 8-word tuple `(call_idx, r5, r6, r7, r8, state=[0x64653a78], p0=[0x641ef4f4], p1=[0x641ef500])`; **first-4 nonzero-`r5` latch** (write-once); **first-4 stalled-code-0 latch** (write-once when `r5==0 && ([0x64653a78]&0xffff)==0`); **last-4 rolling ring**.
- **OFF:** read back live 4 bytes at `0x63777824` and log raw (reload-vs-survived); restore `0xb0044628` via aligned 32-bit `str` + `dmb sy`; **drain**: wait ~50-100 ms, read `total_calls` twice 50 ms apart, log both; **NEW — unused-slack dirty check:** scan the slack bytes between the trampoline end and the window end, log first dirty offset/word if any became nonzero during REC; dump histogram + 3 latch/ring blocks; only then zero the window. Log `status=PASS stock_restored`.
- Own log path (`/tmp_bt/wall_b1_gate_trace.log`); add to `scripts/fetch_mod_log.py`.

### 3c. Unicorn verification (mandatory before staging)
- Test the trampoline against `av-cam.bin` across `r5 ∈ {0, 2, 4, 99}`: correct bucket/latch fires; `sp`/`r0`/`r4-r11` match the stock epilogue effect; control returns to `0x63777828`.
- **Back-to-back calls**: verify `ldrex`/`strex` integrity, latch saturation (write-once holds after 4), ring wrap, and `call_idx` monotonicity.
- Confirm OFF restores `0xb0044628` byte-exact.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE123B_REPORT.md`; append a **Wave 123b** section to `WALL_B_TRACE.md`.
2. Report: did both confirm-gates pass? Both `.mod` SHA-256, the `MLV2.TAR` digest, bundle-member byte-match, and the Unicorn results across the four `r5` cases + back-to-back.
3. State explicitly that nothing was armed and no camera was touched.
4. Give the two-clip operator sequence: Clip 1 stock + hook; Clip 2 shrink + hook. ON order: hook (while `0x641ef4f4`=2), shrink, probe. OFF order: probe, shrink, hook.
5. Concise user summary (<= 25 lines).
