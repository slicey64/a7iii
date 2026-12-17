# Task: Wave 123 — Pre-Build Static Checks, Then Build `WallB1GateTrace.mod` (First `.text` Trampoline) + Fix `RouteFYuvProbe` (A7 III FW 4.04)

## Ground Truth (post-Wave 122, hook design reviewed by the external reviewer)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). **Read 32-bit literals only at 4-byte-aligned addresses.**
- **Static analysis is exhausted.** Wave 122: the ~24 Hz storm trigger is behind indirect dispatch (the four `r1=9` Sequence methods have no indexed direct callers; `FUN_63949358`'s pointer `0x63949359` is in table `0x6475d9e4`). `[seq+0xd64]`'s nonzero writer is unreachable (3 `+0xd64` stores all zero/unrelated; memcpy sweep of 10,217 sites, 48 overlap `+0xd64`, none rooted at `ret(0x63d2c33e)`). The only runtime-answerable questions left are **which exit path `0x63776eb0` takes** and **whether `[seq+0xd64]` is stale** — hence this hook.
- **Hook site (verified):** `0x63777824` = `mov r0,r5` (`4628`) + `add sp,#0x10` (`b004`); next is `0x63777828 = pop {r4-r8,pc}` (`e8bd 81f0`). The site is **4-byte aligned**; **stock little-endian u32 at `0x63777824` is `0xb0044628`** (raw bytes `28 46 04 b0`). `B.W` displacement to a `0x64696700` trampoline = `0xf1eed8` = 15.1 MiB, inside the Thumb-2 `B.W` ±16 MiB range.
- **Why `r7`:** `0x63776eb0` saves entry `r0` in `r7` at `0x63776eb8`. On the early code-2/code-4 return path, `r7` reaches `0x63777824` holding that entry handle — which for two of three callers came from `[seq+0xd64]`. So `r7` on a code-4 sample IS the validated (check-side) handle. Register map at `0x63777824` (Wave 118): early code-2/4 → `r5`=code, `r7`=entry handle, `r8`=first `0x63776098` result; later code-0 → `r5`=0, `r7`=profile-coded (P0→1,P1→3), `r8`=profile-coded (P0→0,P1→2).
- **Tail disasm (verified locally):** from `0x637777f4` to `0x63777824` nothing writes `r7`/`r8`; `r5` is set to 0 (`0x637777fe`), 2 (`0x63777806`), 4 (`0x6377780a`). There is a **conditional `bl` at `0x63777820`** (f1f3 f9ce), reached only when `cbz` at `0x63777818` sees a nonzero masked byte (`and.w r3,r3,#0x40`); on the common path that `bl` is skipped and the hook site is reached directly.
- **Counters:** P0 `0x641ef4f4`, P1 `0x641ef500`. State byte word: `0x64653a78` (P0/P1 bytes). `slot136_calls`/`ldrex`/`strex` pattern already exists in `RouteFYuvProbe`.
- **`RouteFYuvProbe` bug:** last 6 OFF dumps fail `map_errno=0x09` (EBADF) — `manager_row_14/15/1a`, `cached_mode_row_profile1`, `apl_dma_ports`; and the mid-REC line prints only 20 of 29 words. One persistent `/dev/mem` fd exists, but `log_line` opens a fresh fd per write; the robust fix is to map each distinct page once and reuse, and emit all 29 words.
- **Existing scratch windows (do not overlap):** RouteFStage3B1b `0x64695f00..0x6469607f`, VcdPatch2304 `0x64696100..0x64696180`, RouteFStage3B2 `0x64696200..0x64696300`, RouteFYuvProbe `0x64696300..0x646964ff`. Zero-fill `.bss` range is `0x64045400..0x64696c00`.
- **Goal:** build (not arm) two modules — the probe fix and the first `.text` trampoline hook — after three pre-build static checks pass. **Building commits to nothing; arming is the operator's separate decision.**
- **DO NOT touch the camera, service mode, USB or sudo. Do NOT arm anything. Do NOT edit `.text` on any live system — this is an offline build against the static image only.**

## Execution Rules
1. **Tracks 1–3 are read-only static** (no builds). **Step 4 builds two `.mod` files + Unicorn tests.** No camera, no staging to a live system, no arming.
2. **Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.**
3. **Spawn 3 parallel read-only sub-agents immediately** for Tracks 1–3. Wait for all 3; **if any FAILS its check, STOP and report — do not build.**
4. **Sub-agent output budget:** <= 30 lines each.
5. If a check cannot be established statically, say so — a stated gap on a safety check means STOP, not proceed.

---

## Parallel Read-Only Sub-Agent Tasks (SAFETY GATES — all must pass to build)

### Sub-Agent 1 — `r7`/`r8` Preservation and the Conditional `bl` Callee
- **Anchors:** tail `0x637777f4..0x63777824`; conditional `bl` at `0x63777820`.
- **Questions:**
  1. Resolve the `bl` target at `0x63777820`. Does that callee preserve `r4-r11` per AAPCS (i.e. does it push/pop `r7` and `r8` if it uses them)? If it does NOT preserve `r7`/`r8`, the code-4 handle read is unsafe on the bit-set path — say so loudly.
  2. Confirm no other instruction on any path from `0x63776eb8` (where `r7` is saved) to `0x63777824` overwrites `r7` or `r8`, other than that `bl`.
  3. State whether the common (bit-clear) path to `0x63777824` is `bl`-free, so `r7` is guaranteed intact there.

### Sub-Agent 2 — Enumerate Every `r5` Value Reaching `0x63777824`
- **Anchors:** all branch sources landing at or flowing into `0x63777824`; the three `r5` arms (`0x637777fe`=0, `0x63777806`=2, `0x6377780a`=4).
- **Questions:**
  1. Find every branch/xref whose control reaches `0x63777824`. Is `r5` ever set to a value outside `{0,2,4}` on any such path? If so, enumerate the values — the histogram must have a `cnt_other` bucket for them (it will).
  2. Confirm `0x63777824` has no branch target at `+2` (`0x63777826`), so the 4-byte `B.W` patch cannot be split by an incoming branch.

### Sub-Agent 3 — Verify the New Scratch Window Is Cold and Unreferenced
- **Anchors:** proposed `WallB1GateTrace` window `0x64696500..0x646968ff` (accumulator `0x64696500..0x646966ff`, trampoline at `0x64696700`).
- **Questions:**
  1. Via `picmap`/`gotxref`/`picxref`, does anything in `av-cam.bin` reference any address in `0x64696500..0x646968ff`? It must be unreferenced.
  2. Confirm it does not overlap the four existing windows above, lies inside `0x64045400..0x64696c00`, and that `0x64696700 - 0x63777828 = 0xf1eed8` is within `B.W` range.
  3. Confirm the image bytes in that range are zero (so an arm-time all-zero precheck can pass).

---

## Step 4 — Build (after all three gates pass; build only, do NOT arm)

### 4a. Fix `RouteFYuvProbe.mod`
- Replace the per-dump transient `mmap`/`munmap` with **one `/dev/mem` fd and each distinct physical page mapped once and reused**, so the `map_errno=0x09` (EBADF) on the last 6 dumps is eliminated. Verify by construction that all dumps (`manager_row_14/15/1a`, `cached_mode_row_profile1`, `apl_dma_ports`) now map.
- **Emit all 29 mid-REC words** (the dump currently truncates at 20). Keep `MIDREC_SOURCE_ADDRESSES[0..20]` and the appended handle words unchanged.
- Keep it entirely read-only — **no `.text` writes** in this module.
- Update `scripts/decode_yuv_probe.py` in step; selftest.

### 4b. Build `WallB1GateTrace.mod` — the first `.text` trampoline
- **Window:** `0x64696500..0x646968ff` (own, cold, verified by Sub-Agent 3).
- **Precheck:** refuse to arm unless the LE u32 at `0x63777824` reads exactly **`0xb0044628`** AND every byte of the `0x400` window reads zero.
- **Arm:** write a `B.W 0x63777824 -> 0x64696700` as a **single aligned 32-bit `str` + `dmb sy`** over the 4 stock bytes.
- **Trampoline at `0x64696700`:** save `{r0-r3, r12, lr}` (do NOT disturb `sp`, `r4-r11` before the replayed `add sp,#0x10`); read `r5`, `r6`, `r7`, `r8`, `[0x64653a78]`, `[0x641ef4f4]`, `[0x641ef500]`; update the accumulator (below) using `ldrex`/`strex` on the claim index; restore saved regs; execute the replayed `mov r0,r5` then `add sp,#0x10`; `B.W 0x63777828` back.
- **Accumulator at `0x64696500` (all `ldrex`/`strex` protected):**
  - 5-word histogram: `total_calls`, `cnt_code0`, `cnt_code2`, `cnt_code4`, `cnt_other`.
  - 8-word tuple format: `(call_idx, r5, r6, r7, r8, state=[0x64653a78], p0=[0x641ef4f4], p1=[0x641ef500])`.
  - **First-4 nonzero-`r5` latch** (write-once, preserves earliest errors across post-STOP recovery).
  - **First-4 stalled-code-0 latch** (write-once when `r5==0 && ([0x64653a78] & 0xffff)==0`).
  - **Last-4 rolling ring** (most recent calls).
- **OFF:** read back the live 4 bytes at `0x63777824` and log them raw (reload-vs-survived check); restore `0xb0044628` via one aligned 32-bit `str` + `dmb sy`; **drain: wait ~50-100 ms, read `total_calls` twice 50 ms apart, log both** (confirm no in-flight execution); dump histogram + 3 latch/ring blocks; only then zero the `0x400` window. Log a `status=PASS stock_restored` line.
- **Own log path** (e.g. `/tmp_bt/wall_b1_gate_trace.log`); add it to `scripts/fetch_mod_log.py`.

### 4c. Unicorn verification (mandatory before staging)
- Test the `WallB1GateTrace` trampoline against `av-cam.bin` across `r5 ∈ {0, 2, 4, 99}`: confirm the accumulator updates correctly, the correct bucket/latch fires, `sp`/`r0`/`r4-r11` match the stock epilogue's effect, and control returns to `0x63777828`. Confirm OFF restores `0xb0044628` byte-exact.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE123_REPORT.md`; append a **Wave 123** section to `WALL_B_TRACE.md`.
2. Report: did all three safety gates pass? If any failed, STOP and do not build — say which and why.
3. Report both `.mod` SHA-256 values, the `MLV2.TAR` digest, the Unicorn results across the four `r5` cases, and confirm bundle members byte-match standalone.
4. **State explicitly that nothing was armed and no camera was touched.**
5. Give the two-clip operator sequence (Clip 1 stock + hook baseline; Clip 2 shrink + hook), arming order: hook first (while `0x641ef4f4`=2), then shrink, then probe; OFF in reverse: probe, shrink, hook.
6. Report a concise summary to the user (<= 25 lines).
