> **SUPERSEDED — this handoff has been consumed.** Its completed work is recorded in
> `FINDINGS.md` "Wave 16", and its remaining items were taken up in "Wave 17": the `picxref`
> tail-call blind spot is fixed (S1), P3's mandatory positive control is found and the depth-byte
> negative is now controlled (S5–S7), and P7's downstream targets are identified (S8). The items
> still open are listed under **"Open after Wave 24"** in `FINDINGS.md`, which is the current list —
> read that, not the table below. For the current *brief* (environment, tooling state, pathway),
> read `HANDOFF_ANTIGRAVITY.md`, which was rewritten after Wave 18 and updated after Wave 24.
>
> **If you read nothing else:** `FINDINGS.md` Wave 24 S1 documents a **fifth addressing channel**
> (GOT-indirect slot loads, 33,358 of them) that no tool modelled before `scripts/gotxref.py`.
> Every "no code references X" negative in this file predates it.

# Continuation Handoff — A7III `av-cam.bin` RE, Wave 16 (mid-wave) → Claude

**To:** Claude (or next agent picking this up)  
**From:** Antigravity session (2026-12-02)  
**Repo:** `C:\Users\techb\a7iii-deep-analysis`, branch `deep-analysis`  
**Target image:** `D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin`  
**Verified SHA-256:** `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` (18,449,784 bytes, base `0x635C6000`)

The user asked to pause here, summarize progress, and hand the remaining work back to Claude. **`FINDINGS.md` has NOT been edited yet** — all completed results below are verified and ready to be folded into `## Wave 16` once the remaining items finish.

---

## 1. Status Overview (from `HANDOFF_ANTIGRAVITY.md` §7)

| Task | Status | Notes |
|---|---|---|
| **P1** (`structural_map.py`) | **DONE** — `SELFTEST PASS` (9/9) | Rebuilt `functions.json` (`112,059` functions), `dispatch.json`, `mmio.json`, `structural_metrics.json`, `batches/`. Re-merged `labels/` at gate `0.5`. |
| **P5** (`scripts/litmap.py`) | **DONE** — `SELFTEST PASS` (16/16) | Replaced tautological selftest with 14 hand-verified `(func, site, val)` triples + 2 negative controls; kept `smoke` for `limit=400`. Rebuilt `litmap.json`. |
| **P2** (`picmap.py`, `picxref.py`, maps) | **TOOLING & RUNS DONE** (`SELFTEST PASS`) | Fixed `picmap.py` & `picxref.py`; rebuilt `picmap.json`; ran `picxref` on `0x645ff774` and `0x640e0998`. **Remaining:** write claim-by-claim reconciliation table in `FINDINGS.md`. |
| **P6** (`scripts/ptrslice.py`) | **DONE** — `SELFTEST PASS` (5/5), 3 sinks run | Built targeted backward slicer (`slice`, `audit-offset`, `selftest`). Closed `+0x110` argument-passing audit (found 3rd init site `0x63bea53c`); sliced `0x63689918` `[r1,#0x36]` to all 3 callers. |
| **P7** (`+8` flag consumer) | **MOSTLY DONE** | Verified `0x63be58fc` -> `0x637edfb0` sets `0x6467cb86 = 1`, consumed & cleared by `0x637f34e0` (`LC::SCAN_TIMEOUT`). **Remaining:** check `0x638204c4`/`0x637ecba0(0xa)` downstream & document in `FINDINGS.md`. |
| **P3** (`McAvcYcData+0x36`) | **IN PROGRESS** (major leads found) | Found `sfmc_enc_timing` constructor via `.got` (`0x63651850`), `P` constructor (`0x63650e08` -> `0x63c49aa6` `memset(P+0x78, 0, 0xd0)`), and 26 `picmap` refs to `0x64356e58` (`0x64356e48` is 4-word array before it). **Remaining:** run `picxref` on `0x64356e58`, trace `P+8` writers, run neighboring-field positive control. |
| **P4** (Waves 1–5 re-audit) | **NOT STARTED** | Enumerate waves 1–5 negatives in `FINDINGS.md`, re-test with rebuilt `picmap.json`/`picxref.py` (using thermal strings as positive control). |

---

## 2. Completed Work & Verified Measurements (ready for `FINDINGS.md` Wave 16)

