# Independent Audit Response — A7III `av-cam.bin` (Waves 1–14)

**Target:** Sony A7III (ILCE-7M3) firmware 4.04 `av-cam.bin`  
**Verified SHA-256:** `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` (matches ground rules; code base `0x635C6000`).  
**Scope:** Adversarial verification of `AUDIT_REQUEST.md` (§4, §5.1–§5.11, §6.1–§6.5, §7) and `FINDINGS.md` against raw image bytes, Capstone Thumb-2 disassembly, and source inspection of the scanning scripts. No firmware bytes or generated maps were modified or committed.

---

## 1. Highest-Consequence Findings (Refutations & Settled Open Questions)

### 1.1 §5.2 Asymmetry Argument & Wave 14 `+0x50` Retraction — **REFUTED**
- **Claim:** Wave 14 (`FINDINGS.md` lines 1365–1386) asserts that `picxref.py`'s stale-fact bug could *only add* false accesses and never hide real ones, so all "no reader" negatives survive its fix — and specifically withdraws Wave 12's `+0x50` read in `0x63be50bc` (`0x411d SET_STREAMING_FORMAT`), stating *"`+0x50` has no recorded access at all — the former `0x63be50dc` read was also an artifact."*
- **Refutation:** `picxref.py` lines 78–80 invalidate every register written by an instruction (`holds.pop(w, None)`) **before** line 108 checks `if b in holds:` to record the memory access. Consequently, **`picxref.py` silently drops every `ldr rD, [rD, #imm]` read where the destination register is the same as the base register.**
- **Bytes & disassembly proving `+0x50` (and `+0x34`) ARE read in `0x63be50bc`:**
  - At `0x63be50bc`: `ldr r3, [pc, #0x14c]` (`0xa1a6b0`) / `push {r4,r5,r6,r7,lr}` / `0x63be50c0: add r3, pc` -> `r3 = 0x645ff774`.
    - `0x63be50c6: ldr r2, [r3, #0x48]` (recorded)
    - `0x63be50d4: ldr r2, [r3, #0x4c]` (recorded)
    - `0x63be50dc: ldr r3, [r3, #0x50]` (**DROPPED** — `r3` is both base and dest; also shadowed when `+2` duplicate `0x63be50be` is scanned first)
  - `0x63be5124: ldr r3, [pc, #0xf4]` (`0xa1a648`) / `0x63be5128: add r3, pc` -> `r3 = 0x645ff774`.
    - `0x63be512a: ldr r3, [r3, #0x34]` (**DROPPED** — `r3` is both base and dest)
  - `0x63be513c: ldr r2, [pc, #0xe0]` (`0xa1a632`) / `0x63be513e: add r2, pc` -> `r2 = 0x645ff774`.
    - `0x63be5140: ldr r5, [r2, #0x48]` (recorded)
    - `0x63be5146: ldr r5, [r2, #0x4c]` (recorded)
    - `0x63be514c: ldr r2, [r2, #0x50]` (**DROPPED** — `r2` is both base and dest)
- **Downstream impact in `FINDINGS.md`:**
  - The asymmetry defense for `picxref`-based negative claims is invalid.
  - Wave 14's specific claim that `+0x50` has no recorded access at all (lines 1375–1376) is false. (Note: the broader Wave 14 point that `+0x48/+0x4c/+0x50` still have no proven *outside* reader on `0x645ff774` survives for now because `0x63be243a` really was a stale-fact artifact from `ldr r2, [r0, #0x2c]` at `0x63be2430`, and `0x63bde16c` reads `[r0, #0x4c]` from its incoming `r0` argument before calling `0x63be5844`.)

