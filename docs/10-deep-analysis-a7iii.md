# A7III av-cam.bin Deep-Analysis — systematic RE plan & coverage tracker (started 2026-12-01)

Goal: build the A7III (ILCE-7M3, FW 4.04) equivalent of the A6400 "AVCam Status" deep-analysis
effort — a **coverage-tracked, whole-binary structural map**, not one-off mod hunting. The A6400
crew is at ~96% maturity on their `av-cam.bin`; the A7III is under-served and harder to work with
(fewer community artifacts, full-frame **IMX410** sensor vs the A6400's APS-C IMX284, different
readout/ISP config). This doc is the living tracker; numbers are reproduced by
`research/deep_analysis/recon.py <firmware>` (capstone venv).

> **Results so far: [11-deep-analysis-findings.md](11-deep-analysis-findings.md)** (2026-12-03).
> This doc stays the plan and the scorecard; 11 is what the effort has actually found. Its §1
> documents a **fifth addressing channel** that earlier scans did not model, which is the
> prerequisite for trusting any "no references" result produced under this plan, and its §8
> carries the methodology rules the waves had to learn. The scorecard below has **not** been
> re-measured since 2026-12-01 and is left exactly as it stood (R13 — don't restate a metric you
> did not re-derive).

## Why the A6400 method ports directly

The A6400 status board's "Candidate Functions" = **58,144**. Our A7III prologue scan = **59,425**.
Same build generation, same toolchain, same architecture — so their KPI model and shard breakdown
apply almost 1:1. We adopt their scoring: each unit is `SPEC_READY (1.0) / DECOMPILED (0.6) /
LOCATED (0.25) / UNMAPPED (0)`, weighted per KPI.

## A7III baseline (measured 2026-12-01)

| metric | A7III value | A6400 (theirs) | notes |
|---|---|---|---|
| file size | 18.45 MB (~10 MB code) | — | raw Thumb-2 LE, base `0x635C6000` |
| candidate functions | **59,425** prologues | 58,144 | `push{..,lr}` proxy |
| ASCII strings (≥4) | 157,341 | — | |
| `FC/*` source files (from asserts) | 116 | — | C++ module tree |
| distinct TAG tokens | 1,379 | 748 classified | leading log-tags |
| dispatch/vtable tables (≥6 ptrs) | **1,478** | — | 40,861 handler pointers total |
| largest dispatch table | 3,457 entries @ `0x646d719c` | — | vtable/command cluster `0x646d–0x6472` |

## Module tree (Sony `FC/` = firmware-camera root)

`FC/Alg` (28 — CV/AF: face, blink, skin, object, distortion, beauty), `FC/Feature` (21),
`FC/Seq` (17 — **mode/sequence engine**), `FC/Drv` (14 — drivers), `FC/Api` (10), `FC/Lib` (10),
`FC/aed` (6 — AE/AF data?), `FC/Misc` (5), `FC/SaFuncDrv` (2), plus `fc_top` / `fc_tsk_start` /
`fc_seq_controller` roots. (The asserts only name files that carry assertion strings — the real
tree is larger; this is the located subset.)

## TAG subsystems (the "[TAG]" KPI)

Top log-tags map to the pipeline: **LiroSeq** (381 — the LIRO sequencer / inter-RTOS command
boundary; = A6400 shards "Linux-LIRO boundary" + "Mode sequencer"), **AVIO** (AV I/O), **DCV**
(the look/color engine — matches the A6400 `DcvSoft` mod), **Sens** (sensor), **Stage**,
**Reg0/Reg1** (ISP register banks), **SHD** (shading), **DEC** (decode), **VATR**, **YAP**, **OLC**.
`N7..mc` / `N15NS..` tokens are mangled C++ class names (vtable RTTI material).

## Coverage scorecard (A7III, honest current state)

