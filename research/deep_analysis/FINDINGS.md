# A7III av-cam.bin structural pass — 2026-12-01

The supplied image matched the expected 18,449,784-byte size and SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.

## Results

- The sweep decoded 59,400 of 59,425 prologue anchors. It recovered 275,144 direct calls, with
  zero mismatches between the raw Thumb-2 branch decode and Capstone. Of the resolved anchors,
  13,315 (22.42%) are reachable from pointer-table entries; 46,085 are currently unreachable from
  those roots. “Unreachable” does not mean dead code.
- The pointer-table scan reproduced 1,478 runs and 40,861 entries. It identified 954 vtables from
  adjacent Itanium RTTI headers, including `Camera::Imager::IMX410::C_ImagerCtrl_IMX410`,
  `Camera::DFECore::*`, `Camera::LC::CaptureSequence*`, and `sfmc_enc::*` classes. Fourteen tables
  also have direct code references consistent with constructors. The other 524 tables remain
  unclassified. The largest run, 3,457 entries at `0x646d719c`, has no verified registrar or index
  mapping yet.
- The external-address scan produced 436 4 KiB page candidates from 3,837 LDR-literal and
  MOVW/MOVT-pair references. Class context supports 15 ISP and 1 display guess; 420 pages remain
  unnamed. These are candidates for further tracing, not confirmed register blocks.
- The first label batches contained 78 video, 46 sequencer, 28 sensor, and 190 ISP functions.
  Direct string xrefs were found for only 17 functions, so class RTTI supplies most shard context
  at this stage.

The shard batches are grounded in RTTI names: the sensor batch includes the IMX410 imager classes;
sequencer includes `CaptureSequence` and `BLSequencerState`; video includes `sfmc_enc` state/timing
classes; ISP includes DFE and YC pipeline classes. These are grouping hints, not full behavioral
descriptions.

## Label integration — 2026-12-02

All four returned label files matched their prepared batches exactly: 342 labels, no missing or
extra VAs, no duplicates, and no invalid categories or confidence values. The confidence gate
accepted 28 names (`>=0.6`), kept 313 names as `name_candidate`, and left one record unnamed. Across
the full 59,400-function inventory, that is 0.05% named and 0.57% with any label. Category totals
were ISP 164, encoder 78, sequencer 31, sensor 27, RTOS 25, lens 14, and one each unknown, power,
and util. The merged labels are in the ignored local `functions.json` map.

## Limits and next work

Function entries are prologue-anchored and extents stop at the first return or next anchor. The
pass verifies instructions and call targets, but does not prove every anchor is a source-level
function. No command array has been distinguished from the 524 remaining tables, and command IDs
or adjacent opcode tables are not mapped. The MMIO names need call-site and register-use analysis.

xt-forge's raw firmware and string inspection worked. Its function/disassembly verbs and overview
need a configured hub MCP, and `xt-forge mcp status` found none declared. Local Capstone decoded the
Thumb-2 image. The returned shard labels were merged with `scripts/merge_labels.py`.