### 1.2 §5.6 / §6.3 Gate-Bypass Question & `0x63be5850` Role — **REFUTED / SETTLED**
- **Claim:** `0x63be5850` is "the dispatcher" (Wave 9), and it is unresolved whether external requests can reach the gated commands (`0x411b`, `0x411d`, `0x411e`, `0x4121`, `0x4122`) via `0x63be5850` and bypass the 5-byte enable table at `0x63f932b6` (Wave 11/12).
- **Findings:**
  1. **`0x63be5850` is NOT the primary external dispatcher — it is an internal bulk-replay helper for command `0x4074`:**
     - A raw-image scan of every Thumb-2 `BL`/`BLX`/`B.W` encoding across the entire 18,449,784-byte image finds **163** direct calls to `0x63be5850`, **all 163 inside `0x63dc578c`**, `0` stored Thumb pointers (`0x63be5851`), and `0` `picmap` references.
     - `0x63dc578c` has **1** raw caller (`0x63be41ba` inside `0x63be41b8`), `0` stored pointers, and `0` `picmap` references.
     - `0x63be41b8` (`0x63be41b9` stored at `0x6473a314`) is **command `0x4074`** in `av_command_table` (`flag=0`, checker `0x63dc6117`).
     - Inspection of all 163 calls inside `0x63dc578c` (162 `movw r0, #imm` + 1 `mov.w r0, #0x4100` at `0x63dc5e5a`) confirms `0x63dc578c` dispatches a fixed list of hardcoded IDs from an internal struct (`r4`), and **none** of the 5 gated IDs (`0x411b`, `0x411d`, `0x411e`, `0x4121`, `0x4122`) appears among the 163 calls.
  2. **`0x63be58a2` is mis-anchored; the real external packet dispatcher starts at `0x63be589c`:**
     - Disassembly before `0x63be58a2` shows the true prologue begins 6 bytes earlier:
       - `0x63be589c: ldr r3, [pc, #0xd8]` (`0xb6e010`)
       - `0x63be589e: ldr r2, [pc, #0xdc]` (`0x454`)
       - `0x63be58a0: add r3, pc`
       - `0x63be58a2: push.w {r4, r5, r6, r7, r8, lr}`
     - Because `structural_map.py` only anchored at `push {..., lr}`, `functions.json` recorded `0x63be58a2`, causing Wave 12 to find 0 callers.
     - Raw-image branch scanning finds **`0x6392651c` calling `0x63be589c` at `0x63926562`**. `0x6392651c` is the RTOS message-queue task loop (`bl #0x635e3858` on queue `0x30001`): it switches on `msg[0]` (`ldrb r3, [r4]`): type `2` -> `0x63928dbc`, type `5` -> `0x63be589c`, type `0` -> `0x63926334`.
     - Thus **external packet requests (`msg[0] == 5`) enter through `0x63be589c` and ARE gated by `0x63f932b6` (`0x63be58ca`)**, and cannot bypass the gate via `0x63be5850`.
  3. **Additional observation on both dispatchers:** Neither `0x63be5850` (`0x63be5872` -> `0x63be5874`) nor `0x63be589c` (`0x63be58ec` -> `0x63be58ee`) branches on the checker's return value before invoking the handler. Also, `0x63be589c` at `0x63be58fc` reads `ldrb r3, [r5, #8]` (the static `+8` flag that Waves 6/7/11 could not find a consumer for): when `0`, it calls `0x637edfb0` before returning `1`; when nonzero, it skips `0x637edfb0`.

### 1.3 §6.4 Waves 1–5 PIC-Blind Negatives — **REFUTED (Wave 4 H2 Thermal & `clipDurationPtm64`)**
Wave 1's `structural_map.py` (lines 257–333) only indexed raw literal-pool values (`ldr rD,[pc,#imm]`) and `MOVW/MOVT` pairs, completely missing `ldr + add pc`. Every negative in Waves 1–5 resting on `functions.json`'s `string_xrefs`, `dispatch.json` referrers, or `mmio.json` is unreliable. Re-checking with `picmap.json`:
- **Wave 4 H2 (Thermal shutdown/caution) — REFUTED:**
  - `FINDINGS.md` lines 478–484 claimed zero code references to thermal strings and no identifiable threshold compares or warning/stop branches.
  - `picmap` resolves them directly:
    - `0x63f950db` (`Env:THERMAL_SHUTDOWN:(%d - %d) > %d`) -> **`0x63bed5a2`** (preceded by `0x63bed58e: subs r5, r5, r4`, `0x63bed592: ldrsh.w r3, [r3]`, `0x63bed596: cmp r5, r3`, `0x63bed598: ble`)
    - `0x63f950ff` (`Env:THERMAL_CAUTION:(%d - %d) > %d`) -> **`0x63bed5d2`** (preceded by `0x63bed5b4: ldrsh.w r6, [r3]`, `0x63bed5b8: cmp r5, r6`, `0x63bed5ba: ble`, `0x63bed5be: bl #0x63bed3dc`)
    - `0x63f951dc` (`Abs:THERMAL_SHUTDOWN: %d > %d`) -> **`0x63bedac0`** (`0x63bedab4: ldrsh.w r1, [r3]`, `0x63bedab8: cmp r1, r2`)
    - `0x63f951fa` (`Abs:THERMAL_CAUTION:%d > %d`) -> **`0x63bedae6`** (`0x63bedad0: ldrsh.w r7, [r3]`, `0x63bedad4: cmp r7, r5`, `0x63bedada: bl #0x63bed3dc`)
    - `0x63f95216` (`send THERMAL_CAUTION on/off`) -> **`0x63bedb50`** (followed by `0x63bedb5c: bl #0x63bed8e0(0x1d)` and `0x63bedb66: bl #0x63bed7fc(1)`)
    - `0x63f95298` (near `send THERMAL_SHUTDOWN`) -> **`0x63bedd8a`**