| KPI | weight | A7III status | where |
|---|---:|---|---|
| ORIL ABI & Boot | 15% | ⬜ UNMAPPED | RTOS entry/boot not yet examined |
| Command dispatch (`av_command_table` equiv) | 20% | 🟨 PARTIAL (954 RTTI vtables; `0x646d719c` classified as a `sfmc_enc::sm_output_` event-handler array, conf 0.35; 524 tables still unclassified) | `dispatch.json`; command IDs/registrar unmapped |
| [TAG] Subsystems | 15% | 🟨 LOCATED (1,379 raw tags; no useful direct tag assignments yet) | `recon.py`; RTTI class context covers 3,469 functions |
| Candidate Functions | 30% | 🟨 STRUCTURAL MAP (59,400 decoded anchors; 187 accepted names @ gate 0.5, 154 review candidates) | `functions.json`; 22.42% reachable from table roots |
| MMIO 4 KiB Pages | 20% | 🟨 PARTIAL (436 external-address page candidates; 420 unnamed) | `mmio.json`; 15 ISP and 1 display guess from class context |

### Structural pass (2026-12-01)

`research/deep_analysis/structural_map.py` verifies the firmware size and SHA-256 before analysis.
It decoded instructions at 59,400 of the 59,425 prologue anchors and checked 275,144 direct
`BL`/immediate `BLX` targets against the raw Thumb-2 encoding; there were no target mismatches.
Function extents stop at the first `pop {...,pc}` / `bx lr`, or the next prologue. The 46,085
“orphans” are candidates unreachable from pointer-table entries through the decoded direct-call
graph; this does not establish that they are dead code.

The dispatch scan reproduced all 1,478 pointer runs and 40,861 entries. It found Itanium RTTI
headers for 954 vtables and constructor/code-reference evidence for 14 tables. The remaining 524
tables have no verified kind. No command array or index-to-handler mapping has been confirmed; the
3,457-entry table at `0x646d719c` remains unclassified. Direct C-string xrefs are sparse (17
functions), and none currently provide a reliable subsystem TAG assignment, so the raw TAG counts
are not yet a broad function-label map.

The MMIO pass grouped 3,837 code references to external 32-bit addresses (LDR literals and
MOVW/MOVT pairs) into 436 reported 4 KiB pages. It made 15 ISP and 1 display guesses from associated
class names; the other 420 pages remain unnamed candidates. Treat these as address candidates, not
confirmed hardware blocks.

The local batches contain 342 functions: video 78, sequencer 46, sensor 28, and ISP 190. All four
DeepSeek label files matched their batches with no missing, duplicate, extra, or unknown function
addresses. **Re-merged at gate 0.5** (tuned for this binary — RTTI-inferred names cap ~0.6, so the
stock 0.6 gate under-hardens): 187 accepted names, 154 review candidates, one unnamed. This is 0.31%
named and 0.57% labeled across all 59,400 anchors. Generated maps, batches, and labels remain
ignored by Git.

### Wave 2 (2026-12-02) — command table, new batches, 10-bit close-out

Driver `research/deep_analysis/scripts/wave2.py`; findings in `research/deep_analysis/FINDINGS.md`.

- **Command table `0x646d719c` classified.** 3,456 code entries (2,223 `movs r0,#1; bx lr` success
  stubs + 1,233 `b.w` thunks, 1,152 resolving to mapped functions). The `-8`/`-4` prefix points to
  `process_event_functor` typeinfo, not a vtable offset-to-top → best byte-backed classification is a
  **`sfmc_enc::sm_output_` state-machine event-handler array** (`kind:command`, conf 0.35). No
  registrar or indexed consumer verified; command IDs remain unknown. This is the mod-menu hook surface.
- **New `.ready` batches for the next DeepSeek pass:** display 180, af_ae_awb 117, power_clock 400
  (697 functions). `liro` / `boot_rtos` / `usb_storage` produced 0 records — no RTTI class/module
  handle in the current map (not proof the subsystems are absent). Note: 175 of the power_clock set
  are TimerManager-MMIO-correlated accessors (weaker than explicit-class members).
- **10-bit producer leads (Job C) — byte-verified, both dead ends as framed.** C1: the port-mode
  writer `0x639d92c8` `[15:8]` field is a FIFO burst size `(size+31)>>5`, not bpp; mode-5 sites carry
  no pixel math, mode 7 is never set by this writer. C2: the depth byte `McAvcYcData+0x36`
  (`0x64356e58`) is read-only at its fixed base (all 4 PC-relative formations are reads; no bound
  writer among 105 `+0x36` store sites). Residual escape hatch: the codec reads depth from an
  unresolved runtime object alias. Full detail in [06](06-real-10bit.md). A dedicated dataflow pass
  (wave-2.5) is queued to close or exploit that alias.

