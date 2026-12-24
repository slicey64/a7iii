# Task: Wave 124 — Build `WallB1GateTrace.mod` (first `.text` trampoline, trimmed 0x280 window) + fix `RouteFYuvProbe` (A7 III FW 4.04)

## Status: window + design fully CLEARED by external review. One confirm-gate, then BUILD. Build only — do NOT arm, no camera.

## Ground Truth
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **CLEARED window: `0x64695f00..0x6469617f` (`0x280` = 640 bytes).** It sits STRICTLY BELOW the `0x646961a0` test-fill buffer, with a 32-byte guard gap `0x64696180..0x6469619f` separating them. Prior scans found the only reference in `0x64695f00..0x646962ff` was `0x646961a0` itself (now excluded); nearest preceding PIC base `0x64695310` touches only offset 0; Wave 123c Track 2 returned `PRECEDING: CLEAR`. The dense `0x64695000`-page writers (`0x636bb510`, `0x63bfe8dc`) all target `≤ 0x64695bff`, below `0x64695f00`.
- **Executability:** proven — `RouteFStage3B1b` (`0x64695f00..0x6469607f`) and `VcdPatch2304` (`0x64696100..0x6469617f`) have executed on exactly these pages across prior clips. The trampoline sits at `0x64696060..0x6469617f`, fully on the proven-executable `0x64696000` page. `B.W` from `0x63777828` to `0x64696060` = `0xf1e838` (~15.12 MiB), within range.
- **Overlap gate:** `WallB1GateTrace` window `0x64695f00..0x6469617f` overlaps `RouteFStage3B1b` and `VcdPatch2304` → mark MUTUALLY EXCLUSIVE with all three Wall-A modules (`RouteFStage3B1b`/`VcdPatch2304`/`RouteFStage3B2`); never co-armed. Strictly DISJOINT from `RouteFYuvProbe` (`0x64696300..0x646964ff`) — confirmed (`0x6469617f < 0x64696300`).
- **Hook site (verified):** `0x63777824`, stock LE u32 `0xb0044628` (`mov r0,r5` `4628` / `add sp,#0x10` `b004`); next is `0x63777828 = pop {r4-r8,pc}`. Only `r5 ∈ {0,2,4}` reaches it; no branch target at `0x63777826`.
- **Register basis (CLEARED, Wave 123b/c Track 2):** on code-2 (`0x63776ecc`)/code-4 (`0x63776eda`) paths, `r7` = the validated handle at `0x63777824` (every code-0 `r7`/`r8` rewrite bypassed); the conditional `bl 0x63777820` → logger `0x6396abc0` preserves `r6`/`r7`, leaves `r8` untouched. So read `r7` as handle only when `r5 ∈ {2,4}`; on code-0 `r7`/`r8` are profile codes (still logged).
- **Why:** static is exhausted; this hook reads `r5` (return code) and `r7` (validated handle) at the common return tail, at ~24 Hz, to settle which exit path `0x63776eb0` takes and whether the handle is stale.
- **`RouteFYuvProbe` bug:** last 6 OFF dumps fail `map_errno=0x09` (EBADF); mid-REC prints 20/29 words. Fix: one `/dev/mem` fd, map each distinct page once + reuse; emit all 29 words.
- **No self-check guard in the trampoline** (a `0xde` fill makes the entry halfword `0xdede` = `UDF`, faulting before any self-check runs). Protection is prevention (clean window) + OFF-time full-trampoline byte readback.
- **DO NOT touch the camera, service mode, USB or sudo. Do NOT arm anything. Do NOT edit live `.text`. Offline build against the static image only. Arming is the operator's separate decision.**

## Window layout (use exactly)
| Sub-region | Size | Contents |
|---|---|---|
| `0x64695f00..0x64695f1f` | 0x20 (32 B) | 8-word header/histogram: `magic, total_calls, cnt_code0, cnt_code2, cnt_code4, cnt_other, err_latched, c0_latched` |
| `0x64695f20..0x6469605f` | 0x140 (320 B) | 10 × 32-byte (8-word) tuples: first-3 nonzero-`r5` latch, first-3 stalled-code-0 latch, last-4 rolling ring (`total_calls & 3`) |
| `0x64696060..0x6469617f` | 0x120 (288 B) | Thumb-2 trampoline (entirely on exec page `0x64696000`) |
| `0x64696180..0x6469619f` | 0x20 (32 B) | untouched guard gap below `0x646961a0` |
- Tuple format: `(call_idx, r5, r6, r7, r8, state=[0x64653a78], p0=[0x641ef4f4], p1=[0x641ef500])`.
- First-3 nonzero-`r5` latch: write-once. First-3 stalled-code-0 latch: write-once when `r5==0 && ([0x64653a78]&0xffff)==0`. Last-4 ring: index `total_calls & 3`.
- **If the assembled trampoline exceeds 288 B** (unlikely; probe trampoline is 160 B), drop the two write-once latches from 3 to 2 entries each (frees 64 B). Do NOT grow past `0x6469617f`.