- **Wave 4/5 `clipDurationPtm64_*` — REFUTED as unowned:**
  - `FINDINGS.md` line 621 claimed `clipDurationPtm64_*` had no mapped owners. `picmap` resolves `0x63eb4ac6` (`clipDurationPtm64_low`) to **`0x6366fc2e`** and `0x63eb4af7` (`clipDurationPtm64_high`) to **`0x6366fc62`**.
- **Wave 1 structural inventory:** Only 17 functions got `string_xrefs`, 524 pointer tables remained unclassified, and Wave 2/3 batches (`liro`, `boot_rtos`, `usb_storage`) came back empty or tiny because of this same PIC blindness.

---

## 2. Claim-by-Claim Audit (§5 & §6)

### 2.1 §5.1 All `picxref`-derived access maps (`0x645ff774`) — **PARTIALLY REFUTED (Incomplete / Mis-typed)**
- **Confirmed:** Running `picxref.py base 0x645ff774` reproduces 415 forming instances across 316 functions and 912 accesses. Hand-disassembling 10 randomly sampled accesses (`0x63be3a56`, `0x63bdfc80`, `0x63bdf5e8`, `0x63be4440`, `0x63be0a02`, `0x63be06f2`, `0x63be0482`, `0x63bdfe44`, `0x63be43e2`, `0x63bdfbe0`) confirmed all 10 genuinely dereference `0x645ff774`, and a CFG forward-dataflow check across all 316 functions found **0** CFG-unreachable/wrong-path false positives among the 912 reported accesses (the 8 accesses initially flagged by a simple CFG check in `0x63be477e` and `0x63be4c70` are reachable via a `tbb` table and a truncated tail respectively).
- **Refuted (completeness & widths):**
  1. **17+ missed accesses inside `0x645ff774`-forming functions:**
     - **14 single-register `ldr rD, [rD, #imm]` reads** dropped because `holds.pop(w)` executes before access recording: `0x63be0fec` (`0x63be107c` `+0x840`), `0x63be2680` (`0x63be290c` `+0x1cc`), `0x63be3282` (`0x63be32cc` `+0x56d`), `0x63be3e54` (`0x63be3f0c` `+0x840`), `0x63be41b8` (`0x63be4218` `+0x6cc`), `0x63be4400` (`0x63be4444` `+0x5c`), `0x63be4570` (`0x63be45a8` `+0x140`), `0x63be4938` (`0x63be4958` `+0x544`), `0x63be4afc` (`0x63be4b46` `+0x30`), `0x63be4c70` (`0x63be4cae` `+0x30`, `0x63be4cfa` `+0x3c`, `0x63be4dcc` `+0x24`), `0x63be50bc` (`0x63be50dc` `+0x50`, `0x63be512a` `+0x34`, `0x63be514c` `+0x50`).
     - **3 `ldm` reads** in `0x63be44c8`: `0x63be450a: add.w r1, r4, #0x228` followed by `0x63be4514: ldm r1, {r1, r2, r3}` (`+0x228`, `+0x22c`, `+0x230`).
  2. **9 missed `str` writes in the truncated tail of `0x63be4c70` (`SET_MOVIE_FORMAT`):** `functions.json` ended `0x63be4c70` at the early `pop {r4-r7, pc}` at `0x63be4e56`, cutting off `0x63be4e58..0x63be4e9c` which writes `0x645ff774` offsets `+0x20`, `+0x24`, `+0x2c`, `+0x30`, `+0x34`, `+0x38`, `+0x3c`, `+0x40`, `+0x44` (`0x63be4e68..0x63be4e8a`).
  3. **Missed `memcpy` read/write and two undocumented getters:**
     - `0x63be5770` (`0x63be578c: blx #0x63ad2a58`, called by `0x63952c52` in `0x639526ac`) copies `0x9dc` bytes from `0x645ff774` to caller buffer `r0` (`picxref` reports `accesses: []`).
     - `0x63bdf6b0` (`0x63bdf6ca: blx #0x63ad2a58`) `memcpy`s `0x41` bytes to `0x645ff774 + 0x918`.
     - **Two getters** return `0x645ff774` in `r0`: **`0x63be5844`** (**268** raw callers: 207 checkers + 61 non-checkers) and **`0x63be5764`** (**7** raw callers).
  4. **Wrong access width:** `0x63be09b4` (`0x63be0a02: ldrsb.w r1, [r3, #0x2eb]`) is recorded as `width=4` instead of `1` (and 18 `ldrsb` sites exist in `0x645ff774`-forming functions).

