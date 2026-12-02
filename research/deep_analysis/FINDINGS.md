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

## Wave 2 — dispatch, remaining batches, and YC-depth leads (2026-12-02)

The firmware SHA-256 and size matched the Wave 1 pin before the byte checks. The new reproducible
driver is `research/deep_analysis/scripts/wave2.py`; it consumes the existing maps and updates only
the targeted dispatch row and six Wave 2 batches.

### Job A — `0x646d719c`

The 3,457-word pointer run contains **3,456 unique code entries plus one data false-positive**.
The first 3,456 entries resolve to 2,223 two-instruction `movs r0,#1; bx lr` success stubs and 1,233
`b.w` thunks. Of the thunk destinations, 1,152 match an exact function start in `functions.json`;
81 do not resolve to a mapped function anchor. Each entry and mapped thunk destination is recorded
in the local `dispatch.json` row, including available function context and call-graph counts. The last
word at `0x646da79c` is `0x63ebb4f7`, which points to the ASCII string `NORMAL_RECORDING`; it is not
a handler.

The two words before the run do not form a conventional Itanium vtable prefix. The word at
`0x646d7194` points to the mangled `process_event_functor_i<...delete_augi>` name; the word at
`0x646d7198` points to typeinfo whose name is `process_event_functor`. In particular, the `-8`
word is a string pointer rather than the usual signed offset-to-top. This makes a
`sfmc_enc::sm_output_` state-machine event-handler array the best byte-backed classification, rather
than a conventional C++ vtable cluster. The map records `kind: command` with confidence `0.35` and
an explicit caveat: no registrar or indexed consumer was verified, so command IDs and semantics
remain unknown. `xt-forge re xrefs` also found no direct reference to the table base.

### Job B — remaining label batches

All candidates with a non-null Wave 1 `confidence` were excluded. The JSONL records use the seven-key
Wave 1 schema and contain at most 40 disassembled instructions. Each shard has a `.ready` marker,
including completed empty shards.

| Shard | Records | Evidence used | `.ready` |
|---|---:|---|---|
| `liro` | 0 | No matching class/module hint; all `tag_hint` values in this map are `unknown` | yes |
| `boot_rtos` | 0 | No matching class/module hint | yes |
| `display` | 180 | 163 explicit class/module matches; 17 additional accessors from display-associated MMIO pages | yes |
| `af_ae_awb` | 117 | Explicit `FC/aed`, `Aed`, `MarioAfc`, and `PhaseAF` class/module matches | yes |
| `usb_storage` | 0 | No matching class/module hint | yes |
| `power_clock` | 400 | 225 explicit date/time/timer/regene matches; 175 accessors from the TimerManager-associated `0xfffff000` MMIO page, selected by call-graph degree to meet the cap | yes |

The `0xfffff000` MMIO block itself remains unidentified; its TimerManager link is page-level
correlation, not proof that every selected accessor is a timer operation. The empty shards mean the
existing structural evidence did not support a safe candidate set; they are not evidence that the
subsystems are absent.

### Job C1 — port modes 5 and 7

The writer at `0x639d92c8` is confirmed in Thumb bytes. At `0x639d92e2` (`65 f3 02 04`) it inserts
the descriptor byte's low three bits at `[2:0]`; at `0x639d92ea` (`65 f3 06 14`) it inserts the next
byte at `[6:4]`. At `0x639d92f2` it loads the halfword at descriptor `+8`; `0x639d92f6` adds
`0x1f`, `0x639d92f8` shifts right by five, and `0x639d92fc` inserts the result at `[15:8]`.
`0x639d932c` (`62 f3 c7 11`) inserts argument `r2` at bit 7. Thus the burst field is
`(size + 31) >> 5`, in 32-byte units.

| Port-mode sites | Descriptor evidence | Adjacent sizing result |
|---|---|---|
| `0x639d9f7c`, `0x639d9ffc` | Both pass through wrapper `0x63d53f44`, which sets `r2=0`. Each descriptor sets mode `5`, fmt `5`, and halfword `+8 = 0xa0`. | `ceil(0xa0 / 32) = 5` burst units (160 bytes). The setup calls `0x639d98f0` with a fixed count of 4; no width×height or bytes-per-pixel calculation is adjacent. This is not evidence for either 2.5 or 4 B/px, and it does not rule out 2 B/px. |
| Mode `7` | No verified call site sets `[2:0]=7` through this writer. Three nearby callers set mode `6`, fmt `7`; fmt 7 is not port mode 7. | No mode-7 buffer-size calculation can be attributed to this writer. |

The mode-6 descriptors use `+8 = 0x80`, which the writer turns into 4 burst units, again without
pixel dimensions. The two candidate 10-bit mode leads therefore remain unidentified: mode 5 has no
bytes-per-pixel math at its verified sites, and mode 7 was not verified as a setting of this writer.

### Job C2 — `McAvcYcData+0x36`

The supplied codec address is confirmed by bytes. `0x636898d0` reads the comp byte with
`ldrb.w r3,[r1,#0x2f]` at `0x63689904`; it reads depth with `ldrb.w r3,[r1,#0x36]` at
`0x63689918`, then normalizes every nonzero depth to 1 at `0x6368991e`. Chroma is explicitly set to
zero by `movs r3,#0` / `str r3,[r4,#0x1c]` at `0x63689922`–`0x63689924`.