## Execution Rules
1. **Track 1 is a read-only confirm-gate.** **Step 2 builds.** No camera, no staging, no arming.
2. Use `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`, `functions.json`.
3. **Spawn 2 parallel read-only sub-agents immediately** for Track 1a/1b. Wait for both; if either triggers a STOP, do not build.
4. Sub-agent budget: <= 28 lines each.

---

## Parallel Read-Only Confirm-Gates

### Sub-Agent 1a — The trimmed window `0x64695f00..0x6469617f` is clean
- Full `gotxref` census: confirm NO GOT slot in the image holds a value in `0x64695f00..0x6469617f` (the `0x646961a0` reference is ABOVE the window end `0x6469617f`; confirm it does not fall inside). Full `picxref`/`picmap`: confirm no PIC envelope reaches into the window. Confirm all `0x280` bytes are zero in the image. STOP if any reference lands inside.

### Sub-Agent 1b — No writer reaches the window
- `recscan.py copies`/fill census + the known dense-page writers (`0x636bb510`, `0x63bfe8dc`, and `0x63a873ec`): confirm NO `memcpy`/`memset`/byte-fill destination + length lands in `0x64695f00..0x6469617f`. Confirm `0x63a873ec`'s fills (`0x646961a0` zero `0x200`; `0x646963a0` `0xde` `0x200`) both START at/above `0x646961a0`, i.e. above the window end. STOP if any writer reaches in.

---

## Step 2 — Build (only if both gates pass; build only, do NOT arm)

### 2a. Fix `RouteFYuvProbe.mod`
- One `/dev/mem` fd; map each distinct physical page once and reuse (kill `map_errno=0x09`). Verify all dumps map (`manager_row_14/15/1a`, `cached_mode_row_profile1`, `apl_dma_ports`). Emit all 29 mid-REC words; keep `MIDREC_SOURCE_ADDRESSES[0..28]` unchanged. No `.text` writes. Update `scripts/decode_yuv_probe.py`; selftest.

### 2b. Build `WallB1GateTrace.mod`
- Window + layout above. Overlap gate: MUTUALLY EXCLUSIVE with the three Wall-A modules, DISJOINT from `RouteFYuvProbe`.
- **Precheck (refuse to arm unless all hold):** LE u32 at `0x63777824` == `0xb0044628`; all `0x280` window bytes read zero.
- **Arm:** single aligned 32-bit `str` + `dmb sy` writing `B.W 0x63777824 -> 0x64696060` over the 4 stock bytes.
- **Trampoline (`0x64696060`):** save `{r0-r3,r12,lr}` (do NOT disturb `sp`/`r4-r11` before the replayed `add sp,#0x10`); read `r5,r6,r7,r8,[0x64653a78],[0x641ef4f4],[0x641ef500]`; update header/histogram + latches/ring via `ldrex`/`strex` on the claim index; restore saved regs; execute replayed `mov r0,r5` then `add sp,#0x10`; `B.W 0x63777828`. No logging syscalls in the trampoline.
- **OFF:** read back live 4 bytes at `0x63777824`, log raw; restore `0xb0044628` via aligned 32-bit `str` + `dmb sy`; **drain**: wait ~50-100 ms, read `total_calls` twice 50 ms apart, log both; **full-trampoline byte readback**: verify every installed trampoline byte against expected image, log first mismatch if any; **unused-slack dirty check**: scan slack to the window end, log first dirty offset/word; dump header/histogram + latches + ring; only then zero the `0x280` window. Log `status=PASS stock_restored`. Own log path `/tmp_bt/wall_b1_gate_trace.log`; add to `scripts/fetch_mod_log.py`.

### 2c. Unicorn verification (mandatory before staging)
- Across `r5 ∈ {0,2,4,99}`: correct bucket/latch fires; `sp`/`r0`/`r4-r11` match the stock epilogue effect; control returns to `0x63777828`.
- Back-to-back calls: `ldrex`/`strex` integrity, latch saturation (write-once holds after 3), ring wrap (`&3`), `call_idx` monotonicity.
- OFF restores `0xb0044628` byte-exact; full-trampoline readback matches.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE124_REPORT.md`; append a **Wave 124** section to `WALL_B_TRACE.md`.
2. Report both gates' results; both `.mod` SHA-256, the `MLV2.TAR` digest, bundle-member byte-match, Unicorn results (four `r5` cases + back-to-back).
3. State explicitly that nothing was armed and no camera was touched.
4. Give the two-clip operator sequence: Clip 1 stock + hook + probe; Clip 2 same boot, hook → 28-target shrink → probe. ON order: hook (while `0x641ef4f4`=2), shrink, probe. OFF order: probe, shrink, hook.
5. Concise user summary (<= 25 lines).