### 2.2 §5.2 & §6.1 "No Reader" Negatives (`+0x110`, `+0x67c`, `+0x680`, `+0x682`) — **Asymmetry REFUTED; Outside-Reader Negative HOLDS (with caveats)**
- Independent verification of `+0x110`:
  - All `picmap` resolutions inside `[0x645ff774, 0x645ff774 + 0x1000)` hit only `+0x0` (415), `+0x9e0` (`0x64600154`, 4), `+0x9ec` (`0x64600160`, 2), `+0xa84` (`0x646001f8`, 3), and `+0xb1c` (`0x64600290`, 2) — none targets `+0x110` (`0x645ff884`).
  - Scanning all 59,615 mapped functions for `ldr* [reg, #0x110]` gives 840 hits; in the `0x63bd*..0x63dc*` region, 9 are non-`pc`/`sp`. Inspecting all 9 (`0x63bda644`, `0x63bda668`, `0x63be61ce`, `0x63bfbdc4`, `0x63bffbfa`, `0x63dc1a4c`, `0x63dc6c86`, `0x63dc6d10`, `0x63dca510`) plus all 268 callers of `0x63be5844`, all 7 callers of `0x63be5764`, and `0x639526ac` (11,206 bytes, full extent decoded beyond the 8,192 cap) shows:
    - `0x63be61c0` (`0x4002` checker `CheckSetHSmovieRecTime`) **does** read `0x645ff774 + 0x110` at `0x63be61ce` (`ldr.w r2, [r0, #0x110]`, via `bl 0x63be5844`).
    - Similarly, `0x63be92d0` (`0x4121` checker) reads `+0x67c` and `0x63be9304` (`0x4122` checker) reads `+0x680`/`+0x682` via `0x63be5844`.
    - `0x63dc1486` (`0x63dc1a4c: ldrb.w r3, [r5, #0x110]`) reads from `0x63c06570` (`0x64609080 + 0x86c*idx`), not `0x645ff774`.
  - **Result:** No *non-checker* direct or getter-based consumer of `+0x110` was found, so Verdict B's "NOT CONNECTED" holds on current evidence, **subject to** the `0x63be5770` `0x9dc`-byte struct copy (`0x63952c52`) and unanchored functions/indirect pointers.

### 2.3 §6.2 Single-Struct Check (`0x645ff774`) — **CONFIRMED**
- Across all 318 unique command handlers, `0x645ff774` has 372 PIC formations. The second-most-frequent target (`0x647538b4`, 288 hits) is the `.got` base (used with offset `0x49f8` to check debug-log flag `+0x32` before calling `0x6396abc0`). Remaining targets are format strings (`0x63f8xxxx`).