The upward path from `0x63c4724c` is:

`0x636b12e4 → 0x63c641da → 0x63c4724c → 0x6368b7f4 → 0x636898d0`.

At `0x63c641da`, the code loads an object pointer from `[r0,#0x10]`, sets the copy destination to
`sp+8`, and calls `0x63c48e60`. That thunk adds 8 to the source pointer and branches to
`0x63c48faa`; the latter copies `0xd0` bytes from source `+0x70`, so the effective source is
`A+0x78`. The caller passes `sp+0xc` to `0x63c4724c`; that function passes it in `r2` to
`0x6368b7f4`, which sets `r1=r8` before calling the codec. The codec therefore reads depth from
`A+0x78+4+0x36 = A+0xb2` in the copied input. If that copied record is a `McAvcYcData` row, its
logical base would be `A+0x7c`; the bytes do not resolve that dynamic object pointer to the fixed
table address.

The table address itself is byte-confirmed: a full Thumb scan of the 59,388 mapped functions found
four PC-relative formations of `0x64356e58`, all in `0x639563c0`. At `0x63956b54`, the resulting
pointer is read at `+0x33`; at `0x63956e80`, it is read at `+4`. Most clearly, `0x63956c38`
forms the base, `0x63956c32` loads stride `0x3c`, and `0x63956c3c` computes `base + index*0x3c`
before calling `0x63d8cd96`. That helper copies 60 bytes **from** its `r1` source into its local
`r0+0x14` destination (`ldm r5!` followed by `stm r4!`); this is a table read, not a table write.
The fourth formation at `0x63956b80` puts the same base in `r8`; no reachable ordinary store using
that value was found. XT-Forge's generic `re xrefs` command returned zero for this base, while the
local Thumb scan recovered these PC-relative references.
The ordinary byte at `0x64356e8e` is zero in the file image, as is the surrounding region; that is
consistent with zero-initialized storage but does not establish runtime contents.

Two apparent `strh [r3,#0x36]` stores in the same large function, at `0x6395676a` and
`0x63956770`, are not writes to this table: their `r3` was formed from `0x643566ea` at
`0x63956742`, so both target `0x64356720`. A byte-store scan across the mapped function extents
finds 105 functions with non-stack `strb [reg,#0x36]` sites (141 instructions); 39 of those
functions also contain a non-stack byte store at `+0x2f`. These are offset-only matches, not
attributed writers to the fixed table. Their register bases are not tied to `0x64356e58`:

| Store site | Byte operation | Destination evidence |
|---|---|---|
| `0x6385b76c` | Loads byte 2 from a PC-relative table and stores it at `[r4,#0x36]` | Caller `0x63859cb0` passes a stack temporary; source bytes at `0x6430752c` are zero |
| `0x63994dbc` | Stores the low byte of `[r4,#0xbc]` at `[r3,#0x36]` | Generic register destination |
| `0x639a090c` | Copies `[r2,#0x2c]` to `[r3,#0x36]` | Generic register destination |
| `0x6399b0b8` | Copies `[r1,#0x32]` to `[r4,#0x36]` | Generic record-copy routine |
| `0x63afb4ee` | Adds source bytes `[r5,#0x108]` and `[r5,#0x148]`, stores at `[r3,#0x36]` | Value can be nonzero; destination alias unresolved |
| `0x63afc1a0` | Adds `[r5,#0x6fc]` and `[r5,#0x1a8]`, stores at `[r4,#0x36]` | Value can be nonzero; destination alias unresolved |

None of these six identified candidates is reachable from either known codec caller closure
(`0x636b12e4` or `0x636af830`) in the Wave 1 direct-call graph. They demonstrate why an offset-only
search cannot enumerate writers to one named global.

The anchor function `0x63938454` also contains a halfword store at `0x639384cc` to `[r4,#0x36]`.
Here `r4` is formed from the literal at `0x639385e0` (`0x00a1d090`) plus PC at `0x639384b4`
(`0x639384b8`), yielding `0x64355548`; the store targets `0x6435557e`, not `0x64356e8e`. This
separates that store from the named table. The nearby `0x63938494` load and exact `cmp #1` branch
remain a separate hazard path; no patch was made.

The offset scan also finds halfword stores at `+0x36`. Those could overwrite the depth byte if their
base were the table row, but their register bases are likewise unbound; they are not counted as
confirmed table writers. This prevents the offset-only search from supporting a complete negative.

**C2 result:** none of the four verified PC-relative formations of `0x64356e58` is used as a direct
store; the row-stride access is read-only. This does not prove that no dynamic alias can write the
depth byte. The codec path receives a runtime object and its alias to the fixed table is unresolved.
The bytes also do not prove that the generic byte/halfword stores target that table. A pointer-flow
link tying the codec's `A+0x7c` record to `0x64356e58`, or an exhaustive indirect-alias proof, is the
remaining evidence needed to close the claim.

Cross-reference anchors were checked against the image. `0x639f12bc` is the start-parameter builder
but is not a writer of the table depth byte. At `0x63938494`, bytes `33 6b` decode to a word load
from `[r6,#0x30]`; at `0x63938498`, bytes `01 2b` decode to `cmp r3,#1`. The exact-equality branch
is present, but the load begins at `+0x30`, so this alone does not prove a byte store to `+0x2f`.
No patch was made.