**Already substantially done (video/encoder shard — ahead of a cold start):**
- `config_start_param_avc` bitrate table — **fully mapped** ([09](09-bitrate-table-map.md))
- Movie YC producer `FUN_63941720`, shared sizer `FUN_63d42b14` — decoded ([06](06-real-10bit.md))
- IMOLA encoder / `hd_comp0` 4:2:2 path — working ([03-address-map](03-address-map.md))
- 10-bit question — settled ([06](06-real-10bit.md))
- Address map so far — [03](03-address-map.md)

## Domain shards (adapted to A7III)

| # | shard | A7III state |
|---|---|---|
| 1A | ORIL boot / RTOS kernel | unmapped |
| 1B | Linux-LIRO boundary / UIPC (LiroSeq) | located (tag only) |
| 1C | DMM memory map / cache | unmapped |
| 2A | Mode sequencer / camera state (FC/Seq) | located |
| 2B | **IMX410** sensor readout/timing | unmapped (A7III-specific — their IMX284 map won't transfer) |
| 2C | ISP imaging pipeline (Reg0/1, SHD, DCV) | **partial** (YC producer decoded) |
| 2D | Stillvideo encoders / RAW (IMOLA) | **partial** (bitrate table, 4:2:2 path, command/event array `0x646d719c`, 10-bit closed) |
| 2E | Display EVF/LCD/HDMI/CEC | **batch ready** (180 funcs, DeepSeek pending) |
| 2F | Peripherals / sub-micro | **partial** (power_clock batch ready, 400 funcs; af_ae_awb 117) |
| 9R | Residue: unclassified | n/a yet |

## The systematic plan (order of attack)

1. **Function inventory → real list.** Promote the 59k prologue proxy to a true function table
   (entry, size, xrefs) via a linear-sweep + call-graph pass. Foundation for everything.
2. **Classify the 1,478 dispatch tables.** These are vtables + command/message handler arrays —
   the command surface the emulator mod menu hooks. Decode the big ones first; cross-ref to TAG
   strings to name the owning subsystem.
3. **Attribute TAG strings to functions.** Each log-string xref labels its caller for free →
   turns thousands of `FUN_x` into named handlers. This is the cheapest coverage gain.
4. **Carve MMIO.** Find pointer literals into peripheral register ranges (outside the code image)
   → the "MMIO 4 KiB pages" KPI; names the hardware blocks (sensor IF, ISP, IMOLA, display).
5. **Per-shard deep passes.** Sensor (IMX410), mode sequencer (FC/Seq/LiroSeq), ISP (Reg/SHD/DCV).

## Tooling & how to run it at scale

- **Ghidra** does the actual decompilation (free, correct). One-time: headless auto-analysis of
  the raw image, export C + function list. Use the recon artifacts above to seed entry points.
- **DeepSeek** = labeling/annotation layer over Ghidra C, **scoped per shard** (not whole-binary) —
  feed it a subsystem's functions + their TAG/xref context, get named/explained handlers. ~$10–30
  per shard sweep.
- **xt-forge** recognized the raw ORIL image and extracted strings, but its function/disassembly
  and overview verbs require a configured hub MCP; `xt-forge mcp status` currently reports no
  declared MCP servers. Capstone provides the local Thumb-2 decode path until that runtime is
  configured.
- **Parallelism:** the shards are independent → natural fit for parallel sessions (one per shard),
  each committing its map to this repo. That mirrors the A6400 board's "10 parallel shards".

## Honest limits

- The decompile/label pipeline is cheap and fast (days of compute, low $). The slow part is
  **validation on hardware** — any behavioral claim still needs the camera test loop.
- Some A7III targets are hardware-walled regardless of RE depth: real 10-bit (no), open-gate
  (A7III reverts). Coverage ≠ capability.
- A7III-specific shards (IMX410 sensor) must be done from scratch — the A6400 maps don't transfer.