### 2.4 §5.3 Delegated Agent Claims — **CONFIRMED**
- **`0x6396a2dc`:** Confirmed (`push {r0-r6,lr}`, `uxtb r5,r0`, loads halfword at `[*(GOT+0x88) + 6]`, tests bit `r5`, packs 12-byte record on stack, calls `0x635e38c8`, `0x63969488`, `0x6396a2ac`, etc.).
- **`0x411d SET_STREAMING_FORMAT` (`0x63be50bc`):** Confirmed (reads `[4..10]`, calls `0x6396a2dc` with `r0=4`, `r1=0x2049`, `r3=[4]|[5]<<8|[6]<<16|[7]<<24`, `r2=[8]<<16|[9]<<8|[10]`).
- **`0x4121` (`0x63be161c`) & `0x4122` (`0x63be15c8`):** Confirmed (`0x4121` stores `[8]` to `+0x67c`; `0x4122` stores `[8..9]` to `+0x680`, `[0xa..0xb]` to `+0x682`, increments byte `+0x684`).
- **`0x63be5850` call count from `0x63dc578c`:** Confirmed (163 `bl 0x63be5850` sites).
- **Command table unique counts:** Confirmed (322 rows: 318 unique handlers, 215 unique checkers).

### 2.5 §5.4 Flash/RAM Region Census — **CONFIRMED overall; REFUTED for `flash_VA_range` completeness**
- `litmap` (129,257 loads): `0x200000..0x1200000` = 91,767; `<0x10000` = 25,737; `other` = 7,258; `0xF0000000+` = 3,739; `0x40000000..0x63000000` = 503; `flash_VA_range` = 253.
- Function-anchored `MOVW/MOVT` pairs (355 total, 187 distinct): **`flash_VA_range` = 315**, `other` = 25, `<0x10000` = 11, `0x200000..0x1200000` = 2, `0x40000000..0x63000000` = 1, `0xF0000000+` = 1. (Raw unanchored `MOVT` scan: 1,612 hits, 613 in `0x635c..0x6475`).
- Overall low-DRAM/MMIO proportions are unchanged (`<0.3%` shift), **but** `MOVW/MOVT` accounts for **more** `flash_VA_range` constructions (315) than `litmap` (253), refuting the prose claim that absolute data addresses are never materialized.