### 2.1 P1 — `structural_map.py` rebuild (`SELFTEST PASS`, 9/9)
- **Image layout finding:** Thumb `.text` ends at **`0x63dce15c`** (`CODE_END`), where `.init_array` begins (`0x63dce15c..`). A separate ARM32 fast/low-level code block exists at `0x64696c00..0x6469bc00`. Old `structural_map.py` scanned the entire 18.4 MB image for `0xB5xx`/`0xE92D` bytes, creating 829 bogus "functions" in `.rodata`/`.data` — including the 6.6 MB canary `0x640453e8` right before the zero-filled `.bss` (`0x64045400..0x64696c00`).
- **Changes in `structural_map.py`:**
  - Bounded Thumb discovery to `0x635C6000..0x63DCE15C`, excluding ARM32 `BLX` targets (`973` entries incl. `0x635c6000`).
  - Unioned `push {...,lr}` prologues (`58,382`), stored Thumb pointers `(w & 1)` in `.rodata`/`.data` (`41,430`), iterative CFG-decoded `BL` / tail-call `B.W` targets across 6 rounds (`59,150` `BL` targets), dropped `450` push-only false anchors sitting inside literal pools / jump tables (e.g. `0x63be4c64` inside `0x63be4c10`'s pool, which otherwise would have shadowed `0x63be4c70`), walked backward from `push` (`116` pre-push prologues), collapsed `11,483` fallthrough prologue clusters, and seeded `10` remaining uncovered getter shapes (`0x63704328`, `0x63743040`, `0x63762460`, `0x63767a40`, `0x63801b38`, `0x638c37f0`, `0x63960018`, `0x63960030`, `0x6396003c`, `0x63960048`).
  - Replaced linear sweep with intra-function CFG traversal (`trace_cfg_lite`: follows `b`, `b.w`, conditional `b<cc>`, `cbz`/`cbnz`, `tbb`/`tbh`; stops paths at unconditional returns without truncating on early returns; skips literal pools and jump-table bytes).
  - Added `pic_add_pc` (`ldr` + `add pc`) resolution with register-write invalidation alongside `ldr_literal` and `movw_movt`.
  - Added `selftest` subcommand implementing all P1 controls.
- **Before vs. After (`structural_metrics.json` & `selftest`):**
  - Functions: `59,615` → **`112,059`** (`min=2`, `med=18`, `p99=868`, `max=20,712`; `>8192`: `15`, down from `70`; `0x640453e8` absent).
  - Reachable from tables: `13,315` (`22.42%`) → **`74,638`** (`66.61%`).
  - Functions with `string_xrefs`: `17` → **`8,444`**.
  - Dispatch classes: `vtable=954`, `command=31`, `unknown=493` (was `524`).
  - Controls: `0x63be589c` present (size `218`), `0x63be58a2` absent; `0x6392651c` calls `0x63be589c`; `0x63be50bc` present (size `336`), `0x63be50be` absent; `0x63be4c70` size `556` (end `0x63be4e9c`, includes full tail); `0x63be5844` & `0x63be5764` present (size `6`); `1,611/1,611` getter shapes covered (`766` standalone + `845` inside switch/branching leaves like `tbh` function `0x63668458`); `0` overlapping `+2/+4/+6` duplicates (all remaining `+2` pairs have `prev_size == 2` stubs like `0x63dc6110..0x63dc6116`); all 9 regression functions sane (`0x63be403c:38`, `0x63be44c8:86`, `0x63be09b4:178`, `0x63be161c:38`, `0x63be15c8:68`, `0x63be92d0:42`, `0x63be9304:78`, `0x63be61c0:42`, `0x6392651c:108`).
  - Re-ran `merge_labels.py` with `MERGE_GATE=0.5`: `1,190` named, `453` candidate, `24` va-miss (old shifted anchors).

### 2.2 P5 — `scripts/litmap.py` (`SELFTEST PASS`, 16/16)
- Replaced the tautological `limit=400` / self-comparing selftest with `KNOWN_LOADS`: 14 hand-verified `(func_va, site_va, literal_value)` triples recomputed from bytes, plus negative controls (`add@0x63be4040` not reported as a load; `0xDEADBEEF` absent). Old 400-function fast check moved to `litmap.py smoke` (`SMOKE PASS`, 2,041 sampled loads).
- Raised default cap to `0x10000` and rebuilt `litmap.json`: **`163,693` literal loads, `125,396` distinct values, `156,077` distinct pool slots** (was `129,257` / `102,215`).

### 2.3 P2 — `scripts/picmap.py` & `scripts/picxref.py` (`SELFTEST PASS`)
- **`picmap.py` fixes:**
  - Invalidates `pend[reg]` on `regs_access()[1]` writes and across `bl`/`bx`/`blx` (`CALLER_SAVED`).
  - Uses `trace_cfg_lite` spans and `CAP=0x10000` so inline pools / `tbb` tables do not truncate functions.
  - Overlap-aware `+2/+4/+6` dedupe (`size > d`).
  - `known` now checks 4 hand-verified sites (`0x63be4040 -> 0x645ff774`, `0x63be3f76 -> 0x645ff774`, `0x63be3f7e -> 0x647538b4`, `0x63be3f98 -> 0x63f8d281`); `1,882` printable C strings in first 3,000 functions.
  - Rebuilt `picmap.json`: **`111,335` resolutions, `36,034` distinct targets** (was `86,214` / `31,571`).
- **`picxref.py` fixes:**
  - Fixed `funcs_index()` to collapse only **overlapping** `+2/+4/+6` entries (`byva[va - d]["size"] > d`) — blind `va - d in byva` would drop genuine functions sitting immediately after 2/4/6-byte stubs (`1,347` 2-byte stubs, `25,124` 4-byte stubs, `4,830` 6-byte functions). Updated Gate 7 accordingly.
  - Updated `analyse()` to walk `trace_cfg_lite` code spans and raised default `CAP = 0x10000`. **Important discovery:** linear `md.disasm` in `picxref.py` previously stopped at `0x63952e18` inside `0x639526ac` (`cfg_size = 10,066`), throwing away **8,166 bytes** (`0x63952e18..0x63954dfe`) even with `--cap 0x10000`!
  - `picxref.py selftest`: **10/10 PASS**.
- **Re-run measurements (`--cap 0x10000`):**
  - `0x645ff774`: **`673` instances, `1,449` accesses** (was `645` / `1,392`). Now includes `0x63be4c70` tail writes `+0x20..+0x44` and read `+0x48` (`0x63be4e5c`), and `0x63be477c` (`+0xec/+0xf0/+0xf4`). `+0x110` still has only `0x63be403c` write (`0x63be4046`) and `0x63be61c0` read (`0x63be61ce`, via getter). `+0x67c/+0x680/+0x682/+0x684` unchanged. `+0x48` now has `3` reads (`0x63be4c70`, `0x63be50bc`) and `1` write (`0x63be50bc`).
  - `0x640e0998`: **`254` instances, `756` accesses** (was `119` / `421` — CFG-span decode exposed reads in `0x639526ac` past `0x63952e18`, e.g. `+0xf8`, `+0x114..+0x120`, `+0x2b0`, `+0x658`, `+0x7dc`, `+0x7e4`), still **0** accesses at `+0x110`, `+0x67c`, `+0x680`, `+0x682`, `+0x684`.

### 2.4 P6 — `scripts/ptrslice.py` (`SELFTEST PASS`, 5/5)
- Implemented `SliceContext` with CFG instruction-level predecessor graph, canonical register aliases (`sb`=`r9`, `sl`=`r10`, `fp`=`r11`, `ip`=`r12`), stack-slot spill tracking, `PIC`/`MOVW+MOVT`/getter resolution, `BL`/`B.W` caller expansion, `vtable_entry` tagging, and explicit `depth_exceeded` reporting.
- `selftest` passes 5/5 gates (getter `0x63be5844 -> 0x63be61ce`, arg pass `0x63952c52 -> 0x63be5770` `r0=0x640e0998`, writer `0x63be4046`, `depth_exceeded` at `--depth 1` on `0x63689918 r1`, and `0x63689918` upstream trace at `--depth 6`).
- **Priority sinks run:**
  1. `audit-offset 0x645ff774 0x110 --depth 4`: scanned `439` non-PC/SP `[rB, +0x110]` sites across all `112,059` functions → **3 matches**:
     - `0x63be403c` at `0x63be4046` (`str.w`, `pic`)
     - `0x63be61c0` at `0x63be61ce` (`ldr.w`, `getter`)
     - **New:** `0x63bea53c` at `0x63bea5c6` (`str.w r5, [r0, #0x110]` where `r5=0`), reached via `0x63be5728` (`r0 = 0x645ff774; b.w 0x63bea53c`), called by `0x63926590` (init/reset of `0x645ff774`).
  2. `audit-offset 0x640e0998 0x110 --depth 4`: **0 matches**.
     - Both audits hit 1 `depth_exceeded` path (`0x63994000` at `0x639942a0` `ldrh.w`, via `0x63d4cb58` `r1`). Re-ran `ptrslice.py slice 0x63994000 0x639942a0 r1 --depth 10`: resolved to `[r1 + 0x79c] -> [+0x104]` (`0x6399428c`), NOT `0x645ff774`/`0x640e0998`.
  3. `slice 0x636898d0 0x63689918 r1 --offset 0x36 --depth 8`: traced all 3 paths to stack buffers:
     - `0x63c641da` (`0x63c641fa: add r3, sp, #0xc`) → `0x63c4724c` → `0x6368b7f4` → `0x636898d0`
     - `0x636b17ac` (`0x636b18fa: add r4, sp, #0x20` + `0x636b1906: adds r3, r4, #4` = `sp+0x24`) → `0x636af830` → `0x63c47074` → `0x6368bda8` → `0x636898d0`
     - `0x636b199c` (`0x636b1c4a: add r3, sp, #0x24`) → `0x636af830` → `0x63c47074` → `0x6368bda8` → `0x636898d0`
     - **Refutation of Wave 2.5 (`FINDINGS.md` line 241):** Wave 2.5 claimed `0x636b17ac` passes `this+4` (`adds r3, r4, #4`). In fact `0x636b18fa` overwrites `r4 = sp + 0x20` right before `0x636b1906: adds r3, r4, #4`, so `0x636b17ac` passes `sp + 0x24` too.

---

## 3. Active Leads & Exact Next Steps for Claude

### 3.1 Finish P3 (`McAvcYcData+0x36`, highest priority)
What was just uncovered via `.got` + `litmap`:
1. **`sfmc_enc_timing` constructor found:** `0x6475aedc` holds `0x646a8640` (vtable `-8`), which sits at **`GOT + 0x7628`** (`0x647538b4 + 0x7628`). Searching `litmap.json` for `0x7628` hit `0x636515a2` (inside `0x636515a0`, destructor/base) and **`0x6365186a`** (inside **`0x63651850`**, the `sfmc_enc_timing` constructor!).
2. **`this+0x10` (`P`) producer traced:**
   - `0x63651850` loads stack arg0 `[sp, #0x28]` into `sb` and stores it at `[r4, #0x10]` (`0x63651878: str.w sb, [r4, #0x10]`), while setting `vptr = 0x646a8648`.
   - Sole caller of `0x63651850` is **`0x636519ec`** (called by `0x63651b58` ← `0x63651ca0` ← `0x63c22992`), which sets `P = r4 + 0xa78` (`sb`) and constructs `P` via **`0x63650e08(P, ...)`** (vtable `0x646a6278` `sfmc_enc::sfmc_enc_timing_if` via `GOT + 0xc00`).
   - `0x63650e08` calls **`0x63c49aa6(P + 8, ...)`**, which runs **`memset((P+8) + 0x70, 0, 0xd0)`** (`P + 0x78 .. P + 0x148`) at `0x63c49b1a..0x63c49b42` — initializing the exact `0xd0`-byte buffer copied by `0x63c48e60` (`+8 -> 0x63c48faa`) to `0x63c641da`!
3. **`0x64356e44/48/58` layout:** Rebuilt `picmap.json` found **26** refs to `0x64356e58` (vs. Wave 2's 4), plus refs to `0x64356e40` (2), `0x64356e44` (4), `0x64356e48` (9). Disassembly at `0x639563c8..0x639563dc` (`add r6, pc -> 0x64356e48; subs r6, #4 -> 0x64356e44; ldr r3, [r6, #4]!`) shows `0x64356e48..0x64356e58` is a 4-word array immediately preceding the `0x64356e58` `McAvcYcData` array (`0x64356e44` is simply `base - 4` for pre-indexed loop iteration).
4. **What remains on P3:**
   - Run `..\..\.venv\Scripts\python.exe -I scripts\picxref.py base 0x64356e58` (started in `task-309` and canceled on user stop; inspect all 26 refs, especially writes vs. reads).
   - Inspect `0x636898d0` completely to list neighboring fields around `+0x36` (e.g. `+0x2f`, `+0x34`, `+0x38`).
   - Trace methods on `P` / `P+8` (`0x646a6278` vtable, `0x63690500`, `0x63c48d96` called at `0x636b1c02`, `0x63c49aa6`'s sibling functions in `0x63c48000..0x63c4a000`) to **find a concrete writer of a neighboring field** (`+0x2f`, `+0x34`, `+0x38`, i.e., `P+0xab`, `P+0xb0`, `P+0xb4`, or `(P+8)+0x70..+0x140`) — this is the **mandatory P3 Positive Control** before stating any negative on `+0x36` (`P+0xb2`). Also check `0x636b17ac` / `0x636b199c` (`sp+0x24` callers `0x63c5d136` / `0x63c5d2a2` / `0x63c5d160`) to see whether `[sp+0x5a]` is ever written or uninitialized.

### 3.2 Finish P7 (`+8` flag consumer)
Verified so far:
- `0x63be589c` at `0x63be58fc`: `ldrb r3, [r5, #8]; cmp r3, #0; bne #0x63be5970; bl #0x637edfb0`. When `flag == 0`, calls `0x637edfb0`; when `flag != 0`, branches to `0x63be5970` (`movs r0, #1; pop.w {r4..r8, pc}`), skipping `0x637edfb0`. (Note: `0x63be58f4: bl #0x63be5734` runs unconditionally before `+8` is checked.)
- `0x637edfb0` sets global byte **`0x6467cb86 = 1`** (`bx lr`). Sole callers: `0x63be5902` (`0x63be589c`) and `0x63d3f4ca` (`0x63d3f4c8`, which sets `r0=1, r1=1, r2=0` and tail-calls `0x63d3f10e`).
- `0x6467cb86` has only two other `picmap` refs: `0x637ecce2` (`0x637ecce0`, `ldrb r0, [r3]`) and `0x637ecd08` (`0x637ecd04`, `strb 0, [r3]`). Both are called ONLY by **`0x637f34e0`** (`LC::SCAN_TIMEOUT`, callers `0x637f44ac`, `0x637f44fc`).
- In `0x637f34e0`: at `0x637f3dc2` it calls `0x637ecce0`; if `0x6467cb86 != 0`, it branches to `0x637f3c36`, checks `fp == 0`, calls **`0x638204c4`** (sets another global byte = 1) and **`0x637ecba0(0xa)`** (stores reason `0xa`), and at `0x637f3cc2` clears `0x6467cb86 = 0` via `0x637ecd04`.
- In `av_command_names.json`: `flag=0` (`276`) includes `SET_MOVIE_FORMAT`, all `45` `PID_*`, `ZOOM_*`, `FOCUS_*`, `SET_AF_*`, `SET_STROBE_*`, etc.; `flag=1` (`46`) are passive/config settings (`SET_HSMOVIE_REC_TIME`, `SET_WB_*`, `SET_DRIVE_MODE`, `SET_TC_*`, `SET_COLOR_MODE`, `SET_NR_LEVEL`, `SET_CONTRAST`/`SATURATION`/`SHARPNESS`/`BRIGHTNESS`, `SET_ZM_DRIVE`, `SET_STEPFOCUS`, etc.).
- **Remaining:** Briefly inspect `0x638204c4` / `0x637ecba0` targets (fix quotes via a `.py` file, not `-c`) to name what `0x6467cb86` triggers in `LC::SCAN_TIMEOUT`, and record P7 in `FINDINGS.md`.

### 3.3 Complete P2 & P4 & `FINDINGS.md` Wave 16
- **P2 remaining:** Add forward argument-passing check on `0x645ff774`-forming functions (optional extra closure on Verdict B), check `picmap.py strings-for-commands` / `av_names.py` for any delta in `AV_COMMAND_NAMES.md`, and write the Wave 10/11/12/14/15 claim-by-claim reconciliation table in `FINDINGS.md`.
- **P4 (not started):** Enumerate every negative claim in `FINDINGS.md` waves 1–5 (`string_xrefs`, `dispatch.json` referrers, `mmio.json`, wave-2/3 empty batches `liro`/`boot_rtos`/`usb_storage`, wave-1 524 unclassified tables), validate sweep on thermal strings (`0x63f950db` etc.), and tabulate survives / refuted / unvalidated.
- **Wave 16 write-up:** Append `## Wave 16 — …` to `FINDINGS.md` and mark in-place retractions at Wave 2.5 T3 (`0x636b17ac` `sp+0x24` vs `this+4`) and Wave 11/12/14 `litmap.py selftest` notes (P5).

---

## 4. Environment & Quick Reproduction

```powershell
Set-Location C:\Users\techb\a7iii-deep-analysis\research\deep_analysis
$env:FW = "D:\a7iii\fw_unpacked\firmware.tar_unpacked\0700_part_image\dev\nflasha3_unpacked\av-cam.bin"
..\..\.venv\Scripts\python.exe -I structural_map.py selftest
..\..\.venv\Scripts\python.exe -I scripts\litmap.py selftest
..\..\.venv\Scripts\python.exe -I scripts\picmap.py selftest
..\..\.venv\Scripts\python.exe -I scripts\picxref.py selftest
..\..\.venv\Scripts\python.exe -I scripts\ptrslice.py selftest
```

Scratch outputs from this session (outside repo) live in:
`C:\Users\techb\.gemini\antigravity\brain\b73cf907-f23b-4a5e-9f9f-8cb91ba99aa3\scratch\`
(`picxref_645ff774_cfg.txt`, `picxref_640e0998_cfg.txt`, `slice_63689918.txt`, `audit_110_645ff774.txt`, `audit_110_640e0998.txt`).
