# Task: Wave 123c — Characterize `0x63a873ec` (window gate), audit the preceding symbol, then build Option A `WallB1GateTrace.mod` + fix `RouteFYuvProbe` (A7 III FW 4.04)

## Status: design + register basis CLEARED. One safety question remains: is `0x63a873ec` reachable in Movie 4K? If not, build.

## Ground Truth (reviewer-corrected GOT reading integrated)
- **Target image:** `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin` (`base=0x635c6000`, `18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). Read 32-bit literals only at 4-byte-aligned addresses.
- **GOT mechanics (corrected — do not repeat the earlier error):** GOT slots live at `0x6475xxxx`; a `.bss` object's address is the VALUE stored in a slot, so a "slot-address hit count = 0" inside `0x6469xxxx` is trivially true for ANY `.bss` object and is NOT evidence of being passive. **Both `0x646961a0` and `0x646963a0` ARE loader-backed `.bss` symbols**, loaded in function `0x63a873ec` (`0x63a87436` loads slot `0x6475410c` → `0x646961a0`; `0x63a87426` loads slot `0x6475cd2c` → `0x646963a0`). They sit on a `0x200` stride with the previously-rejected window's `0x646965a0` (loaders `0x63a8b170`/`0x63a8b4e6`) — likely sibling `0x200`-byte buffers/structs.
- **The ONLY remaining safety question:** is `0x63a873ec` reachable during Movie / Full Frame / XAVC S 4K 24p standby, REC, STOP, or MLV2 menu navigation? If it is boot-only or belongs to an unrelated mode (Still/RAW, Playback, USB/Network, unused peripheral), Option A is safe. If it is Movie/Menu-active (READ or WRITE), Option A is unsafe — a live read fetching our trampoline/accumulator as data can fault as badly as a write.
- **Positive precedent (needs confirming, not assuming):** `0x646963a0` is exactly `RouteFYuvProbe` window + `0xa0` — the start of its mid-REC snapshot, which the probe has WRITTEN cleanly on every Movie 4K run since Wave 111. That implies `0x63a873ec` does not harmfully read `0x646963a0` in Movie mode, but confirm via its body/reachability.
- **Window (Option A):** `0x64695f00..0x646962ff`, exactly `0x400`, the Wall-A band (RouteFStage3B1b `..0x6469607f`, VcdPatch2304 `0x64696100..0x6469617f`, RouteFStage3B2 `0x64696200..0x646962ff`), hardware-proven cold+executable across C0251–C0261/Reply 45. `WallB1GateTrace` is MUTUALLY EXCLUSIVE with those three, strictly NON-OVERLAPPING with `RouteFYuvProbe` (`0x64696300..0x646964ff`).
- **Register basis (Track 2, CLEARED):** `r7` = validated handle at `0x63777824` on code-2/4 (early branches `0x63776ecc`/`0x63776eda` bypass all code-0 rewrites); `bl 0x63777820` → logger `0x6396abc0` preserves `r6`/`r7`, leaves `r8` untouched. Only `r5 ∈ {0,2,4}` reaches the hook; no branch target at `0x63777826`.
- **Hook site:** `0x63777824`, stock LE u32 `0xb0044628` (`mov r0,r5`/`add sp,#0x10`); next `0x63777828 = pop {r4-r8,pc}`.
- **`RouteFYuvProbe` bug:** last 6 OFF dumps fail `map_errno=0x09` (EBADF); mid-REC prints 20/29 words. Fix: one `/dev/mem` fd, map each page once + reuse; emit all 29.
- **DO NOT touch the camera, service mode, USB or sudo. Do NOT arm anything. Do NOT edit live `.text`. Offline build against the static image only. Arming is the operator's separate decision.**

## Refined STOP criterion (use exactly this)
> STOP if any GOT/PIC-referenced symbol overlapping `0x64695f00..0x646962ff` is READ or WRITTEN by code reachable during Movie 4K standby/REC/STOP or MLV2 menu navigation. A referenced symbol inside the window is permitted ONLY if disassembly of its loader function(s) confirms the path is unreachable in Movie/Menu operation (or init-only prior to arming), AND the window reads all-zero at arm time.

## Execution Rules
1. **Tracks 1–2 are read-only static gates.** **Step 3 builds, only if both pass.** No camera, no staging, no arming.
2. Use `functions.json` CFG spans, `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, `scripts/recscan.py`.
3. **Spawn 2 parallel read-only sub-agents immediately** for Tracks 1–2. Wait for both; if either triggers the STOP criterion, STOP and report — do not build.
4. Sub-agent budget: <= 32 lines each.

---

## Parallel Read-Only Gates

### Sub-Agent 1 — Characterize `0x63a873ec` and its Movie/Menu reachability
- **Questions:**
  1. Disassemble `0x63a873ec` fully. What subsystem is it (via body, callers, nearby strings/log tags, GOT neighbours)? What is the ACCESS TYPE at `0x646961a0` and `0x646963a0` — read, write, or both — and the byte EXTENT at each (how far past the base does it touch)?
  2. Trace its callers upward. Is `0x63a873ec` reachable during Movie / Full Frame / XAVC S 4K 24p standby, REC, STOP, or MLV2 menu navigation? Or is it boot-only / Still / Playback / USB / an unused peripheral? Give the evidence (caller chain, mode guards, init-vs-runtime dispatch).
  3. Reconcile with precedent: since `RouteFYuvProbe` writes `0x646963a0` cleanly every Movie 4K run, is that consistent with your reachability finding? If `0x63a873ec` appears Movie-active on `0x646963a0`, explain why the probe stayed clean — a contradiction means the analysis is wrong somewhere; flag it.
- **VERDICT line:** `OPTION_A: CLEAR` (0x63a873ec unreachable in Movie/Menu, or init-only) or `OPTION_A: BLOCKED` (reachable read/write) + one-line reason.

### Sub-Agent 2 — Preceding GOT/PIC symbol below `0x64695f00`
- **Questions:**
  1. Find the nearest GOT-referenced AND nearest PIC-referenced `.bss` symbol BELOW `0x64695f00`. For each, give its base, loaders, and maximum accessed byte offset/size. Confirm each ends before `0x64695f00` and does not extend into the window.
  2. Confirm the full `0x400` window (incl. the two `0x80` gaps `0x64696080..0x646960ff`, `0x64696180..0x646961ff`) is all-zero in the image and inside `0x64045400..0x64696c00`.
- **VERDICT line:** `PRECEDING: CLEAR` or `PRECEDING: BLOCKED` + reason.

---

## Step 3 — Build (ONLY if both VERDICTs are CLEAR; build only, do NOT arm)

**If Sub-Agent 1 returns `OPTION_A: BLOCKED`:** do NOT build. Report, and recommend the Option B fallback (constrained scan in `0x64695000..0x64695eff` with preceding-symbol extent audit) for a follow-up brief. Do not attempt to dodge individual offsets within the band.

### 3a. Fix `RouteFYuvProbe.mod`
- One `/dev/mem` fd; map each distinct physical page once and reuse (kill `map_errno=0x09`). Verify all dumps map. Emit all 29 mid-REC words; keep `MIDREC_SOURCE_ADDRESSES[0..28]` unchanged. No `.text` writes. Update `scripts/decode_yuv_probe.py`; selftest.

### 3b. Build `WallB1GateTrace.mod`
- **Window** `0x64695f00..0x646962ff`; overlap gate: MUTUALLY EXCLUSIVE with RouteFStage3B1b/VcdPatch2304/RouteFStage3B2, NON-OVERLAPPING with RouteFYuvProbe.
- **Precheck:** LE u32 at `0x63777824` == `0xb0044628` AND every byte of the `0x400` window reads zero.
- **Arm:** single aligned 32-bit `str` + `dmb sy` writing `B.W 0x63777824 -> trampoline`.
- **Trampoline:** save `{r0-r3,r12,lr}` (do NOT disturb `sp`/`r4-r11` before the replayed `add sp,#0x10`); read `r5,r6,r7,r8,[0x64653a78],[0x641ef4f4],[0x641ef500]`; update accumulator via `ldrex`/`strex`; restore; execute replayed `mov r0,r5` then `add sp,#0x10`; `B.W 0x63777828`.
- **Accumulator:** 5-word histogram (`total_calls,cnt_code0,cnt_code2,cnt_code4,cnt_other`); 8-word tuple `(call_idx,r5,r6,r7,r8,state=[0x64653a78],p0=[0x641ef4f4],p1=[0x641ef500])`; first-4 nonzero-`r5` latch (write-once); first-4 stalled-code-0 latch (write-once when `r5==0 && ([0x64653a78]&0xffff)==0`); last-4 rolling ring.
- **OFF:** read back live 4 bytes at `0x63777824`, log raw; restore `0xb0044628` via aligned 32-bit `str` + `dmb sy`; drain: wait ~50-100 ms, read `total_calls` twice 50 ms apart, log both; **unused-slack dirty check** (scan slack between trampoline end and window end, log first dirty offset/word if nonzero); dump histogram + 3 latch/ring blocks; then zero the window. Log `status=PASS stock_restored`. Own log path `/tmp_bt/wall_b1_gate_trace.log`; add to `scripts/fetch_mod_log.py`.

### 3c. Unicorn verification (mandatory before staging)
- Across `r5 ∈ {0,2,4,99}`: correct bucket/latch fires; `sp`/`r0`/`r4-r11` match the stock epilogue effect; return to `0x63777828`.
- Back-to-back calls: `ldrex`/`strex` integrity, latch saturation (write-once holds after 4), ring wrap, `call_idx` monotonicity.
- OFF restores `0xb0044628` byte-exact.

## Main Agent Consolidation
1. Write `research/deep_analysis/WAVE123C_REPORT.md`; append a **Wave 123c** section to `WALL_B_TRACE.md`.
2. Report both VERDICT lines; if BLOCKED, say so and stop. If built: both `.mod` SHA-256, `MLV2.TAR` digest, bundle-member byte-match, Unicorn results (four `r5` cases + back-to-back), and the `0x63a873ec` subsystem finding.
3. State explicitly that nothing was armed and no camera was touched.
4. Give the two-clip operator sequence: Clip 1 stock + hook; Clip 2 shrink + hook. ON: hook (while `0x641ef4f4`=2), shrink, probe. OFF: probe, shrink, hook.
5. Concise user summary (<= 25 lines).