### 2.6 §5.5, §5.7–§5.11 — Summary Verdicts
- **§5.5 (`0x63be5850` is "the dispatcher"):** **REFUTED** (see §1.2 above; `0x63be589c` is the packet dispatcher, `0x63be5850` is command `0x4074`'s internal bulk helper).
- **§5.6 (Attribute table `0x63f932b6`):** **CONFIRMED** (`354 × 5` records `{u16 id, u16 0, u8 enable}`, IDs `0x4000..0x4161`, 0 bad IDs, 0 nonzero bytes 2–3, 5 zero-enable IDs `0x411b`, `0x411d`, `0x411e`, `0x4121`, `0x4122`; sole reader `0x63be589c` at `0x63be58ca`).
- **§5.7 (Empty stubs `0x411b`, `0x411e`):** **CONFIRMED** (`0x63dc5ff8` `movs r0,#1; bx lr` shared by `0x4040`, `0x409d`, `0x40c3`, `0x411b`, `0x411e`; `0x63dc6116` `bx lr` shared by 108 IDs).
- **§5.8–§5.11 (Table structure, `0x63bdf97c` linear scan, `AV_COMMAND_NAMES.md`, `+0x9` runtime state):** **CONFIRMED** (checked raw bytes for `0x63bdf97c`, `0x63be4adc`, and 10 entries in `av_command_names.json`).

### 2.7 §6.5 10-bit `McAvcYcData+0x36` (Wave 2/2.5) — **UNRESOLVED (Built on PIC-Blind Maps)**
- Wave 2.5's conclusion that no constructor/allocator was found for `sfmc_enc_timing` vtable `0x646a8648` or `this+0x10` relied on Wave 1's PIC-blind `functions.json`/`dispatch.json`.
- `picmap` has no hit for `0x646a8648` itself, **but** a stored word `0x646a8640` (vtable `-8`) exists at `0x6475aedc`, and `picmap` finds 5 refs to `0x64356e48` and 1 to `0x64356e44` inside `0x639563c0` (`16` and `20` bytes below `0x64356e58`). The 10-bit producer/alias question remains open.

---

## 3. Tooling Defects Audit (§4)

| Tool | Selftest Result | Defects Found |
|---|---|---|
| `structural_map.py` (`functions.json`) | — | 1) Anchors only on `push {...,lr}`, missing leaf functions and mis-anchoring pre-`push` prologues (e.g., `0x63be58a2` vs `0x63be589c`, `0x63be50be` vs `0x63be50bc`). 2) Stops `size` at the **first** `bx lr`/`pop {pc}` (lines 335–337), cutting off reachable post-return code (e.g., `0x63be4e58..0x63be4e9c` in `0x63be4c70`). 3) Linear `md.disasm` inside `va..va+size` stops early on embedded literal pools/jump tables in **1,443** functions; 82 functions exceed the 8,192-byte cap. 4) Blind to `ldr + add pc` (Waves 1–5). |
| `litmap.py` | `SELFTEST PASS` | `selftest` is **tautological**: checks only `limit=400` functions, its "second pass" re-calls the exact same deterministic function on the same 400 functions (lines 84, 94), and its known-answer check tests `sample[0][2]` against `sample` (line 112). |
| `picmap.py` | `SELFTEST PASS` | Never invalidates `pend[reg]` when `reg` is overwritten (including across `bl`/`bx`/`blx`, lines 85–86). Does not collapse `+2` duplicate function entries (`0x63be4058` counted twice). `selftest` docstring claims two hand-verified sites, but `known` tests only one (`0x63be4040`, line 118). |
| `picxref.py` | No `selftest` | 1) Kills `written` *before* recording `ldr` (lines 78–80 vs 108–117), dropping every `ldr rD,[rD,#imm]`. 2) `add rD,rS,#imm` copies `holds[src]` without adding `#imm` (line 122), misattributing offsets; `sub` is unhandled. 3) Ignores `ldm`/`stm`/`ldrd`/`strd`/`memcpy`. 4) Reports `width=4` for `ldrsb`/`ldrsh` (lines 54, 113–115). 5) Records register-indexed `[rB,rI]` (e.g., GOT lookups `[r4,r0]`) as `offset=0`. 6) Pre/post-indexed writeback kills base before recording. 7) Non-PIC `ldr rD,[pc,#imm]` sets `keep = rD` (lines 75–77), preserving stale `holds[rD]`. 8) No CFG and doesn't collapse `+2` overlaps. |
| `ptrtrack.py` | `FAIL` (3 expected gates) | 1) `width` checks `m.endswith('b')` (line 89), misreporting `ldrb.w`/`strb.w` as width `4`. 2) `ldr`/`str` hits `continue` (line 110) skipping `regs_access()`, missing writeback invalidation. 3) Ignores `ldrd`/`strd`/`ldm`/`stm`. 4) `global_mem` (lines 93–98) is populated in VA sort order rather than call order. |

---

## 4. Method Opinion (§7 — General Engine vs. Targeted Slice)

**Do not finish `ptrtrack.py` as a general whole-firmware abstract interpreter before settling the remaining two questions (`hsrec_time` and `McAvcYcData+0x36`).**

1. **Fix `functions.json` boundaries first** using per-function CFG traversal (following internal `b`/`cbz`/`tbb`/`tbh` branches past early returns while skipping inline pools) plus pre-`push` prologue anchoring and raw-image `BL` targets. That eliminates the 1,443 early-disassembly stops, truncated tails (`0x63be4c70`), and missed callers (`0x63be589c`).
2. **Fix `picxref.py`'s local semantics** (record memory reads before invalidating `rd`, track `(base, disp)` on `add`/`sub`, handle `ldm`/`stm`/`ldrd`/`strd`/`ldrsb`/`ldrsh`, ignore `[rB, rI]` or mark `disp=unknown`, and run intra-function CFG dataflow).
3. **Use targeted backward slicing** from the two specific sinks (`0x63689918` `[r1, #0x36]` and `0x645ff774 + 0x110` / `0x63be5770`) over raw-image `BL` edges, `picmap` globals, and vtable/pointer-table cross-references. A targeted slice settles concrete producer/consumer chains in a fraction of the complexity and bug surface of a general whole-image fixpoint engine.
