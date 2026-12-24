# A7III av-cam.bin structural pass — 2026-12-01

The supplied image matched the expected 18,449,784-byte size and SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.

## Results

> **PARTLY SUPERSEDED — see "Wave 16" and "Wave 19 Q1" below.** Wave 1's `59,400` push-only map
> missed PC-relative (`ldr + add pc`) addressing and leaf thunks. On the rebuilt map (`112,059`
> functions), table reachability is `66.61%` (`74,638` vs `13,315`), `8,444` functions carry
> `string_xrefs` (vs `17`), and `86` pointer tables have code registrars (`70` via PIC).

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

> **PARTLY REFUTED — see "Wave 19 Q1" below.** The zero counts for `liro` (0), `boot_rtos` (0), and
> `usb_storage` (0) were artifacts of Wave 1's PIC-blind `functions.json` (17 `string_xrefs`). On the
> rebuilt map, `DIRECT_PATTERNS` matches `231` `liro`, `33` `boot_rtos`, and `2` `usb_storage` functions.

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
(Wave 17: it is `.bss`. The address sits inside a 6,622,059-byte zero run,
`0x64046115..0x64696c80`, matching the `.bss` bounds Wave 16 P1 established. So no reading of this
array's image bytes carries any weight at all, and this caveat should have been the headline.)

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

> **RETRACTED — see "Wave 17" below.** The "row-stride access is read-only" conclusion is false.
> The rebuilt `picmap` finds 26 PC-relative formations of this base, not four, and `0x63955c24`
> writes the array: `0x63955d0c` stores the row's valid flag and 47 further accesses write most
> of the row. Wave 2 saw four formations because `structural_map.py` was PIC-blind and
> `functions.json` recorded the two owning functions wrongly. The hedge in the next sentence was
> right, but the claim it hedges was wrong.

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

### Wave 2.5 — C2 close-out (2026-12-02)

This pass used the pinned 18,449,784-byte image with SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, ARM Thumb little-endian at
base `0x635c6000`. Reproduction driver: `research/deep_analysis/scripts/wave2_5.py`.

**T1 — pointer producers.** The map marks `0x636b12e4` (`sfmc_enc_timing_setup`) as a method in
vtable `0x646a8648`; that table's third word is `0x636b12e5`, the Thumb entry for this method. At
`0x636b12ea`, bytes `05 46` move incoming `r0` (`this`) to `r5`. On the path to the helper,
`0x636b175a`–`0x636b1760` contain bytes `28 46; 49 46; 5a 46; b2 f1 3b f5`, decoding to
`mov r0,r5; mov r1,sb; mov r2,fp; bl 0x63c641da`. The map gives
`0x636b12e4` no direct callers, consistent with virtual dispatch. At `0x63c641e2`, bytes `00 69`
load `r0 = *(this+0x10)`, which is the runtime pointer `P` used by this helper. The next two
instructions at `0x63c641e4`/`0x63c641e8` are bytes `02 a9` / `e4 f7 3a fe`, setting destination
`sp+8` and calling `0x63c48e60`.

No allocator, constructor, or store that initializes `this+0x10` is identified in the mapped direct
call graph. The 17 mapped methods associated with this vtable also have no direct callers in
`functions.json`. Thus the byte chain identifies the field load and the incoming object, but not
who creates that object or supplies `P`. **Confidence:** high for the immediate register chain; low
for any claim about the runtime producer because it remains unresolved.

**T2 — alias verdict.** At `0x63c641e4`, the copy destination is `sp+8`; `0x63c48e60` adds 8 to
its source before branching to `0x63c48faa` (bytes `08 30; 00 f0 a2 b8`). The helper checks bytes
at effective source offsets `P+0x78` and `P+0xb8`: `0x63c48faa` has bytes `90 f8 70 20`, followed
by `cbz` bytes `52 b1` at `0x63c48fb2`; `0x63c48fb4` has bytes `90 f8 b0 20`, followed by `cbz`
bytes `4a b1` at `0x63c48fb8`. Its `r0` is `P+8`. If both are nonzero, bytes `d0 22` at
`0x63c48fbc` set the byte count to `0xd0`, bytes `03 f1 70 01` at `0x63c48fbe` set source to
`P+0x78`, and bytes `89 f6 4a ed` call the copy routine at `0x63ad2a58`. At `0x63c641fa`, bytes
`03 ab` pass `sp+0xc` to `0x63c4724c`; this is four bytes into the copied buffer. That function
passes the pointer in `r2` (`1a 46` at `0x63c47266`) to `0x6368b7f4`; the wrapper saves it in
`r8` (`90 46` at `0x6368b800`) and sets it as codec `r1` (`41 46` at `0x6368b908`). Therefore
codec input depth at `r1+0x36` corresponds to source byte `P+0xb2`. If this is a 0x3c-byte
`McAvcYcData` row, its logical row base would be `P+0x7c`.

The prior Wave 2 scan found four code formations of fixed table `0x64356e58`; their traced uses are
reads/copy-out, with no direct store tied to that base. It did not connect this runtime `P` to the
table. No bytes in this pass resolve
`P+0x7c` to `0x64356e58 + n*0x3c`, or prove that it points elsewhere. **T2 remains unresolved:**
alias versus distinct cannot be decided statically from the mapped pointers. **Confidence:** low for
the alias status because the runtime pointer producer is missing.

> **ANSWERED in "Wave 18" below — they are distinct.** The conclusion that this "cannot be decided
> statically" was premature: it could, once the producer was found. `P+0x7c` is sub-structure id 0
> of a serialized `SdfDataStructureYcBase` (`SSYC`) blob whose base a memory-manager vtable hands
> over at runtime, while `0x64356e58` is a link-time `.bss` array belonging to `SyncYCOut.cpp`.
> Same `McAvcYcData` type and layout — which is why the offsets always matched — different
> instances. See Wave 18 S1–S4.

**T3 — writers and value reaching the codec.** On a successful copy, byte `P+0xb2` is copied
unchanged to `sp+0x42` and then reaches the codec. The codec's `ldrb.w r3,[r1,#0x36]` at
`0x63689918` (bytes `91 f8 36 30`) reads it and normalizes any nonzero value to 1 (`cbz` at
`0x6368991c`, then `movs r3,#1` at `0x6368991e`). The caller at `0x63c641da` does not test the
copy helper's return value. If either source check fails, the helper returns without copying; the
local buffer byte `sp+0x42` has no explicit scalar `STR*` in this function overlapping it.

There are two additional direct callers of the codec wrapper path:

| Caller | Register/stack value supplied as codec input | Depth byte read |
|---|---|---|
| `0x636b17ac` at `0x636b1906`–`0x636b1908` | Bytes `23 1d` form `r3 = this+4`; `0x636af830` preserves `r3`, `0x63c47074` forwards it, and `0x6368bda8` saves it in `sb` (`99 46`) and supplies it as codec `r1` (`49 46` at `0x6368bdfe`) | `this+0x3a` |
| `0x636b199c` at `0x636b1c4a`–`0x636b1c50` | Bytes `09 ab` form `r3 = sp+0x24`, forwarded through the same path | `sp+0x5a` |

The mode-log function allocates `0x104` stack bytes but has no scalar `STR*` overlapping `sp+0x5a`,
and no earlier helper in that path receives `sp+0x24`. The mapped direct-call
closure of all 17 mapped `sfmc_enc_timing` vtable methods contains 203 exact-start function entries;
a direct `STR* [reg,#offset]` scan found no stores at `+0x36`, `+0x3a`, `+0xaa`, or `+0xb2` in
those entries. This is useful negative evidence for the mapped direct-call closure, but it does not
cover indirect calls, call targets that `functions.json` does not map to exact function starts, or
unknown pointer aliases. Wave 2 also lists offset-only byte and halfword stores whose bases were not
tied to this object.

**T3 result:** no confirmed explicit writer that sets this tracked depth byte nonzero was found in
the mapped direct-call closure. A zero-only conclusion is not established: the successful copy
preserves any nonzero `P+0xb2`, and the failed-copy and secondary paths read bytes with no explicit
initialization in their local call paths. The source object and its alias remain unresolved, so the
10-bit negative is still open. These bytes do not establish an intentional 10-bit producer either.
**Confidence:** medium for the direct-call store scan; low for an all-path zero claim.

To close the alias and value questions dynamically, capture `this` and `P=*(this+0x10)` at
`0x636b12e4`/`0x63c641da`; compare `P+0x7c` against `0x64356e58+n*0x3c`; record `P+0xb2`,
`P+0xb8`, the copy helper's return, and codec `r1` plus `*(r1+0x36)`. Also capture `this+0x3a` on
the `0x636b1908` path and `sp+0x5a` on the `0x636b1c50` path. A trace of the first allocation and
store to `this+0x10` is needed to name the missing producer.

No firmware patch was made; the `0x63938454` `comp==1` hazard remains untouched.

## Wave 3 — Job D

### D1 — indexed consumer and ID bound

The mapped code contains 32 copy-based consumers through the Wave 2-identified memcpy-like helper at `0x63ad2a58`. The source pointer is formed by adding a PC-relative literal to the ordinary Thumb PC value (instruction address + 4); each source resolves to a 4-byte-aligned slot in the handler run. Each verified copy uses `0x1b0` (432) bytes = 108 four-byte slots = 36 rows of three pointers.

| Function | Copy call | 108-slot group | First slot | Bytes copied | 12-byte rows |
|---|---|---:|---:|---:|---:|
| `0x63695000` | `0x6369509c` | 19 | 2052 | 432 | 36 |
| `0x636951b4` | `0x63695250` | 9 | 972 | 432 | 36 |
| `0x63695368` | `0x63695404` | 22 | 2376 | 432 | 36 |
| `0x6369551c` | `0x636955b8` | 5 | 540 | 432 | 36 |
| `0x636956d0` | `0x6369576c` | 14 | 1512 | 432 | 36 |
| `0x63695884` | `0x63695920` | 25 | 2700 | 432 | 36 |
| `0x63695a38` | `0x63695ad4` | 27 | 2916 | 432 | 36 |
| `0x63695bec` | `0x63695c88` | 24 | 2592 | 432 | 36 |
| `0x63695da0` | `0x63695e3c` | 10 | 1080 | 432 | 36 |
| `0x63695f54` | `0x63695ff0` | 2 | 216 | 432 | 36 |
| `0x63696108` | `0x636961a4` | 28 | 3024 | 432 | 36 |
| `0x636962bc` | `0x63696358` | 31 | 3348 | 432 | 36 |
| `0x63696470` | `0x6369650c` | 30 | 3240 | 432 | 36 |
| `0x63696624` | `0x636966c0` | 0 | 0 | 432 | 36 |
| `0x636967d8` | `0x63696874` | 3 | 324 | 432 | 36 |
| `0x6369698c` | `0x63696a28` | 1 | 108 | 432 | 36 |
| `0x63696b40` | `0x63696bdc` | 18 | 1944 | 432 | 36 |
| `0x63696cf4` | `0x63696d90` | 6 | 648 | 432 | 36 |
| `0x63696ea8` | `0x63696f44` | 13 | 1404 | 432 | 36 |
| `0x6369705c` | `0x636970f8` | 17 | 1836 | 432 | 36 |
| `0x63697210` | `0x636972ac` | 8 | 864 | 432 | 36 |
| `0x636973c4` | `0x63697460` | 15 | 1620 | 432 | 36 |
| `0x63697578` | `0x63697614` | 16 | 1728 | 432 | 36 |
| `0x6369772c` | `0x636977c8` | 11 | 1188 | 432 | 36 |
| `0x636978e0` | `0x6369797c` | 7 | 756 | 432 | 36 |
| `0x63697a94` | `0x63697b30` | 21 | 2268 | 432 | 36 |
| `0x63697c48` | `0x63697ce4` | 4 | 432 | 432 | 36 |
| `0x63697dfc` | `0x63697e98` | 26 | 2808 | 432 | 36 |
| `0x63697fb0` | `0x6369804c` | 23 | 2484 | 432 | 36 |
| `0x63698164` | `0x63698200` | 29 | 3132 | 432 | 36 |
| `0x63698318` | `0x636983b4` | 20 | 2160 | 432 | 36 |
| `0x636984cc` | `0x63698568` | 12 | 1296 | 432 | 36 |

In representative function `0x63695000`, the literal at `0x636951b0` is word `0x01044112` (bytes `12 41 04 01`); `0x6369508a` (`49 49`) loads it and `0x63695096` (`79 44`) adds Thumb PC `0x6369509a`, yielding source `0x646d91ac` (slot 2052). `0x63695090` (`4f f4 d8 72`) sets copy size `0x1b0`; `0x6369509c` (`3d f0 dc e4`) calls the copy helper. `0x63695016` (`65 68`) loads `r5` from `[r4,#4]`. The copied-row stride is 12: `0x63695098` (`4f f0 0c 0a`) sets `sl=0xc` and `0x636950aa` (`0a fb 05 fa`) multiplies it by `r5`. The code calls the callback at row offset `+0`, `+4`, or `+8`; for example, `0x636950b4`–`0x636950ba` (`09 eb 0a 03; 9b 68; 98 47`) select `copy_base + 12*r5 + 8`. The copied slice contains rows 0–35, but this routine does not compare `r5` with an immediate 36. Its nearby compares use helper-returned values, so the actual runtime maximum remains unproven. Across all 32 consumers the group IDs cover 0–31 exactly once. The slot formula is `108*group + 3*r5 + column`, where `column` is 0, 1, or 2. This recovers the local row/column selector, not an external command ID. Together with the `process_event_functor` typeinfo, this suggests 32 state-machine callback slices, each with 36 rows and three callbacks per row; exact event values remain unknown. All 32 consumer routines match the same verified `r5`/12-byte-row/three-column instruction signature. The full 32-function scan found 128 `cmp` instructions with `r5` as the left operand and 0 immediate bounds; all comparisons use register operands (`r0` or `r6`). For example, `0x63695026` and `0x6369504a` contain bytes `85 42` (`cmp r5,r0`), while `0x636950f8` contains `b5 42` (`cmp r5,r6`).

**Confidence: high** for source slots, copy size, row stride, and callback columns; **medium-low** for the semantic name of the selected state and its runtime bound.

### D2 — table population

The image bytes already contain 3,456 odd Thumb code pointers across 3,456 slots, with 3,456 unique values; each slot was cross-checked against the existing dispatch map before emitting command_table.json. This establishes a prepopulated static pointer run in the firmware image. The copy-based consumers recover a local row/column selector, but no external command/event ID mapping. No absolute table-base literal, direct store, or registrar was verified in the mapped-code scan, so there is no evidence for a runtime fill loop. The raw firmware has no section permissions here, so this does not prove the array is immutable after startup.

**Confidence: high** that the handler pointers are present in the image; **medium-low** that no runtime rewrite exists.

### D3 — handler attribution

Wrote ignored `research/deep_analysis/command_table.json` with 3,456 records and the requested seven fields. `handler_va` is the destination of a thunk, or the success stub address for a stub; `entry_va` is the slot address. Per-entry labels were joined from functions.json (0 named/name-candidate handler destinations). Style counts: {'stub': 2223, 'thunk': 1233}. Labeled category counts: {}. Contiguous runs sharing a class/category include:
- No adjacent labeled runs of two or more handlers.

**Confidence: high** for slot bytes and stub/thunk shape; **medium or low** for labels inherited from functions.json.

### D4 — typeinfo and sibling tables

The bytes at `0x646d7194` and `0x646d7198` are `0x63ecc350` and `0x646d7020`. The `-8` pointer resolves to `N7mc_util13state_machine18state_machine_backIN8sfmc_enc10sm_output_EE23process_event_functor_iINS2_11delete_augiEEE`. The second word resolves through the typeinfo name pointer to `N7mc_util13state_machine18state_machine_backIN8sfmc_enc10sm_output_EE21process_event_functorE`. Other dispatch-map tables with the same `-4` typeinfo pointer: none among the indexed dispatch.json tables. The existing byte evidence says the `-8` word is a mangled-name string pointer rather than the conventional offset-to-top; therefore the run is not a conventional Itanium vtable. No per-state sibling family was found in the current dispatch map.

**Confidence: high** for the two preheader words and their strings; **medium** for the no-sibling conclusion, bounded by dispatch-map coverage.

**XTF cross-check:** `xt-forge re xrefs` against the pinned raw image returned zero direct cross-references to `0x646d719c`. Its raw-image disassembly verb returned zero instructions, so the instruction-level scan above used the repository Capstone driver.

## Wave 3 — Job E

Candidate seeds were existing category/class/module/name/string evidence; expansion followed the undirected union of `callers` and `callees`. All output functions with non-null confidence were excluded, as were `boot_rtos` RTOS-category seeds that are already MMIO-page accessors. After a second-opinion review found contamination, three guardrails were added: (1) candidates with more than 40 total call-graph edges (generic hubs / leaf stubs) are dropped; (2) candidates whose class/module belongs to another subsystem (VDF, tcub/timecode, OSD, menu) are dropped unless they carry the shard's own hint token; (3) a candidate qualifies only as a direct (1-hop) neighbor of a category/strong seed, or by carrying the shard's own hint token at any hop — the earlier pure two-hop-via-shared-seeds path, which crossed subsystem boundaries, was removed. Counts below include only solid candidates, capped at 300.

| Shard | Records | Seeds | Selected 1-hop | Selected 2-hop | Solid before cap | `.ready` |
|---|---:|---:|---:|---:|---:|---|
| `liro` | 31 | 14 | 31 | 0 | 31 | yes |
| `boot_rtos` | 36 | 176 | 36 | 0 | 36 | yes |
| `usb_storage` | 0 | 2 | 0 | 0 | 0 | yes |

Seed basis: `liro` uses `category=liro` plus `LiroSeq`/`UIPC` class, module, name, summary, and decoded-string hints; `boot_rtos` uses RTOS-category labels outside MMIO accessors (including the earliest-VA cluster) plus `fc_tsk_start`, `fc_top`, scheduler, kernel, and `BootSeq` hints; `usb_storage` uses USB/UVC/MassStorage/nflash/storage/filesystem/file-system hints from the same text and string sources.

The three batch files use the seven-key Wave 1 schema, at most 40 disassembly instructions, and have `.ready` markers.

`usb_storage` remains below 20 candidates; it was left small. A future pass needs stronger class/module hints, string references, or a newly labeled caller/callee bridge.

## Wave 3 — Job F

> **REFUTED FOR EMPTY SHARDS — see "Wave 19 Q1" below.** The zero/tiny counts rested on Wave 1's
> 17 `string_xrefs` functions. On the rebuilt map (`8,444` `string_xrefs` functions), keyword matching
> finds `387` `raw_still`, `1` `fs_storage`, `37` `network`, `813` `audio`, `196` `lens_mount`,
> `36` `dma_irq`, and `98` `menu_ui` functions.

Candidates were drawn from still-unlabeled anchors (`confidence` is null) using class/module hints, names/summaries, label tags, and decoded `string_xrefs`. Functions with existing confidence were skipped; candidates were assigned to one shard by strongest token evidence and capped at 300. Hint tokens are listed with their record counts. Empty shards have an empty JSONL and a `.ready` marker.

| Shard | Records | Matched hint tokens | `.ready` |
|---|---:|---|---|
| `raw_still` | 2 | JPEG (2) | yes |
| `fs_storage` | 0 | no evidence | yes |
| `network` | 0 | no evidence | yes |
| `audio` | 0 | no evidence | yes |
| `lens_mount` | 0 | no evidence | yes |
| `dma_irq` | 27 | interrupt/IRQ (27) | yes |
| `menu_ui` | 0 | no evidence | yes |

## Wave 3 — Job G

Joined all 420 rows whose existing `block_guess` was unknown to their distinct accessor functions and the merged functions.json labels. A proposal requires at least two distinct referrers agreeing on a normalized subsystem. A repeated exact class hint takes priority; otherwise subsystem votes come from the labeled category or the class namespace, and a proposal requires no competing subsystem with two or more referrers. Mixed evidence and one-referrer cases remain unnamed. The ignored local mmio.json now carries `page_base`, `referrer_count`, `proposed_block`, numeric `confidence`, and up to 20 `evidence_classes` strings for each previously unnamed page. These remain candidates, not confirmed register blocks.

New proposals: **4 / 420**.

| Proposed block | Pages |
|---|---:|
| `SEQUENCER/AttrUpdateTCRunMode` | 1 |
| `DISPLAY` | 1 |
| `SEQUENCER` | 1 |
| `DISPLAY/SenserDiagImageDrawerImpl` | 1 |

| Page | Proposed block | Referrers | Confidence |
|---|---|---:|---:|
| `0xf1000000` | `SEQUENCER/AttrUpdateTCRunMode` | 6 | 0.62 |
| `0xff00e000` | `DISPLAY` | 11 | 0.52 |
| `0xfff60000` | `SEQUENCER` | 4 | 0.60 |
| `0xffff0000` | `DISPLAY/SenserDiagImageDrawerImpl` | 5 | 0.62 |

**Confidence:** medium-low; agreement is based on current labels and page-level accessors, not register semantics.

## Wave 4 — Job H: record, thermal, and mode levers

> **PARTLY REFUTED — see "Wave 15 R6" and "Wave 19 Q1" below.** H2 ("no thermal references or
> threshold compares") is refuted: `0x63bed528` and `0x63bed924` carry the thermal strings and
> compares. In H1/H3, `0x6396c584` (`0x6396c230`), `0x6396d99a` (`0x6396d898`), and `0x6397e47c`
> all carry PIC `string_xrefs` (`APL`, `MARBLE`, `CLP`), and `0x63b617f4` is inside `0x63b61618`
> (`size=480`), not unmapped.

Driver: `research/deep_analysis/scripts/wave4.py --job-h`. The pinned image hash and size match.
The pass decoded all 59,400 mapped function extents, tracked direct compares and simple
literal-fed constants, checked `functions.json` string references and PC-relative string loads,
and joined the current dispatch and MMIO maps. XTF-Forge's raw string pass was also used. No
firmware bytes were changed.

### Ranked candidates

| Rank | Area | Candidate site | Finding and patch effect | Confidence / hazard |
|---:|---|---|---|---|
| 1 | H1 — possible 1,800-event gate | `0x63b61618`, compare at `0x63b616c8`, bytes `b3 f5 e1 6f`, `cmp.w r3,#0x708`. | On a `0x340` message, the handler increments a halfword at state offset `+0x5f6`. Under additional guards, `bls.w` at `0x63b616cc` returns for counts `<=1800`; above 1,800 it falls through and writes `1` to `+0x5f3` and `+0x5f4`. Raising the compare would delay those flag writes on this path. No byte path ties the flags to movie auto-stop. | **High** for local instruction flow; **low** for duration/movie meaning. Event cadence and field meanings are unknown, and the return-form branch target is outside the mapped function extent. Do not patch. |
| 2 | H1 — possible 900-event gate | `0x63b5ea64`, compare at `0x63b5ed5c`, bytes `b3 f5 61 7f`, `cmp.w r3,#0x384`. | For event `0x341`, this handler increments a halfword at `+0x6a2`; when its guard is true, `bls` at `0x63b5ed60` takes the `<=900` path, while `>900` proceeds through another status update. Changing the value would delay that local transition. No movie-stop link is established. | **High** for local instruction flow; **low** for duration/movie meaning. The event and state fields are unlabelled. Do not patch. |
| 3 | H2 — thermal shutdown | **None identified.** | Warning and shutdown text exists, but no threshold compare, gated flag, or event-post path could be tied to it. A patch effect cannot be established. | **Medium-low** for absence in current maps; removing a future-confirmed thermal gate would remove temperature protection. |
| 4 | H3 — mode/menu availability | **None identified.** | A few mode-like selectors exist, but no model/region/menu predicate was tied to an otherwise supported recording mode. No patch effect is justified. | **Low** semantic confidence for unlabelled selectors; forcing one could corrupt an unrelated state dispatch. No walled mode was considered. |

### H1 — stop-event and duration/size evidence

XTF-Forge found the strings `recording_stop_command` (`0x63ebb595`),
`recording_stop_comp_v` (`0x63ebbb86`), `recording_stop_comp_a` (`0x63ebbb9c`),
`SET_HSMOVIE_REC_TIME[%d]` (`0x63f8d2c2`), `CheckSetHSmovieRecTime` (`0x63f941df`), and
`clipDurationPtm64_low/high` (`0x63eb4ac6` / `0x63eb4af7`). It also found encoder event type-name
strings for `recording_stop_command` at `0x63ecb13e` (audio), `0x63ecb827` (`sm_output_`), and
`0x63ecc865` (video). The corresponding absolute pointer words sit in data/type metadata near
`0x646d6cec`, `0x646d6fb0`, `0x646d7080`, and `0x646da7c4`; they are not code sites. The generic
handler array at `0x646d719c` remains low-confidence as an event table, has no mapped
encoder/sequencer labels on its 1,152 exact handler targets, and XTF-Forge `re xrefs` returned
zero references to its base. These bytes establish stop-event names, not the counter-to-stop path.

The compare scan checked the requested durations (1,800 / 1,799 / 1,740 / 3,600 seconds and
54,000 / 43,200 / 45,000 / 108,000 frames) and file-size boundaries. It found 766 compares to the
candidate constant set across the mapped functions, but none connects a duration/size counter to a
recording-stop handler. Most 1,800 (`0x708`) hits are generic loop or selector code: for example,
`0x637ba5da` bytes `b6 f5 e1 6f` compare `r6` with `0x708`, after `0x637ba5c2` bytes `78 36`
advance `r6` by `0x78`; the branch at `0x637ba5de` bytes `ed d1` loops back to `0x637ba5bc`. The
paired `0x637ba60c` compare uses `0xe10` after the same `+0x78` stride. This is an indexed walk,
not an elapsed-time check. The `0x63b616c8` counter gate below is a stronger byte-level lead, but
its relationship to recording remains unproven.

At `0x6396c584` bytes `b1 f5 e1 6f` compare `r1` with `0x708`; the following branches feed a
`TBH` selector at `0x6396c5d6` bytes `df e8 11 f0`. A similar `0x708` compare at `0x6396d99a`
feeds a `TBB` selector at `0x6396d9ec` bytes `df e8 01 f0`. Both functions are unlabelled and
have no string xrefs; their values and branch shape do not identify a recording-time cap. The
4-GiB sentinel `0xffffffff` appears in 709 compare hits, but none is tied by the map or strings to
movie/file-size handling; it is too common to identify a split limit on its own. No size-limit
compare that posts a stop event was confirmed.

#### H1 event-counter leads

The `0x63b61618` function (mapped size 362, no name or string xrefs) compares the first halfword
of its `r0` message at `0x63b61668` (`33 88; b3 f5 50 7f`, `cmp.w r3,#0x340`) and branches on
equality at `0x63b6166c` (`05 d0`) to the counter path. It loads `[r4,#0x5f6]` at `0x63b6167a`
(`b4 f8 f6 35`), increments it at `0x63b6167e` (`01 33`), and stores it at `0x63b61680`
(`a4 f8 f6 35`). The caller `0x63b591c0` calls it at `0x63b591e0` (`08 f0 1a fa`) only after
the state byte `[r4,#0x64]` compares equal to 1 (`0x63b591d6`, `b8 f1 01 0f`; `bne` at
`0x63b591da`, `04 d1`, skips the call). Its outer caller `0x63bb7098` calls `0x63b591c0` at
`0x63bb7178` (`a2 f7 22 f8`). All three functions are unlabelled and have no string xrefs.

The threshold is guarded. It is reached only when `[r7+1] != 2`, `[r7] != 0`, and not both
`[r6+0x6b4] == 2` and `[r6+0xd80] == 0`; the corresponding load/branch sequence is
`0x63b616ac`–`0x63b616c2`. If the guards bypass the compare, execution goes straight to the flag
path. At `0x63b616c4` (`b4 f8 f6 35`) the handler reloads the counter, then `0x63b616c8`
(`b3 f5 e1 6f`) compares it with 1,800. `bls.w` at `0x63b616cc` (`40 f2 92 80`) branches to
`0x63b617f4` when the count is at most 1,800. That address is outside the mapped function extent;
its raw bytes `bd e8 f0 81` decode as `pop.w {r4,r5,r6,r7,r8,pc}`, but the function-map owner is
unresolved. When the count is greater than 1,800, fallthrough sets `1` at `[r4,#0x5f3]` and
`[r4,#0x5f4]` (`0x63b616d4` / `0x63b616d8`, both `84 f8 ...`). The path later resets `+0x5f6`
at `0x63b6177a` (`a4 f8 f6 35`). Thus the bytes prove a guarded event counter and a two-flag
transition, not a time unit or recording stop. Raising `0x708` would defer this transition for
some counts; it does not establish longer recording.

A sibling handler, `0x63b5ea64`, checks event IDs `0x340` and `0x341`. On the `0x341` route it
increments a halfword at `[r4,#0x6a2]` (`0x63b5ed4c` `b4 f8 a2 36`, `0x63b5ed50` `01 33`, and
`0x63b5ed56` `a4 f8 a2 36`). If `r7 == 1`, it compares that counter with 900 at `0x63b5ed5c`
(`b3 f5 61 7f`); `bls` at `0x63b5ed60` (`15 d9`) takes the `<=900` path to `0x63b5ed8e`, and
counts above 900 continue through a different status update. This is a second unlabelled event
counter, not an identified movie-duration limit.

The `+0x5f6` field is accessed in 11 mapped function extents, including the counter handler. The
other 10 are `0x6361e5ac`, `0x6398bf42`, `0x639a9978`, `0x639b3740`, `0x639b3e84`, `0x639b8f98`,
`0x63ba2dde`, `0x63ba65fc`, `0x63c1b898`, and `0x63d978ee`; they have no usable labels here, and
some access the offset as a byte while this handler uses a halfword. That prevents assigning a
global field meaning from the offset alone. No branch from either counter gate was proven to post
`recording_stop_command` or reach a movie stop handler, so neither is a patch recommendation.

### H2 — thermal evidence

The image contains `Env:THERMAL_SHUTDOWN:(%d - %d) > %d` at `0x63f950db`,
`Env:THERMAL_CAUTION:(%d - %d) > %d` at `0x63f950ff`,
`Abs:THERMAL_SHUTDOWN: %d > %d` at `0x63f951dc`,
`Abs:THERMAL_CAUTION:%d > %d` at `0x63f951fa`, plus `send THERMAL_CAUTION on/off` and
`send THERMAL_SHUTDOWN` at `0x63f95216` / `0x63f95263`. These are byte-backed strings; their
format text alone does not prove a compare. XTF-Forge `re xrefs` returned zero references to
`0x63f950db`; the local direct/literal-fed scan found no code function referring to the thermal
strings, and none of the 436 MMIO pages has a thermal/temperature candidate label. Consequently,
no threshold value, compare instruction, warning flag, hard-stop flag, or event branch can be
reported. The separate caution and shutdown names suggest two stages exist in the image, but the
bytes traced here do not prove their control flow or thresholds.

### H3 — mode/menu evidence

The map contains generic mode helpers such as `select_mode_params` (`0x6397e47c`) and
`decode_mode_to_params` (`0x638d0afc`), but neither carries recording-menu, model, or region evidence.
The enum-like selectors at `0x6396c230` and `0x6396d898` likewise have no class or string context
that ties them to mode availability. They remain unclassified and are not patch candidates. The
settled 10-bit path and other already-closed hardware-walled modes were not reopened.

**Scope:** The negative result covers the pinned image, the 59,400 existing function extents,
known dispatch/MMIO maps, and the requested constants plus conservative register-constant
propagation. It does not prove the absence of an indirect counter alias, an unanchored function,
or a runtime-created event path. The known `0x63938454` DMA-overrun hazard was not touched.

## Wave 4 — Job I: command-table attribution

Driver: `research/deep_analysis/scripts/wave4.py --job-i`. The ignored output is
`research/deep_analysis/command_table_attributed.json`; `.gitignore` now names it explicitly. The
map contains all 3,456 slots, with `row = slot_index // 3`, callback position `slot_index % 3`,
and callback offsets `+0x0`, `+0x4`, and `+0x8`.

| Contiguous row cluster | Category / class | Exact mapped functions | Result |
|---|---|---:|---|
| `0–1151` | Unattributed | 1,152 | Every `handler_name`, `category`, and `class_hint` is null in the current join. No subsystem cluster can be assigned. |

The 1,152 mapped handler targets are unique exact starts in `functions.json`; none carries a
`name`, `name_candidate`, `category`, or `class_hints` entry. The other 2,304 slot targets consist
of 2,223 success stubs and 81 thunk destinations without an exact function start. Callback
resolution is entirely at `+0x8`: all 1,152 `+0x0` entries are success stubs; `+0x4` has 1,071
success stubs and 81 unresolved thunk destinations; all 1,152 `+0x8` entries resolve to mapped
functions. This is positional evidence only; the bytes and current labels do not identify these
positions semantically as enter/handle/exit.

Wave 3 Job D byte evidence divides the array into 32 consumer slices of 36 rows each. For consumer
group `g = 0..31`, its contiguous rows are `36*g .. 36*g+35`; each slice has 36 mapped `+0x8`
targets and 72 remaining callback slots without exact mapped functions. All 32 slices are
unattributed by subsystem/class. The cluster report therefore remains one all-unattributed range,
with the 32 structural slices preserved as row metadata in the generated map.

**Confidence:** high for slot arithmetic, callback offsets, unique function-start joins, and
row-slice counts; none for subsystem/state names. The requested join cannot name which camera
states these handler triads serve until those 1,152 handler functions receive usable labels.

## Wave 5 — record-cap trace

> **PARTLY REFUTED — see "Wave 10", "Wave 15 R4/R6", and "Wave 19 Q1" below.** Retracted negatives:
> `SET_HSMOVIE_REC_TIME[%d]`, `CheckSetHSmovieRecTime`, and `clipDurationPtm64_low/high` all have
> mapped owners (`0x63be403c`, `0x63be61c0`, `0x6366f1f4`); `0x63b617f4` is inside `0x63b61618`;
> `0x63dc09d0`, `0x63b2dd70`, and `0x63b2deac` are exact mapped functions; `0x64738ed0` sits in a
> struct at `0x64738ec0` with 5 PIC refs. Verdict B (`NOT CONNECTED`) survives on corrected evidence.

Image: `av-cam.bin`, 18,449,784 bytes, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, base `0x635c6000`.
The hash was checked before the byte reads. `scripts/wave5.py` reproduces the mapped call-site,
field-offset, and string-xref checks. XTF-Forge's research command could not open its local
database, and its native disassembler reported that the hub runtime is not enabled; the trace
therefore uses the repository venv's Capstone 5.0.7 and the pinned raw image. The result agrees
with Wave 4 H1 and does not contradict docs/03, docs/06, or docs/09.

### T1 — event source and cadence

The byte-verified local handler path is:

| Edge | Byte/map evidence | Confidence |
|---|---|---|
| `0x63bb7098 -> 0x63b591c0` | Direct call at `0x63bb7178`, bytes `a2 f7 22 f8`. | **High** for the call. |
| `0x63b591c0 -> 0x63b61618` | At `0x63b591d6`, `b8 f1 01 0f` compares `[r4+0x64]` with 1; `04 d1` at `0x63b591da` skips the call unless equal. The call is `08 f0 1a fa` at `0x63b591e0`. | **High** for the guarded call; **low** for any recording meaning of the state byte. |
| `0x63b591c0 -> 0x63b5ea64` | Direct call at `0x63b593ba`, bytes `05 f0 53 fb`; the caller sets `r8=0x12` at `0x63b593b6`. | **High** for the call; no HSmovie meaning established. |
| Incoming dispatch to `0x63bb7098` | `functions.json` shows no direct callers and `in_table:false`. A data word at `0x64738ed0` is `0x63bb7099` (Thumb pointer); no dispatch table is attributed at that address, and no attributed command-table handler resolves to `0x63bb7098`. | **Low / unresolved indirect edge.** The pointer word alone does not identify its owner or invocation cadence. |

The candidate `0x340`/`0x341` construction sites do not close that incoming edge. At
`0x636c6cc4` / `0x636c6cd0`, code loads the constants and calls `0x636c5bc0`. That helper builds a
16-byte record: its first halfword comes from the two byte stores at `0x636c5be6` / `0x636c5bea`,
while the caller's `0x340` / `0x341` argument is copied to record offset `+0xe` by
`0x636c5bfc` (`ad f8 0e 70`). The counter handler reads its event id from the *first* halfword
(`ldrh r3,[r6]` at `0x63b61666`), so these queue records are not byte-proven messages for that
handler. The queue helper's direct mapped edge ends at `0x636c5ab0`; the mapped direct-call graph
from this sender does not reach `0x63b591c0`.

Two other sites pass the ids directly in `r0` to unanchored `0x63b2dd70`: `0x63b34b5c` passes
`0x340` at `0x63b34b8a` / `0x63b34b90`, and `0x63b2f08c` passes `0x341` at `0x63b2f0de` /
`0x63b2f0e8`. The helper is outside the function map. Its bytes loop over 0x62 pointer entries
(`cmp r7,#0x62` at `0x63b2ddaa`) with a call to unanchored `0x63ad4b28`, then call
`0x63d4686e`, `0x63b2b7a8`, `0x63dac5ec`, and unanchored `0x63b2deac`. No byte or map edge from
this helper reaches `0x63bb7098` or `0x63b591c0` in the mapped direct-call graph; its exact higher-level role remains
unconfirmed. The call edges to `0x63b2dd70` and the helper's decoded calls are **high confidence**;
the missing connection from this helper to the counter dispatcher is **unproven**, and its
higher-level semantics remain low confidence. These sites are not evidence of a periodic post.

**Cadence is unresolved.** No proven poster feeds the handler path, so the 1,800 and 900 values
cannot be converted to seconds or frames. The incoming callback slot is unowned, and there is no
verified timer period, frame/vsync source, or recording-state string xref on the candidate senders.

### T2 — threshold, flags, and stop path

The previously reported compare bytes recheck at `0x63b616c8`: `b3 f5 e1 6f` is
`cmp.w r3,#0x708`. `bls.w` at `0x63b616cc` (`40 f2 92 80`) returns to `0x63b617f4` for counts
`<=1800`; above 1800 falls through to byte stores of 1 at `0x63b616d4` and `0x63b616d8`
(`+0x5f3` and `+0x5f4`). `0x63b617f4` is outside the mapped extent of `0x63b61618` (size 362,
ending at `0x63b61782`); its bytes `bd e8 f0 81` decode as `pop.w {r4,r5,r6,r7,r8,pc}`. The
owner is therefore **unmapped/unresolved**, not a proven second handler. The `>1800` continuation
stays in `0x63b61618`: it calls `0x63b615a8` at `0x63b61754`, calls `0x63b63ac4` at
`0x63b6175e`, sets `[r4+0x80]`, clears the halfword at `+0x5f6` at `0x63b6177a`, and returns at
`0x63b6177e`. Those two helpers have no mapped callees or string xrefs. No stop command or encoder
stop routine is reached in this byte-visible path. **Confidence: high** for both direct call edges
and the local stores/return; helper semantics beyond their mapped bodies remain unproven.

The direct-offset scan finds one potentially relevant `+0x5f3` read at `0x63bb63c0`:
`97 f8 f3 35` loads a byte from `[r7+0x5f3]`, then `84 f8 66 30` copies it to an output record's
`+0x66`. It does not branch on the value. Its mapped caller is `0x63bd5f40`, which next calls
`0x63bb6554` and unanchored `0x63dc09d0`; the source pointer passed in `r1` is global-derived in
that caller, and aliasing it to H1's `r4` state pointer is not proven. **Confidence: high** for the
direct calls at `0x63bd5f9a`, `0x63bd5fa4`, and `0x63bd5fae`; **low** for any behavior behind the
unmapped `0x63dc09d0` target. The generic accessor at
`0x63c1b898` reads and writes offsets `+0x5f3`, `+0x5f4`, and `+0x5f6` as alternating byte/key
pairs; it does not establish those offsets as stop flags. The direct-offset scan also finds
`+0x5f4` reads in `0x635d6230`, `0x6361a3ec`, `0x6361a46c`, `0x63740220`, `0x63740b04`,
`0x6374d73c`, `0x637d15d8`, `0x6383dcbe`, `0x639345d8`, `0x6398c32a`, `0x639b8f98`,
`0x63a53978`, `0x63ba65fc`, `0x63bbcc34`, `0x63be6f0c`, `0x63c1b898`, `0x63cb1086`, and
`0x63d2b150`. Those are raw offset matches; their base-pointer identity with the H1 object is not
established. No reader-to-recording-stop edge is proved.

The `+0x5f6` field is not exclusively the H1 counter. In addition to its halfword increment and
two zero stores in `0x63b61618`, direct accesses occur in ten other mapped functions; some use
byte width. `0x6361e5ac` initializes a run of bytes including `+0x5f6` to `0xff` (`ff 23`,
`movs r3,#0xff` at `0x6361e688`, followed by byte stores through `0x6361e6c0`), not zero. The
other ten mapped functions are `0x6361e5ac`, `0x6398bf42`, `0x639a9978`, `0x639b3740`,
`0x639b3e84`, `0x639b8f98`, `0x63ba2dde`, `0x63ba65fc`, `0x63c1b898`, and `0x63d978ee`.
`0x639a9978`
copies a byte from its stack frame into `+0x5f6`; `0x639b3740` / `0x639b3e84` copy halfwords;
`0x63d978ee` copies a byte field. `0x63ba2dde` writes byte 0 or 1 depending on a branch after
reading `[r4+0x1b5]`
(`0x63ba2e54` / `0x63ba2e5e`), without a byte-proven record-start label. The in-handler zero at
`0x63b6169c` is also guarded by state bytes, not a named start/open event. **No reset at a proven
record-start event was found**, and the mixed-width writes weaken a single global field meaning.

`0x63938454` is absent from the mapped direct-call closure of the counter handlers and candidate
senders. It was not modified.

### T3 — HSmovie cross-check

The mapped string xref list has no owners for `SET_HSMOVIE_REC_TIME[%d]` (`0x63f8d2c2`) or
`CheckSetHSmovieRecTime` (`0x63f941df`); the same is true of the `recording_stop_*` and
`clipDurationPtm64_*` anchors. The `+0x6a2` direct-offset scan finds 21 accesses across 16
functions, including the `0x63b5ea64` counter handler and unrelated byte/halfword accesses. On
event `0x341`, the handler increments the halfword at `+0x6a2` (`0x63b5ed4c`, `0x63b5ed50`,
`0x63b5ed56`) and tests `r7 == 1` at `0x63b5ed52`; only then does it compare against 900 at
`0x63b5ed5c` (`b3 f5 61 7f`). No verified HSmovie state link reaches this guard. The high-speed
interpretation remains unsupported.

### Verdict B — NOT CONNECTED

The bytes prove two guarded event counters and local state transitions; they do not prove elapsed
recording time, a cadence, or an automatic stop. The event-source chain breaks at the unowned
callback slot `0x64738ed0 -> 0x63bb7098` (**low confidence / indirect**), and the flag-reader chain
ends at a record-copy path with an unanchored downstream helper (**unproven stop edge**). Static
string references do not bridge either chain to the movie-stop names. No patch site is justified.

A read-only runtime trace would need to capture: (1) the callback/queue target and timestamps for
messages whose first halfword is actually `0x340` or `0x341`; (2) the handler arguments and
`[state+0x64]`; (3) `[state+0x5f6]`, `[state+0x5f3]`, and `[state+0x5f4]` with the identity of the
state pointer; (4) any resulting stop-event post or encoder/sequencer stop dispatch; and (5) on
the `0x341` path, `[state+0x6a2]`, `r7`, the active mode, and timestamp deltas. This is needed to
settle both event cadence and whether the flags cause a stop.

## Wave 6 — `av_command_table` at `0x64739ca0`

Driver: `research/deep_analysis/scripts/wave6.py`. The pinned image hash was rechecked before use.
The record bytes verify a 16-byte stride and field offsets `command_id +0`, handler pointer `+4`,
flag word `+8`, and checker pointer `+12`, all little-endian 32-bit fields. The 322 records are
not sorted by ID, confirming that the ID is explicit rather than derived from the row index. IDs
are unique and span `0x4000` through `0x4161`; the half-open array range is
`0x64739ca0..0x6473b0c0` (last record begins `0x6473b0b0`). The flag values are 276 zero and 46
one. All eight supplied ID/handler/checker/flag tuples match. The image stores handler values as
odd Thumb pointers; the supplied handler addresses are the corresponding even instruction
addresses. Checker values are emitted as encoded in the table. Output is the ignored local
`research/deep_analysis/av_command_table.json`.

### K2 — target anchors and batches

The distinct set contains 533 handler/checker targets. All 533 now resolve to function starts in
`functions.json`; 215 starts were absent from the prior map and were added after their first bytes
decoded as a PC-literal-load wrapper (200), `bx lr` return stub (8), or `movs` / `bx lr` success
stub (7). The other 318 were already mapped. None had a non-null confidence or an existing name,
so none was excluded for that reason. `batches/avcmd.jsonl` contains 300 distinct targets and
`batches/avcmd2.jsonl` contains 233; both corresponding `.ready` markers were written. Each record
uses the Wave 1 seven-key schema and lists command IDs by handler/checker role.

### K3 — flag and indexed consumer

**K3a (low confidence / semantics unresolved):** The bytes establish only a 0/1 flag word at `+8`.
Both flag groups have non-null handler and checker pointers; flag 0 is not a “checker absent” value.
There is no verified consumer yet to show whether the flag gates a checker, changes dispatch, or
marks command permissions. Sample pairs do not reveal a consistent meaning: for flag 1, command
`0x4002` handler `0x63be403c` stores the request byte to the state location formed for offset
`+0x110`, and checker `0x63be61c0` reads that location after comparing its input with 1. For flag 0,
command `0x4000` checker `0x63be6120` also compares its input with 1 after a helper call. These
examples show checker behavior, not a flag-dependent branch. The flag’s operational meaning
remains unresolved.

**K3b (unresolved):** The Wave 6 scan found no exact table-base literal in mapped code, no
PC-relative literal whose loaded value or relative addend resolves to `0x64739ca0`, and no
same-register MOVW / MOVT pair constructing that address. It therefore does not establish an
indexed consumer, ID lookup method, ID bound, or consumer site. No runtime registrar/write loop was
identified. The records are already present at this address in the pinned file image, establishing
static prepopulation only; this does not prove that startup code never rewrites them. This result
is separate from the `0x646d719c` event-handler table in Wave 3/4. The bounded scan is high
confidence for checked mapped function extents and low confidence as a claim that no unanchored
consumer exists.

The Wave 6 bytes do not contradict docs/03, docs/06, or docs/09; those documents do not identify
this distinct command table or claim its consumer / registrar is known.

### K4 — command-ID map and a whole-image reachability scan (post-wave-6)

Driver: `research/deep_analysis/scripts/fold_av_names.py`, which joins the Wave 6 table to the
merged labels and emits the ignored local `av_command_map.json` plus the committed
`AV_COMMANDS.md`.

**The 533 new names carry no information.** All 322 handler and 322 checker names are ID-derived
placeholders of the form `av_cmd_<id>_handler` / `av_cmd_<id>_check`, so a command-ID → name map
restates the table. Category assignment is equally uninformative: 296 of 322 records land in
`rtos`, 25 in `sequencer`, 1 in `power`. The informative label content is the summary text, which
describes 240 handlers as storing a byte or word to a state-struct offset and many checkers as
validating a specific field offset (`0x214`, `0x7fc`, and similar). 11 handler summaries and 115
checker summaries describe a stub. 120 of 322 records mention at least one hex offset in prose.
`AV_COMMANDS.md` therefore tabulates summaries and prose-derived offset hints rather than names,
and marks the hints as unverified. Extracting those offsets by static decode is Wave 7 Job L2.

**Reachability (byte scan over the whole image, all alignments, not only mapped code).** The
32-bit value `0x64739ca0` occurs zero times anywhere in the image, and no word-aligned word points
into the table interior `0x64739ca0..0x6473b0c0`. The table is thus reached neither by a stored
pointer nor by any literal-pool entry, which extends the Wave 6 K3b negative from mapped code to
the entire image: the address must be computed at runtime, or its consumer is not in this image.
The base `0x646d719c` likewise occurs zero times, but exactly two aligned words point into that
array's interior — `0x646d766c` stored at `0x63ea5c7c` (base + `0x4d0`, slot 308) and `0x646d7300`
stored at `0x63f68368` (base + `0x164`, slot 89). The nearest referenced anchor at or below the
command table is `0x647390a0`, displacement `+0xc00`, with a single reference stored at
`0x6475dfc0`; the `0x646c28xx` and `0x64738exx` anchor clusters below it are single-reference data
pointers of unestablished relevance.

These are negative results about stored 32-bit words only. They do not exclude split or computed
immediate construction, an `ADR`/`ADD pc` short-range reference, a base-plus-displacement load
through a region pointer, or the address arriving as a call argument. High confidence as a claim
about stored words (exhaustive scan); it is not a claim that no consumer exists.

## Wave 7 — table reachability and per-command offsets

Driver: `research/deep_analysis/scripts/wave7.py`. The pinned image hash was rechecked before use.
An earlier Codex-authored draft of this script disassembled all 59,615 mapped functions before
performing any analysis, did not finish, and produced nothing; the committed script decodes only
the 644 handler/checker targets and uses byte-pattern search in place of disassembly sweeps.

### L1b — immediate construction (negative, self-validated)

No `MOVW`/`MOVT` encoding of either address half exists anywhere in the image, for any destination
register `r0`-`r12`: `0x9ca0` / `0x6473` for the command table and `0x719c` / `0x646d` for the
`sfmc_enc` array all return zero byte-pattern hits. The search enumerates the Thumb-2 T3 `MOVW`
and T1 `MOVT` encodings (`imm16 = imm4:i:imm3:imm8`, `hw1 = 0xF240`/`0xF2C0 | i<<10 | imm4`) for
each register and matches exact bytes, so it covers cross-register pairs and unmapped regions,
both outside the Wave 6 same-register/mapped-code scan. The script self-tests the encoder by
reproducing the bytes of real `MOVW`/`MOVT` instructions in the image (12 matched, 0 mismatched);
a zero result is therefore a property of the image, not of a broken encoder. High confidence.

### L1a — withdrawn, and a method warning

An L1a attempt asked whether any anchor whose displacement to the table is encodable
(`<= 4095`) is a literal-pool entry, by disassembling a 4 KB window before each candidate. It
reported zero, but a positive control — rediscover 12 known PC-relative literal loads sampled from
`functions.json` extents — **failed 12 of 12**. A window starting at an arbitrary address desyncs,
and capstone stops at the first undecodable pair, so the scan returned a false negative. The same
defect invalidates whole-image linear sweeps: `md.disasm(img, BASE)` terminates at the first data
byte, and an earlier sweep that appeared to show "no `MOVT` anywhere in the firmware" was
truncated and must not be cited. Any revived L1a must build its literal map from known function
extents. No L1a conclusion is supported by this wave.

### L1 reframing — the runtime address is probably not the flash VA

The table's own records store flash VAs (record 0 is `0x4000`, `0x63be4c71`, `0x0`, `0x63be6121`),
confirming `0x635C6000` as the correct base for code pointers. A zero-based reading was tested and
refuted: neither file offset `0x1173ca0` nor `0x111119c` occurs as a word anywhere.

However, the literals that code actually loads are low addresses — `0x8ccc6c`, `0x910042`,
`0xbd6fa4`, and a per-command ascending series from about `0x00a1b730` — all below the code base
and within the image size. Code runs at `0x635C6xxx` while the data it dereferences lives in a low
RAM region. The most economical explanation of a flash VA that appears nowhere in any form is that
const data is copied flash-to-RAM at init by a *region* copy, and the dispatcher indexes the RAM
copy at `ram_dest + (0x64739ca0 - region_start)`, so the exact VA is never materialized. This is a
hypothesis, not a result. The decisive next test is to locate the boot-time copy/region descriptor
table, recover the flash-to-RAM delta for the region containing `0x64739ca0`, and search for the
table's RAM address. Until then the consumer remains unidentified and the Wave 6 K3b question open.

### L2 — per-command store offsets

All 644 targets decoded: 311 non-stub handlers and 11 stubs, 207 non-stub checkers and 115 stubs,
consistent with the summary-derived stub counts in K4. Handler stores number 485 word, 337 byte,
and 53 halfword. 581 distinct offsets are written, spanning `-0x4` to `0x998`; 66 offsets are
written by more than one command. The two hottest are `0x540` and `0x541`, each written by 41
different commands, followed by `0x0` (26), `0x4` (22), `0x8` (15) and `0xc` (12). Output is the
ignored local `av_command_offsets.json`.

**Unreliable field — state base.** The `state_base_src` field must not be trusted. Register
provenance is tracked only through single `LDR`/literal steps, and for 289 handlers it resolves to
a literal that is *distinct per command* and ascends monotonically (`0x00a1b730`, `0x00a1b7fa`,
`0x00a1b8c2`, ...). Those are far more likely per-command descriptor or debug-string pointers —
the K4 summaries describe many handlers as "stores byte, optional debug log" — than a state struct
base. The offsets themselves come from each store's own displacement and are unaffected. Whether
the 322 commands share one state struct is therefore still unresolved, and the ascending series
near `0x00a1b730` is a separate lead worth identifying.

### L3 — flag semantics (still unresolved)

The contingency numbers do not separate the groups. Checker stubs: flag 0 is 106 stub / 170
non-stub (38%), flag 1 is 9 / 37 (20%). Handlers that store: flag 0 259 of 276, flag 1 44 of 46.
Offset band of the highest offset written: flag 0 is 167 high / 68 mid / 24 low / 17 none, flag 1
is 33 / 4 / 7 / 2. Both groups are dominated by the same shape — a word store to a high offset
through a non-stub handler — and the flag-1 sample (46) is too small for the modest stub-rate
difference to carry weight. No verified consumer reads the `+8` word, so its meaning stays
unresolved, as in Wave 6 K3a. Settling it needs the L1 consumer, not more sampling.

## Wave 8 — flash-to-RAM mapping and the dispatcher

Driver: `research/deep_analysis/scripts/wave8.py`; all new decoding starts at entries in
`functions.json`. Startup verified branch `deep-analysis` and the firmware SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. The validated `litmap.py`
self-test printed `SELFTEST PASS`; build reported 129,257 loads and 102,215 distinct values.

### M1 — bounded literal-use scan; no region map found

The scan used the existing map, not a fresh image sweep: 132 distinct flash-VA literal values,
253 load sites in 183 decoded functions. Positive control passed: it decoded the known literal
load at `0x646b777c` from function start `0x646b7424` and recovered pool value `0x6375af3d`.
Literal-site use buckets were 18 call-argument candidates, 9 destination-like, 6 single-pointer,
and 220 other. “Call-argument candidate” is a syntactic classification, not proof of a copy.

The clearest repeated candidate is function `0x63ad43f4`: its literal loads, adjacent immediate
arguments, and calls to `0x63ad5840` give these triples (source at the LDR-literal pool value;
destination from `r4 + displacement`; length from `movs r2,#0x20`):

| src | dst | len | evidence (source load / destination add / length immediate / call) |
|---|---|---:|---|
| `0x64722b34` | `0x643a6914` | `0x20` | `0x63ad4422 / 0x63ad442a / 0x63ad4428 / 0x63ad4432` |
| `0x64722b54` | `0x643a6934` | `0x20` | `0x63ad4436 / 0x63ad443a / 0x63ad4438 / 0x63ad443e` |
| `0x64722b74` | `0x643a6954` | `0x20` | `0x63ad4442 / 0x63ad4446 / 0x63ad4444 / 0x63ad444a` |
| `0x64722b94` | `0x643a6974` | `0x20` | `0x63ad444e / 0x63ad4452 / 0x63ad4450 / 0x63ad4456` |
| `0x64722bb4` | `0x643a6994` | `0x20` | `0x63ad445a / 0x63ad445e / 0x63ad445c / 0x63ad4462` |
| `0x64722bd4` | `0x643a69b4` | `0x20` | `0x63ad446a / 0x63ad4466 / 0x63ad446c / 0x63ad446e` |

These are six adjacent source blocks from `0x64722b34` through `0x64722bf4`, sent to fixed
destinations in the flash VA range `0x643a6914` through `0x643a69d4`. The arguments have a
copy-like shape, but callee `0x63ad5840` was not independently established as a copy routine.
None of these source ranges contains `av_command_table` at `0x64739ca0`; no RAM destination or
region descriptor array was recovered. This is a bounded negative for the literal-use sites and
direct call shapes examined, not proof that no descriptor-driven or non-literal copy loop exists.
No table RAM address or RAM delta can therefore be computed. The six calls and the 18 syntactic
call-argument sites are the identified uses relevant to copy triage; remaining literal sites stay
in their conservative categories above.

With no region descriptor recovered, the remaining table-reachability explanations are ranked
weakly: (1) a pointer arrives in a call argument or global established by an unmapped caller;
(2) the consumer is in another core/image that shares this table or its copy; (3) this table is
unused in this firmware build. The ranking reflects only that the mapped literal scan found no
table address and no copy region; it is not positive evidence for any hypothesis. To settle (1),
identify the indexed consumer and trace incoming arguments/callers through the unmapped boundary.
To settle (2), map the companion core/images and find a consumer using the same 16-byte record
shape or a shared-memory pointer. To support (3), establish the full set of firmware images and
show no consumer/reference path across them; static absence in this image alone is insufficient.

### M2 — dispatcher unvalidated

The initial M2 positive control failed because the script read consecutive byte offsets rather
than the four fields at `+0,+4,+8,+12`. Per the scan rule, that line was stopped; no indexed
consumer scan was run and no dispatcher conclusion is supported. The `0x40xx`, `+4` handler,
16-byte stride, and literal-322 sites remain unexamined in Wave 8. The control result is **FAIL**.

### M1 corrections and a validated three-way negative (post-wave-8 verification)

The Wave 8 M1 lead was checked by disassembling the cited function, and three of this wave's
premises need correcting.

**The six "copy triples" are string copies, not a region copy.** Callee `0x63ad5840` is a bounded
string copy: it moves bytes with `ldrb r6,[r3],#1` / `strb r6,[r0],#1` and terminates on NUL via
`cbz r6`, with `r2` as a maximum. The six `bl` sites therefore copy at most `0x20` bytes each and
stop at a NUL; they are not a flash-to-DRAM region map. Wave 8 was right not to claim the callee
was a copy routine. This lead is closed.

**The destinations are RAM inside the image's VA span.** `0x63ad43f4` builds `r4 = 0x643a680c`
with `movw r4,#0x680c` / `movt r4,#0x643a` and then forms each destination as `add.w r0,r4,#imm`
(`0x108`, `0x128`, ... giving `0x643a6914` onward). Those addresses read as all zeros in the image,
so `0x643a6xxx` is zero-filled, writable RAM that falls inside the nominal VA range rather than
flash content. The flash/RAM split is thus not simply "0x635C6000+ is flash, 0x200000-0x1200000 is
DRAM".

**`MOVW`/`MOVT` is a primary addressing idiom here, and `litmap` cannot see it.** The function above
uses `movt r4,#0x6469` and `movt r4,#0x643a` directly. `litmap.py` records only PC-relative literal
loads, so every MOVW/MOVT-constructed address is invisible to it. The Wave 8 kickoff's claim that
the 132 flash-VA literals are the "complete candidate set" for a copy source was therefore wrong:
it is complete only for literal-pool references. Any future scan must cover both idioms.

**The strengthened negative.** The correction above makes the MOVW/MOVT result load-bearing, so it
was re-run with positive controls against halves now known to be present. `MOVT #0x6469` returns 23
hits including the known site `0x63ad43fe`, and `MOVT #0x643a` returns 200 hits including the known
site `0x63ad4424`; the controls pass. `MOVT #0x6473` and `MOVT #0x646d` each return **zero** hits
across all destination registers `r0`-`r12`. Because `ADD` imm12 tops out at 4095 and
`0x64739ca0 - 4095 = 0x64738ca1` is still in the `0x6473` page, any construction of the table
address requires `MOVT #0x6473`. No code in this image constructs an address in the `0x6473xxxx` or
`0x646dxxxx` pages at all.

Three independent, separately controlled mechanisms are now all negative for both tables: the
address is never a stored 32-bit word (exhaustive byte scan, any alignment), never a literal-pool
value (validated `litmap`), and never built by `MOVW`/`MOVT` (byte-exact, encoder and search both
controlled). Meanwhile the same idioms are used heavily for neighbouring pages — 200 `MOVT` hits
for `0x643a` alone — so the absence is a property of these two pages, not of the compiler's style.

This substantially raises Wave 8's hypothesis (2): the consumer of `av_command_table` is most
likely not in this image, with the table read by another core or DMA engine, or reached only
through a pointer originating outside the mapped code. It is now low-probability that a consumer
exists in this image and was simply missed by all three scans. Confirming this requires the
companion images or a live RAM trace; static analysis of `av-cam.bin` alone has been exhausted on
this question.

## Wave 9 — PC-relative addressing: the dispatcher, and real command names

Drivers: `research/deep_analysis/scripts/picmap.py` and `scripts/av_names.py`.

### The mechanism every prior wave missed

This firmware is position independent. Code does not hold absolute data addresses; it loads a
PC-relative *offset* from a literal pool and adds PC:

```
0x63be403c  ldr r2, [pc, #0x24]   ; literal = 0x00a1b730   <- an offset, not an address
0x63be4040  add r2, pc            ; r2 = 0x00a1b730 + (0x63be4040 + 4) = 0x645ff774
```

Resolution rule: for `add rD, pc` at site `A` following `ldr rD,[pc,#imm]` with value `V`, the
target is `V + A + 4`. `LDR` literal aligns PC to 4; the `ADD` does not.

This retrospectively explains Waves 6-8 completely. The command table's absolute address is never
a stored word, never a literal-pool value, and never built by `MOVW`/`MOVT` because absolute data
addresses are never materialised anywhere in this image. All three earlier negatives were true and
all three were beside the point. The "ascending per-command literal series near `0x00a1b730`"
flagged in Wave 7 was simply PC-relative offsets ascending with the handlers' own addresses; it is
not a descriptor array.

`picmap.py` resolves 86,214 PC-relative references to 31,571 distinct targets. Its self-test
reproduces a hand-recomputed resolution and requires that resolved pointers yield printable C
strings — 1,850 do, which a wrong PC rule would not produce.

### The dispatch layer (answers Wave 6 K3b)

`0x64739ca0` is referenced from four sites: `0x63bdf984`, `0x63be4aec`, `0x63be5868`, `0x63be58e2`.

**`0x63bdf97c` — command-ID to index lookup.** A linear scan: index in `r3`, `r1 = r3 << 4`
(16-byte stride confirmed), `ldrh r2,[r2,r1]` reads the command id as a **halfword** at `+0`,
compares against the requested id, and on no match increments and tests `cmp.w r3, #0x142` — a hard
bound of **322**, matching the record count exactly. On failure it logs and returns `0xFFFF`. So the
lookup is a linear scan with an explicit 322 bound, not a hash or a positional index.

**`0x63be5850` — the dispatcher.** It calls the lookup, rejects `>= 0x142`, forms the record at
`table + index*16`, then:
```
ldr  r3, [r5, #0xc]   ; checker pointer (+12)
ldrb r1, [r5, #9]     ; the byte at +9
blx  r3               ; checker(arg, byte@+9)
ldr  r3, [r5, #4]     ; handler pointer (+4)
blx  r3               ; handler(arg)
```
The checker runs **first**, receiving the `+9` byte as its second argument; the handler runs only
after. This is the dispatch path for all 322 commands.

**`0x63be4adc` — the `+9` byte is runtime state.** It looks up an id and executes
`strb r2,[r3,#9]` with `r2 = 1`, writing 1 into byte `+9` of the record. So the 4-byte field Wave 6
read as a word at `+8` is really at least two bytes: the static flag at `+8` (276 zero / 46 one in
the image) and a separate runtime-mutable byte at `+9` that this function sets and the dispatcher
feeds to the checker. Wave 6's `+8` word reading was not wrong about the bytes, but the field is not
a single word, which is why L3's contingency tables could not separate the groups — they were
testing the wrong byte.

**A second, previously unknown table.** `0x63be58a2` parses a command id from a packet
(`(byte[3] << 8) | byte[2]`), subtracts `0x4000`, bounds it with `cmp.w r8, #0x162` (354, the full
id span `0x4000..0x4161`), then computes `r8 = r8 * 5` and reads `ldrb r5,[r6,#4]` from a
PC-relative base. That is a **5-byte-stride attribute table indexed directly by `id - 0x4000`**,
distinct from the 16-byte record table and not previously identified. Its base and contents are not
yet dumped.

`0x646d719c` (the `sfmc_enc` array) resolves from 12 sites spaced exactly `0x1b0` apart
(`0x636966ba`, `0x63696a22`, `0x63695fea`, ...), a strided access pattern worth its own pass.

### Real command names and parameter names

Resolving the debug strings each handler and checker references gives the firmware's own names.
493 of 644 targets carry strings. `AV_COMMAND_NAMES.md` (committed) holds the map: **269 of 322
commands have a recovered name**, 207 have a checker function name, and 207 have parameter names.
Name prefixes: `SET` 211, `PID` 45, `ZOOM` 3, `FOCUS` 2, and singletons including `BRACKET` and
`FATAL`. The subsystem tag in the error strings is `LiroSeq`, matching the existing `liro` batch.

Examples, all firmware strings rather than inferred labels:

| ID | name | checker fn | parameters |
|---|---|---|---|
| `0x4000` | `SET_MOVIE_FORMAT` | `CheckSetMovieFormat` | `mov_size_req`, `frate_req`, `mov_aspect_req`, `mov_sizeh_req`, and proxy/raw fields |
| `0x4002` | `SET_HSMOVIE_REC_TIME` | `CheckSetHSmovieRecTime` | `hsrec_time` |
| `0x4003` | `SET_ZM_DRIVE` | `CheckSetZoomDrive` | `zoom_speed`, `zoom_drive`, `zoom_trigger` |
| `0x400c` | `SET_WB_MODE` | `CheckSetWBMode` | `wb_mode`, `wb_adjust_LB`, `wb_adjust_CC`, `wb_color_temp` |
| `0x400e` | `SET_DRIVE_MODE` | `CheckSetDriveMode` | `drive_mode`, `drive_speed`, `burst_count_max` |

The `0x4000` handler string enumerates `size`, `fr`, `asp`, `sizeh`, `proxy`, `proxysize`,
`proxyfr`, `raw`, `rawsize` — the movie-format control surface, with its own parameter checker.
These supersede the ID-derived placeholders recorded in K4; `AV_COMMANDS.md` is now the weaker
document of the two.

### What this changes

Every prior "no reference exists" conclusion in this project was reached with scans that could not
see PC-relative addressing, which is this image's primary data-addressing idiom. Any such earlier
negative should be re-tested with `picmap.py` before being relied on. In particular the Wave 8
conclusion that the consumer is "most likely not in this image" is **withdrawn**: the consumer is
`0x63be5850`, in this image, reached by the mechanism the scans were blind to.

## Wave 10 — re-opening the two closed questions with PC-relative xrefs

Driver: `research/deep_analysis/scripts/picxref.py`. Both questions were closed using scans that
could not see PC-relative addressing, so their evidence was re-examined rather than their verdicts
assumed.

### Control — the gap in Wave 5 is closed

Wave 5 recorded that "the mapped string xref list has no owners for `SET_HSMOVIE_REC_TIME[%d]`
(`0x63f8d2c2`) or `CheckSetHSmovieRecTime` (`0x63f941df`)", and its Verdict B chain broke there.
Both owners resolve immediately once PC-relative references are followed: `0x63f8d2c2` is
referenced from `0x63be4058` inside handler `0x63be403c`, and `0x63f941df` from `0x63be61de`
inside checker `0x63be61c0` — the command `0x4002` pair. The missing-owner finding was an artifact
of the scan, not a property of the firmware. This serves as the positive control for this wave.

### The single shared request state struct at `0x645ff774`

Wave 7's L2 could not identify the handlers' state base and flagged 289 "distinct" literal bases as
unreliable. They are one struct. Every such literal is a PC-relative offset that resolves to the
same address: command `0x4002` uses `0xa1b730 + 0x63be4044` and command `0x4003` uses
`0xa1b7fa + 0x63be3f7a`, both giving **`0x645ff774`**. The offsets Wave 7 extracted (`-0x4`
through `0x998`) are offsets into this one `LiroSeq` request struct, and the "ascending series" was
never a descriptor array. Wave 7's offset data is therefore usable as a single-struct field map;
its `state_base_src` field remains wrong and should be ignored.

### `SET_HSMOVIE_REC_TIME` — stored, with no consumer that forms the base

Handler `0x63be403c` reads the request byte at `+8` and executes `str.w r1,[r2,#0x110]`, so
`hsrec_time` is a 4-byte field at **`0x645ff774 + 0x110` = `0x645ff884`**. Unlike the format
commands it posts no event; it stores and logs only.

Across every function that forms the `0x645ff774` base PC-relatively, `+0x110` has **one write and
zero reads**. No code that constructs this base consumes the stored high-speed record time.

**Limitation, stated plainly:** `picxref.py` tracks only functions that form the base themselves,
following register copies and displacement adds within one function. A consumer that receives the
struct pointer as a call argument, reads it through a saved global, or is reached by a tail call
would not appear. This is therefore a bounded negative over base-forming functions, not a proof
that nothing reads `hsrec_time`. It does narrow the remaining search to pointer-passed consumers,
which is a far smaller problem than Wave 5 faced.

The `~29-minute` limit remains **not connected**, as in Verdict B. What changed is that the chain
no longer breaks at an unattributable string: the field, its address, its width and its writer are
now known, and the next step is a defined one — find who receives `0x645ff774` as an argument.

### `SET_MOVIE_FORMAT` — the command layer exposes no bit-depth parameter

Handler `0x63be4c70` compares each requested byte against current state and, on any difference,
packs the fields and posts an event:

| state offset | request byte | role (from the handler's own format string) |
|---|---|---|
| `+0x20` | `[8]` | `size` |
| `+0x24` | `[9]` | `fr` (frame rate) |
| `+0x2c` | `[0xa]` | `asp` (aspect) |
| `+0x30` | `[0xd]` | `sizeh` |
| `+0x34` | `[0xe]` | proxy group |
| `+0x38` | `[0xf]` | proxy group |
| `+0x3c` | `[0x10]` | proxy / raw group |

On mismatch in the first group it calls `0x6396a2dc` with `r0 = 4`, `r1 = 0x2044` and two packed
words (`byte[4] | byte[5]<<8 | byte[6]<<16 | byte[7]<<24`, and a second word combining bytes 8, 9,
`0xa`, `0xd`). The second group posts the same way with `r1 = 0x2042`. So **event IDs `0x2044` and
`0x2042`** carry movie-format changes into the pipeline — a concrete, previously unrecorded entry
point. The same fields are read by `0x63be4afc` (`SET_MOVIE_EE_INIT`, `0x4109`) and `0x63be50bc`
(`SET_STREAMING_FORMAT`, `0x411d`), which are the format group's other participants.

The parameter set is `size`, `fr`, `asp`, `sizeh`, `proxy`, `proxysize`, `proxyfr`, `raw`,
`rawsize`. **There is no bit-depth or 10-bit parameter.** `CheckSetMovieFormat` validates only
`mov_size_req`, `frate_req`, `mov_aspect_req` and `mov_sizeh_req`. This is independent evidence,
reached through the previously blind mechanism, that the command layer offers no 10-bit internal
knob to set: the earlier "hardware-walled" conclusion is consistent with what the command surface
actually exposes.

This does **not** re-close the deeper question. FINDINGS already records at Job C2/T3 that "the
10-bit negative is still open" because no explicit writer of the tracked depth byte
(`McAvcYcData+0x36`) was found and a zero-only claim was never established. Wave 10 adds that the
depth byte is not reachable from the `av_command_table` surface; it says nothing new about the
codec-side object. Events `0x2044`/`0x2042` and the consumers above are the route by which a
format change reaches the encoder, and are where that question should be taken next.

The per-command low-address series and its targets were not analyzed in this wave. No label batch
was emitted. As no flash-to-RAM delta was recovered, any RAM-usable offset translation remains
unknown; if a region is later found, the translation is `ram = dst + (flash_va - src)`.


## Wave 11 - pointer-passed consumers and the format event path

Driver: `research/deep_analysis/scripts/wave11.py`. Firmware SHA-256 verified as `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; branch `deep-analysis`.

### Tool selftests and scan control

- `litmap.py selftest`: SELFTEST PASS; 2,142 sampled loads, zero value mismatches, zero second-pass misses, zero changed values, zero misaligned literal targets. Its known-answer value appeared at 9 sampled sites.
- `picmap.py selftest`: SELFTEST PASS; hand-computed `0x63be4040 -> 0x645ff774` matched and 1,850 resolved targets were printable C strings.
- N1 base-form positive control passed: the consolidated access set contains `str.w` at `0x63be4046`, function `0x63be403c`, offset `+0x110`; reads at `+0x20/+0x24` in `0x63be4afc`; and a read at `+0x24` in `0x63be50bc` (also reads at `+0x20/+0x24` in `0x63be4c70`).

### N1 - consumer result is not closed

The attempted whole-image argument-register propagation in `wave11.py` is invalidated: it did not kill stale register facts on all destination writes and emitted false call candidates. Its 361 candidates are discarded. No pointer-passed consumer census or consolidated cross-function field map is claimed.

Validated base-forming accesses characterize nearby fields: `+0x100` written by `0x63be079c`; `+0x10c` written by `0x63be3fb4`; `+0x110` written by `0x63be403c`; and `+0x114/+0x118/+0x11c/+0x120` written by `0x63be5040`. No base-forming reader was recorded for these offsets. There is no verdict on whether an argument-passed consumer reads `+0x110`, and no duration/stop decision can be connected to it from this pass. This pointer-passed search is unvalidated.

Residual blind spots include pointers saved to globals and reloaded elsewhere, pointers stored in structure fields, interprocedural flow beyond the tracked direct-call shapes, and indirect/vtable callees. Even direct-call tracking is not reliable until register writes, call clobbers, branches, and function boundaries are modeled correctly. Depth-three forwarding was not completed; no claim about what such a cap hides is made.

### N2 - movie-format event path

The immediate scan found five instruction sites using `0x2044`/`0x2042`: `movw` at `0x63be4cd8` (`0x2044`) and `0x63be4d06` (`0x2042`) in `SET_MOVIE_FORMAT` (`0x63be4c70`); `0x63be4b70` (`0x2044`) in `0x63be4afc`; `0x636fd17e` in `0x636fcfbc`; and `0x636fd280` in the separate function `0x636fd238`. No `0x2042` immediate was found outside the movie-format handler by this function-anchored immediate scan. This does not establish that all consumers compare inline constants; an event table may encode IDs as data.

At `0x6396a2dc`, bytes begin `push {r0-r6,lr}; uxtb r5,r0`; the helper reads a halfword at `global+6`, tests a bit selected by the low byte of `r0`, and either exits early or packages the four inputs into a 12-byte stack record (two halfwords and two words) before invoking helpers at `0x635e38c8`, `0x63969488`, `0x6396a2ac`, and the `0x635e38xx` family. This supports an event/message submission wrapper that can filter by event type. Queue put versus direct dispatch and a symbolic API name remain unresolved from this disassembly. Evidence-based call shape is `(u8 event_group, u16 event_id, u32 payload0, u32 payload1)`; confidence medium for widths, low for semantic API label.

For `0x2044`, argument `r3` packs request bytes `[4]`, `[5]`, `[6]`, `[7]` into lanes `[7:0]`, `[15:8]`, `[23:16]`, `[31:24]`. Argument `r2` packs `[0xd]`, `[0xa]`, `[9]`, `[8]` in that lane order: `sizeh`, `asp`, `fr`, `size`. For `0x2042`, argument `r2` is request byte `[0xe]` zero-extended (the `proxy` field); argument `r3` packs `[0x14]`, `[0x11]`, `[0x10]`, `[0xf]` into lanes `[7:0]`, `[15:8]`, `[23:16]`, `[31:24]`. The names associated with `[0xf]` and `[0x10]` are `proxyfr`/`raw` per the command strings; the packed `[0x11]`/`[0x14]` fields remain unclear. The 2042 path does not reuse the earlier word: it explicitly loads `[0xe]` into `r2` before the call.

Wave 9 records 12 PC-relative references to the `sfmc_enc` array target `0x646d719c`, spaced `0x1b0` apart. This pass established no link from the immediate sites above to that array.

REA follow-up (2026-12-06; exact raw-binary hash recorded in the REA checkpoint): the ARM import has `TMode=0` and no listing at `0x636fcfbc`. A separate Thumb-only diagnostic import decoded it and the adjacent function `0x636fd238`; it is not a valid whole-image model for the camera's mixed ARM/Thumb code. In the decoded function, `0x636fcfbc` is an `INT SYS HS` mode-control routine (strings include `PreVfc`, `vfc_main`, and `Change Mode`). It scans a 16-byte table and, on a matching flagged entry, passes key `0x2044` and a table value to setter thunk `0x63d6cf7e`; the thunk branches through `0x63d6c986`, which subtracts `0x0cc00000`, then branches to `0x63a19a64`. That setter writes the value through the resulting pointer and a shared pointer. The calculated location for key `0x2044` is `0xf3402044`, outside the loaded image. The routine also posts internal message `0xc2` on mode transitions. The separate initializer at `0x636fd238` sets keys `0x204c` and `0x2050` to 1 and key `0x2044` to 0 through the same setter.

These are state-setter paths, not evidence that either function consumes the queued `SET_MOVIE_FORMAT` event. The equal `0x2044` values may be related, but no direct call/data-flow link to event consumer, sensor readout, ExlHelper, front-end geometry, or MPR canvas is established. Relevant Evidence IDs include the ARM producer `ev_15cda28e01862d01d339ae8a7cd605fd7d8da05c826fef6c95c621d6a393c51b`, helper `ev_53da3f2791d64ce4bc3e6a504576aaa99d4ee389a6cacf35e8b818fa123e0941`, Thumb mode routine `ev_da0fdee6cae85b2d8f57bac84fe0d9471e2e64e44250121af8c9fae7a79dfa71`, initializer `ev_f8f0d2319799b6f78ee6175dcd47f422445322655858c3faa0c61050185dc5d9`, and setter `ev_6af350c42eb93d4799c1c2cee55fbde91890bff562ad952b86344394e0201f20`. The complete REA checkpoint is `research/handoffs/open_gate_rea_final_checkpoint_2026-12-06.json` (80 records); focused ARM and Thumb bundles are alongside it.

### N3 - 5-byte command attribute table

The base resolves from `0x63be58be` (`ldr r7,[pc,#0xc0]`) plus `add r7,pc` at `0x63be58c4`: literal `0x003ad9ee` + (`0x63be58c4 + 4`) = `0x63f932b6`. The function bounds index at `0x162` (354), scales by 5, and reads byte `+4`. `av_command_attrs.json` contains all 354 records for IDs `0x4000..0x4161`.

Byte-position distributions:

- Byte 0: values `0..97` occur twice each; `98..255` occur once each (low index byte).
- Byte 1: `0x40` 256 times; `0x41` 98 times.
- Bytes 2 and 3: zero in all 354 records.
- Byte 4: zero 5 times; one 349 times.

Byte +4 does not by itself identify the 16-byte table's static flag: among IDs present in local `av_command_table.json`, `(attr+4=1, static=0)` occurs 271 times, `(1,1)` 46 times, and `(0,0)` 5 times; 32 attribute IDs have no corresponding record in that map. Correlation with command-name prefixes was not computed and remains open.

### N3 verification and the five gated commands (independent check)

The resolved base was recomputed by hand: `0x3ad9ee + (0x63be58c4 + 4)` = `0x63f932b6`, matching.
Re-reading all 354 records straight from the image reproduces `av_command_attrs.json` exactly, and
the record layout is **`{command_id:u16, zero:u16, enable:u8}`** — byte 0/1 are the id little-endian
(hence byte 0's "0..97 twice, 98..255 once" distribution over the contiguous span `0x4000..0x4161`),
bytes 2-3 are always zero, and byte `+4` is the only payload.

Byte `+4` is an **enable gate**: `0x63be58a2` reads it with `ldrb r5,[r6,#4]`, tests `cmp r5,#0`
and branches away to `0x63be592a` when zero, skipping the lookup and dispatch entirely. Exactly
five commands are gated off, and all five have real handler/checker records in the 16-byte table:

| ID | enable | name / checker evidence |
|---|:-:|---|
| `0x411b` | 0 | unnamed |
| `0x411d` | 0 | `SET_STREAMING_FORMAT` |
| `0x411e` | 0 | unnamed |
| `0x4121` | 0 | checker `CheckSetMovieAFLockOnRange` |
| `0x4122` | 0 | checker `CheckSetMovieAFRefocusPoint` |

These are implemented commands with code behind them, switched off by a single byte. `0x411d`
(`SET_STREAMING_FORMAT`) is also one of the two readers of the movie-format fields `+0x20`/`+0x24`
identified in Wave 10, so a disabled command still participates in the format group's state.

**Scope limit, important.** The gate is read only on the `0x63be58a2` path, which parses a command
id out of a packet (`(byte[3] << 8) | byte[2]`). The main dispatcher `0x63be5850` does **not**
consult the attribute table; it goes straight from the `0x63bdf97c` lookup to checker and handler.
So "disabled" means rejected on the packet-parsed entry path, not globally unreachable. Which
callers use which path is not established here.

### N4 - command-table checker and format-state latch (REA follow-up, 2026-12-06)

REA found a data row at `0x64739ca0` containing command `0x4000`, setter `0x63be4c70`
(`SET_MOVIE_FORMAT`), and checker `0x63be6120`. The checker compares the request's `size`, `fr`,
`asp`, and `sizeh` bytes against stored state. When its second argument is 1 and a checked field
changed, it calls `0x639254e0(0x4000)` and then `0x639250b4`.

The latch helper writes `0x4000` to bytes at `0x64685c0d` and `0x64685c0e`. In this seeded REA
profile, the resolved references identify the writer and two data-pointer fields, but no code
reader. `0x639250b4` copies two 8-byte state records selected by channel/profile checks; its local
body shows no sensor-geometry or MPR call. The size/sizeh validation uses a sparse 7-by-8 selector
table. It constrains accepted values and normalizes the default column, but does not map them or
`asp` to physical image dimensions.

The command-table ID `0x4000` is separate from queued event ID `0x2044`. No bridge was found from
this checker or latch to the `0x2044` consumer, a sensor readout mode, front-end geometry, or
`libmpr.so::EncOpen`; this trace therefore does not establish a native 3:2 recording mode. Evidence
is in the [159-record REA trace bundle](../handoffs/open_gate_rea_queue_trace_2026-12-06.json):
row `ev_910ec9304a95afcbb59e6a7eb98bae045dba9e645e50664e6de6a5c294c86a3a`, checker
`ev_59c9e4318df16250eb5fe183f81bb0a0206fdef74dbb8d9e1916c880005768c4`, latch references
`ev_9d108f01b1c89a6371ef06c9c5dd6a207b5004d2f1072acf942db85f03ae0287`, and selector-table bytes
`ev_b7132afb65f87d6f6acee86934a2a2b280885869a27fa2f02fdd891a46acc378`.

### N5 - shared per-channel table consumer (REA follow-up, 2026-12-06)

A new Thumb-seeded profile at `0x63925590` let REA decompile the functions that reference the
checker's per-channel output table. The update chain is:

```text
SET_MOVIE_FORMAT checker 0x63be6120
  -> 0x639250b4 selects 8-byte records for channels 0 and 1
  -> 0x63968cec copies each record to 0x64688cbd + channel*8, if *0x64688cfd == 0
  -> 0x637be404 reads active 8-byte channel records and checksums/serializes them
```

The fixed pointer slot at `0x6475902c` contains `0x64688cbd`; REA xrefs from that slot and the
destination reach `0x637bd660`, `0x637be404`, `0x63968cec`, and related code. The `0x637be404`
body compacts enabled channel entries, calls `0x63cee6d6` to compute a 16-bit sum/complement, then
passes the resulting bytes to `0x637c57c4`. It is called from `0x637bd794` behind the
`0x637be3e0` mode check. `0x637bd794` references the strings
`N6Camera6Imager18ZitZphDefectBufferE` and `BinLog0_B/E` / `BinLog1_B/E`; these identify an
imager/defect-buffer logging context, but do not define the 8-byte record fields.

This establishes a shared-data bridge from the changed movie-format checker into an imager-related
per-channel serialization path. It does not show the values as dimensions, identify a sensor readout
mode, or reach front-end geometry or MPR. The two latch bytes at `0x64685c0d/e` remain a separate
unresolved state: current xrefs show their writer and pointer-table entries, with no code reader.
The command ID `0x4000` and queued event ID `0x2044` remain distinct; no connection between their
consumers was found.

Evidence is in the [289-record REA latch trace bundle](../handoffs/open_gate_rea_latch_trace_2026-12-06.json):
checker update `ev_0198d78b0f9b4b8fdb433d788e3c5c05c44fd1633629547b74e6236b2f5d05b8`, copy helper
`ev_e209c058fc9bf72bc4ee3086aea6acb3e55b7c505b26a0f755b12ba909414234`, serializer consumer
`ev_2a8e27f63ecb89df4eb3cf7676bf47bceeb9c6f9b7573f76c9299d67ac168aa6`, caller/context
`ev_597c284d81e0f2f46d4e29fdcaa9871f6b65d71ad295f94a8b4f7f054eb45aaf`, shared-buffer xrefs
`ev_2631f9b687f9f63b459ef1f8791b9e4f49ddbe6fc3e3a11b98d74e2a38713757`, and pointer-slot xrefs
`ev_3ce9013bc3450f7d469229c1928d79200307f32839ee74c3979ed1b558720b19`.

### N6 - candidate `0x2044` handler table (REA follow-up, 2026-12-06)

REA's complete initialized-memory search found `0x2044` at `0x637e2398` and `0x64739968`.
The latter belongs to a 128-byte sequence at `0x64739940` of alternating 32-bit IDs and odd code
pointers. Adjacent rows include `0x2043 -> 0x63bda7c5`, `0x2044 -> 0x63bda811`,
`0x2045 -> 0x63bda84d`, and `0x2046 -> 0x63bda899`. The alternating layout and Thumb pointer bits
make an event-handler table plausible, but the table's owner/dispatcher is not yet identified.

A selected-entry REA profile decompiled `0x63bda810`. If its third argument is zero and the byte at
`param1 + 0x30 + 0x40` differs from the byte at computed address `0x646944ef`, the function updates
that byte, copies 9 bytes from `0x646944e7` to its second argument through `0x63ad2a58`, and returns
9. The callee is a byte-copy routine. The handler contains no geometry or MPR operation. Its loaded
state block at `0x646944e0` is zero-filled in the file; runtime contents are not established.

Ghidra returned no resolved direct caller for this handler and no xref to the candidate table in
this profile; the other adjacent pointers were not defined as functions. The data row and pointer
are observed, while the event-table interpretation and its connection to the `SET_MOVIE_FORMAT`
producer remain inferences. Thus this is a new consumer candidate, not a completed producer-to-sensor
chain. No bridge to ExlHelper, sensor readout, front-end geometry, or `libmpr.so::EncOpen` is shown.
Evidence is in the [330-record REA handler trace bundle](../handoffs/open_gate_rea_2044_handler_trace_2026-12-06.json):
complete search `ev_7cfc75d6fbc1027674d91a900a3f6eec6b5cb57fdd336348f50f06c5dc9c84af`, table bytes
`ev_f22a72f8ff9016ccc2c6df10d3f08774aaa2b19e311452ac08c5bfdc3f843dca`, handler dossier
`ev_86f95a35923de19a52bc92067a4b8105c51ae78538a9727a5c0222e3cd2fcfe8`, pseudocode view
`ev_8c2aecd6cf05ba2f19821cb07bda7b89ab7cccd2ed8d1cdf3c3f9acc07e9b19d`, table xrefs
`ev_9197085ed5b5656d5a6e6f55bb68981ab2974fb678b2f30ddfd549fd8d970aea`, and no-caller observation
`ev_36da2bbb9969f92d9d96b9f8b54a7f0b76859c2ed545f8470387582172e4f8f2`.


### N7 — expanded candidate `0x2044` handler registry (REA follow-up, 2026-12-06)

A focused read from `0x647397f8` covers 1,192 bytes: 149 consecutive 8-byte ID/pointer entries.
IDs increase from `0x2000` through `0x20b2` with 17 gaps; every pointer is odd. The `0x2044`
row at `0x64739968` points to `0x63bda811` (Thumb entry `0x63bda810`), between
`0x2043 -> 0x63bda7c5` and `0x2045 -> 0x63bda84d`. The earlier read beginning at `0x64739940`
was only an interior slice: that address is row `0x203f`, not the registry base.

`SET_MOVIE_FORMAT` (`0x63be4c70`) posts event `0x2044` through `0x6396a2dc`, so the producer ID
matches this registry row. A complete initialized-memory search found the handler pointer only in
its row at `0x6473996c`, but found no literal pointer to registry base `0x647397f8` or row address
`0x64739968`. The selected-entry Ghidra profile has no resolved reference to the registry and no
direct caller for `0x63bda810`; computed or relative dispatch remains possible. Thus the row and
handler are directly observed, while runtime dispatch and receipt of the movie-format payload remain
unproven. The handler compares/updates one byte and copies 9 bytes; it contains no geometry or MPR
operation. The other `0x2044` search hit at `0x637e2398` is not in a Ghidra procedure and has no
resolved xref in this profile; its role remains unknown.

The next analysis should use the saved combined Ghidra project read-only and check its mixed-mode
references for the registry owner/dispatcher. That can establish the event consumer before tracing
any geometry, ExlHelper, sensor-readout, or MPR path.

Evidence is in the [REA registry trace bundle](../handoffs/open_gate_rea_registry_trace_2026-12-06.json):
full 149-row bytes `ev_c4b65e5ed63f26028435c049b7effd2ee1a1172986e749e313f009fab43bb2ac`,
expanded region `ev_087fec99d2bf416d77ceea3f1a998b58206b4c2be9c0b209b641bb11bd0e7e2e`,
no literal pointer to base `ev_fe9d31023efc042493ffc62636f2718265cd96c9b89ef3721abf2644d5e39171`,
handler-pointer scan `ev_a49b9c8c32d5bc2b0aca4eba2d9f25737c9746ea77bdb303423267d352c501ee`, and
no pointer to row address `ev_cf82de21fb8d3de59f4d013ab1a6eee71714f0db82b27f200979a60147963127`.
The selected-entry decompilation is `ev_8c2aecd6cf05ba2f19821cb07bda7b89ab7cccd2ed8d1cdf3c3f9acc07e9b19d`.

## Wave 12 — the five gated commands

Driver: `scripts/wave12.py`, using Capstone and `functions.json` function starts. Firmware hash
verified as `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; branch
`deep-analysis`. No firmware-derived maps or firmware bytes were added.

### Tool checks and positive controls

- `litmap.py selftest`: **SELFTEST PASS**; 2,142 sampled loads, no mismatches, second-pass misses,
  changed values, or misaligned targets; known value loaded at nine sites.
- `picmap.py selftest`: **SELFTEST PASS**; hand check at `0x63be4040` resolves to `0x645ff774`,
  and 1,850 resolved targets are printable strings.
- `picxref.py` has no `selftest` command (invoking it prints usage). Its bounded table-base analysis
  was controlled by the requested table reader: it found `0x63be58a2` reading width 1 at base
  offset `+4`.
- `wave12.py` decoder control: command `0x4002` handler `0x63be403c` reads request byte `[8]` at
  `0x63be4042` and stores it with `str.w` (4 bytes) to `LiroSeq +0x110` at `0x63be4046`.
- Attribute-table PIC scan control: formed base `0x63f932b6` at `0x63be58c4`; the validated
  `picxref.py base` analysis confirms the `ldrb` at `0x63be58ca`, offset `+4`.

### P1 — behavior and fields

The byte loads listed below are request bytes read by handlers/checkers. Accesses to `LiroSeq` are
shown as operation, width, and offset. `0x411b` and `0x411e` share one handler, so the image alone
does not show distinct behavior for those two records.

| ID | Byte evidence | Supported capability / confidence |
|---|---|---|
| `0x411b` | Handler `0x63dc5ff8` is `movs r0,#1; bx lr`; no request bytes, state accesses, or strings. Checker `0x63dc6116` likewise has no resolved strings or direct byte loads. | No command-specific operation recoverable; **high** confidence in the trivial handler, low confidence about any capability beyond the shared checker. |
| `0x411d` | Handler `0x63be50bc` reads bytes `[4..10]` (including `[8..10]`); compares `[8..10]` to `LiroSeq +0x48/+0x4c/+0x50` (4-byte reads at each offset), and later reads `+0x24` (4 bytes), `+0x34` (4 bytes), and `+0x48/+0x4c/+0x50` again. It references `SET_STREAMING_FORMAT[streaming:%d streamingsize:%d streamingfr:%d]` and an invalid-params variant. On its first changed-parameter path it calls `0x6396a2dc` with group 4, event `0x2049`, `r3 = [4] | [5]<<8 | [6]<<16 | [7]<<24`, and `r2 = [8]<<16 | [9]<<8 | [10]`. | Controls streaming format parameters `streaming`, `streamingsize`, `streamingfr`; **high** for name, reads, and event packing. |
| `0x411e` | Same handler and checker as `0x411b`: trivial success handler, no direct request-byte loads, state accesses, or resolved strings. | No distinct operation recoverable; **high** for shared handler identity. |
| `0x4121` | Handler `0x63be161c` reads request `[8]` and stores 4 bytes at `LiroSeq +0x67c`; string `MovieAFLockOnRange[%d]`. Checker `0x63be92d0` compares request `[8]` with that field and names it `movie_af_lock_on_range_level`; function name string `CheckSetMovieAFLockOnRange`. | Sets a movie AF lock-on range level; **high** for parameter name and one-byte request input, medium for behavior implied by the command name. |
| `0x4122` | Handler `0x63be15c8` reads `[8],[9]` into a 2-byte value stored at `+0x680`, reads `[0xa],[0xb]` into a 2-byte value stored at `+0x682`, then increments one-byte counter `+0x684`. String `SetMovieAFRefocusPoint[%d, %d, %d]`. Checker compares those pairs and names `RefocusPoint_X` and `RefocusPoint_Y`; checker name `CheckSetMovieAFRefocusPoint`. | Sets movie AF refocus point X/Y plus a changing byte at `+0x684`; **high** for X/Y parameter names and byte layout, medium for the third logged value's role. |

No `0x4121` or `0x4122` handler posts event `0x6396a2dc`. Their handlers only update the shared request-state fields and conditionally log via `0x6396abc0`. `0x411d` posts `0x2049`, not the `0x2044/0x2042` pair described for `SET_MOVIE_FORMAT` in Wave 10.

The shared checker at `0x63dc6116` was decoded but has no resolved strings or direct byte loads in the bounded function body. `0x4121`/`0x4122` parameter names come directly from their checker strings. No further command name for `0x411b` or `0x411e` was recovered, including from their shared handler/checker.

### P2 — caller paths and bypass question

The caller list for `0x63be58a2` in `functions.json` is empty. Its recorded callee is `0x63bdf97c` (the ID lookup), not the reverse. Function-anchored direct-branch decoding found no direct branch to `0x63be58a2`; the same scan positively finds the repeated calls to `0x63be5850` below. Indirect or otherwise unmodeled entries remain possible, so caller identity and transport are **unresolved**.

For `0x63be5850`, `functions.json` names `0x63dc578c` as its caller. Function-anchored direct-branch decoding confirms repeated calls from that function (sites throughout `0x63dc5798..0x63dc5fd2`), serving as a positive control for direct-call detection. That caller has no resolved string. One level upstream, `0x63be41b8` calls `0x63dc578c` at `0x63be41ba`; its strings are `CNT[%d]`, `SET_AF_LIGHT[%d]`, and `SET_WB_MODE[%d: %d: %d: %d: %d]`, which do not identify the transport. The scan found no PIC-formed references to either code address; that zero is not relied upon because these are code calls, not necessarily formed data pointers.

**Bypass verdict: unresolved.** The dispatcher itself does not consult the attribute table (Wave 9), and its recorded callers include a separate function, `0x63dc578c`. But bytes recovered here do not establish that this caller accepts the same external request packet or command IDs. Thus the static evidence does not settle whether an external request can reach the five commands through `0x63be5850` while avoiding the packet-path gate. Do not infer that the gate is either globally effective or bypassable from the caller names alone.

### P2c/P3 — attribute table reader and mutability

The only PIC-formed reference into `0x63f932b6..0x63f939a0` (354 × 5 bytes) is the table base formed in `0x63be58a2`. `picxref.py base 0x63f932b6` finds exactly one access: `ldrb`, width 1, offset `+4`, at `0x63be58ca`. No other reader or writer was found by this bounded function-anchored PIC xref scan.

No code reference forming an interior address in the table range, store through the table base, or second reader was found. No copy source covering this region was identified. The scan does not track arbitrary pointer arithmetic passed into generic copy routines or unknown runtime pointers; therefore the byte is **constant-only in the mapped code evidence, medium confidence**, and no RAM initialization copy is evidenced. Static analysis here cannot rule out an indirect writer or a RAM copy through an untracked descriptor. This does not establish runtime writability.

Wave 12 found no contradiction with the Wave 9–11 findings or their stated docs/03, docs/06, and docs/09 checks. No label batch was needed.

### P1 correction — the gated set is three commands, not five

Checked against `av_command_table.json`: `0x411b` and `0x411e` both use handler `0x63dc5ff9`, and
that handler is **shared by five command ids** — `0x4040`, `0x409d`, `0x40c3`, `0x411b`, `0x411e`.
It is the `movs r0,#1; bx lr` success stub, and all five of those ids also share the stub checker
`0x63dc6117`. So `0x411b` and `0x411e` are not implemented features that were switched off; they
are id slots with no implementation behind them, and their enable byte being zero carries no
capability meaning. Three of the five gated ids have real code: `0x411d`, `0x4121`, `0x4122`.

### P1 extension — are the three gated commands' fields consumed?

Using the validated `picxref.py base 0x645ff774` access map, the gated commands' own state fields
divide sharply:

| field | written by | read by (base-forming functions) |
|---|---|---|
| `+0x67c` (`movie_af_lock_on_range_level`) | `0x63be1626` (handler `0x4121`) | none |
| `+0x680` / `+0x682` (`RefocusPoint_X` / `_Y`) | `0x63be15d8` / `0x63be15ec` (handler `0x4122`) | none |
| `+0x684` (counter) | `0x63be15f4` | `0x63be15e8`, its own handler only |
| `+0x48` / `+0x4c` / `+0x50` (streaming) | handler `0x411d` | `0x63be243a`, `0x63be50c6`+, and `0x63be5140`/`0x63be5146`/`0x63be514c` |

So `SET_STREAMING_FORMAT`'s state **is** consumed by code outside its own handler, while the two
movie-AF fields are written and never read by any base-forming function — the same shape as
`hsrec_time` at `+0x110` in Wave 10. Subject to the standing limitation that this xref sees only
functions that form the base PC-relatively (a pointer-passed consumer would be invisible), the two
movie-AF commands look like state that nothing downstream acts on, which is consistent with a
feature that was not wired through on this body. The streaming command is wired up and gated.

That makes `0x411d` (`SET_STREAMING_FORMAT`, with event `0x2049` and consumed state) the only one
of the five whose gate plausibly suppresses working behaviour. Confidence medium: it rests on a
bounded xref, and P2's bypass question is still unresolved, so it is not established that the gate
is the only thing standing between the command and execution.

The 32 attribute IDs with no 16-byte record are `0x4008`, `0x400b`, `0x401f`, `0x4041`-`0x4045`,
`0x4049`-`0x404c`, `0x4069`, `0x407e`, `0x4081`, `0x4086`, `0x4088`, `0x408a`, `0x4092`, `0x4094`,
`0x409b`, `0x409f`, `0x40a4`, `0x40c4`-`0x40c6`, `0x40d3`, `0x40d6`, `0x4118`, `0x411c`, `0x413d`,
`0x413e`. The attribute table is contiguous over the full id span while the command table is sparse,
so these are ids the attribute table reserves but that carry no handler.

Note for any mod work: this table lives at `0x63f932b6`, inside the image as const data, so flipping
an enable byte is a firmware patch rather than a RAM poke unless the table is copied to RAM at init,
which is not established. No patch is proposed here.

## Tooling — validated scanners

Read this section before writing a new firmware scan. All tools must start decoding at known function
starts in `functions.json`; a whole-image Capstone sweep and a fixed window before a target are known
to desynchronize and create false negatives.

| Tool | Sees | Does not see | Self-test | Why it exists |
|---|---|---|---|---|
| `scripts/litmap.py` | PC-relative literal loads, their pool slots and values, from known function extents | Register dataflow beyond the literal load; calls and consumers | `python scripts/litmap.py selftest` | Reusable, anchored map of literal-pool values |
| `scripts/picmap.py` | `ldr literal` followed by `add rD,pc`, resolving PIC references | General pointer propagation, memory consumers, call chains | `python scripts/picmap.py selftest` | Resolve position-independent data references and strings |
| `scripts/picxref.py` | Base-forming PIC references, local register copies/displacements and accesses, `bx lr` getter thunks, and (Wave 17) `add rD,pc; b.w` argument thunks | Pointer-passed readers, global reloads, indirect calls. Register-indexed `[rB,rI]` accesses are reported with `offset=None`, so a row write through a scaled index is counted but not placed | `python scripts/picxref.py selftest` (15 gates) | Bounded local access census for a resolved base |
| `scripts/recscan.py` | Sized copy/fill calls with their recovered src/dst, field accesses by displacement range, the complete access map of an array addressed `base + stride*i` (through `mla`, `muls`+`adds`, register-indexed and re-based pointers), every call a row pointer escapes into, and (Wave 18) records reached through a **call return value** — `bl 0x…` gives `r0` the root `ret(0x…)`, so a base handed back by an accessor is tracked like a PIC base | Interprocedural flow: a base arriving as an argument is a symbolic root, never resolved. `copies` only knows the routines in its `COPY_FNS`. A register that merely survives into an unrelated call is reported as an escape (e.g. `__aeabi_uidiv` at `0x635dff40`). Two distinct `ret(0x…)` bases from the same callee are one symbol, so a count over them is a count of *sites*, not of objects | `python scripts/recscan.py selftest` (15 gates, incl. the neighbouring-field positive control and the Wave 18 call-return control) | Field map of a record whose base is not a resolvable constant |
| `scripts/ptrtrack.py` | Anchored local register facts, local accesses/calls, PIC sites, registered table field target sets | No CFG fixpoint, stack-slot tracking, interprocedural argument propagation, or table-callee continuation; global reload handling is incomplete | `python scripts/ptrtrack.py selftest` (Wave 14 corrected controls; currently exits nonzero) | Local evidence extractor and explicit gate for the not-yet-validated interprocedural queries |
| `scripts/gotxref.py` (Wave 24) | **Addressing channel 5**: loads of a *slot* of a PIC-resolved base — `ldr rB,[pc]; ldr rO,[pc]; add rB,pc; ldr rT,[rB,rO]` — in both register-offset and immediate-offset form. Resolves slot → value and value → slot → loader | Only `ldr`-shaped loads from a base the same function forms; a base arriving as an argument is invisible, as is an `addw rX,rGOT,#hi` / `ldr [rX,#lo]` split. Stores *into* a slot are not tracked. It reports loaders, not dispatchers | `python scripts/gotxref.py selftest` (6 gates, incl. the hand-disassembled control site `0x635e3c74` and an invented-slot negative) | Finds what installs a pointer the other four channels cannot see at all |

## Wave 13 — interprocedural pointer tracking

Firmware SHA-256 was verified as `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; current branch was `deep-analysis`. The new scanner decoded from function starts and stopped at recorded extents (with an 8192-byte per-function cap). Its local cache is `ptrtrack.json` (ignored), keyed by the verified firmware hash. Table metadata is data-driven in `ptrtrack_registry.json`.

### Q2 controls — blockers remain

The selftest prints each control and returns nonzero when any fail. Run: `python scripts/ptrtrack.py selftest`.

| Control | Result | Evidence |
|---|---|---|
| PIC `0x63be4040 -> 0x645ff774` | PASS | Resolved target matches hand calculation |
| Handler store `+0x110`, site `0x63be4046` | PASS | `str.w`, width 4, function `0x63be403c` |
| `+0x20/+0x24` reads in `0x63be4afc` | PASS/PASS | Both local reads present |
| `+0x20/+0x24` reads in `0x63be50bc` | FAIL/PASS | `+0x24` exists; this pass did not recover the required `+0x20` read |
| Requested `+0x48/+0x4c/+0x50` labels | FAIL/FAIL/FAIL | The addresses as supplied do not match the scanner’s access-site records; the independent local record for function `0x63be50bc` has reads at sites `0x63be50c6` (`+0x48`), `0x63be50d4` (`+0x4c`), `0x63be50dc` (`+0x50`), and repeats at `0x63be5140/46/4c`. The label mismatch must be reconciled before this is counted as a pass. |
| Attribute table gate read | PASS | `ldrb` width 1, `0x63be58ca`, table base `0x63f932b6 + 4` |
| Repeated direct calls to dispatcher | PASS | 163 recorded calls from `0x63dc578c` |
| Indirect checker/handler table fields | PASS (local table content control) | 322 records each match raw image words; checker field has 215 unique targets, handler field 318 unique targets. This verifies registry extraction, not a complete interprocedural dispatch graph. |
| Lookup bound `Const(0x142)` | PASS | Compare at `0x63bdf98e` |
| Invented absent-base negative | PASS | Zero accesses at `0x12345678` |

**Q2 gate: FAIL.** The missing `+0x20` and unresolved requested address labels prevent treating the full controls as passed. The tracker therefore did not proceed to Q3. No Q3 conclusion below should be inferred from this wave.

### Q1 implementation status and Q3 reach

This is not the complete engine required by the Wave 13 specification. The module docstring lists the implementation and blind spots directly. In particular, the prototype does not yet build a CFG/fixpoint, track stack slots, or propagate argument abstractions across calls; its access `chain` is local to a function. Consequently the `consumers` and `callers` commands are not valid substitutes for the requested interprocedural queries. The Q2 local table check enumerates 322 raw field values, but does not prove those calls are reachable through the dispatcher.

Q3a (`hsrec_time`), Q3b (movie-AF fields), Q3c (gated packet path and transport), Q3d (format consumers), Q3e (event queue consumer), Q3f (`sfmc_enc` dispatch), and Q3g (10-bit object construction and aliases) were **not reached**, because the full Q2 control set did not pass. Prior Wave 9–12 findings remain the only supported conclusions; this wave neither contradicts nor supersedes them.

No label batch was emitted. No firmware bytes or firmware-derived cache/map were committed.

## Wave 14 — corrected control audit and tracker status

Branch `deep-analysis`; firmware SHA-256 verified as
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Rebuilt the cached local
scan after suppressing 184 function entries whose starts fall inside an earlier recorded function
extent. This includes the known +2 duplicates such as `0x63be50be` and `0x63be403e`; the cache
reports `duplicate_function_entries_collapsed`. The lower function start is retained.

The selftest now checks the corrected function/site/offset/width facts individually, including the
late `+0x20/+0x24` writes in `0x63be4c70`. It no longer claims `0x63be50bc` reads `+0x20`.
Those corrected local accesses pass. PIC resolution, the attribute byte, repeated direct calls,
the `0x142` compare and the absent-base negative also pass. For the registered command table, the
field values match the firmware bytes: 322 checker records (215 unique targets) and 322 handler
records (318 unique targets). This is table extraction only; it does not prove execution into those
targets.

### Control discrepancy and gate

The requested `0x63be234c` / `0x63be243a` / `+0x48` read is not supported as an access to
`0x645ff774`. Anchored bytes decode as:

```
0x63be2430  ldr r2, [r0, #0x2c]
0x63be2432  ldrb.w r1, [r2, #0x46]
0x63be2436  ldrb.w r0, [r2, #0x47]
0x63be243a  ldrb.w r2, [r2, #0x48]
```

Thus the byte access at the specified site exists, but `r2` is a pointer loaded from the caller
object at `[r0+0x2c]`; the bytes do not establish that it aliases `0x645ff774`. The old
`picxref.py` linear holder follows a stale base across this register-defining `ldr`, the exact
class of stale-fact failure that must not be used to force a pass. The address/base part of this
control is therefore marked FAIL (control likely misattributed), pending an independent alias
proof.

The R2 indirect-call control also remains incomplete. The scanner extracts and byte-verifies all
322 checker and handler words from the record fields, but does not enqueue those callees with
inherited arguments. Its continuation rows fail explicitly. Consequently R2 does not pass and no
R3 query was run. This Wave 14 edit does not claim the requested CFG/fixpoint, stack-slot, global
store/reload, or interprocedural worklist implementation; `consumers` and `callers` remain
unsuitable for those queries. The prototype must not be described as a completed engine.

R3a–R3g were not reached because the interprocedural continuation gate failed. The earlier
Wave 9–12 findings remain the supported answers; this wave establishes no new consumer verdict.
No generated firmware map was committed. The generated cache remains gitignored.

### Wave 14 follow-up â€” `picxref.py` had the same stale-fact bug, now fixed

> **PARTLY RETRACTED — see "Wave 15" below.** The defect described here was real and the fix
> was necessary, but the fix introduced the opposite bug (reads hidden instead of added), and the
> "could only add, never hide" argument in this section is **wrong**. Two specific statements
> below are retracted: that `+0x50` has no recorded access, and that every "no reader" negative
> survives unchanged. Do not cite this section's conclusions without reading Wave 15 R1–R4.

Wave 14's control discrepancy was correct and it found a real defect in `picxref.py`, which
produced parts of the Wave 10, 11 and 12 access maps. At `0x63be234c` the bytes are:

```
0x63be2430  ldr    r2, [r0, #0x2c]     <- r2 REDEFINED from a caller object
0x63be2432  ldrb.w r1, [r2, #0x46]
0x63be2436  ldrb.w r0, [r2, #0x47]
0x63be243a  ldrb.w r2, [r2, #0x48]
```

`picxref.py` never dropped a register from its tracking set when an instruction overwrote it, so a
base held in `r2` survived its own redefinition and subsequent `[r2,#imm]` accesses were attributed
to `0x645ff774`. This is the identical stale-fact failure that invalidated Wave 11's N1, in the tool
that was used to check it.

Fixed by invalidating every register an instruction writes before interpreting it, using capstone's
`regs_access()`, while preserving only the four forms that legitimately establish or propagate a
base (`add rD,pc`; `mov` of a tracked register; `add rD,rS,#imm` from a tracked register; the
literal load feeding an `add pc`). Calls now also clobber `r0-r3` and `r12`.

**Directional consequence, which bounds the damage.** The bug could only ever ADD accesses that do
not exist; it could not hide a real one. Every conclusion of the form "offset X has no reader"
therefore survives unchanged and is now better supported, while any conclusion resting on the
PRESENCE of a particular access needed rechecking.

Post-fix verification: the `+0x110` write by `0x63be403c` at `0x63be4046`, the `+0x20`/`+0x24` reads
by `0x63be4afc` and `0x63be4c70`, and the `+0x48` read by `0x63be50bc` at `0x63be50c6` all still
pass; the `0x63be234c` artifact is gone. The map is now 912 accesses, smaller and more conservative.

**Wave 12's streaming-versus-AF distinction is WITHDRAWN.** After the fix, `+0x48` and `+0x4c` are
read only within `0x63be50bc` (and its `+2` duplicate entry), and `+0x50` has no recorded access at
all â€” the former `0x63be50dc` read was also an artifact. The only reader outside the handler had
been the `0x63be234c` artifact. So all three real gated commands are uniform: each writes state
that no base-forming function outside its own handler reads, exactly like `hsrec_time` at `+0x110`.
The Wave 12 claim that `SET_STREAMING_FORMAT` is "wired up" while the movie-AF commands are not is
not supported, and nor is the claim that `0x411d` is the only gated command whose gate plausibly
suppresses working behaviour. Whether any of the three has a consumer at all remains open pending
the interprocedural engine.

Unaffected: `hsrec_time` at `+0x110` still shows one write and zero reads, so Verdict B's "NOT
CONNECTED" is undisturbed. The movie-AF fields `+0x67c`, `+0x680`, `+0x682` likewise still show
writes with no outside reader, and `+0x684` is still read only by its own handler.


## Wave 15 — independent audit results, and the corrections they force

An external reviewer (Antigravity) was given `AUDIT_REQUEST.md` and the image, and returned
`AUDIT_RESPONSE.md`. It is the most productive wave so far, because it found a defect I had
introduced one wave earlier and had explicitly reasoned my way into trusting.

Everything below marked **verified here** was re-derived from the image bytes in this session
rather than accepted from the audit. The audit's remaining claims are marked as its own.

### R1 — the wave-14 "directional" argument was wrong, and it was wrong about my own fix

Wave 14 stated: *"The bug could only ever ADD accesses that do not exist; it could not hide a
real one. Every conclusion of the form 'offset X has no reader' therefore survives unchanged."*

That was true of the bug being fixed and false of the fix. The fix invalidated every written
register **before** the instruction's memory access was recorded, so `picxref.py` silently
dropped every `ldr rD,[rD,#imm]` — the very common case where a load's destination is also its
base. 17 real accesses disappeared.

**Verified here.** `0x63be50dc: ldr r3, [r3, #0x50]` is present in the bytes:

```
0x63be50da  ldrb   r2, [r4, #0xa]
0x63be50dc  ldr    r3, [r3, #0x50]
0x63be50de  cmp    r2, r3
```

So the wave-14 sentence *"`+0x50` has no recorded access at all — the former `0x63be50dc` read
was also an artifact"* is **retracted**. The read is real; my tool had stopped being able to see
it. The lesson is narrower and more uncomfortable than "tools have blind spots": I reasoned about
the direction of a bug's effect, concluded my negatives were safe, and did not test the claim.
A directional argument about a tool is not a substitute for a known-answer test on that tool.

### R2 — `picxref.py` rewritten, with a selftest that gates on the regression

The per-instruction order is now explicit and the class of bug is gone, not the instance:

1. record memory accesses against the **pre**-instruction register state
2. compute the binding this instruction creates, also from the pre-state
3. invalidate every register the instruction writes
4. apply the new binding

Pre/post-indexed writeback, `ldm` with its base in the register list, and same-register loads are
now correct by construction. Also fixed, all found by the audit: bases carry an accumulated
displacement so `add rD,rS,#imm` no longer misattributes later offsets (`sub` too); `ldrsb`/
`ldrsh` report width 1/2 instead of 4; `ldm`/`stm`/`ldrd`/`strd` are decoded; register-indexed
`[rB,rI]` accesses record `offset=None` instead of a false `0`; the 837 spurious `+2` duplicate
entries in `functions.json` are collapsed.

`picxref.py selftest` now has 10 known-answer gates, including the dropped `+0x50` and `+0x34`
reads as explicit regression gates. **A zero result from this tool means nothing unless it
passes.** The old version had no selftest at all — that is how this survived two waves.

The access map for `0x645ff774` went from 912 accesses to **1,392**.

### R3 — the getter channel, which every earlier wave was blind to

`0x63be5844` is a three-instruction thunk (**verified here**):

```
0x63be5844  ldr    r0, [pc, #4]
0x63be5846  add    r0, pc          -> r0 = 0x645ff774
0x63be5848  bx     lr
```

Callers obtain the struct base as a **return value**, so no `add pc` appears in their own body
and `picxref` saw nothing. This was not a small gap: **1,611** such thunks exist image-wide
(detected by byte pattern `0x48xx / 0x4478 / 0x4770`, each confirmed by disassembly). They are
invisible to `functions.json` as well, because they are leaves with no `push {...,lr}` — the
first version of the detector iterated `functions.json` and found **zero** getters, including the
one the audit had just named. `picxref` now binds `r0` after a `bl` to a detected getter.

Consequence: the "no outside reader" negatives of waves 10–12 were **unvalidated**, not merely
imprecise. They had been drawn with a tool blind to the dominant access channel.

### R4 — Verdict B survives, on a corrected and much stronger basis

`hsrec_time` at `0x645ff774+0x110` **does have a reader**. Wave 5's and wave 14's "one write,
zero reads" is retracted. **Verified here**, the reader in full:

```
0x63be61c0  push   {r4, r5, r6, lr}      <- 0x4002 checker, CheckSetHSmovieRecTime
0x63be61c6  bl     #0x63be5844           <- r0 = 0x645ff774
0x63be61ce  ldr.w  r2, [r0, #0x110]      <- the stored value
0x63be61d2  ldrb   r3, [r4, #8]          <- the value in the request packet
0x63be61d4  cmp    r2, r3
0x63be61d6  beq    #0x63be61e8           <- equal: return, do nothing
0x63be61e4  b.w    #0x6396abc0           <- differs: tail-call the logger
```

The only consumer of the field reads it to compare it against the request and complain to the
log when they disagree. It is an echo check inside the setter's own validation path; nothing acts
on the value. **Verdict B's substance — nothing in this image consumes `hsrec_time` — holds.**

The audit flagged one remaining channel, and it was a real hole. `0x63be5770` does
`memcpy(dst=r0, src=0x645ff774, 0x9dc)` (**verified here**: `movw r2,#0x9dc`,
`blx #0x63ad2a58`, src base recomputed to `0x645ff774`), so the whole struct including `+0x110`
is replicated. Its one caller `0x63952c52` passes `r0 = 0x640e0998` (**verified here**). So the
decisive question became whether `0x640e0998+0x110` is read.

It is not. `picxref base 0x640e0998` reports 119 instances and **421 accesses, none at
`+0x110`** — the snapshot is consumed at `+0x0..+0x16`, `+0x280`, and a large cluster from
`+0x9e4` up. The copy channel is closed.

Both results are **cap-insensitive**: identical at `--cap 0x10000` as at the 8,192 default.
70 `functions.json` entries exceed the old cap, so this is now a flag and a measured exposure
rather than an unexamined constant.

The same structure holds for the movie-AF fields: `+0x67c` (`0x4121`) and `+0x680`/`+0x682`
(`0x4122`) each have exactly one write by their handler and one read by their own checker via the
getter (**verified here** at `0x63be92de` and `0x63be9318`). Uniform with `hsrec_time`.

### R5 — `0x63be5850` is not the dispatcher; the gate-bypass question is settled

Wave 9 called `0x63be5850` "the dispatcher". The audit refutes this: all 163 direct calls to it
sit inside `0x63dc578c`, itself reached only from `0x63be41b8` — which is command `0x4074`'s
handler. It is that one command's internal bulk-replay helper, and none of the five gated IDs
appears among its 163 hardcoded calls (the audit's claim; the 163 count was previously confirmed).

The real external packet dispatcher is `0x63be589c`. Wave 12 found "0 callers" because
`structural_map.py` anchors on `push {...,lr}` and so recorded the function 6 bytes late, at
`0x63be58a2`, past the `ldr`/`ldr`/`add pc` that opens it. **Verified here**:

```
0x63be589c  ldr    r3, [pc, #0xd8]       <- true prologue
0x63be58a0  add    r3, pc
0x63be58a2  push.w {r4, r5, r6, r7, r8, lr}   <- what functions.json recorded as the start
0x63be58b4  sub.w  r8, r1, #0x4000       <- id - 0x4000
0x63be58b8  cmp.w  r8, #0x162            <- bound 354: the ATTRIBUTE table, not the 322 cmd table
0x63be58c0  add.w  r8, r8, r8, lsl #2    <- x5: the 5-byte record stride
0x63be58ca  ldrb   r5, [r6, #4]          <- the enable byte
0x63be58cc  cmp    r5, #0
0x63be58ce  beq    #0x63be592a           <- disabled: refuse
```

and its caller (**verified here**):

```
0x6392655e  mov    r0, r4
0x63926562  bl     #0x63be589c           <- in 0x6392651c, the RTOS queue task, on msg[0] == 5
```

**The gate-bypass question of waves 11–12 is answered: no.** External packet requests enter
through `0x63be589c` and are gated by `0x63f932b6` before dispatch; `0x63be5850` is not an
alternative entry an external request can reach. The five zero-enable IDs are unreachable from
outside without changing the table.

The audit also reports that `0x63be589c` reads the long-unexplained static flag at command-table
`+8` (`0x63be58fc: ldrb r3,[r5,#8]`), calling `0x637edfb0` when it is zero — the consumer waves
6, 7 and 11 looked for and could not find. Not independently re-derived here.

### R6 — waves 1–5 contain real false negatives from PIC blindness

This was the largest unaudited surface and it did not survive. `structural_map.py` indexed only
literal-pool values and `MOVW`/`MOVT` pairs, never `ldr` + `add pc`, so every wave-1–5 negative
resting on `string_xrefs`, `dispatch.json` referrers or `mmio.json` is unreliable.

**Wave 4 H2 (thermal) is refuted. Verified here** — the claim was zero code references to the
thermal strings and no identifiable threshold compares:

```
0x63bed58e  subs    r5, r5, r4
0x63bed592  ldrsh.w r3, [r3]
0x63bed596  cmp     r5, r3           <- the threshold compare
0x63bed598  ble     #0x63bed5ae
0x63bed5a2  add     r0, pc           -> 0x63f950db  "Env:THERMAL_SHUTDOWN:(%d - %d) > %d"
0x63bed5a8  bl      #0x6396abc0
```

Threshold compares, warning/stop branches and the string references all exist. The audit lists
five further thermal sites and resolves `clipDurationPtm64_low/high` (wave 4/5 "no mapped
owners") to `0x6366fc2e` and `0x6366fc62`.

### R7 — `functions.json` is the root defect, and it is upstream of everything

Three distinct faults, all with confirmed consequences:

- **Anchors on `push {...,lr}`** → functions whose prologue loads a literal first are recorded
  late (`0x63be589c`→`0x63be58a2`, `0x63be50bc`→`0x63be50be`), which both hides their callers and
  loses the `add pc` that establishes their base. Leaf functions with no `push` — all 1,611
  getter thunks — are absent entirely.
- **Sizes stop at the first `bx lr`/`pop {pc}`** → reachable code past an early return is cut
  off. **Verified here**: `0x63be4c70` (`SET_MOVIE_FORMAT`) is truncated at the `pop` at
  `0x63be4e56`, discarding a tail that writes nine `0x645ff774` fields:
  `0x63be4e68 str.w lr,[r3,#0x20]` … `0x63be4e8a str r2,[r3,#0x44]`.
- **837 spurious `+2` duplicate entries**, now collapsed in `picxref`.

### R8 — two smaller admissions

- **`litmap.py selftest` is tautological.** Its "second pass" re-calls the same deterministic
  function on the same 400 functions, and its known-answer check compares `sample[0][2]` against
  `sample`. It cannot fail. `SELFTEST PASS` from it has never meant anything.
- **The prose claim that this image never materializes absolute data addresses is wrong.**
  Function-anchored `MOVW`/`MOVT` pairs account for **315** `flash_VA_range` constructions
  against `litmap`'s 253. PIC is the dominant idiom, not the only one.

### Status after the audit

| Question | Before | Now |
|---|---|---|
| Gate bypass (waves 11–12) | unresolved after two waves | **settled: no external bypass** |
| Verdict B, `hsrec_time` | NOT CONNECTED, "zero reads" | **NOT CONNECTED, corrected basis; copy channel closed** |
| Movie-AF `+0x67c/+0x680/+0x682` | no outside reader (unvalidated) | checker-only reader, uniform with `hsrec_time` |
| `0x63be5850` = dispatcher | asserted | **refuted**; real dispatcher `0x63be589c` |
| Wave 4 H2 thermal | closed, no references | **refuted**; compares and strings found |
| Waves 1–5 generally | unaudited | **unreliable where they rest on wave-1 maps** |
| 10-bit `McAvcYcData+0x36` | open | still open, and its wave-2.5 negative was PIC-blind |

The two original research questions are now in different states than I reported. The record limit
(Verdict B) is confirmed static-dead on better evidence. The 10-bit negative is **not** safe: it
was reached with the same blind tooling that produced the thermal false negative, so
"HARDWARE-WALLED (closed)" is downgraded to open pending a re-derivation with `picmap`/`picxref`.

## Wave 16 — tooling rebuilt on correct function boundaries (partial)

Work by Antigravity (commit `dc19f6b`), handed back mid-wave in `HANDOFF_CLAUDE.md`, then
checked here. This section records only what is verified or selftest-backed. P3, P4 and the rest
of P7 are **not finished**; see "Open" at the end.

Provenance labels used below:

- **verified here** — re-derived from the image bytes in this session.
- **selftest-backed** — produced by a tool whose known-answer selftest passed in this session.
- **Antigravity, not re-derived** — reported in the handoff, not independently checked yet.

All five selftests pass as of this write-up: `structural_map.py` 9/9, `litmap.py` 16/16,
`picmap.py`, `picxref.py` 10/10, `ptrslice.py` 5/5.

### P1 — `structural_map.py` rebuilt (selftest-backed)

The old builder scanned the whole 18.4 MB image for `push {...,lr}` bytes, so it found "functions"
in data. Antigravity bounded Thumb discovery to `.text` (`0x635C6000..0x63DCE15C`; `.init_array`
starts at `0x63dce15c`, and a separate ARM32 block sits at `0x64696c00..0x6469bc00`). It also
unioned four anchor sources: push prologues, stored Thumb pointers, CFG-decoded `BL`/tail-`B.W`
targets, and backward walks from a push to the true prologue. Extents now come from an
intra-function CFG walk instead of stopping at the first return, and `ldr`+`add pc` resolution was
added.

| Metric | Before | After |
|---|---|---|
| Functions | 59,615 | **112,059** |
| Entries over 8,192 bytes | 70 | 15 (max 20,712) |
| Garbage canary `0x640453e8` (6.6 MB) | present | **absent** |
| Reachable from tables | 13,315 (22.4%) | 74,638 (66.6%) |
| Functions with `string_xrefs` | 17 | 8,444 |
| Getter thunks in the map | 0 of 1,611 | 1,611 of 1,611 |
| Overlapping `+2/+4/+6` duplicates | 837 | 0 |

The selftest checks the wave-15 handoff controls as known answers:

- `0x63be589c` is present (size 218) and `0x63be58a2` is gone.
- `0x6392651c` now calls `0x63be589c`.
- `0x63be50bc` is present and `0x63be50be` is gone.
- `0x63be4c70` now ends at `0x63be4e9c`, so it includes the tail that was cut off.
- Both getters are present.
- All nine regression functions are intact.

Labels were re-merged at gate 0.5: 1,190 named, 453 candidates, and 24 lost because their old
anchors shifted.

### P5 — `litmap.py` selftest replaced (selftest-backed)

The old selftest could not fail (§Wave 15 R8). It now checks 14 hand-verified
`(function, site, literal)` triples plus two negative controls: the `add` at `0x63be4040` must not
be reported as a load, and `0xDEADBEEF` must be absent. The old 400-function check survives as
`litmap.py smoke` and is no longer called a selftest. The rebuild at cap `0x10000` gives **163,693**
literal loads and 125,396 distinct values (was 129,257 and 102,215).

**Every `litmap` "SELFTEST PASS" recorded before this wave carried no information.**

### P2 — `picmap.py` / `picxref.py` fixes and re-runs (selftest-backed; map numbers Antigravity, not re-derived)

`picmap.py` now:

- forgets a pending literal when its register is overwritten or clobbered by a call — the
  stale-fact class that hit `picxref` twice;
- decodes along CFG spans;
- collapses only overlapping duplicates;
- checks four hand-verified sites instead of one.

Rebuilt map: **111,335 resolutions, 36,034 distinct targets** (was 86,214 / 31,571).

`picxref.py` changed in two ways:

- **Duplicate collapse.** The wave-15 version dropped any entry 2, 4 or 6 bytes after another
  entry. That would also have dropped real functions sitting right after short stubs (1,347
  two-byte stubs and 25,124 four-byte stubs exist). It now drops an entry only if the previous one
  actually overlaps it.
- **Decoding.** It now decodes along CFG spans. **Linear decoding had stopped at `0x63952e18`
  inside `0x639526ac`, discarding 8,166 bytes even at `--cap 0x10000`.** So the wave-15 statement
  that the results were "cap-insensitive" was true of the cap but not of decoding; the wave-15
  counts were undercounts.

Re-run at cap `0x10000`:

| Base | Wave 15 | Wave 16 | `+0x110` |
|---|---|---|---|
| `0x645ff774` | 645 instances, 1,392 accesses | **673, 1,449** | write `0x63be4046`, read `0x63be61ce` (checker) — unchanged |
| `0x640e0998` (snapshot) | 119, 421 | **254, 756** | still **0** accesses |

The snapshot also still shows no accesses at `+0x67c`, `+0x680`, `+0x682` or `+0x684`.

The claim-by-claim reconciliation table for waves 10–15 is **not written yet**.

### P6 — `ptrslice.py`, targeted backward slicer (selftest-backed)

A backward slicer with these features:

- an instruction-level CFG;
- register aliases normalised (`sb`=`r9`, `sl`=`r10`, `fp`=`r11`, `ip`=`r12`);
- stack-slot spill tracking;
- PIC, `MOVW`/`MOVT` and getter resolution;
- caller expansion over `BL`/`B.W`;
- **`depth_exceeded` reported as its own outcome, never as "not found".**

Its five selftest gates are known answers from waves 14–15: the getter chain, the argument pass
into the struct copy, the `+0x110` writer, `depth_exceeded` at depth 1, and the upstream trace of
the codec sink.

### Verdict B — a third `+0x110` site, still not connected

`ptrslice.py audit-offset 0x645ff774 0x110 --depth 4` checked 439 `[reg,#0x110]` sites across all
112,059 functions and found three that hit this struct. The third is new. **Verified here:**

```
0x63926590  push   {r4, lr}
0x63926592  bl     #0x63be5728          ; init/reset routine
0x63be5728  ldr    r0, [pc, #4]
0x63be572a  add    r0, pc               ; r0 = 0x645ff774
0x63be572c  b.w    #0x63bea53c          ; tail call, not bx lr
   ...
0x63bea5c2  str.w  r5, [r0, #0xec]
0x63bea5c6  str.w  r5, [r0, #0x110]     ; hsrec_time
0x63bea5ca  str.w  r5, [r0, #0x114]
```

This is a bulk field initialiser, so it adds a **writer**, not a reader. Verdict B is unchanged:
the only reader is still the `0x4002` checker's echo comparison at `0x63be61ce`. The audit of the
snapshot base `0x640e0998` at `+0x110` found **0** sites. Each audit hit one `depth_exceeded`
path, which was re-sliced at depth 10 and resolves to `[r1+0x79c]+0x104`, a different object
(Antigravity, not re-derived).

**New blind spot for `picxref`:** `0x63be5728` has the getter shape but ends in a tail call
(`b.w`) rather than `bx lr`. `picxref.py`'s getter scan requires `bx lr`, so it cannot see these
thunks. `ptrslice.py` can. Any `picxref`-only negative remains subject to this.

### P3 — 10-bit depth byte: producer found, writer search not finished

The codec sink is unchanged (**verified here**). `0x636898d0` packs fields from its input record
`r1`:

- `+0x2f` is the comp/mode byte, mapped to 1, 2 or 3, otherwise 0.
- `+0x36` is the depth byte, normalised to a 0/1 flag and stored to output `+0x14` at
  `0x63689918`–`0x63689920`.

Wave 2.5 mapped `r1+0x36` to source byte `P+0xb2`, where `P = *(this+0x10)` in the
`sfmc_enc_timing` object, and this still holds. Wave 2.5 left two questions open: **who creates
`P`** (T1) and **whether `P` aliases the fixed table `0x64356e58`** (T2). This wave answers T1.

**The constructor (verified here).** `0x6475aedc` holds `0x646a8640` at `GOT+0x7628`, which is the
`sfmc_enc_timing` vtable minus 8.

```
0x63651850  push.w {r0,r1,r2,r4,r5,r6,r7,r8,sb,lr}   ; sfmc_enc_timing constructor
0x63651856  ldr.w  sb, [sp, #0x28]                    ; first stack argument
0x63651878  str.w  sb, [r4, #0x10]                    ; this+0x10 = P
0x6365187e  stm.w  r4, {r3, r6, r7, r8}               ; this+0 = vtable (GOT word + 8)
```

**Who supplies `P` (Antigravity, not re-derived).** The only caller is `0x636519ec`, reached from
`0x63651b58`, `0x63651ca0` and `0x63c22992`. It sets `P = r4 + 0xa78`, an object embedded in a
larger one, and constructs it with `0x63650e08`, which calls `0x63c49aa6(P+8, ...)`.

**`P`'s record region starts zeroed (verified here).** Inside `0x63c49aa6`, with `r4 = P+8`:

```
0x63c49b1a  add.w  r0, r4, #0x70          ; P+0x78
0x63c49b3e  movs   r2, #0xd0
0x63c49b42  blx    #0x63ad313c            ; memset
```

This covers `P+0x78..P+0x148`, exactly the `0xd0` bytes the copy-out helper `0x63c48faa` later
copies toward the codec. So the depth byte `P+0xb2` is **zero at construction**. Whether anything
later sets it nonzero is the remaining question.

**Wave 2.5 T3 table row corrected (verified here).** Wave 2.5 said the `0x636b17ac` caller passes
`this+4`, reading the depth byte from `this+0x3a`. It does not:

```
0x636b18f8  mov    r0, r4                 ; arg0 = this (old r4)
0x636b18fa  add    r4, sp, #0x20          ; r4 redefined
0x636b1906  adds   r3, r4, #4             ; r3 = sp+0x24, not this+4
0x636b1908  bl     #0x636af830
```

So all three codec paths pass **stack buffers**: `sp+0xc` from `0x63c641da`, and `sp+0x24` from
both `0x636b17ac` and `0x636b199c`. `ptrslice.py` traced all three upstream to these buffers.
This is the same stale-register misreading that has hit this project's tools three times, made
here by hand.

**The fixed table `0x64356e58` (Antigravity, not re-derived).** The rebuilt `picmap` finds 26
references (wave 2 found 4). It also finds references to `0x64356e40`/`44`/`48`. The words at
`0x64356e48..0x64356e58` form a 4-word array just before the table, and `0x64356e44` is only
`base - 4` for a pre-indexed loop.

**Alias status (T2):** `P` is now known to be `r4+0xa78` inside a larger constructed object, not a
PC-relative global. That **argues against** `P+0x7c` aliasing `0x64356e58`, but it does not prove
it. That needs `r4` resolved, and `r4` is not resolved.

> **Resolved in "Wave 18" below, and this directional argument happened to point the right way —
> for the wrong reason.** The proof did not need `r4` at all; it came from the *descriptor* the
> record is deserialized through. Correctly treated as non-probative here, per §4.

**Status: open.** No writer that sets `P+0xb2` nonzero has been identified. Under §4 R1 that is
**not** a negative: the mandatory positive control has not been run. That control is finding a
writer of the neighbouring comp byte `P+0xab`, which the codec uses as a 1/2/3 mode and so must be
written somewhere. "HARDWARE-WALLED (closed)" stays downgraded, as recorded in Wave 15.

### P7 — the command-table `+8` flag (partly verified)

**Verified here** — the dispatcher's check and the setter it calls:

```
0x63be58f4  add.w  r0, r5, #9
0x63be58f8  bl     #0x63be5734            ; runs for every command, before +8 is checked
0x63be58fc  ldrb   r3, [r5, #8]           ; static flag
0x63be58fe  cmp    r3, #0
0x63be5900  bne    #0x63be5970            ; flag != 0 -> return 1
0x63be5902  bl     #0x637edfb0            ; flag == 0 -> ...
0x637edfb0  ldr    r3, [pc, #8]
0x637edfb4  add    r3, pc                 ; -> 0x6467cb86
0x637edfb6  strb   r2, [r3]               ; = 1
```

**Antigravity, not re-derived:**

- `0x6467cb86` is read only via `0x637ecce0` and cleared only via `0x637ecd04`. Both are called
  only from `0x637f34e0`, which carries the `LC::SCAN_TIMEOUT` string.
- When the byte is set, that function calls `0x638204c4` and `0x637ecba0(0xa)`, then clears it.
- In the 322-record table, 276 commands have `flag=0` and 46 have `flag=1`.
  - The `flag=0` group is the active controls: `SET_MOVIE_FORMAT`, all 45 `PID_*`, and the
    `ZOOM_*`, `FOCUS_*`, `SET_AF_*` and `SET_STROBE_*` families.
  - The `flag=1` group is passive settings: `SET_HSMOVIE_REC_TIME`, `SET_WB_*`, `SET_DRIVE_MODE`,
    `SET_TC_*`, colour mode, NR, contrast, saturation, sharpness, brightness, and others.

**Working reading, not established:** a `flag=0` command marks activity that the `SCAN_TIMEOUT`
logic consumes, so active controls reset or redirect a timeout and passive settings do not. What
`0x638204c4` and reason code `0xa` mean has not been checked. Wave 6's question (b) is
**narrowed, not closed**.

### Open after Wave 16

| Item | State |
|---|---|
| P3 writer of `P+0xb2`, with the `P+0xab` positive control | not done |
| P3 alias: resolve `r4` in `0x636519ec`, compare `P+0x7c` to `0x64356e58 + n*0x3c` | not done |
| P7 meaning of `0x638204c4` / reason `0xa` | not done |
| P2 claim-by-claim reconciliation of waves 10–15 | not written |
| P4 re-audit of wave 1–5 negatives | not started |
| `picxref` tail-call thunk blind spot (`ldr r0; add r0,pc; b.w`) | known, unfixed |
| Re-derive Antigravity's map counts (P2 table) independently | not done |

## Wave 17 — the YC pin record: the positive control P3 required, and what it settles

Everything marked **verified here** was re-derived from the image bytes in this session.
**selftest-backed** means a tool whose known-answer selftest passed in this session produced it.
The pinned image hash was rechecked before any byte read; branch `deep-analysis`.

All six selftests pass: `structural_map.py` 9/9, `litmap.py` 16/16, `picmap.py`, `picxref.py`
**15/15** (was 10), `ptrslice.py` 5/5, and the new `recscan.py` 13/13.

### S1 — `picxref`'s tail-call thunk blind spot is closed, and the negatives survive it

Wave 16 recorded this as known and unfixed: `0x63be5728` has the getter shape but ends in `b.w`,
so `find_getters` (which requires `bx lr`) could not see it, and the function it tail-calls never
forms the base itself. `ptrslice.py` found the third `+0x110` writer through it; `picxref` could
not. `picxref.py` now has `find_arg_thunks`, and it reproduces that finding independently.

The detector needs three filters, and saying why matters more than the code:

| Filter | Why | Effect |
|---|---|---|
| register must be `r0`-`r3` | AAPCS argument registers; a base left in `r4`-`r12` across a tail call is callee-saved, not an argument | — |
| branch target must be an exact `functions.json` start | the dominant raw hit is an in-function `b.w` jumping forward over an inline literal pool (`0x63be0e66` forms the base and branches 12 bytes to `0x63be0e72`), already counted via its own `add pc` | 3,241 raw shapes → 312 |
| thunk must sit outside the callee's extent | a backward local jump is not a call into the function | — |

Unfiltered the scan reported **3,330** "thunks", 11 of them for `0x645ff774`, all but one spurious.
That is the same over-broad reading that this project has now made four times; it is recorded here
because the filtered count is only trustworthy next to the unfiltered one.

**Verified here**, the one real case:

```
0x63be5728  01 48        ldr r0, [pc, #4]      ; pool 0x63be5730 = 0x00a1a046
0x63be572a  78 44        add r0, pc            ; 0xa1a046 + 0x63be572e = 0x645ff774
0x63be572c  04 f0 06 bf  b.w #0x63bea53c       ; tail call, not bx lr
0x63bea5c6  c0 f8 10 51  str.w r5, [r0, #0x110]
```

312 argument thunks exist image-wide; exactly **1** forms `0x645ff774` and **0** form the snapshot
base `0x640e0998`. The `0x645ff774` census grows from 1,449 accesses to **2,032** (selftest-backed).

**Every new access is a write, from the bulk initialiser `0x63bea53c`. No new reader appears.**

| offset | before | after |
|---|---|---|
| `+0x110` (`hsrec_time`) | 1 write, 1 read | 2 writes, **1 read** (still only the `0x4002` checker's echo at `0x63be61ce`) |
| `+0x67c`, `+0x680`, `+0x682` | 1 write, 1 read | 2 writes, 1 read (own checker) |
| `+0x684` | 1 write, 1 read | 2 writes, 1 read (own handler) |

So **Verdict B is undisturbed**, and the movie-AF uniformity holds, now measured by a tool that can
see the channel it was previously blind to rather than by an argument about why the gap was safe.
Wave 14's mistake was exactly that kind of argument, so this distinction is the point.

### S2 — `recscan.py`, because the codec record has no resolvable base

`P` is `r4+0xa78` inside a larger constructed object, not a PC-relative global, so `picxref` and
`litmap` cannot reach the record at all, and an offset-only store scan over 112,059 functions
returns noise — Wave 2 ran that scan and correctly refused to conclude from it. `recscan.py`
answers four bounded questions instead: `copies <size>`, `fields <lo> <hi>`, `rows <base> <stride>`
and `pair <offA> <offB>`. Its selftest gates on the two copy-out gate reads, the `0xd0` memset, the
`+0x2f` row write, three separate addressing forms, two negative controls, and the codec sink's own
two-field read as a shape control.

### S3 — the codec record's producer chain (verified here)

The record the codec reads is a **0x3c-byte row**, and its producer is now identified end to end.
Only 13 calls in the whole image copy or fill exactly `0xd0` bytes (selftest-backed), which is what
made this tractable. Three write `this+0x70`, and **all three are zeroing** — `0x63c48ff6`,
`0x63c4905c` and the constructor `0x63c49aa6`. Nothing bulk-populates the record.

The populator is `0x63c491c8`, and it is explicit:

```
0x63c491ca  04 46        mov   r4, r0            ; this = the P+8 object
0x63c491d0  0d 46        mov   r5, r1            ; source object
0x63c491d4  04 f1 74 01  add.w r1, r4, #0x74     ; out-param = this+0x74
0x63c491d8  d9 f7 d3 fe  bl    #0x63c22f82
0x63c491e0  84 f8 70 00  strb.w r0, [r4, #0x70]  ; valid flag = that call's return
```

`this+0x74` is exactly the codec's record base: the copy-out at `0x63c48fc2` sends `this+0x70`
to `sp+8`, and the caller passes `sp+0xc` on, so codec `r1` = `this+0x74` = `P+0x7c`. The object
holds a series of (flag byte, payload) pairs — `+0x70`/`+0x74`, `+0xb0`/`+0xb4`, `+0xd0`/`+0xd4` —
and the copy-out gate tests the first two flags, `[this+0x70]` and `[this+0xb0]`, before copying.

Inside `0x63c22f82` the row is produced and handed over:

```
0x63c22f84  95 b0        sub  sp, #0x54          ; a 0x54-byte value object
0x63c22f8c  98 f6 cc fe  bl   #0x63abbd28        ; ctor: memset(temp+0x14, 0, 0x3c)
0x63c22f94  6a f1 58 fb  bl   #0x63d8d648        ; fill temp from a descriptor lookup
0x63c22f98  28 b9        cbnz r0, #0x63c22fa6    ; lookup failed -> return 0
0x63c22f9e  69 f1 0b ff  bl   #0x63d8cdb8        ; copy temp's row -> out
0x63c22fa2  01 24        movs r4, #1             ; return 1
```

`0x63d8cdb8` copies **0x3c bytes from `r0+0x14` to `r1`**, and `0x63d8cd96` immediately before it
is the mirror, copying 0x3c bytes **into** `r0+0x14`. `0x63d8cd96` is the helper Wave 2 found at
`0x63956c38` taking `0x64356e58 + index*0x3c` as its source. So the codec record and the
`0x64356e58` rows are the same 0x3c-byte type, moved by the same pair of helpers.

### S4 — Wave 2's "read-only" verdict is refuted: `0x63955c24` writes the array

`picxref base 0x64356e58` now reports 26 formations and, against Wave 2, **writes**:

```
0x63955cfe  ldr.w r3, [pc, #0x5a8]   ; 0x00a0114c
0x63955d04  movs  r1, #0x3c
0x63955d06  muls  r1, r5, r1         ; index * 0x3c
0x63955d08  add   r3, pc             ; 0xa0114c + 0x63955d0c = 0x64356e58
0x63955d0a  adds  r2, r3, r1         ; &row[index]
0x63955d0c  strb  r0, [r3, r1]       ; row[index] +0x0 = 1   (valid)
```

and at `0x6395627c`, on the failure path, the same byte is set to 0. Wave 2 saw four formations
instead of 26, and no writes, because `structural_map.py` was PIC-blind and the two owning
functions were mis-recorded. This is the fifth wave-1-to-5 negative to fall to PIC blindness, as
Wave 15 R6 predicted.

### S5 — the positive control P3 required, and the complete row map

Wave 16 made this mandatory: no negative on the depth byte counts until a writer of a
**neighbouring** field is found by the same method. It is found (**verified here**):

```
0x63955e94  94 f8 3c 10  ldrb.w r1, [r4, #0x3c]   ; source flag
0x63955e9a  41 b1        cbz    r1, #0x63955eae
0x63955ea4  00 fb 05 22  mla    r2, r0, r5, r2    ; r0 = 0x3c -> &row[index]
0x63955ea8  82 f8 2f 30  strb.w r3, [r2, #0x2f]   ; comp = 1
   ... else branch:
0x63955eb8  83 f8 2f 10  strb.w r1, [r3, #0x2f]   ; comp = 0
```

That is the comp byte the codec reads at record `+0x2f` and maps to 1, 2 or 3. The control passes.

Getting the rest of the row needed three addressing forms the obvious scan misses, each of which
would on its own have produced a false negative:

- `mla rD,#0x3c,index,base` — the row pointer itself.
- a **re-base**: `0x63955ef6 add.w r3, r2, #0x30` then `0x63955efa strh r0, [r3, #4]` is a write to
  row `+0x34`, not `r3+4`. Grepping for `[r2,#...]` sees 31 stores and misses this one.
- `muls` + `adds`, and register-indexed `[r3,r1]`, used for the low fields.

With all of them tracked, the array has **48 accesses, all in `0x63955c24`** (selftest-backed):

| | row bytes |
|---|---|
| written | `0x0`, `0x4`-`0x9`, `0xc`-`0x11`, `0x13`-`0x35`, `0x38`-`0x39` |
| never touched | `0x1`-`0x3`, `0xa`, `0xb`, `0x12`, **`0x36`, `0x37`**, `0x3a`, `0x3b` |

**The depth byte at `+0x36` is never written**, while the comp byte at `+0x2f`, the halfword at
`+0x34`/`+0x35` immediately before it, and the halfword at `+0x38`/`+0x39` immediately after it all
are. `+0x36`/`+0x37` is a two-byte hole in an otherwise unbroken written run from `0x13` to `0x35`.

A row pointer handed to a callee would escape this census, so those are reported too. There are
exactly two, and neither writes the row: `0x63956c40` passes it to `0x63d8cd96` as the copy
**source**, and `0x63955d5e` passes `r2` into `0x635dff40`, which is `__aeabi_uidiv` (a `clz`
reciprocal divide) — a register that merely survived into an unrelated call, not an argument.

Image-wide, `recscan pair 0x2f 0x36 --exact` finds 36 bases carrying both fields as byte accesses,
23 of them writing `+0x36`. None has a `0x3c` stride (the two strided ones are `0xc8` and `0x86c`).
So no other record of this shape has its depth byte written either. Without base tracking the same
query returns 712 bases, because a word access at `+0x2c` overlaps `+0x2f`; Wave 2's 105-function
offset scan was this measurement, and its refusal to conclude was correct.

### S6 — what the array is: `SyncYCOut.cpp` YC pin parameters

Both owning functions reference `SyncYCOut.cpp` (`0x63f207d8`), and `0x639563c0` references
`PIN_YC_FACE face param error`, `EE / REC / PROXY / 4K EE PIN_OUT_STATE is not READY`,
`EE PIN send err_code[%d] frc_count[%d] inc_count[%d] disp_info[%d]`, `[RECPin] vx[%d] vy[%d]`,
`EV SYNC_EE_PIN_START` and `SendYCPin[%d] is error %x!` (**verified here**).

So `0x64356e58` is the **per-pin YC output parameter array** of `SyncYCOut.cpp` — one 0x3c-byte
`McAvcYcData` row per output pin (EE, REC, PROXY, 4K EE). `0x63955c24` is its builder, called as
`build(pin_index, src, out_flag)`: `r5` is the pin index from `r0`, and `0x63955c34`
(`ldr.w r2,[r3,r0,lsl #2]`) indexes a per-pin pointer table, returning early with the flag cleared
when that entry is null. It bounds nothing itself; its three callers are `0x63944628`,
`0x63944f78` and `0x63956380`.

That the codec's depth byte comes from a YC **output pin** descriptor, built per pin from a source
object's flag bytes, is the clearest statement of the 10-bit question's shape the project has had.

### S7 — where the 10-bit question now stands

Established, with a passing positive control:

1. The record region is zeroed at construction — `memset(P+0x78, 0, 0xd0)` at `0x63c49b42`, plus two
   further reset methods — so the depth byte starts at 0 (**verified here**, confirms Wave 16).
2. The record is a `McAvcYcData` row moved by `0x63d8cd96` / `0x63d8cdb8`.
3. The only code in this image that populates such rows is `0x63955c24`, and it writes the
   neighbouring comp byte but never `+0x36`.
4. The array is `.bss`, so its image bytes say nothing; this was never evidence either way.

**Still open, and it is one specific thing.** `0x63c22f82` fills its temp through
`0x63d8d648` → `0x63d8d204`, which is a generic lookup over a descriptor at `arg0+4`, reading a
base at `+0x18`, an offset at `+0x1c` and a size at `+0xc`. That descriptor's base is **not** shown
to be `0x64356e58`. The type match (0x3c row, same helper pair, same `+0x2f`/`+0x36` layout) is
strong but it is not the alias proof Wave 2.5 T2 asked for, and it is not claimed as one.

So: the depth byte is zero-initialised and has no writer in the one YC-pin populator this image
contains, found by a method that locates its neighbour. That is the first **controlled** negative
on this question in seventeen waves. It is not yet a proof, because the descriptor that feeds the
codec's copy is not tied to the array. `"HARDWARE-WALLED (closed)"` stays downgraded, as Wave 15
left it — but it is now downgraded with evidence rather than for want of any.

### S8 — P7: what the `+8` flag reaches (verified here)

Wave 16 left the downstream of `LC::SCAN_TIMEOUT` unchecked. Both targets are two-instruction
PIC setters:

```
0x638204c4  02 4b  ldr r3,[pc,#8] ; 0x00e5ceac
0x638204c6  01 22  movs r2,#1
0x638204c8  7b 44  add r3,pc      ; 0xe5ceac + 0x638204cc = 0x6467d378
0x638204ca  1a 70  strb r2,[r3]   ; flag = 1

0x637ecba0  01 4b  ldr r3,[pc,#4] ; 0x00a26a92
0x637ecba2  7b 44  add r3,pc      ; 0xa26a92 + 0x637ecba6 = 0x64213638
0x637ecba4  18 60  str r0,[r3]    ; reason word = 0xa
```

`0x638204d4` is the matching clear of `0x6467d378`. Censuses (selftest-backed):
`0x6467d378` has 2 writes and 4 readers (`0x638204ec`, `0x638204f8`, `0x63820510`, `0x6382057c`);
`0x64213638` has 2 writes and 2 readers (`0x637ecb94`, a getter, and `0x637ee078`). So the `flag=0`
path sets a byte flag and records reason `0xa` in a word, both of which are read elsewhere — these
are a latched state and a last-reason code, not dead stores. The format string of `0x637f34e0` is
`LC::SCAN_TIMEOUT %d, %d, %d, %d, %d, %d, %d, %d` (`0x63f032da`). None of the six functions carries
a name or further string, so **what the flag and reason `0xa` mean is still not named.** Wave 6's
question (b) stays narrowed, not closed.

### Open after Wave 17

| Item | State |
|---|---|
| P3 alias (Wave 2.5 T2): tie `0x63d8d204`'s descriptor base to `0x64356e58` | the one thing blocking a proof |
| P3: which of `0x63c491c8`'s four callers runs, and the pin index used | not done |
| P7: name `0x6467d378` and reason `0xa` from their four readers | readers found, semantics unnamed |
| P2 claim-by-claim reconciliation of waves 10–15 | not written |
| P4 re-audit of wave 1–5 negatives | not started; S4 is the fifth confirmed casualty |
| Re-derive Antigravity's Wave 16 map counts independently | not done |
| `picxref` register-indexed accesses report `offset=None` | known; `recscan rows` covers it for strided arrays |

(Superseded by "Open after Wave 18" at the end of this file.)

## Wave 18 — the alias is settled: the codec's record is **not** `0x64356e58`

Wave 2.5's T2 question — does the codec's `P+0x7c` record alias the fixed table `0x64356e58`? —
has been the single blocker on a proof since wave 2, and Wave 17 closed with it as the only
"one thing blocking a proof". It is now answered, in the negative. The two are the same
`McAvcYcData` type with the same 0x3c layout (which is exactly why every wave that compared
field offsets found them agreeing), but they are **different instances, in different storage
classes, written by different producers.**

### S1 — the descriptor's backing store is a serialized SDF blob, magic `SSYC`

`0x63d8d204(r0=desc, r1=out)` does not index an array. It reads a buffer base from `[desc+0x18]`,
an offset from `[desc+0x1c]` and a magic pointer from `[desc+0xc]`, and hands them to
`0x63d8d57e`, which **walks a linked list of entries, matching each entry's id against a key.**
The magic pointer is set by the descriptor's ctor `0x63644a38` to `0x63ed0b63`, and the four
bytes there are `'SSYC'`. Its string neighbours name the class and the compilation unit:

```
0x63ed0b63  "SSYC"
            "22SdfDataStructureYcBase"
            "SdfMemMgr.cpp"
            "[SDF][ERROR]"
```

So the record the codec reads is **sub-structure id 0 of a serialized `SdfDataStructureYcBase`
blob**, deserialized into the caller's 0x3c-byte buffer — not an element of a table.

### S2 — the blob format, recovered from its own walker

Read off `0x63d8d57e` and its accessors; all offsets relative to the blob base:

| Where | Field | Read at |
|---|---|---|
| blob `+0x00` | magic, 4-byte `memcmp` against `[desc+0xc]` | `0x63d8d48a` |
| blob `+0x0c` | entry count | `0x63d8d4a6` |
| blob `+0x10` | offset of the first entry | `0x63d8d4ae` |
| entry `+0x04` | id, compared against the key | `0x63d8d4b8` |
| entry `+0x0c` | payload offset | `0x63d8d4c8` |
| entry `+0x14` | next-entry offset (0 terminates) | `0x63d8d4dc` |

### S3 — no such blob exists in `av-cam.bin`

With the header layout in hand, every `'SSYC'` occurrence in the image can be tested as a
candidate blob base. There are 14, and **none of them is one**:

- three are literal-pool words loading the constant `0x43595353` (`0x636019c4`, `0x637158c6`,
  `0x63aadd3a`) — i.e. the magic compared as an immediate, not a header;
- one is the magic string `0x63ed0b63` itself;
- one is inside a method name;
- nine are rows of a format-tag table at `0x647529d7` (`SSHV` / `SSYC` / `SDSV` …).

Each candidate's `+0xc`/`+0x10` fail the count/offset sanity test. **The blob is built at runtime
and is not firmware content**, so the record's *values* are not determinable from this image by
any method. That is a hard limit on the 10-bit question, and it is worth stating plainly: no
further static work on this image can read the depth byte's value. Only its *writers* are
answerable statically — which is what S5–S6 do.

### S4 — where the buffer comes from: a memory-manager handle, not an address

The setter is `0x63d8d1f0(desc, base, size, off)`:

```
0x63d8d1f6  81 61  str r1,[r0,#0x18]   ; blob base
0x63d8d1f8  c3 61  str r3,[r0,#0x1c]   ; offset
0x63d8d1fa  02 62  str r2,[r0,#0x20]   ; size
0x63d8d200  b.w 0x63d8d1c0             ; tail call: re-reads them and computes base+offset
```

Two independent callers reach it with the same shape, and both get `base` from
`0x63c0cddc(handle, 0x10, 2)`:

- **the codec path** — `0x63c22f4c(src, p)` copies a 0x14-byte buffer descriptor into `src+0x28`
  and calls `setBuffer(src+4, p[+8], p[+0x10], p[+0xc])`. Its caller `0x63c21494` fills that
  descriptor: `0x63644688(obj+0x1b4, sp+4)` yields a handle/size pair in `sp+0x2c`/`sp+0x30`,
  and `0x63c0cddc([sp+0x2c], 0x10, 2)` at `0x63c214c6` turns the handle into the base.
- **the VDF path** — `0x6371ecfc` does `0x63c0cddc([r4+0xe0], 0x10, 2)`, takes the size from
  `[r4+0xe4]`, passes offset 0 and `desc = r4+0x14`, and zeroes the buffer's first byte at
  `0x6371ed1e` before populating it.

`0x63c0cddc` is **not** an alignment helper (an earlier reading of it in this session was wrong
before it was disassembled): it is a two-key dispatcher that selects an arm by `(r1=kind,
r2=sub)` and tail-calls into the memory manager's vtable —
`*(table + 0x6964)` → `[+0x14]` → `[+0x30c]` → `blx` (`0x635e3c50`, `0x635e3c6c`). So the blob's
base is a **runtime value obtained by a virtual call on a memory-manager object.**

That is the structural refutation of the alias, independent of any field census.
`0x64356e58` is a link-time `.bss` address, formed PC-relative at 26 sites and written by one
`.text` function. The codec's record is at a base that does not exist until a memory manager
hands it over through a vtable. **Nothing can make those the same storage.**

### S5 — two more producers of this record, both in VDF

`recscan`'s `pair` had been blind to all of them, because the record arrives as a *return value*
and the tool had no root for `r0` after a call. Adding call-return roots (S7) exposed them:

| Function | Name | Does |
|---|---|---|
| `0x63739a58` | `VDF::VdfInputCmdUpdateYuvPin::changeSSYCData` | writes `+0x2f` at `0x63739aa6`, plus `+0x2c`, `+0x31`, halves `+0x1a`/`+0x22`/`+0x2a`; reads `+0x32` |
| `0x637317b8` | `VDF::VdfInputCmdEscapeDispMem::Execute` | writes `+0x2f` at `0x637319c8` and `0x637319ce` |
| `0x6373c838` | `VDF::rc_resize_prm_gen(…, RC_RESIZE*)` | reads `+0x2f` at `0x6373c938` |

All three reach the payload the same way: `0x6371d5c8` opens an accessor over the control
buffer, and `0x63ca6390(acc, idx)` returns `[acc+4] + entry[idx].payload_offset`. `r4 =
payload(id 0)` — **the same id `0x63c22f82` looks up on the codec path.** So these functions and
the codec are reading the same sub-structure of the same kind of blob.

### S6 — the measurement: three writers of the comp byte, zero touching the depth byte

Image-wide sweep over `ret(0x63ca6390)`-rooted bases, from known function starts:

```
=== count of ret(0x63ca6390) bases in each sweep ===
+0x2f : 4
+0x36 : 0
=== owning functions of the +0x2f writers ===
0x637317b8 (size 866)  ==>  write w1 +0x2f  at 0x637319c8  (strb.w [r0])  base=ret(0x63ca6390)
0x637317b8 (size 866)  ==>  write w1 +0x2f  at 0x637319ce  (strb.w [r0])  base=ret(0x63ca6390)
0x6373c838 (size 574)  ==>  read  w1 +0x2f  at 0x6373c938  (ldrb.w [r5])  base=ret(0x63ca6390)
```

The positive control is intrinsic here and did not have to be constructed: the method that finds
**four** accesses to the comp byte at `+0x2f` finds **none** to the depth byte at `+0x36`, on the
same bases, in the same sweep. Combined with Wave 17's result on the other instance — where
`0x63955c24`'s complete 48-access row map writes `+0x2f` but leaves `+0x36` among the eight bytes
never touched — the position is now:

> **Two independent `McAvcYcData` producers exist in this image. Both write the component byte at
> `+0x2f`. Neither writes the depth byte at `+0x36`.**

That is two controlled negatives by two different methods on two different instances. It is still
not a proof that the field is unused — S3 shows the blob's contents are outside this image, and a
third producer could live in code this image does not contain — but the claim "no writer of
`+0x36` has been found by a method demonstrated to find its neighbour" is now true twice over.

### S7 — the tooling change, and why it was load-bearing

`recscan` grew call-return roots: after `bl 0x…`, `r0` is bound to the symbolic root
`ret(0x…)`. Before this, a record obtained from an accessor had no root at all, so
`changeSSYCData` — a function that writes the very field under investigation — was **invisible to
`pair`**. This is the Wave 14 failure mode again in a new place: a tool's zero is worth nothing
until the tool is shown to find the positive case, and here the tool could not have found it.

Two further fixes went in with it:

- field loads now carry root `"MEM"` instead of `None`. `None` had meant "resolved absolute", so
  every value loaded from memory was being treated as a resolved base; `stores --off 0x18` fell
  from 1,819 noise rows to 104, and an `mla` on a memory-rooted base is no longer misread as an
  array index.
- the call detector is bounded by the owning function's extent, so an intra-function `b.w` over
  an inline literal pool is no longer counted as a call (this had inflated the row-pointer
  escape count from 2 to 9 in Wave 17's map).

`recscan.py` now passes **15/15** gates, the last two being "call-return base: `0x63739aa6`
writes `+0x2f` on `ret(0x63ca6390)`" and the negative "`changeSSYCData` writes nothing at
`+0x36`". `picxref.py` holds at 15/15.

### S8 — what this costs the earlier waves

Wave 2.5's T2 is closed, but not in the direction the question assumed, and that invalidates the
*reasoning* of anything that treated the codec record and the array as one object. Reviewing the
chain: no wave actually asserted the alias as fact — wave 2.5 raised it as a question and waves
15 and 17 both named it as the open blocker — so nothing needs retracting. What changes is that
the array's field map (Wave 17 S5–S7) is now known to be evidence about **SyncYCOut's per-pin
output parameters**, not about the codec's input record. The codec's record needed its own
census, and S5–S6 are it.

### Open after Wave 18

| Item | State |
|---|---|
| P3 alias (Wave 2.5 T2) | **closed** — not an alias; different storage classes, different producers (S4) |
| P3: can the depth byte's *value* be read statically? | **no** — the blob is runtime-built and absent from the image (S3). This line of attack is exhausted |
| P3: is there a writer of `+0x36` anywhere? | two controlled negatives on two instances (Wave 17 S5–S7, Wave 18 S6). Remaining gap: code outside this image |
| P3: which of `0x63c491c8`'s four callers runs, and the pin index used | **resolved in Wave 19 Q4** |
| P7: name `0x6467d378` and reason `0xa` from their four readers | **resolved in Wave 19 Q5** |
| P2 claim-by-claim reconciliation of waves 10–15 | **completed in Wave 19 Q2** |
| P4 re-audit of wave 1–5 negatives | **completed in Wave 19 Q1** |
| Re-derive Antigravity's Wave 16 map counts independently | **deferred to a non-Antigravity session (Q3)** |
| `picxref` register-indexed accesses report `offset=None` | known; `recscan rows` covers it for strided arrays |
| `recscan` merges two distinct objects returned by one callee into one `ret(…)` symbol | known; S6's counts are per-site, which is what the shape test needs |

## Wave 19 — Q1/Q2/Q4/Q5/Q6: size-4 soundness, waves 1–5 & 10–15 audits, codec config, and `LC::SCAN_TIMEOUT` (2026-12-02)

Firmware SHA-256 verified as
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; branch `deep-analysis`.
Provenance labels: **verified here** (re-derived from image bytes or raw map files in this
session); **selftest-backed** (produced by a tool whose enumerated selftest passed in this
session).

### Q6 — Housekeeping and tool gates (selftest-backed / verified here)

All six active tools pass their selftests: `structural_map.py` 9/9, `litmap.py` 16/16,
`picmap.py` **16/16** (upgraded), `picxref.py` 15/15, `recscan.py` 15/15, and `ptrslice.py` 5/5.

- **`ptrtrack.py` retired.** Moved `scripts/ptrtrack.py` and `ptrtrack_registry.json` to
  `attic/` (`git mv`) and deleted the 66.8 MB gitignored `ptrtrack.json` cache so no future wave
  cites it by accident.
- **`picmap.py` upgraded to 16 enumerated gates.** Replaced the non-enumerated `SELFTEST PASS`
  check with 13 hand-verified PIC sites (the 4 original `0x645ff774`/`0x647538b4`/`0x63f8d281`
  resolutions, 4 thermal strings in `0x63bed528`/`0x63bed924`, `clipDurationPtm64_low/high` in
  `0x6366f1f4`, `0x64356e58` at `0x63955d08`/`0x63955ea2`, and `0x63952f18 -> 0x640e0998` past
  `0x63952e18` to gate CFG spans across literal pools), plus printable C strings >= 1,000
  (`1,882` in first 3,000 functions), non-add/absent-target negative, and a synthetic
  overwritten-pending-literal negative control. Passes **16/16**.
- **All 15 entries > 8,192 bytes in `functions.json` verified as real functions (verified here).**
  Twelve have 90–99% CFG span coverage across 16–280 spans (max `20,712` bytes at `0x63aef810`,
  `cov=20,232`). The three with small `cov` vs `size` — `0x635d0170` (`size=11,340`, `cov=268`),
  `0x638bf6d8` (`size=9,262`, `cov=66`), and `0x6395d4d4` (`size=8,386`, `cov=54`) — are all
  legitimate 32-bit offset switch functions using `adr rB, #8; ldr.w rT, [rB, rIdx, lsl #2];
  add rB, rT; bx rB` (`r3 <= 0x35`, `r4 <= 0x7b`, `r0 <= 0xff`) with `bhi.w` default blocks at
  the tail of the function (`trace_cfg_lite` only walks `tbb`/`tbh` switch tables).

### Q1 Step 1 — Size-4 anchor soundness in `functions.json` (verified here)

`functions.json` contains `112,059` entries: `1,422` of size `2` and `25,128` of size `4`. Both
small-stub positive controls match: `0x63dc6116` (`size=2`, `bx lr`, stored Thumb ptr) and
`0x63dc5ff8` (`size=4`, `movs r0,#1; bx lr`, stored Thumb ptr).

A random sample of **200** size-4 entries (`random.Random(20261202)`) classifies as:

| Classification | Count (n=200) | Rate |
|---|---:|---|
| Real 2-insn constant-return stub (`movs; bx lr`) | 89 | 44.5% |
| Real 4-byte `b.w` branch thunk | 88 | 44.0% |
| Real other 2-insn `bx lr` stub (with caller/table/stored-ptr provenance) | 22 | 11.0% |
| False anchor (`0x635c97ea`: second halfword `0xb53c` of `b.w` at `0x635c97e8`, + `pop`) | 1 | 0.50% |

False-anchor rate in the `n=200` sample: **0.50%** (95% Wilson CI: **[0.09%, 2.78%]**).

An exhaustive check over all **25,128** size-4 entries confirms this:
- `25,019 / 25,128` (**99.57%**) have incoming callers, pointer-table membership, or stored Thumb
  pointer provenance AND end in `bx lr` / `b.w` (`12,208` constant-return stubs, `9,747` `b.w`
  thunks, `3,064` other 2-insn `bx lr` stubs).
- `36 / 25,128` (`0.14%`) have provenance without a 4-byte return (mostly 8-byte `ldr; add pc;
  b.w` arg thunks split at `+4`).
- `73 / 25,128` (**0.29%**, 95% Wilson CI **[0.23%, 0.36%]**) are orphan push/data anchors with no
  caller, table, or stored-pointer provenance; `59 / 73` are second halfwords of 32-bit `b.w`
  instructions whose encoding happened to match `0xB5xx`.

Because the false-anchor rate is **0.50% (<< 10%)**, no intrusive filter was added to
`structural_map.py`, and **Wave 18 S6's image-wide sweep (`0` vs `4` accesses on
`ret(0x63ca6390)`) is unaffected by anchor noise.**

### Q1 Steps 2–4 — Re-audit of waves 1–5 negatives (selftest-backed / verified here)

Mandatory positive controls passed in the same run on `picmap.json` / `functions.json`:
- All 5 thermal strings (`0x63f950db`, `0x63f950ff`, `0x63f951dc`, `0x63f951fa`, `0x63f95216`)
  resolve to owners `0x63bed528` and `0x63bed924`.
- `0x64356e58` resolves at `26` sites across `0x63955c24` and `0x639563c0`.

| Wave & Claim | Prior Basis | Current Evidence (rebuilt maps) | Verdict |
|---|---|---|---|
| W1: 59,400 fns; 22.42% table-reachable; 17 `string_xrefs` | W1 push-only `functions.json` | `112,059` fns; `74,638` (`66.61%`) reachable; `8,444` `string_xrefs` | **Refuted** (W16) |
| W1: 524 unclassified tables; `0x646d719c` no registrar | W1 literal/`MOVW` `dispatch.json` | `493` `unknown` of `1,478`; `86` with registrar (`70` via PIC); `0x646d719c` has `31` PIC hits (`0x63695000`+) | **Refuted** (`0x646d719c`) / **Updated** |
| W1: 436 MMIO pages, 420 unnamed | W1 `mmio.json` | `448` reported pages (`539` candidate pages), `441` `unknown`, `81` with tag/class hints, `0` with PIC mode | **Updated** (MMIO remains `ldr_literal`) |
| W2 Job A: `0x646d719c` 0 `xt-forge` xrefs / no consumer | `xt-forge` / `dispatch.json` | `31` `picmap` hits (`32` copy consumers in W3 D1; `0x636962bc` split at interior anchor `0x6369631a` so `size=94`) | **Refuted** (W3/W9/W19) |
| W2 Job B: `liro` 0, `boot_rtos` 0, `usb_storage` 0 | W1 17 `string_xrefs` | Rebuilt `DIRECT_PATTERNS` (`meta+str`): `liro` **231**, `boot_rtos` **33**, `usb_storage` **2** | **Refuted** (`liro`/`boot_rtos`) |
| W2 Job C1: no call sets port mode `[2:0]=7` via `0x639d92c8` | W1 callers of `0x639d92c8` | Direct/1-hop callers still pass mode `5`/`6` (fmt `7` != mode `7`); 2-hop `0x63d5409c -> 0x63d54140` adds 18 callers (`0x63c897e8`, `0x63d3d8bc` pass dynamic `r0` mode with `fmt=7`) | **Survives** (static sites; dynamic `r0` callers noted) |
| W2 Job C2: `0x64356e58` 4 formations, read-only; `.bss` zero bytes | W1 `functions.json` + `.bss` image | `26` formations; `0x63955c24` writes `48` accesses; `0x64046115..0x64696c80` is `.bss` | **Refuted** (W17) |
| W2 Job C2: 6 `+0x36` candidates unreachable from codec closure | W1 direct call graph | Still `False` across `459`-function closure from `0x636b12e4`/`0x636af830`; all 6 owners carry `strings=[]` | **Survives** |
| W2.5 T1: no ctor/allocator for `sfmc_enc_timing+0x10`; 17 methods uncalled | W1 `functions.json` | Ctor `0x63651850 <- 0x636519ec` found (W16); slot 0 `0x636515a0` has callers, slots 1–24 still vtable-only | **Partly Refuted** (W16) |
| W2.5 T2: `P+0x7c` vs `0x64356e58` alias undecidable statically | W2.5 pointers | Distinct: `SSYC` blob id 0 via `0x63c0cddc` mem-mgr vtable vs `.bss` array | **Refuted** (W18) |
| W2.5 T3: `0x636b17ac` passes `this+4`; no `+0x36` writer | manual trace + W1 closure | `0x636b17ac` passes `sp+0x24` (W16); `+0x36` writer still negative on controlled SSYC sweep (W18) | **Partly Refuted** (`this+4`) / **Survives** (`+0x36`) |
| W3 Job D2: no literal/store registrar rewriting `0x646d719c` | literal/direct scan | `31` PIC reads only (`ldr+add pc` -> `memcpy`); no PIC writes into `0x646d719c..0x646da7a0` | **Survives** |
| W3 Job D3 / W4 I: `81` unmapped `b.w` targets; `0` labeled `+0x8` targets | W1 `functions.json` | **`80/81` now exact** in `functions.json` (only `0x63c4f73c` unmapped); `0/1,233` targets have `string_xrefs`/RTTI | **Partly Refuted** (`80/81`) / **Survives** (attribution) |
| W3 Job D4: no sibling table with typeinfo `0x646d7020` | W1 `dispatch.json` | Still `0` in `dispatch.json` (`0x646d7020` words are `0x646a7b94` and the `0x646d701c..0x646d7198` `sm_output_` RTTI cluster) | **Survives** |
| W3 Job E: `usb_storage` 0 (2 seeds) | W1 metadata | `DIRECT_PATTERNS` (`meta+str`): `2` (`0x63be976c`, `0x63bedcfc`) | **Weakly Updated** |
| W3 Job F: `raw_still` 2; `fs_storage`/`network`/`audio`/`lens_mount`/`menu_ui` all 0 | W1 `string_xrefs` | Rebuilt keyword scan (`meta+str`): `raw_still` **387**, `fs_storage` **1**, `network` **37**, `audio` **813**, `lens_mount` **196**, `dma_irq` **36**, `menu_ui` **98** | **Refuted** (empty shards) |
| W3 Job G: `4/420` unnamed MMIO pages proposed | W1 `mmio.json` | `441` of `448` `mmio.json` pages remain `block_guess="unknown"` (`81` now carry tag/class hints) | **Updated** |
| W4 H1: `0x6396c584` / `0x6396d99a` unlabelled, no string xrefs | W1 `string_xrefs` | Inside `0x6396c230` (`APL::APL_SetMovMode`) and `0x6396d898` (`MARBLE: MOV`); 5 of 10 `+0x5f6` fns also carry strings (`Async`, `ShiftQsrfShd`, `SPICA`, `EC_SetExtInfo.cpp`) | **Refuted** (strings) / **Survives** (mixed `+0x5f6`) |
| W4 H1 / W5 T2: `0x63b617f4` outside extent / owner unresolved | W1 `0x63b61618` (size 362) | **Inside `0x63b61618`** (`size=480`, ends `0x63b617f8`); `0x63b615a8`/`0x63b63ac4` still carry `strings=[]` | **Refuted** (extent) / **Survives** (no stop edge) |
| W4 H1 / W5 T3: `SET_HSMOVIE_REC_TIME`, `CheckSetHSmovieRecTime`, `clipDurationPtm64`, `recording_stop_*` unowned | W1 `string_xrefs` | `SET_HSMOVIE_REC_TIME` -> `0x63be403c`; `CheckSetHSmovieRecTime` -> `0x63be61c0`; `clipDurationPtm64_*` -> `0x6366f1f4`. `recording_stop_command`/`_comp_v`/`_comp_a` have `0` `picmap`/literal code refs (only stored metadata pointers near `0x646d6cec`, `0x646d7004`, `0x646d7008`) | **Refuted** (`HSmovie`/`clipDuration`) / **Survives** (`recording_stop_*`) |
| W4 H2: no thermal string refs, compares, or warning/stop paths | `xt-forge` / literal scan | `0x63bed528` & `0x63bed924` carry strings, threshold compares, and `bl 0x63bed3dc`/`0x63bed8e0`/`0x63bed7fc`; `mmio.json` still has `0` thermal blocks (`0xff00e000` matched `Temporary` via `temp`) | **Refuted** (code) / **Survives** (MMIO) |
| W4 H3: `0x6397e47c`, `0x638d0afc`, `0x6396c230`, `0x6396d898` no string/class context | W1 `string_xrefs` | `0x6397e47c` (`CLP::Set_Async_IFMT_OAC_OB`), `0x6396c230` (`APL`), `0x6396d898` (`MARBLE`); `0x638d0afc` still `strings=[]`; none carries menu/region/model wall evidence | **Refuted** (strings) / **Survives** (no wall) |
| W5 T1: `0x63bb7098` no direct callers; `0x64738ed0` unattributed | W1 `functions.json` / `dispatch` | `0x63bb7098` still `callers=[]`, but `0x64738ed0` is `+0x10` of a sparse table/struct at `0x64738ec0` PIC-referenced 5× by `0x63bb6180` and `0x63bb6554` | **Partly Refuted** (table PIC-linked) |
| W5 T1/T2: `0x63b2dd70`, `0x63ad4b28`, `0x63b2deac`, `0x63dc09d0` unmapped | W1 `functions.json` | `0x63b2dd70` (exact, `362` callers), `0x63b2deac` (exact), `0x63dc09d0` (exact) are mapped; `0x63ad4b28` remains unmapped; `0x63b2dd70` (`92` fns) & `0x636c5bc0` (`9` fns) still do not reach `0x63b591c0`/`0x63bb7098` directly | **Refuted** (3/4 anchors) / **Survives** (reachability) |

### Q2 — Claim-by-claim reconciliation of waves 10–15 (selftest-backed)

Positive controls verified in the same run (`picxref.py` 15/15, `picmap.py` 16/16):
- `0x645ff774` at `--cap 0x10000` and `--cap 8192`: **674 instances, 2,032 accesses**, `2` getters,
  `1` arg thunk (`0x63be5728 -> 0x63bea53c`).
- `+0x110` (`hsrec_time`): **2 writes** (`0x63be403c` at `0x63be4046`; `0x63bea53c` at `0x63bea5c6`
  via arg thunk) and **1 read** (`0x63be61c0` at `0x63be61ce`, `CheckSetHSmovieRecTime` via
  getter `0x63be5844`). **Verdict B holds — no non-checker consumer exists.**
- `0x640e0998` (snapshot copy): **254 instances, 756 accesses** at `--cap 0x10000` (vs `236`
  instances, `733` accesses at `--cap 8192`, because `0x639526ac` is `10,066` bytes > `8192`), `0`
  getters, `0` arg thunks, **0** accesses at `+0x110`, while `+0x114`, `+0x118`, `+0x11c` are all
  read in `0x639526ac` (`0x63952f7e`, `0x63952f84`, `0x63952f8e`).

| Wave & Claim | Wave 10–15 Statement | Current Measurement (rebuilt map, `--cap 0x10000`) | Status |
|---|---|---|---|
| W10: `0x63be403c`/`0x63be61c0` string owners | `0x63be4058`, `0x63be61de` | Unchanged | **Unchanged** |
| W10/14/15: `+0x110` (`hsrec_time`) | W10: 1W/0R; W15: 1W/1R (checker echo) | 2W (`0x63be4046`, `0x63bea5c6`), 1R (`0x63be61ce` checker echo) | **Strengthened** (Verdict B holds across all 4 channels) |
| W10: `SET_MOVIE_FORMAT` `+0x20..+0x3c` | Reads/writes in `0x63be4c70`, `0x63be4afc`, `0x63be50bc` | `+0x20..+0x44` writes in `0x63be4c70` tail (`0x63be4e68..0x63be4e8a`) + `0x63bea53c` init; `+0x20/+0x2c/+0x30` also read by `0x63be6120` via getter | **Strengthened** (extent + getter + thunk complete) |
| W11 N1: `+0x100/+0x10c/+0x114..+0x120` no base-forming readers | Unvalidated (no getters) | `+0x100` (1W/0R), `+0x10c` (2W/**1R** `0x63be8a1c` via getter), `+0x114` (3W/**1R** `0x63be90ec` via getter), `+0x118/+0x11c` (2W/0R), `+0x120` (3W/**1R** `0x63be90ec` via getter) | **Refuted for `+0x10c/+0x114/+0x120`** (checker reads via getter) |
| W11 N2: `0x2044`/`0x2042` immediate scan | 5 `0x2044` hits? (`0x636fcfbc`, `0x63be4afc`, `0x63be4c70`); 0 `0x2042` outside `0x63be4c70` | **4** `0x2044` hits (`0x636fcfbc` `0x636fd17e`, `0x636fd238` `0x636fd280` [now split fn], `0x63be4afc` `0x63be4b70`, `0x63be4c70` `0x63be4cd8`), **1** `0x2042` (`0x63be4c70`), **1** `0x2049` (`0x63be50bc`) | **Unchanged** (with `0x636fd238` split & exact 4-hit count) |
| W11 N3 / W12 P1: 5 gated IDs (`0x411b/1d/1e/21/22`) | 3 real commands, 2 shared stubs (`0x63dc5ff8`/`0x63dc6116`) | Unchanged | **Unchanged** |
| W12 P1: `+0x67c`, `+0x680/+0x682`, `+0x684` | 1W/0R (`picxref` blind to getters) | 2W/1R each: checkers `0x63be92d0` (`+0x67c`) & `0x63be9304` (`+0x680/+0x682`) via getter; `+0x684` `0x63be15c8` only | **Superseded by W15/W17** |
| W12 P1/W14/W15 R1: `+0x48/+0x4c/+0x50` | W14 claimed `+0x50` absent; W15 retracted & restored `0x63be50dc` | `+0x48` 2W/3R (`0x63be4c70` `0x63be4e5c` + `0x63be50bc` `0x63be50c6`/`0x63be5140`); `+0x4c` & `+0x50` 2W/2R (`0x63be50bc` only) | **Strengthened** (W15 R1 confirmed; `0x63be4c70` tail `+0x48` read restored) |
| W12 P2 / W15 R5: `0x63be5850` vs `0x63be589c` | W12 unresolved; W15 settled no external bypass (`0x6392651c -> 0x63be589c`) | Confirmed (`0x63be589c` `size=218`, caller `0x6392651c`, `0x63be58a2` absent) | **Unchanged** |
| W12 P2c: `0x63f932b6` single access `+4` at `0x63be58ca` | `picxref` saw `+4`; W15 selftest passed | `picxref base 0x63f932b6` reports `1` instance, `0` accesses (because `0x63be58c6` executes `add.w r6, r7, r8`, an indexed add `picxref` does not track); `0x63be58ca` `ldrb r5,[r6,#4]` verified by disassembly | **Unchanged** (tool scope note) |
| W14: `0x63be243a` `+0x48` is NOT `0x645ff774` (`r2=[r0+0x2c]`) | Marked artifact; `picxref` fixed | Confirmed absent from `0x645ff774` map | **Unchanged** |
| W15 R4: `0x640e0998` snapshot copy | `119` instances, `421` accesses, `0` at `+0x110` | **`254` instances, `756` accesses**, `0` at `+0x110`, `+0x114/+0x118/+0x11c` read in `0x639526ac` | **Strengthened** (pre-rebuild `421` updated to `756`) |

### Q4 — Codec path live configuration (`0x63c491c8` and `0x63d8cd96`/`0x63d8cdb8`) (verified here / selftest-backed)

1. **Three of `0x63c491c8`'s four callers are live state-machine callbacks; none hardcodes a pin index (verified here).**
   - `0x63c49482`, `0x6368f910`, and `0x6368f310` sit behind thunks (`0x63c4a636 -> 0x63c4a63c -> 0x63c4a640`, `0x63c4a644 -> 0x63c4a64a -> 0x63c4a64e`, and `0x63c4a660 -> 0x63c4a666 -> 0x63c4a66a`) in slots **22, 24, and 27** (rows 7, 8, 9) of the 61-slot `sfmc_enc_input_yc` state-machine table at `0x646d6bd4`.
   - That table is dispatched by `0x63690584` <- `0x63c4a482` <- `0x63c48f76` <- `0x6368e6b4` (`enc/sfmc_enc_input_if.cpp`) <- `0x636b0690` (`sfmc_enc_timing::execute_start`), which is called from `sfmc_enc_timing` vtable (`0x646a8648`) methods `0x636b10ac`, `0x636b199c`, and `0x636b1ca4` (via `0x636b073c`/`0x636b08fc`).
   - The fourth caller `0x6368f070` has `0` direct callers and `0` stored pointers in the image (it starts immediately after a 3-word literal pool at `0x6368f064`).
   - Every caller receives `r1 = const MSG_PIN_SEND&`, passes it to `0x6368ed94` (`sfmc_enc_input_yc::open_pin_data`), which extracts `[r1+0x28..0x30]` dynamically and populates the stack `'SSYC'` descriptor via `0x63c22d80` -> `0x63644688` -> `0x63c22f4c` -> `0x63d8d1f0` (`setBuffer`). Thus **no static pin index is hardcoded**; the record (`this+0x74` = `P+0x7c`) is populated solely from the incoming `MSG_PIN_SEND`'s runtime `'SSYC'` blob (id 0), whose writers in this image are the Wave 18 VDF handlers (and not any `av_command_table` handler).
2. **`0x63d8cdb8` / `0x63d8cd96` and the `recscan copies 0x3c` positive control (selftest-backed / verified here).**
   - `0x63d8cdb8` (`callers=['0x63c22f82']` only) copies `0x3c` bytes **out of** `r0+0x14` (the `0x54`-byte `SdfDataStructureYcBase` value object after `0x63d8d648` deserializes SSYC id 0) into `this+0x74` (`P+0x7c`).
   - `0x63d8cd96` (`callers=['0x63922c7c', '0x639563c0', '0x63c2f012']`) is the mirror copying `0x3c` bytes **into** `r0+0x14` (`McAvcYcData` -> SDF value object).
   - **Positive-control check (R1):** `recscan.py copies 0x3c` finds **88** `memcpy`/`memset` calls of size `0x3c` (including the `0x3c`-byte struct zero-initializations in `0x63abbd28`, `0x6368ee64`, `0x63922c7c`, and `vdf_input_cmd_update_yuv_pin`), and **does not** report `0x63d8cdb8` or `0x63d8cd96`, because both helpers implement the copy via inline 15-word `ldm`/`stm` sequences rather than calling `memcpy` (`0x63ad2a58`). The `copies 0x3c` set is therefore incomplete for inline `ldm`/`stm` copies, and `0x63d8cdb8`/`0x63d8cd96` were tied by direct disassembly instead.

### Q5 — Semantics of the `LC::SCAN_TIMEOUT` flag (`0x6467d378`) and reason `0xa` (`0x64213638`) (verified here)

Tracing `0x637edfb0`, `0x637f34e0`, `0x638204c4`/`d4`/`ec`/`f8`/`510`/`57c`, and `0x637ecba0`/`b94`/`e078` closes Wave 6's open question (b):

| Symbol / Global | Role | Verified Behaviour |
|---|---|---|
| `0x6467cb86` (`av_cmd_flag0_pending`) | Pending active-command trigger | Set to `1` by `0x637edfb0` (called by `0x63be589c` on `av_command_table` `flag=0` commands — `276/322`: `SET_MOVIE_FORMAT`, all `45` `PID_*`, `ZOOM_*`, `FOCUS_*`, `SET_AF_*`, `SET_STROBE_*` — and by `0x63d3f4c8`). Read (`0x637ecce0`) and cleared (`0x637ecd04`) only by `0x637f34e0` (`LC::SCAN_TIMEOUT`). |
| `0x64213638` (`lc_scan_timeout_reason`) | Last Lens Control (`LC`) scan-timeout/abort reason code | Written by `0x637ecba0(reason)` across ~23 priority-ordered LC abort conditions in `0x637f34e0` (plus `0x63823a24` `LC_near_1st`). Code **`0xa`** is assigned exclusively at `0x637f3c3c..0x637f3c42` when no higher-priority condition fired (`fp == 0`) AND `0x6467cb86 != 0` — i.e., **command-initiated LC scan timeout/abort**. Read via `0x637ecb94` in `0x637ecbe8` (`<- 0x637ecd70 <- 0x637f44ac/4fc`, explicitly testing `reason == 0xa \|\| reason == 5` to gate a `0x12c`-unit timing/window calculation), `0x637c1c54` (packed into `[r7+#0xf3]` bits `[7:4]`), and `0x637ee078` (`0x646f4ae4` table, packed into LC status packet `+7`). |
| `0x6467d378` (`lc_cmd_abort_latch`) | Latched reason-`0xa` command-abort flag | Set to `1` by `0x638204c4` **exclusively** on the `reason = 0xa` branch of `0x637f34e0` (`0x637f3c3c`), and cleared by `0x638204d4` on `LC::SCAN_TIMEOUT` reset (`0x637f3cd0`). Consumed by: `0x638204ec` (`0x63805bcc` LC branch gate), `0x63820510` (`0x6381be74` LC state transition gate), `0x638204f8` (`0x6381be74` status mirror), and `0x6382057c` (`0x646f4ae4` table sibling to `0x637ee078`, packed into byte `+6` of the 8-byte LC diagnostic/status packet). |

In short, `av_command_table` `+8 == 0` flags active control commands (`276/322`) that signal `LC::SCAN_TIMEOUT` (`0x637f34e0`) to abort/timeout a pending lens scan with reason `0xa` and latch `0x6467d378 = 1`, whereas `flag == 1` commands (`46/322`, passive parameter settings like `SET_HSMOVIE_REC_TIME`, `SET_WB_*`, `SET_DRIVE_MODE`, `SET_TC_*`) bypass `0x637edfb0` and do not disturb an ongoing LC scan.

### Open after Wave 19

| Item | State |
|---|---|
| P3 alias, static `+0x36` value, `+0x36` writers, `0x63c491c8` live callers (Q4) | **closed statically** (remaining `+0x36` gap is code/runtime blobs outside `av-cam.bin`) |
| Verdict B (`hsrec_time` `+0x110`) | **closed statically** — checker-only echo read confirmed across all 4 channels |
| P7 (`LC::SCAN_TIMEOUT` flag `0x6467d378` & reason `0xa`, Q5) | **closed** — command-initiated LC scan abort latch & reason code |
| P2 reconciliation of waves 10–15 (Q2) | **closed** |
| P4 re-audit of waves 1–5 & size-4 soundness (Q1) | **closed** (size-4 false-anchor rate `0.50%`, CI `[0.09%, 2.78%]`) |
| Housekeeping (`ptrtrack.py` retired, `picmap.py` 16 gates, 15 large fns checked, Q6) | **closed** |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | **open — deferred to a non-Antigravity / third-agent session per Q3** |
| `picxref` register-indexed `add rD, rS, rIdx` (`0x63be58c6` on `0x63f932b6`) | known limit (`picxref` tracks `add rD, rS, #imm` only) |
| `recscan copies` misses inline `ldm`/`stm` copy helpers (`0x63d8cdb8`, `0x63d8cd96`) | known limit (`COPY_FNS` covers `memcpy`/`memset` only) |

---

## Wave 20 — `SSYC` Layout (`dataflowInfraFramework.so`) & Downstream `Imola` Bit-Depth / Profile Trace (verified here)

Cross-referencing the companion Linux ARM shared library
`D:\a7iii\nflasha15_ext\lib\dataflowInfraFramework.so` against `av-cam.bin`'s `'SSYC'` (`SdfDataStructureYcBase`) serializers and Sony's `Imola` hardware encoder stack closes two follow-ups: what `McAvcYcData+0x36` actually is (`YcBitDepth`), whether anything in `av-cam.bin` populates it, what `input_image_bit_depth` controls downstream, and whether any `Imola` AVC/HEVC table contains 10-bit or 4:2:2 profiles.

### 1. `'SSYC'` Entry 0 identification & `dataflowInfraFramework.so` comparison

In `D:\a7iii\nflasha15_ext\lib\dataflowInfraFramework.so` (unstripped `.dynsym` for Sony's `C_DataflowInfra_Entry_ImageSizeInfo`, which wraps the same `0x54`-byte `C_DataflowInfra_StdData_YC` / `SdfDataStructureYcBase` Entry 0 object with a `0x14`-byte header and `0x3c`-byte payload, so entry offset `E = payload_off + 0x14`):

- `0x2356f` (`SetData_YcCompress(uchar)`): `strb.w r1, [r0, #0x43]` (`payload+0x2f`)
- `0x235dd` (`SetData_StripWidth(ushort)`): `strh.w r1, [r0, #0x48]` (`payload+0x34`)
- `0x235f3` (`SetData_YcBitDepth(uchar)`) & `0x235fd` (`GetData_YcBitDepth(uchar*)`): `r0+0x4a` (**`payload+0x36`**)
- `0x23609` (`SetData_CamFreqCharH(ushort)`): `strh.w r1, [r0, #0x4c]` (`payload+0x38`)

In **`av-cam.bin`**:
- `C_DataflowInfra_Entry_ImageSizeInfo` (`SdfDataStructureYcBase` Entry 0 setters, `0x63d8cf04..0x63d8cf40` called by `0x6371ecfc`) stop at `+0x48` (`StripWidth`, `payload+0x34`); `SetData_YcBitDepth` / `SetData_CamFreqCharH` are absent.
- Every `'SSYC'` id-0 serializer in `av-cam.bin` (`0x63922c7c`, `0x63aadbd8`, `0x6371ecfc`, `0x63c2f012`, `0x639563c0` via `0x63d8cd96`) zero-initializes the `0x3c`-byte payload and never writes `payload+0x36`.
- A firmware-wide scan of `nflasha15_ext` (`libBizFw.so`, `libInfraHdmi.so`, `libObj.so`, `scenario/*.so`) finds `YcBitDepth` symbols/strings exclusively in `dataflowInfraFramework.so` itself; `libObj.so` (`0x1fc0a..0x2001d`) likewise ends its `ImageSizeInfo` setters at `SetData_YcCompress`.

### 2. End-to-end trace of `McAvcYcData+0x36` (`YcBitDepth`) into `Imola`

1. **`enc/sfmc_enc_codec_video.cpp` (`0x636898d0`, called by `0x6368b7f4` `VIDEO_ENC_OPEN` & `0x6368bda8` `VIDEO_ENC_START`):**
   - `0x63689904`: reads `[r1, #0x2f]` (`YcCompress`), keeps `{1, 2, 3}` else clamps to `0` -> `[r4, #0x18]` (`open_param+0x54` / `start_param+0x44`, `input_image_compress`).
   - `0x63689918`: reads `[r1, #0x36]` (`YcBitDepth`), clamps nonzero to `1` -> `[r4, #0x14]` (`open_param+0x50` / `start_param+0x40`, `input_image_bit_depth`, logged in `0x6368a5c0`, `0x63a0a7d0`, and `0x63a0ae9c`).
   - `0x63689922`: **hardcodes `0` -> `[r4, #0x1c]`** (`open_param+0x58` / `start_param+0x48`, `input_image_chroma`).
2. **`TSKVIDENC` (`0x63a0bef4 -> 0x63d681b6 -> 0x63a0c114`) -> `enc/imola_enc_state.cpp`:**
   - `action_open_command` (`0x639f45c4 -> 0x639f1e78`) copies `0x88` bytes of `open_param` into `m_open_param` (`[r4+0x6e4..0x76c]`) and matches the `create_ch` ROM table (`0x63e389d8`, `168` rows, `0x28` B/row) plus `create_imola_enc_start_param` ROM tables using only 7 keys: `(stream_type, picture_width, picture_height, coding_frame_rate, input_scan_mode, picture_quality, input_frame_rate)`. `m_open_param+0x50` (`[r4+0x734]`) is never read.
   - `action_start_command` (`0x639f599c -> 0x63d5c088 -> 0x639f12bc`) copies `0x74` bytes of `start_param` into `m_start_param` (`[r5+0x76c..0x7e0]`).
   - Inside `create_imola_enc_start_param` (`0x639f12bc`), `input_image_bit_depth` (`[r5+0x7ac]`) is used **only** to choose the input YC buffer pixel format **`InputFormat` (`[r4+0x50]`)** alongside `(input_image_compress [r5+0x7b0], input_image_chroma [r5+0x7b4])` (`0x639f1374..0x639f149c`):
     - When `compress == 0` and **`chroma == 0`** (hardcoded by `0x63689922`), `0x639f1380 -> 0x639f13b6` sets `InputFormat = 6` **without reading `input_image_bit_depth`**.
     - `input_image_bit_depth` (`0` or `1`) is read only when `compress == 0 & chroma == 1` (`InputFormat = bit_depth + 4`), `compress == 2` (`InputFormat = bit_depth`), or `compress == 3` (requires `bit_depth == 1`, else `'InputFormat err'`).
   - **Encoded bitstream `Profile`, `Level`, `ChromaFormat`, and `BitDepth` (`start_ipc+0x88..0x248`) are never computed from `YcBitDepth` / `input_image_bit_depth`**: `0x639f15d8..0x639f1dc4` copies them verbatim from the static ROM table selected at `VIDEO_ENC_OPEN` (`0x639f1e78`) and sends them via `ImolaEncStart` (`0x639e09b0`) -> `0x639e4498` -> `0x639fc0be` -> `0x639fcaa4`.

### 3. Static `Imola` ROM Codec Tables & Reachability (`enc/imola_enc_param.cpp`)

`0x639fd398` decodes `stream_type` (`0..0x16`) via `tbb [pc, r0]` (`0=MP4`, `1=AVCHD`, `4=XAVCS_MP4`, `5=XAVC_MXF_L`, `6=MPEG2_HD422_MXF`, `7=MPEG2_HD420_MXF`, `14=HEVC_MP4`, `17=STREAMING_AVC_BSF`, `20=XAVC_PROXY_AVC`, `22=UNKNOWN`).

| Table | ROM VA & Stride | Rows | `stream_type` Coverage | Observed `Profile`, `Level`, `ChromaFormat`, `BitDepth` (`ImolaEncStart`) |
|---|---|---|---|---|
| **Table 1 (AVC)** | `0x63e34054` (`0x64` B) | 148 | `0` (19), `1` (14), `4` (37), `5` (29), `17` (39), `20` (10) | **`st=4` (`XAVCS_MP4`, all 37 rows)**: **`Profile=100` (High), `Level=40/41/42/51`, `ChromaFormat=1` (4:2:0), `BitDepth=0` (8-bit)** (same 8-bit 4:2:0 across `st=0,1,17,20` and `st=5` 4K rows `[37..42]`).<br>**`st=5` (`XAVC_MXF_L`) rows `[43..65]` (`1920x1080`, `1920x540`, `1280x720`)**: **`Profile=122` (High 4:2:2), `Level=41/42`, `ChromaFormat=2` (4:2:2), `BitDepth=1` (10-bit)**. |
| **Table 2 (HEVC)** | `0x63e33e74` (`0x60` B) | 4 | `14` (`HEVC_MP4`) | `3840x2160` & `1920x1080`: **`Profile=1` (Main), `Level=156` (5.2), `TierFlag=0`, `ChromaFormat=1` (4:2:0), `BitDepth=0` (8-bit)**. |
| **Table 3 (MPEG-2)** | `0x63e338e0` (`0x54` B) | 16 | `6` (`MPEG2_HD422_MXF`), `7` (`MPEG2_HD420_MXF`) | MPEG-2 MXF configs (`CodecType=0`). |

- **Reachability on A7 III:** Generic switch wrappers `0x63689420` (called only at `0x6368b8b8` in `0x6368b7f4`) and `0x636b1436` (`sfmc_enc_timing.cpp`) contain `case` arms mapping input `fileformat=6` -> `st=5` (`XAVC_MXF_L`) and `0xf` -> `st=14` (`HEVC_MP4`). However, PIC-reference scans across `av-cam.bin` find **zero code references** to `'XAVC_MXF_L'`, `'HEVC_MP4'`, or the enum label `'220_422_10BIT'` (`0x63ebfb97`, part of the shared codec debug string block `0x63ebfb00..0x63ebfc3d`) outside the enum printers (`0x639fd398`), confirming that Table 1 rows `[43..65]` (`High 4:2:2` / 10-bit) and Table 2 (`HEVC_MP4`) are shared Sony Imola/VDF platform table entries rather than active A7 III consumer recording paths.

> **THIS BULLET'S ARGUMENT IS WITHDRAWN — see "Wave 21" below.** The string-reference scan has no
> discriminating power: the **active** format label `'XAVCS_MP4'` has exactly the same reference
> profile (2 `picmap` refs, both in the enum printers `0x639fd398` and `0x639fda4c`) as the dormant
> `'XAVC_MXF_L'`. A method that treats the camera's real recording format as indistinguishable from
> a dormant one cannot establish dormancy. The **conclusion** about `st=4` survives on better
> evidence that is already in Table 1 above — all `37/37` `st=4` rows are `Profile=100,
> ChromaFormat=1, BitDepth=0` — but the reachability of `st=5` is **open**, not settled. Wave 21
> §3 says what would settle it. Everything else in Wave 20 was independently verified and stands.

### Open after Wave 20

| Item | State |
|---|---|
| `SSYC` Entry 0 `+0x36` identity (`YcBitDepth`) & downstream `Imola` consumer trace | **closed statically** (`dataflowInfraFramework.so` `0x235f3` + `av-cam.bin` `sfmc`/`TSKVIDENC`/`imola` end-to-end) |
| Active `XAVCS_MP4` (`st=4`) 10-bit or 4:2:2 encoder config | **negative** — all `37/37` rows are `Profile=100, ChromaFormat=1, BitDepth=0`; only dormant `st=5` (`XAVC_MXF_L`) HD/FHD rows `[43..65]` carry `Profile=122, ChromaFormat=2, BitDepth=1` |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | **open — deferred to a non-Antigravity / third-agent session per Q3** |
| Remaining Wave 19 tool-scope limits (`picxref` reg-indexed `add`; `recscan copies` inline `ldm`/`stm`) | **known limits** |

(Superseded by "Open after Wave 21" at the end of this file.)

---

## Wave 21 — independent audit of Wave 20: four claims confirmed, one argument withdrawn

Wave 20 is the first wave to bring evidence from outside `av-cam.bin`, and it answers a question
open since wave 2. This wave re-derives its load-bearing claims from the bytes, without reusing
its offsets or its tooling, and reports one defect.

**Verdict: the identification of `+0x36` and the whole downstream trace hold up exactly. The
`st=5` reachability argument does not, because its method cannot tell the camera's active
recording format from a dormant one.**

### S1 — `McAvcYcData+0x36` is `YcBitDepth`: confirmed, with a self-check on the mapping

`D:\a7iii\nflasha15_ext\lib\dataflowInfraFramework.so` exists (168,056 bytes, SHA-256
`ad77c2ffd1497d919b401c0d8582eb5fad4c0cf807e109e1ec3fa87adc389780`), is an ELF32 ARM shared
object with 26 sections, and carries a **`.dynsym` of 1,394 entries** (there is no `.symtab`, so
"unstripped" means exported symbols only — which is enough here). Parsed as data, never executed.

All four cited symbols verify to the instruction:

| Symbol | VA | Body |
|---|---|---|
| `C_DataflowInfra_Entry_ImageSizeInfo::SetData_YcCompress(uchar)` | `0x2356f` | `strb.w r1,[r0,#0x43]` |
| `…::SetData_StripWidth(ushort)` | `0x235dd` | `strh.w r1,[r0,#0x48]` |
| `…::SetData_YcBitDepth(uchar)` | `0x235f3` | **`strb.w r1,[r0,#0x4a]`** |
| `…::GetData_YcBitDepth(uchar*)` | `0x235fd` | `ldrb.w r3,[r0,#0x4a]` |
| `…::SetData_CamFreqCharH(ushort)` | `0x23609` | `strh.w r1,[r0,#0x4c]` |

Wave 20's `E = payload_off + 0x14` header offset is not asserted here on trust — it **checks
itself**. Under that mapping `SetData_YcCompress` lands at `0x43 - 0x14 = 0x2f`, which is
independently known from `av-cam.bin` to be the comp byte: it is what the codec reads at
`0x63689904` and what three VDF handlers write (Wave 18 S5–S6). An offset convention that is
forced to agree with an already-established field on the same structure is a positive control on
itself. The same mapping gives `0x4a - 0x14 = 0x36` and `0x48 - 0x14 = 0x34`.

**So the field is named, for the first time in the project: `McAvcYcData+0x36` is `YcBitDepth`.**

### S2 — why sixteen waves found no writer: the setter was never linked in

The `Entry_ImageSizeInfo` setter block in `av-cam.bin` is a run of trivial two-instruction
setters, and it simply stops short. Disassembled here:

```
0x63d8cf04  strb.w r1,[r0,#0x42]
0x63d8cf0e  strb.w r1,[r0,#0x43]      ; YcCompress  -- same offset as the .so's setter
0x63d8cf18  strb.w r1,[r0,#0x44]
0x63d8cf22  strb.w r1,[r0,#0x45]
0x63d8cf2c  strb.w r1,[r0,#0x46]
0x63d8cf36  strb.w r1,[r0,#0x47]
0x63d8cf40  strh.w r1,[r0,#0x48]      ; StripWidth -- the LAST setter
0x63d8cf4a  push {r3,r4,r7,lr}        ; a different function begins
```

There is **no setter for `+0x4a`**. The `+0x43` setter matches the `.so` offset-for-offset, so the
two binaries hold the same class with the same layout and `av-cam.bin` is two fields short.

This is the mechanism behind every depth-byte negative in waves 2 through 18. The field is not
missing a *caller*; the accessor method does not exist in this binary. A negative that had been
suspicious for sixteen waves is now explained rather than merely re-confirmed — and it retroactively
justifies the Wave 17/18 positive controls, which were finding the neighbour precisely because the
neighbour's setter *is* linked.

### S3 — the downstream trace: confirmed, and one nuance worth keeping

Re-disassembled at `0x636898d0`:

```
0x63689904  ldrb.w r3,[r1,#0x2f]   ; YcCompress
0x63689908  cmp r3,#2 / #3 / #1 ; movne r3,#0
0x63689916  str r3,[r4,#0x18]      ; input_image_compress
0x63689918  ldrb.w r3,[r1,#0x36]   ; YcBitDepth
0x6368991c  cbz r3 ; movs r3,#1    ; clamp nonzero -> 1
0x63689920  str r3,[r4,#0x14]      ; input_image_bit_depth
0x63689922  movs r3,#0
0x63689924  str r3,[r4,#0x1c]      ; input_image_chroma -- HARDCODED 0
```

And the `InputFormat` selection at `0x639f1374`:

```
0x639f1374  ldr.w r7,[r5,#0x7b0]   ; compress
0x639f137a  bne 0x639f13fc         ; compress != 0 -> other arms
0x639f137c  ldr.w r3,[r5,#0x7b4]   ; chroma
0x639f1382  bne 0x639f13b6         ; chroma != 1 -> skip the bit_depth load entirely
0x639f1384  ldr.w r3,[r5,#0x7ac]   ; bit_depth   <-- reached ONLY when chroma == 1
0x639f138e  adds r3,#4             ; InputFormat = bit_depth + 4
0x639f13b6  cbnz r3,0x639f13c8     ; r3 = chroma; != 0 -> 'InputFormat err'
0x639f13b8  adds r3,#6             ; chroma == 0 -> InputFormat = 6
0x639f13ba  strb.w r3,[r4,#0x50]
```

Confirmed: with `chroma` hardcoded to 0 and `compress == 0`, `[r5,#0x7ac]` is **never loaded**, so
`YcBitDepth` does not influence `InputFormat` on that path.

**The nuance, which Wave 20 states correctly and which should not be lost in summary:** `compress`
is *not* hardcoded — it comes from `YcCompress`, which the codec admits as `{1,2,3}`. On
`compress == 2` and `compress == 3` the bit-depth value **is** read (`compress == 3` even requires
it to be 1). So "the depth byte is ignored" is true of the uncompressed path, not unconditionally.
What is unconditional is the stronger point: output `Profile` / `Level` / `ChromaFormat` /
`BitDepth` are copied verbatim from the ROM table chosen at `VIDEO_ENC_OPEN` and are never computed
from `YcBitDepth` at all.

### S4 — the Imola AVC ROM table: confirmed, columns located independently

Rather than take Wave 20's field offsets, the columns at `0x63e34054` (148 rows × `0x64`) were
located by search: the only byte column whose values all lie in the H.264 `profile_idc` set is
`+0x25`, and the only column that is a subset of the documented `stream_type` values is `+0x00`.
That fixes the layout as `stream_type` at `+0x00` and `Profile, Level, ChromaFormat, BitDepth` at
`+0x25..+0x28`. Row counts per `stream_type` then match Wave 20 exactly: `st=0` 19, `st=1` 14,
`st=4` **37**, `st=5` **29**, `st=17` 39, `st=20` 10.

| `stream_type` | rows | `Profile` | `ChromaFormat` | `BitDepth` |
|---|---|---|---|---|
| `4` `XAVCS_MP4` (the active format) | 0–36, all **37** | `0x64` = 100 High | `1` (4:2:0) | **`0` (8-bit)** |
| `5` `XAVC_MXF_L` 4K rows | 37–42 | `0x64` = 100 | `1` | `0` |
| `5` `XAVC_MXF_L` HD/FHD rows | **43–65** (23 rows) | **`0x7a` = 122 High 4:2:2** | **`2` (4:2:2)** | **`1` (10-bit)** |
| `0`, `17`, `20` | — | `0x4d` = 77 Main | `1` | `0` |
| `1` `AVCHD` | — | `0x64` = 100 | `1` | `0` |

**Uniformity on the active format is the real result here**, and it needs no string scan: every one
of the 37 `st=4` rows is 8-bit 4:2:0, so whatever selects a row for `XAVCS_MP4` cannot reach a
10-bit or 4:2:2 configuration. That is a complete negative over the row space, from the bytes.

### S5 — the withdrawn argument: the reachability scan has no discriminating power

Wave 20 §3's last bullet infers dormancy of `st=5`/`st=14` from finding "zero code references" to
`'XAVC_MXF_L'`, `'HEVC_MP4'` and `'220_422_10BIT'` outside the enum printers. No positive control
was stated for that scan, and R10 requires one on the same channel. The control is obvious and
available: **`'XAVCS_MP4'` is the format the A7 III actually records in.** Running the same scan on
it:

| Label | string VA | `picmap` refs | referencing functions |
|---|---|---|---|
| **`XAVCS_MP4` (ACTIVE)** | `0x63f5aaa7` | **2** | `0x639fd398`, `0x639fda4c` |
| `XAVC_MXF_L` (dormant) | `0x63f5aab1` | **2** | `0x639fd398`, `0x639fda4c` |
| `HEVC_MP4` (dormant) | `0x63f5ab10` | 2 | `0x639fd398`, `0x639fda4c` |
| `MPEG2_HD422_MXF` (dormant) | `0x63f5aabc` | 2 | `0x639fd398`, `0x639fda4c` |
| `AVCHD` | `0x63f5aaa1` | 2 | `0x639fd398`, `0x639fda4c` |
| `220_422_10BIT` | `0x63ebfb97` | 2 | `0x636a92e0`, `0x639fd4d0` |

**The active format is indistinguishable from the dormant ones: identical reference count, identical
pair of owning functions.** The scan therefore supports nothing about dormancy, and the bullet's
argument is withdrawn in place. (Its factual content is sound as far as it goes — `220_422_10BIT`'s
`0x636a954a` reference, which Wave 20 placed "outside the enum printers", sits in a run of
`ldr r0,[pc]; add r0,pc; bx lr` label getters inside `0x636a92e0`, i.e. a third printer. So the
*observation* was right; only the inference from it fails.)

The deeper reason the method cannot work: in this image these labels are debug/enum text consumed
only by printers, so reference counts measure **how many printers name a format**, not whether any
code path selects it. Format selection travels as the small integer `stream_type`, never as its
name.

**What would actually settle it.** Wave 20 already identified the right place and then argued past
it: the `case` arms in `0x63689420` and `0x636b1436` that map input `fileformat` to `stream_type`
(`fileformat=6 -> st=5`, `0xf -> st=14`). The question is whether any reachable caller can present
`fileformat` 6 or 0xf. That is a value-provenance question for the `fileformat` argument —
`ptrslice`'s backward-slice shape, with `depth_exceeded` reported distinctly — not a string scan.

Two measurements for whoever takes this, both verified here:

- `0x63689420` is a real function (`size=278`, `callers=['0x6368b7f4']`) with **exactly one call
  site**, `0x6368b8b8`, re-checked with the caller census capped at `0x8000` and with
  `0x63be589c -> 0x6392651c` as a passing positive control in the same run. The slice is narrow.
- **`0x636b1436` is not a function.** It is **absent from `functions.json`** and sits *inside*
  `0x636b12e4` (`size=1174`, `0x636b12e4..0x636b177a`), one of the `sfmc_enc_timing` closure roots.
  A caller census on it returns 0 and that number is meaningless — this is R3 (site address vs
  function address) presenting itself one more time, and it was caught here only by checking
  containment before believing the zero. Slice `0x636b12e4`'s own `fileformat` parameter instead;
  it has `callers=[]` and is reached through the `sfmc_enc_timing` vtable `0x646a8648`, so its
  provenance runs through stored pointers, not `BL` edges.

### S6 — what this changes

Nothing in Wave 20's headline survives on weaker footing than Wave 20 claimed, except `st=5`
reachability. Restating the 10-bit question as it now stands:

1. **What the field is:** `YcBitDepth`. Settled (S1), by external symbol evidence with a
   self-consistent mapping check.
2. **Why no writer exists in this image:** the `SetData_YcBitDepth` accessor was never linked into
   `av-cam.bin`. Settled (S2). This supersedes "no writer found" as the explanation — the earlier
   negatives were correct and now have a cause.
3. **Whether the value could matter if written:** not on the uncompressed path (`InputFormat = 6`
   without reading it); and never for the output bitstream's `Profile`/`BitDepth`, which come from
   ROM. Settled (S3).
4. **Whether the active recording format has any 10-bit/4:2:2 configuration at all:** no — all
   `37/37` `st=4` rows are 8-bit 4:2:0. Settled (S4), and this is the strongest single fact in the
   chain.
5. **Whether the dormant 10-bit `st=5` rows are reachable:** **open.** Wave 20's argument is
   withdrawn; S5 names the method that would decide it.

`"HARDWARE-WALLED (closed)"` should **not** be restored. The accurate statement is now narrower and
better supported than either the original claim or its wave-15 downgrade: *the A7 III's active
encoder configuration space contains no 10-bit or 4:2:2 entry, and the firmware cannot populate the
bit-depth field because the accessor that writes it is absent from this binary.*

### Open after Wave 21

| Item | State |
|---|---|
| `McAvcYcData+0x36` identity | **closed** — `YcBitDepth` (Wave 20 §1, re-verified Wave 21 S1) |
| Why `+0x36` has no writer in `av-cam.bin` | **closed** — `SetData_YcBitDepth` not linked into this binary (S2) |
| Downstream effect of `input_image_bit_depth` | **closed** — `InputFormat` only, and not on the uncompressed path; never the output profile (S3) |
| Active `st=4` 10-bit / 4:2:2 configuration | **closed, negative** — `37/37` rows 8-bit 4:2:0 (S4) |
| **Reachability of dormant `st=5` / `st=14` rows** | **OPEN** — Wave 20's string-scan argument withdrawn (S5). Decide by slicing `fileformat` provenance into `0x63689420` (one call site, `0x6368b8b8`) and `0x636b1436` |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | open — still deferred to a third-agent session |
| Verdict B (`hsrec_time` `+0x110`) | closed statically (Wave 19 Q2) |
| P7 (`LC::SCAN_TIMEOUT` flag and reason `0xa`) | closed (Wave 19 Q5) |
| Waves 1–5 re-audit, waves 10–15 reconciliation, size-4 soundness | closed (Wave 19 Q1/Q2) |
| `recscan copies` misses inline `ldm`/`stm` copies | known limit — **note this also bounds Wave 17 S3's "only 13 calls copy/fill `0xd0` bytes"**, which used the same `COPY_FNS` method |
| `picxref` register-indexed `add rD,rS,rIdx` | known limit (Wave 19) |

(Superseded by "Open after Wave 22" at the end of this file.)

---

## Wave 22 — the `fileformat` slice: `st=5` is **not** statically excluded

Wave 21 S5 withdrew Wave 20's dormancy argument and named the method that would settle it: slice
the provenance of the `fileformat` argument into the `stream_type` mapper. That slice is done here.

**Result: every gate that can be checked statically *admits* `st=5`.** The mapper accepts it, the
`sfmc_enc_timing` switch has an explicit arm for it, and both ROM tables are fully populated for
it. The one remaining link — who writes the `fileformat` byte — is identified but not resolved,
and two tool attempts at it are reported as failures rather than as negatives, because their
controls did not pass.

### S1 — the mapper's full table, decoded

`0x63689420` is not a chain of `case` arms but a `tbb` jump table:

```
0x63689420  subs r1,#1             ; index = fileformat - 1
0x63689428  cmp r1,#0x30
0x6368942a  bhi 0x63689508         ; out of range -> returns 0x16 (UNKNOWN)
0x6368942c  tbb [pc, r1]           ; table base 0x63689430, 0x31 entries
```

Decoded (`target = 0x63689430 + 2*byte`; arms are `movs r0,#st`):

| `fileformat` | `stream_type` | | `fileformat` | `stream_type` |
|---|---|---|---|---|
| 1 | 1 (`AVCHD`) | | 11 | 0xa |
| 2 | 0 (`MP4`) | | 12 | 0xb |
| 3 | — error | | 13 | 0xc |
| 4 | 3 | | 14 | 0xd |
| **5** | **4 `XAVCS_MP4`** — the active format | | **15** | **14 `HEVC_MP4`** |
| **6** | **5 `XAVC_MXF_L`** — the 10-bit 4:2:2 rows | | 16 | 0xf |
| 7 | 6 | | 17 | 0x14 |
| 8 | 7 | | 18 | 0x15 |
| 9 | 8 | | 19–47 | — error |
| 10 | 9 | | 48, 49 | 0x11 / 0x13, only if `r2 == 4` |

17 of the 49 indices map to a real `stream_type`; the accepted set is
`{1,2,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18}`.

Wave 20's two mapping claims verify exactly (`ff=6 -> st=5`, `ff=0xf -> st=14`). The structurally
important fact is one Wave 20 did not draw: **`fileformat` 5 and 6 are adjacent accepted inputs in
the same table.** The active recording format and the 10-bit format differ by one in this byte, and
the mapper applies no validation that separates them — it is a dense jump table, not a filter.

### S2 — the provenance chain, hand-traced and tool-confirmed

The chain is linear and the argument is passed through untouched at every step:

```
sfmc_enc_timing_setup  0x636b12e4   sb = r1 (arg2);  fileformat = *(sb + 0x14)
   vtable slot 2 of sfmc_enc_timing 0x646a8648 (pointer stored at 0x646a8650)
      |  0x636b175c  mov r1, sb
      v
   0x63c641da        r5 = r1
      |  0x63c641fc  bl 0x63c4724c with r1 = r5
      v
   0x63c4724c        r1 untouched; also copies [r1+0x14] to [r0+0x67f8]
      |  0x63c4726a  bl 0x6368b7f4 with r1 unchanged
      v
   0x6368b7f4        r7 = r1;  r5 = [r1+4] (a 0x68-byte block, memcpy'd to this+0x360)
      |  0x6368b8ae  ldrb r1,[r7,#0x14]   <-- the fileformat argument
      v
   0x63689420        tbb -> stream_type
```

So **`fileformat` is a byte at `+0x14` of the message object passed as argument 2 to
`sfmc_enc_timing_setup`**, and that object reaches the mapper unmodified.

Positive control for this, passing in the same run: `recscan fields 0x14 0x15` reports all five
reads of the byte along the chain, each on a `r1@entry` base —

```
read w1 +0x14 at 0x6368b810  (ldrb [r7])     base=r1@entry
read w1 +0x14 at 0x6368b81c  (ldrb [r7])     base=r1@entry
read w1 +0x14 at 0x6368b8ae  (ldrb [r7])     base=r1@entry
read w1 +0x14 at 0x636b1436  (ldrb.w [sb])   base=r1@entry
read w1 +0x14 at 0x63c47254  (ldrb [r1])     base=r1@entry
```

**A conflation to avoid.** At the call site `0x6368b8b0` reads `[r5,#0x36]` and passes it as the
mapper's `r2`. The offset `0x36` is *not* the depth byte here: `r5 = [msg+4]` is a separate
0x68-byte request block (`memcpy(this+0x360, r5, 0x68)` at `0x6368b80c`), not the 0x3c-byte
`McAvcYcData`. The two structures merely share an offset number. `r2` is consulted only by the
`fileformat` 48/49 arms.

### S3 — `0x636b1436` is a switch on the same byte, with an explicit arm for 6

Wave 21 S5 established that `0x636b1436` is an interior label of `0x636b12e4`, not a function. Its
body is a switch on the very byte this wave is tracing:

```
0x636b1436  ldrb.w r7,[sb,#0x14]     ; fileformat
0x636b143a  cmp r7,#7   ; beq 0x636b14c2
0x636b1440  cmp r7,#4   ; beq 0x636b147c
0x636b1446  cmp r7,#1   ; beq 0x636b14bc
0x636b144a  cmp r7,#2   ; bne 0x636b1484
0x636b1450  cmp r7,#5   ; beq 0x636b14c0      <-- the active format
0x636b1454  cmp r7,#6   ; bne 0x636b1484      <-- 10-bit; falls to 0x636b14c2, shared with 7
0x636b145a  cmp r7,#0x11 ...
```

So `fileformat == 6` is an **anticipated input with its own comparison**, handled beside `== 5`.
This is firmware that expects to see the value, not firmware that rejects it.

### S4 — both ROM tables are fully populated for `st=5`

`create_ch` at `0x63e389d8` (168 rows × `0x28`) is the second gate: `action_open_command` matches
it on seven keys including `stream_type`, so an unmatched `stream_type` would fail the open
regardless of the mapper. Its `stream_type` column is `+0x00` (u32), identified the same way as in
Wave 21 S4 and then **cross-confirmed**: its per-type row counts for the six types the two tables
share are identical to Table 1's (`st=0` 19, `st=1` 14, `st=4` 37, `st=5` 29, `st=17` 39, `st=20`
10). `create_ch` carries 20 further rows for `st=6`/`st=7`/`st=14`, giving its 168.

**`st=5` is present with 29 rows, and they are real configurations, not stubs** — rows 37–65, with
decoded geometry at `+0x18`/`+0x1a`:

| rows | geometry | note |
|---|---|---|
| 37–42 | 3840×2160 | the `st=5` 4K rows |
| 43, 45, 46, 50, 51, 53, 55, 59, 61–65 | 1920×1080 | |
| 44, 49, 52, 54, 58, 60 | 1920×540 | interlaced field height |
| 47, 56 | 1280×720 | |

Several carry explicit frame-rate values at `+0x04` (`0x3c`=60, `0x78`=120, `0x64`=100, `0x32`=50)
rather than the `0xffffffff` wildcard. So neither table blocks `st=5`: the AVC profile table has 29
`st=5` rows (23 of them `Profile=122`/4:2:2/10-bit, Wave 21 S4) and `create_ch` has 29 matching
channel configurations.

*Stated precisely:* both tables have `st=5` occupying rows 37–65, and in Table 1 rows 43–65 carry
`BitDepth=1`. That the two tables' row indices correspond one-to-one is an inference from the
identical per-type counts and ordering, not something proved here.

### S5 — what is not established, and the two failed attempts

**Who writes `msg+0x14` is unresolved.** The message arrives through virtual dispatch (vtable slot
2), so its producer is not reachable by a `BL`-edge walk. Two attempts, both reported as failures
because their controls did not pass:

1. `recscan stores --off 0x14 --value {5,6,15}` returned **0, 0, 0**. That looks like a decisive
   negative and is worthless: the control value **5** must be writable, since the camera records
   `XAVCS_MP4`, and it also returned 0. The subcommand only reports stores whose *destination base*
   is a resolved absolute address, and this message is a heap/stack object with a symbolic root. The
   tool is structurally incapable of answering, so its zeros are discarded per R10 — exactly the
   trap Wave 18 S7 and Wave 21 S5 each fell into once.
2. `recscan pair 0x4 0x14 --exact` found 159 bases but **none** of the four known chain functions.
   This one is my specification error, not a tool defect: `+0x4` in this message is a word
   (`ldr r5,[r1,#4]`) and `--exact` demands width 1.

`recscan fields 0x14 0x15` does see the chain (S2's control), but 584 byte-writes at `+0x14` exist
image-wide across unrelated structures, and the offset alone cannot identify which belong to this
message type.

**What would settle it:** `ptrslice` from the sink `(0x636b12e4, 0x636b1436, sb)` with
stored-pointer provenance for vtable slot 2 of `0x646a8648`, and an explicit depth bound reporting
`depth_exceeded` distinctly. The three `sfmc_enc_timing` methods that Wave 19 Q4 placed upstream
(`0x636b10ac`, `0x636b199c`, `0x636b1ca4`, at vtable slots 15, 14 and 16) are the entry points to
enumerate. Note `0x63c6458c`, the second caller of `0x63c641da`, comes from `0x636b1ca4`, so both
of Wave 20's cited paths converge on the same message object.

### S6 — the verdict, and what it does not mean

> **`st=5` reachability is NOT statically excluded.** The mapper accepts `fileformat=6` as an input
> adjacent to the active format, `sfmc_enc_timing_setup` compares against 6 explicitly, and both
> ROM tables carry 29 fully-specified `st=5` configurations. No gate checkable in this image
> rejects it.

**This is not a claim that the A7 III can record 10-bit internally.** Populated tables in a
binary Sony shares across bodies are exactly what a shared platform build looks like, and that
reading is fully consistent with everything measured here. The honest position is narrower and
goes in both directions:

- Wave 20's *firmware-internal* argument for dormancy had no support (Wave 21 S5) and nothing found
  since has replaced it. "Dormant platform entries" remains a plausible reading, not a finding.
- Equally, "reachable" is not shown. The decisive link is a single identified byte whose writer is
  one virtual dispatch away.

What **is** settled, and is unaffected either way, is the depth-byte chain itself: `+0x36` is
`YcBitDepth` (Wave 20 §1, Wave 21 S1), `av-cam.bin` has no accessor that writes it (Wave 21 S2),
and the active `st=4` configuration space contains no 10-bit or 4:2:2 entry at all (Wave 21 S4).
`st=5` reachability is a separate question from whether the depth byte is ever populated, and
answering it either way would not change those three results.

### Open after Wave 22

| Item | State |
|---|---|
| `fileformat -> stream_type` mapping and provenance chain | **closed** — full `tbb` table decoded (S1); chain traced to `*(arg2+0x14)` of `sfmc_enc_timing_setup` with a passing control (S2) |
| Does any gate in `av-cam.bin` reject `st=5`? | **closed, negative** — mapper, `0x636b1436` switch, `create_ch` and the AVC profile table all admit it (S1, S3, S4) |
| **Writer of the `fileformat` byte `msg+0x14`** | **OPEN — the one remaining link.** Needs `ptrslice` with stored-pointer provenance from `0x646a8648` slot 2; entry points `0x636b10ac`, `0x636b199c`, `0x636b1ca4` (S5) |
| Is `st=5` reachable on the A7 III? | **undetermined, and now explicitly so** — not excluded by any static gate, not demonstrated either (S6) |
| `McAvcYcData+0x36` identity, its missing writer, active `st=4` config space | closed (Waves 20, 21) — unaffected by the `st=5` question |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | open — still deferred to a third-agent session |
| `recscan stores` reports only resolved-address destinations | **known limit, newly documented** — its zeros are meaningless for heap/stack-rooted structures (S5) |
| `recscan pair --exact` is width-1 only | **known limit, newly documented** — unusable for word-sized fields (S5) |
| `recscan copies` misses inline `ldm`/`stm` copies | known limit (Wave 19); also bounds Wave 17 S3 |

(Superseded by "Open after Wave 23" at the end of this file.)

---

## Wave 23 — the last link is **not** closed, and why: a fifth addressing channel

Wave 22 left one open item: the writer of the `fileformat` byte `msg+0x14`. This wave ran the
slice Wave 22 prescribed and then four further attempts to cross the virtual-dispatch boundary.

**Outcome: the link is not closed.** `ptrslice` reaches the boundary and labels it correctly;
every attempt to cross it either failed its own control or was defeated by one. What the wave does
produce is the *reason* the wall is there, and it is a structural finding about the image rather
than a tooling gap: **this vtable is reached through the GOT**, a fifth addressing channel that no
tool in this project models.

Nothing in Waves 20–22 changes. The verdict on `st=5` stands exactly as Wave 22 S6 left it: not
excluded by any static gate, not demonstrated either.

### S1 — `ptrslice` reaches the boundary and labels it (selftest-backed)

`ptrslice.py selftest` passes 5/5 in this session, including its own `depth_exceeded` gate. Run on
Wave 22's sink:

```
ptrslice slice 0x636b12e4 0x636b1436 sb --offset 0x14 --depth 6
[ { "status": "vtable_entry",
    "func": "0x636b12e4", "arg_reg": "r1", "disp": 20, "depth": 0,
    "vtables": [ { "table_va": "0x646a8648",
                   "owner": "N8sfmc_enc15sfmc_enc_timingE" } ],
    "local_chain": [ { "site": "0x636b12ec", "op": "mov sb, r1" } ] } ]
```

This independently reproduces Wave 22 S2's hand-traced chain (`sb <- r1` at `0x636b12ec`, argument
2, displacement `0x14`) and then stops at the documented limit, reporting `vtable_entry` rather
than a misleading `no_producer_found`. The tool behaved correctly; the design choice Wave 16 made
to distinguish these outcomes is what makes this wave's negative honest rather than silent.

### S2 — four attempts to cross the boundary, and why each is discarded

Recorded in full, because a reader who does not know these were tried will try them again.

| # | Attempt | Result | Why it is discarded |
|---|---|---|---|
| 1 | `recscan stores --off 0x14 --value {5,6,15}` | `0, 0, 0` | **Control failed.** Value 5 selects `XAVCS_MP4`, which the camera demonstrably records, so a writer must exist; it also returned 0. The subcommand reports only *resolved-address* destinations, and the message is a heap/stack object. Structurally incapable (Wave 22 S5) |
| 2 | Tabulate every constant stored to a `+0x14` byte image-wide (276 of 800 stores have a recoverable immediate) | 3 sites store `5`, **0 store `6`**, 1 stores `15` | **Control is illusory.** The three sites storing 5 are `0x638b6a4c`, `0x638d8ecc`, `0x638dbc94` — all in the lens-control/other subsystems, none on the enc path. Finding *a* store of 5 to *some* `+0x14` does not show the method can find *this* message's writer. Also 524 of 800 values are non-constant, so the field is normally **copied**, not assigned a literal |
| 3 | Scan for vtable-slot indirect calls (`ldr rT,[rObj]` → `ldr rF,[rT,#imm]` → `blx rF`), filter slot 2 | 1,169 dispatches, 113 at slot 2 | **Control failed.** Slot 0 dispatches found: **0**, though Wave 16 established slot 0 (`0x636515a0`) has callers. `disp == 0` is ambiguous between "load vtable pointer from object" and "load slot 0 from vtable", so the scanner is wrong and its slot-2 count is not trustworthy |

> **Withdrawn in Wave 24 (S6).** Attempt 3's discard reasoning is wrong. Slot 0's two callers,
> `0x63651694` and `0x63c237c4`, both reach it by **direct `bl`**, never by virtual dispatch
> (Wave 24 S4). The control could not have succeeded whatever the scanner did, so its failure
> carried no information about the scanner. The `disp == 0` ambiguity is a real concern but is
> **untested**, and the 113 slot-2 dispatches were discarded without cause. See R15.

| 4 | Filter by message *shape*: a word store at `+0x4` and a byte store at `+0x14` through the same base | 127 image-wide, 2 in the enc region | **Control passed but was satisfiable by noise.** Both enc-region candidates are unrelated: `0x636935d4`'s `+0x14` store is a boolean inversion (`r3 = (r3==0) ? 1 : 0`) into a `0x2c`-stride array element, not a fileformat. A control that noise can satisfy establishes nothing — a weaker failure mode than R10's, and worth naming separately |

Four methods, four discards, and in three of the four the control is what prevented a false
negative from being published. Attempt 2 is the one to remember: it produced exactly the shape of a
publishable finding — *"0 sites store `fileformat=6` anywhere in the image"* — and that sentence
would have been both true and worthless.

### S3 — the real finding: the vtable is reached through the GOT

Asking how `0x646a8648` is referenced at all turns up an anomaly. Measured here:

| Channel | `0x646a8648` | Control |
|---|---|---|
| Inline PIC (`ldr`+`add pc`), via `picmap` (16/16 gates) | **0 references** | **386** other vtable-shaped targets in the same address range *do* have PIC references |
| Stored word anywhere in the image | **0** occurrences (`0x646a8640` occurs exactly once, at `0x6475aedc`) | uninformative — see below |
| `MOVW`/`MOVT`, byte-exact, encoder selftested 3/3 against real bytes from this image (R7) | **0** matches, including any `movt #0x646a` for any register | uninformative — see below |

**The stored-word and MOVW/MOVT zeros are explicitly discounted.** The control shows those channels
are not how vtables are referenced here at all: `0x646e231c`, a vtable with 3 PIC references, also
has 0 stored words and 0 MOVW/MOVT matches. (The 63-match counts seen for some vtables are bare
halfword collisions, not references.) So the four-channel search collapses to **one** informative
channel, and the correct statement is narrow:

> `0x646a8648` is referenced by none of the mechanisms this project's tools model, while 386
> comparable vtables are referenced by PIC. It is anomalous, not merely unreferenced.

The mechanism follows from the one word that does exist. `0x646a8640` — the vtable's `-8` word — is
stored at **`0x6475aedc`**, and the project's GOT base is `0x647538b4` (§6.1 of the handoff), so
that slot sits at **`GOT + 0x7628`**. The vtable is therefore installed by a **GOT-indirect field
load**: code loads `0x646a8640` out of a GOT slot and reaches the table as `+8`, exactly as Wave 21
S1 suspected when it advised reaching it as `0x646a8640 + 8`.

**This is a fifth addressing channel, and §3 of the handoff lists only four.** Every tool in the
project resolves a *target address*; a GOT-indirect load has no target address in the instruction
at all — it is a displacement off a base that happens to be the GOT. `picmap`, `litmap`, `picxref`
and `recscan` are all blind to it by construction, which is why 386 vtables are visible and this
one is not.

One concrete constraint for whoever picks this up: Thumb-2 `ldr.w rT,[rN,#imm12]` caps at 4095, and
`0x7628` exceeds it, so the access **cannot** be a single `ldr`. It needs an `add`/`addw`
intermediate (`add rX, rGOT, #0x7000` then `ldr rT,[rX,#0x628]`, or a register-offset load). That
two-instruction shape, anchored on the known GOT base, is the search that would find the installer
— and it is a new capability, not a new query against existing tools.

### Open after Wave 23

| Item | State |
|---|---|
| **Writer of the `fileformat` byte `msg+0x14`** | **STILL OPEN.** `ptrslice` reaches the vtable boundary and labels it (S1); four crossing attempts discarded, each with its reason (S2) |
| How `sfmc_enc_timing`'s vtable is installed | **mechanism identified, not traced** — GOT-indirect load of `0x646a8640` from `GOT + 0x7628` (`0x6475aedc`), reached as `+8` (S3) |
| **GOT-indirect addressing is a fifth channel, unmodelled by every tool** | **NEW — the most reusable result of this wave.** Needs an `add`/`ldr` pair search anchored on GOT base `0x647538b4`; a single `ldr` cannot span `0x7628` |
| Is `st=5` reachable on the A7 III? | **undetermined** — unchanged from Wave 22 S6; not excluded by any static gate, not demonstrated |
| `fileformat -> stream_type` mapping, provenance chain, no gate rejects `st=5` | closed (Wave 22 S1–S4) |
| `McAvcYcData+0x36` identity, its missing writer, active `st=4` config space | closed (Waves 20, 21) |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | open — still deferred to a third-agent session |
| `recscan stores` resolved-address-only; `pair --exact` width-1 only; `copies` misses inline `ldm`/`stm` | known limits (Waves 19, 22) |
| A control that noise can satisfy is not a control | **new methodology note (S2 attempt 4)** — distinct from R10; see R14 below |

### R14 — a control must be able to fail

R1 requires a positive control; R10 requires it on the same addressing channel. Attempt 4 in S2
adds a third requirement: **the control must be capable of failing for the reason you care about.**
"At least one enc-region function has this field shape" was satisfied by two unrelated structures
that merely share an offset number. Before trusting a control, state what result would falsify it;
if noise satisfies it, it is decoration.

## Wave 24 — the fifth channel, instrumented: the vtable installer found, the class confirmed

Wave 23 ended by naming a capability it did not have: a search for the `add`/`ldr` pair that reaches
a GOT slot. This wave built it, validated it, and used it. The wall Wave 23 described is down; the
link it was blocking is still open, but for a different and much narrower reason than before.

### S1 — `scripts/gotxref.py`, and what it says about the channel's size

The tool models addressing channel 5 as Wave 23 specified it:

```
ldr  rB,[pc,#a]      ; literal = pc-relative offset of a PIC base
ldr  rO,[pc,#b]      ; literal = a large slot displacement
add  rB,pc           ; rB = base (overwhelmingly the GOT, 0x647538b4)
ldr  rT,[rB,rO]      ; loads a POINTER out of a slot of that base
```

It reuses `picxref`'s verified primitives (`BASE`, `load`, `md_thumb`) and repeats its documented
instruction order: record the access from the **pre**-instruction register state, then compute the
new binding, then invalidate every written register, then apply. That order is not cosmetic — it is
the exact fix made to `picxref` in the Wave 14 follow-up, and getting it wrong produces silent false
negatives rather than errors.

Six gates, all passing:

| Gate | Result |
|---|---|
| Control site `0x635e3c74` is found | PASS — the site hand-disassembled in Wave 23 |
| Its base resolves to the GOT | PASS — `0x647538b4` |
| Its displacement is `0x6964`, register-offset form | PASS |
| Literal-pool reader aligns PC **down** to 4 | PASS — `_pool(0x635e3c70, 0x10) = 0x6964` |
| Negative: invented slot `0x6475dead` has 0 loaders | PASS |
| The GOT is the most-loaded base over the whole image | PASS |

The control satisfies R1, R10 and R14: it is a real site on this exact channel, verified by hand
before the tool existed, and the invented-slot negative can fail.

**The channel's measured size: 33,358 slot loads, of which 29,540 go through the GOT.** This is not
a corner case. Four waves of "no code references this address" conclusions were drawn with a tool
set blind to roughly thirty thousand pointer loads.

### S2 — the installer, and the shape that identifies installers generally

`gotxref slot 0x6475aedc` and `gotxref resolves 0x646a8640` independently return the same **two**
loaders, and no others:

| Function | Role |
|---|---|
| `0x636515a0` | slot 0 of the vtable it installs (class hint `N8sfmc_enc15sfmc_enc_timingE`) |
| `0x63651850` | the constructor |

The constructor reads instruction-for-instruction as Wave 23 predicted:

```
0x6365185c  ldr r5,[pc,#0x184]      ; literal 0x01102044
0x6365186a  ldr r3,[pc,#0x17c]      ; literal 0x00007628
0x6365186c  add r5,pc               ; 0x01102044 + 0x63651870 = 0x647538b4  (the GOT)
0x63651874  ldr r3,[r5,r3]          ; r3 = *(GOT+0x7628) = 0x646a8640
0x6365187c  adds r3,#8              ; r3 = 0x646a8648   <-- THE VTABLE
0x6365187e  stm.w r4,{r3,r6,r7,r8}  ; [r4+0]=vtable, +4,+8,+0xc = args 1..3
0x63651878  str.w sb,[r4,#0x10]
```

The **two-loader signature — the class's own slot-0 method plus its constructor — is reproducible,
not a coincidence of this one table.** Querying the containing class's vtable slot `GOT+0x556c`
(`0x64758e20`, holding `0x646a6260`) returns exactly the same shape: `0x63651694` (its slot 0) and
`0x636519ec` (its constructor). That gives channel 5 a usable idiom: for any vtable installed this
way, the two GOT-slot loaders are its destructor-pair entry and its ctor.

### S3 — `sfmc_enc_timing` is a sub-object at `+0x6b0` of a composite

`0x636519ec` is itself a constructor doing its own GOT-indirect install, and it builds the timing
object in place:

```
0x636519f6  add r3,pc               ; -> GOT
0x63651a00  ldr r3,[r3,r2]          ; *(GOT+0x556c)
0x63651a06  adds r3,#8
0x63651a08  str r3,[r6],#4          ; its own vtable, post-incrementing install
...
0x63651a6c  add.w r3,r4,#0x6b0
0x63651a70  mov r0,r3               ; r0 = composite + 0x6b0
0x63651a74  mov r1,r5 / mov r2,r6 / mov r3,r7
0x63651a8a  bl 0x63651850           ; r0 verified intact across the gap
```

Every instruction between `0x63651a70` and the `bl` was disassembled to confirm `r0` is not
rewritten — the claim rests on reading the gap, not on assuming it. So:

```
composite (vtable *(GOT+0x556c) + 8)
   +0x6b0  sfmc_enc_timing   (vtable 0x646a8648)
```

Construction chain: `0x63651ca0` (×2 call sites) → `0x63651b58` → `0x636519ec` → `0x63651850`.
`0x63651b58` also takes `this` in `r0` and initialises `+0x9c` / `+0xcc`, so these are nested
initialisers of one large aggregate; the allocation itself is above `0x63651ca0`.

### S4 — the class identity, confirmed by ABI layout rather than by a hint string

A direct-caller census over all four slots of `0x646a8648`:

| Slot | Target | Direct callers |
|---|---|---|
| 0 | `0x636515a0` | 2 — `0x63651694`, `0x63c237c4` |
| 1 | `0x63c237c4` | 0 — **symbol-named `sfmc_enc_timing_dtor`** (18 bytes, tail-calls slot 0) |
| 2 | `0x636b12e4` | **0** — `sfmc_enc_timing_setup` |
| 3 | `0x636af7d0` | 0 |

Slots 0 and 1 are the complete-object and deleting destructor pair of the Itanium C++ ABI, and slot
1 carries an actual symbol naming the class. That confirms `0x646a8648` is a genuine vtable for
`sfmc_enc_timing` **without relying on the `class_hints` string**, and places
`sfmc_enc_timing_setup` as the class's *first declared virtual function*. The same pattern holds one
level up: `0x63c237b2` (18 bytes) tail-calls `0x63651694`, the composite's slot 0.

Per R12, slot 3 `0x636af7d0` is left unnamed. It has no symbol and was not disassembled.

### S5 — why the link is still open, restated precisely

**`0x636b12e4` has 0 direct callers.** Virtual dispatch through slot 2 is the only route into it, so
the `msg+0x14` writer cannot be reached by call-graph traversal at all. The question is now exactly
one thing: find the site that dispatches slot 2 on an object at `composite + 0x6b0`.

That is a far narrower target than Wave 23 had — the object's address, its vtable, the slot index
and the enclosing class are all now known — but it is a dispatch scanner, which this wave did not
build.

### S6 — retraction: Wave 23's attempt 3 was discarded on an invalid control

Wave 23 S2 recorded the vtable slot-dispatch scanner as discarded because "0 slot-0 dispatches
found though slot 0 is known to have callers." That reasoning is wrong and is withdrawn.

Slot 0's two known callers, `0x63651694` and `0x63c237c4`, both reach it by **direct `bl`**, as S4's
census shows. A direct call is not a virtual dispatch. The control therefore could not have
succeeded no matter how good the scanner was: it tested for a thing the binary does not contain at
that address. The scanner's `disp == 0` ambiguity remains a genuine concern, but it is **untested** —
it was never actually shown to be a defect.

This is R14 turned on my own work. R14 says a control must be able to fail; the complementary error
is a control that cannot *succeed*. Before trusting a negative, state what a pass would have looked
like — here, a hand-verified `ldr rV,[rObj]; ldr rF,[rV,#slot]; blx rF` site, which was never
produced. Building a dispatch scanner should begin by producing one.

### Open after Wave 24

| Item | State |
|---|---|
| **Writer of the `fileformat` byte `msg+0x14`** | **STILL OPEN**, but reduced to one question: who dispatches slot 2 of `0x646a8648` on `composite+0x6b0` (S5). `0x636b12e4` has 0 direct callers, so no call-graph route exists |
| How `sfmc_enc_timing`'s vtable is installed | **CLOSED (S2)** — `0x63651850` (ctor) loads `*(GOT+0x7628) = 0x646a8640`, adds 8, stores at `[this+0]`. Verified instruction-for-instruction |
| Object layout | **CLOSED (S3)** — `sfmc_enc_timing` is a sub-object at `composite + 0x6b0`; ctor chain `0x63651ca0 → 0x63651b58 → 0x636519ec → 0x63651850` |
| Class identity of `0x646a8648` | **CLOSED (S4)** — Itanium D1/D0 pair in slots 0/1, slot 1 symbol-named `sfmc_enc_timing_dtor`; `sfmc_enc_timing_setup` is the first declared virtual |
| **Channel 5 is instrumented** | **`scripts/gotxref.py`, 6/6 gates.** 33,358 slot loads, 29,540 through the GOT — the channel is large, and every pre-Wave-24 "no references" negative was taken with it invisible |
| Vtable installers have a two-loader signature | **NEW (S2)** — slot-0 method + ctor; reproduced on a second, independent vtable |
| Wave 23 S2 attempt 3's discard | **WITHDRAWN (S6)** — its control could not succeed; the `disp == 0` concern is untested, not disproven |
| Is `st=5` reachable on the A7 III? | **undetermined** — unchanged from Waves 22/23. Nothing in this wave touches it |
| Allocation site of the composite | open — above `0x63651ca0`, not traced |
| Slot 3 `0x636af7d0` | open — unnamed by design (R12), not disassembled |
| Independent re-derivation of Antigravity's Wave 16 map counts (Q3) | open — still deferred to a third-agent session |
| Pre-Wave-24 "0 references" negatives | **re-examine before reuse.** Any such conclusion drawn on PIC/MOVW/thunk/accessor channels alone was blind to channel 5 |

(This Wave 24 list is superseded by **Open after Wave 25** below.)

### R15 — a control must be able to succeed

R1 wants a positive control; R10 wants it on the same addressing channel; R14 wants it capable of
failing. S6 adds the mirror: **state what a passing control would look like, concretely, before
reading a zero.** Wave 23 validated a virtual-dispatch scanner against a function reached only by
direct `bl`. The control was impossible, so its failure carried no information — and a real scanner
was discarded on it.

## Wave 25 — virtual-dispatch scan and the `fileformat` caller

### S0 — startup gates and REA procedure inventory

Branch `deep-analysis`, firmware SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` (18,449,784 bytes). The seven
baseline selftests passed before any scan: `structural_map` 9, `litmap` 16, `picmap` 16,
`picxref` 15, `recscan` 15, `ptrslice` 5, `gotxref` 6. Each script exited 0 and printed
`SELFTEST PASS`.

The single REA/Ghidra 12.2 session opened the raw image at `0x635c6000` with the required ARM
`armv7e-m` Thumb settings. `list_procedures` reports 60,770 rows and complete coverage of its
retained inventory view; its separate discovery-coverage field remains `unknown`
(`ev_ad72b6c3fdc9bbbbbde3a0ce9f880316c5db9e94d3e284f45381ff74ea6aa89`, source
`ev_9c0a48f1e6c7b25e76fb15ddfea5c9ae829fe9d46f92b6e4d4d6145bd0c0a846`). REA found and decompiled
the requested procedures `0x636b12e4`, `0x636b0690`, `0x636b073c`, `0x636b08fc`, `0x63c48f76`,
`0x6368e6b4`, `0x63c0cddc`, `0x635e3c50` and `0x635e3c6c`. Pseudocode evidence is retained at:

| Procedure | Pseudocode evidence |
|---|---|
| `0x636b12e4` | `ev_7094fd42c8e86008d921dbafc3e376f1f624d7c3ae27c4bac7e64d090bf8d497`, `ev_c73ce920097337653880c8cddf4627812e99d9875146c7dca0686d9a5a269e44` |
| `0x636b0690` / `0x636b073c` / `0x636b08fc` | `ev_c1df407bbd7a50b1195c69f88758f21dba14fbdb1dc3ba6e659bdf15d3510733`, `ev_441cf8fdfda410677d95a0bb0da77b004d47936f53846719e6c92a1103e3fdf1`, `ev_6a1b696a3aa630a218502f21018c481c5d740c569d3b49859e290114cbb1e7fa` |
| `0x63c48f76` / `0x6368e6b4` / `0x63c0cddc` | `ev_6944e7a3d0b64f99767c6a17537066395c9b39f5fc82eb0a772c514cab463023`, `ev_f62179c1cc03a6b3825d273a7202ea8239cf13929d894de0d7a1d0c5872ce422`, `ev_41d6ce581a8e9459be7cf2d10a46151c8aa79a8bbd65b7378394f1b022eeb06f` |
| `0x635e3c50` / `0x635e3c6c` | `ev_bbb0dd274506372386274b5683352eb7e85a007096a6febf9e82a44a9a8089cf`, `ev_09281fe4aa657ef10114c64b0da51695856b87c362352f7a629df2343cfe2ac3` |

REA lists `0x636b073c` as a caller of `0x636b0690` (`ev_4d4295c6cb4b79b45d6d968af704591265ee4fc973ad661efa701c6fd8c881c3`). The four Wave 24 ctor-chain addresses, including `0x63651ca0`, remain absent from this fresh seeded inventory; no address-variant retry was made. Use raw bytes and the existing Capstone maps for those addresses.

### S1 — hand-verified R15 controls (recorded before scanner work)

The following are function/site pairs, with the register flow and slot offset stated explicitly.
REA instruction evidence and raw-byte evidence are both recorded. File offsets use
`VA - 0x635c6000`.

| Function VA | Site VA | Instructions and register flow | Object origin | Slot offset | REA evidence |
|---|---|---|---|---:|---|
| `0x635e3c50` | `0x635e3c60` | `0x3c58 ldr r3,[r3,r2]`; `0x3c5a ldr r3,[r3,#0x14]`; `0x3c5c ldr.w r3,[r3,#0x308]`; `0x3c60 blx r3` | `r3` is loaded from `*(GOT+0x6964)`; the intermediate vptr is at root object `+0x14` | `0x308` | REA instructions `ev_6005067996319f4740a9aec665c15bf4f817f6bd59d7fe0c067501e14d71b977`; pseudocode `ev_bbb0dd274506372386274b5683352eb7e85a007096a6febf9e82a44a9a8089cf`; code bytes `ev_4a8eecbe2272d7d1fa2887e420565b0e0ea6a6ad9791dd03b53ab2d1a4f762ce`; pool bytes `ev_6c69ac1ec4ba6ccd272b017c2237f4d59e5ec26abe174abe9d15525d7453d790` |
| `0x635e3c6c` | `0x635e3c7c` | `0x3c74 ldr r3,[r3,r2]`; `0x3c76 ldr r3,[r3,#0x14]`; `0x3c78 ldr.w r3,[r3,#0x30c]`; `0x3c7c blx r3` | Same GOT-derived root and `+0x14` vptr path as the preceding wrapper | `0x30c` | REA instructions `ev_2a431d4839dde249114e1cab551f62567393b26d0996caf1734715e094289736`; pseudocode `ev_09281fe4aa657ef10114c64b0da51695856b87c362352f7a629df2343cfe2ac3`; code bytes `ev_7b1309a779e37affe24138acbcc2f9333e2878e4fd5daeeba55bbc8026f6fd90`; pool bytes `ev_ea8d4c5dfc409da2afc8241d618f4aa0b7b863c3c028ee980609e764c823963d` |
| `0x635f7344` | `0x635f7358` | `0x7354 ldr r3,[r0]`; `0x7356 ldr r3,[r3]`; `0x7358 blx r3` | `r0 = FUN_636026b8(*(param_1+4))`, confirmed in pseudocode | `0x0` | REA instructions `ev_e70a476b917491a82bd0ab7ef8c0df7abb5c2485377d7990119cd4d5d4eebecf`; pseudocode `ev_f9f151cb1a3ba4f0aab9308273a2cf550e177d5e1e779d242b46019854a50026`; code bytes `ev_da322de09ad93699f554ab55c09f658bea6f7e57e515b693b1cda839c8b129d4` |
| `0x63690584` | `0x6369071e` | `0x071a ldr r3,[r5]`; `0x071c ldr r3,[r3,#8]`; `0x071e blx r3` | `r5` is the object pointer `piVar7`, loaded from the iterator result in this function | `0x8` | REA instructions `ev_23614b101e6665879925aaf8cb2a0440c7fde0392421bf038001a837b8f6d8cd`; pseudocode `ev_97bbd035ae091e18326b89d005c2088ea3181b58e1e7f2728c3e4e0568e4a28d`; bytes `ev_168a80bc92e2676f30a029df8ff5690ebf7ad3eeafb4a8b3225e92ce695f78cc` |

The slot-zero case is not a single-dereference callback: at `0x635f7354` the first load fetches
the object's vptr, the second fetches slot 0, and only then does `blx` occur. The comparison case
in the same audited function at `0x63690642` is `ldr.w r3,[r9,#-0x68]; blx r3`, a single loaded
function pointer with no preceding object-to-vptr load (REA `ev_23614b101e6665879925aaf8cb2a0440c7fde0392421bf038001a837b8f6d8cd`; raw bytes
`ev_284c35df03e6be873191a2e35fb669ddf68463e97c5fd933f105f78b502144dc`).

For the `0x635e3c50/0x635e3c6c` wrappers, the literal pool resolves the base to GOT `0x647538b4`
and offset `0x6964`, so the slot address is `0x6475a218`; raw bytes there hold `0x635c6000`
(`ev_a1c1c0fe715901bef5f1c3ca12c65fc5cfdf3809037994b0ede9af9c0324487e`). The word at root
`+0x14` is `0x635c60b4` (`ev_7f770f1fe7f100b984dfa4334c3998da24151dc950d0307c7132cf41fa8ee302`). The code
slot at `0x635c63bc` is zero in the raw image (`ev_ae5ea79899db101aab365d8bc4f6fff2837f4e576c41480f298e6d7e0cf6a0c9`), so these two sites
validate the scanner's two-level, nonzero-slot shape; they do not establish that this slot is
populated or reached at runtime. The class/type for this root is unknown.

These controls satisfy the Wave 25.1 gate: real indirect vtable-style sites at nonzero slots,
slot zero with an explicit two-dereference path, and the `+0x14` embedded-vptr offset case. The
single-load callback is retained as a negative discriminator. **No scanner work begins before
this section.**


### S2 — `vdispatch.py`: R15 controls pass

`research/deep_analysis/scripts/vdispatch.py` uses `picxref.BASE`, `load`, and `md_thumb`, then
iterates `functions.json` extents through `trace_cfg_lite` spans with `--cap 0x10000`. Its state
model distinguishes object pointers, loaded vptrs, and loaded slots; it tracks embedded/sub-object
offsets and stack spills. The instruction order is the Wave 14 order: record a call from PRE-state,
compute bindings from PRE-state, invalidate all written registers plus caller-saved registers on
`bl`/`blx`, then apply the new bindings.

The seven `selftest` gates passed: (1) function `0x635e3c50`, site `0x635e3c60`, slot `+0x308`;
(2) `0x635e3c6c`, site `0x635e3c7c`, slot `+0x30c`; (3) function `0x635f7344`, site
`0x635f7358`, double-dereference slot zero; (4) the embedded vptr at object `+0x14`; (5) direct
`bl` site `0x635f734c` is not emitted; (6) impossible slot `+0x7fc` has no control hit; (7) the
single-dereference callback at `0x63690646` is not slot zero. This is the positive-control gate
that Wave 23 lacked.

`find-slot 8 --limit 50000` reports **1,305** sites. The full anchored scan reports **12,933**
virtual-dispatch-shaped sites across **112,059** `functions.json` entries. The output is a static
shape inventory, not proof of runtime object identity or reachability. `trace_cfg_lite` spans are
visited in sorted address order with one symbolic register state; the scanner does not join
path-specific states at CFG merges. Treat ambiguous joins as possible false positives or negatives.

### S3 — slot 2 caller and `msg` provenance remain open

An anchored Capstone pass found **87** `#0x6b0` operand uses in **61** functions. The constructor
path is byte-verified in the REA session: in `0x636519ec`, `0x63651a6c` (`file offset 0x8ba6c`)
forms `r3 = r4 + 0x6b0`, then passes it in `r0` to direct `bl 0x63651850` at `0x63651a8a`.
The separate site at `0x63651af6` loads a receiver from `[r4+0x30]`, then does
`ldr r3,[r0] ; ldr r3,[r3,#0x20] ; blx r3`; `r1` contains `composite+0x6b0`. That is a
slot-`+0x20` dispatch on the `[r4+0x30]` receiver with the timing sub-object passed as an argument,
not a slot-`+8` dispatch on the timing object. REA raw bytes for `0x63651a66..0x63651b06` are
`ev_3d6c5b9b0677bca129e6e2f1a4e785c3edc4161ab4de46d8abc0fc3c211bee6a`. The GOT query confirms
`GOT+0x556c = 0x64758e20` is loaded at `0x6365169e` and `0x63651a00`, each yielding
`0x646a6260`; `gotxref slot 0x64758e20` returned those two loaders.

No `find-slot 8` row has `sub=0x6b0`. In particular, the two verified `#0x6b0` constructor
uses do not produce a virtual slot-`+8` call in their containing functions. This narrows the search
but does not rule out a caller that receives the sub-object pointer as its entry argument.

The `functions.json` call map has two direct calls to `0x636b0690`: `0x636b073c:0x636b087c` and
`0x636b1ca4:0x636b1cfa`. REA's `procedure_callers` result lists `0x636b073c` only
(`ev_4d4295c6cb4b79b45d6d968af704591265ee4fc973ad661efa701c6fd8c881c3`); the second caller is
retained as Capstone-only. `0x636b1ca4` is tagged in `functions.json` as a method in table
`0x646a8648`, and `vdispatch about-func` finds no indirect dispatch in it. The REA-decompiled
`0x636b073c` calls `0x63c645de` with `auStack_28`, then passes that local record to `0x636b0690`;
`0x636b08fc` reaches that path through `0x636b073c`. `0x636b0690` reads its local parameter's
words 0 and 2; this `execute_start` path does not identify the separate `sfmc_enc_timing_setup`
producer (REA pseudocode: `0x636b0690`
`ev_2cc251ed74f432b7a1b3234fb6a671c12d7b2665a2bb2c344891abe0513d5de1`, `0x636b073c`
`ev_c29f713fc50f5737de0ca928d923552e3ff8c6d7371df4c58017a8cb0f08d906`, `0x636b08fc`
`ev_757e7a9872d16dcaff103755f138b18f06ea2cb211a2775f4cb6f2cb5d242068`, and `0x63c645de`
`ev_6d181494b830c25fe2a7c7e15b8cca9f337295314f7a19838b1b9b8d404c9743`).

REA pseudocode for `0x636b12e4` identifies `msg+0x4` as the pointer to its nested parameter record
and reads the one-byte `fileformat` at `msg+0x14` (`ev_69ac9ea38eed8567418b2902b6a0f71af4e31e37965cff371ac841a4620f731a`). The reads are
independently byte-checked: `0x636b132a` (`file offset 0xeb32a`) is `ldr.w r4,[sb,#4]`
(REA bytes `ev_f35556a3d75a6736d2a45e4d95154404626afb6b9c0856410626c472648ebcb0`);
`0x636b1428` (`file offset 0xeb428`) is `ldrb.w r3,[sb,#0x14]` (REA bytes
`ev_11a16c64170526f201ce6298e450995fc17d5b55e9f1591118b919b1f3fd5984`). The vtable word at
`0x646a8650` (`file offset 0x10e2650`) is `0x636b12e5`, the Thumb pointer to the method
(REA bytes `ev_4c5c44ff9d130f031d20cfca933f68cdadf9bae060441ef1d39de0dc5f3fe410`).

`procedure_callers(0x636b12e4)` returns no direct callers (`ev_d37acfff7403eac95a8d374d46c70e0f33ff3ff49538eb6e6b6a3eb25e9b9db2`). `ptrslice.py slice` at
`0x636b132a` with offset `+4` and at `0x636b1428` with offset `+0x14` both terminate as
`vtable_entry`, owner `N8sfmc_enc15sfmc_enc_timingE`, table `0x646a8648`, with no caller chain.
`gotxref resolves 0x636b12e4` finds the vtable word at `0x646a8650` but no GOT loader. The current
evidence therefore does **not** identify who writes either field. No queue boundary (`0x635e3858`,
`0x6392651c`, LiroSeq, or UIPC) is established by this slice; provenance stops at the virtual
method entry. The prior Wave 24 branch analysis still shows code paths for `fileformat == 6`
(`st=5`, XAVC_MXF_L) and `fileformat == 0xf` (`st=14`, HEVC_MP4), but whether either value is
ever populated on the A7 III movie path remains **undetermined**.

### S4 — Channel 5 re-audit

`gotxref.py resolves` tests pointer words that are consumed through the identified PIC/GOT slot
channel. A zero here means no matching word/loader through that channel; it is not a general xref
result. REA xrefs and raw bytes are kept alongside each query.

| Target | Channel 5 result | REA/raw cross-check |
|---|---|---|
| `0x646d719c` (`sm_output_` array) and `0x646d7194` | `resolves 0x646d719c`: 0 words; `slot 0x646d719c`: 0 loaders. `resolves 0x63ecc350` finds `0x646d7194`, 0 loaders. | REA xrefs to `0x646d719c` include `0x636966ba` (`ev_790a113be4d1e51ebdef1a9fa0f4b369485a236d4f628566a968230d26908d6a`). Bytes at `0x646d7194` show `0x63ecc350`, `0x646d7020`, then first array entry `0x63c4d039` (`ev_0b868648595052e073e301e203b88b12e38bf1ef1aff7454badaa73ff143a5e2`). Existing PIC-channel references remain; Channel 5 adds no GOT loader. |
| `recording_stop_command`, `_comp_v`, `_comp_a` metadata | Resolving pointees `0x63ebb595`, `0x63ebbb86`, `0x63ebbb9c` finds metadata slots `0x646d6cec`/`0x646d6fb0`/`0x646da7c4`, `0x646d7004`, and `0x646d7008`, respectively; all have 0 GOT loaders. | REA xrefs to the three strings return those metadata locations (`ev_6e75e04e65ca068b550008e6cc2e2b14c4e126d2d15a377d3e9e4ad19ff560b3`, `ev_f4f526eb253f255c712f7d48da25d5b696d45b76f48517fca8d6cde70194ca0c`, `ev_36f7ffba24f33cb24310695f27ee62739870a694437e2c70868346f9186625c6`). Raw words at `0x646d6cec`, `0x646d7004`, `0x646d7008` are the corresponding string VAs (`ev_d7e4f79dae4fe8f27ec78d879375738c2ef17838d8c3a346653fd1364b1bdcbd`). Static metadata pointers exist; no GOT loader was found. |
| ExlHelper aspect strings | `resolves` of `0x63ef3d33`, `0x63ef3d5d`, `0x63ef3da6`, `0x63ef3dcc`: 0 pointer words. | REA string search lists the `ExlHelper` strings at `0x63ef3d01`, `0x63ef3d33`, `0x63ef3d5d`, `0x63ef3da6`, `0x63ef3dcc` (`ev_b16a23aa3d9b1fd3ca3b2b508e8b3bedb85bfebb7400e821d697acf323e392b7`). Exact xrefs are empty for `0x63ef3d33`; other three checked strings have xrefs at `0x637808d0`, `0x63780930`, `0x63780a4e` (`ev_eaa54f172907da6146b3c6fe609e060d7e8521da1c5c733180d82afbdaace951`, `ev_3988d8e5e79a146dd77216a279b1a3dac92147f9cf2aca814cd824b54e498515`, `ev_3c1f2780e839d566ae11cb7a8d72f1f89c4c111283bd25bb13ba1e3b17f9b804`, `ev_63dc5aabeeb8fdf6608f1af28805f0bd388dfd0bafe0b19148e114c6a25d26eb`). No string-table base/reader is resolved by Channel 5. |
| `config_start_param_avc` `0x63e34054`; `create_ch` `0x63e389d8` | `resolves` returns 0 pointer words for each; `slot` at each table VA returns 0 GOT loaders. | REA exact xrefs show 13 use sites for `0x63e34054` (`ev_4697b0f1a94cc941fb35153e27d4be955988000fae8f00cf9f42fb9dc83f0cc8`) and 3 for `0x63e389d8` (`ev_7473b1b7c4f2e5edc6b04ff9cbf0ddb1412773722eb331eb5b1a25aaf7d96024`). REA bytes at `0x63e34054` and `0x63e389d8` are `ev_2f35edc85e8e20e4971f9f7df88cf473cf887a399698c0c061ddbe7bf67118c5` and `ev_c32e12feab708f6ae39d37a546ae8c3dcd5e27632d40d98155dac1c46498d322`. These targets are used through other addressing forms; zero GOT results are not no-reference results. |

The Channel 5 re-audit found no new GOT loader for the requested negatives. It also confirms why the
channel has to be interpreted narrowly: the event array, recording-stop metadata, and two encoder
tables have other exact xrefs or stored pointers that a `gotxref` zero alone cannot remove.

### Open after Wave 25

| Item | State |
|---|---|
| Caller that dispatches slot `+8` on `composite+0x6b0`; writers of `msg+0x4` and `msg+0x14` | **OPEN** — vdispatch has no such exact sub-object hit; `ptrslice` terminates at the `sfmc_enc_timing` vtable entry. No queue boundary or heap-table producer is yet proven. |
| Whether `fileformat == 6` or `0xf` is populated on the A7 III movie path | **UNDETERMINED** — the handler has code paths for both values, but the writer is not identified. |
| `vdispatch.py` R15 controls and CLI | **CLOSED** — 7/7 selftest gates pass; raw-byte/REA controls are recorded in S1. |
| Channel 5 re-audit of `0x646d719c`, recording-stop metadata, ExlHelper strings, AVC/create_ch tables | **CLOSED** — zero GOT loaders on the queried values; direct xrefs and static metadata are recorded above. |
| Composite allocation site above `0x63651ca0` | OPEN — not traced. |
| Slot 3 target `0x636af7d0` | OPEN — still unnamed and not disassembled by design (R12). |
| Independent re-derivation of Antigravity Wave 16 map counts (Q3) | OPEN — still deferred. |

## Wave 25 audit — one control withdrawn, one defect fixed, the message named

Run by an independent Claude session on 2026-12-03 against the same image
(SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, 18,449,784 bytes),
re-deriving Wave 25's byte claims with its own Capstone pass rather than reusing `vdispatch.py`
or the REA evidence IDs.

**Wave 25's reported data is accurate.** Every byte and instruction claim in S1 and S3 reproduced
exactly: the `0x635e3c58`/`0x635e3c74` chains and their `+0x308`/`+0x30c` slots, `0x635f7354/56/58`,
`0x636b132a` = `ldr.w r4,[sb,#4]`, `0x636b1428` = `ldrb.w r3,[sb,#0x14]`, `0x646a8650` = `0x636b12e5`,
GOT `0x6475a218` = `0x635c6000`, root `+0x14` = `0x635c60b4`, and `0x635c63bc` = 0. `selftest`
reproduced 7/7. `functions.json` was also checked as a denominator: 112,059 rows, 112,059 distinct
VAs, no overlapping extents, all inside the `0x10000` cap — the 12,933 figure is not inflated by
duplicate or nested entries.

### A1 — the `0x635e3c50`/`0x635e3c6c` controls are withdrawn as R15 positives

The GOT-rooted chain resolves into the **LIRO image header**, not an object. At `0x635c6000` the
first word is `0xea00000a` (the ARM boot branch) and the second is `0x4c49524f` — `"ORIL"`. The
"vptr" at root `+0x14` (`0x635c60b4`) is the sixth word of that header, and the slot read at
`0x635c63bc` is zero. A root whose word 0 is a branch instruction is not a C++ object.

Wave 25 stated this correctly in prose — *"they do not establish that this slot is populated or
reached at runtime. The class/type for this root is unknown"* — and then recorded
**CLOSED — 7/7 selftest gates pass** in "Open after Wave 25". Both cannot stand. R15 was written
because Wave 23 discarded a working scanner on a control that could not succeed; this is the mirror
failure, a control that *passes* on a shape that is not a dispatch. It gates instruction-pattern
recognition, which is all a static shape inventory strictly requires, but it is not an R15 positive.

Gates 1, 2 and 4 are relabelled in `vdispatch.py` as **shape gates**. Gate 3 (`0x635f7344`, object
from `bl 0x636026b8`, double-dereference slot 0) is a real R15 positive with an unresolved target
and keeps that label.

**S6 addendum.** S6 says to state what a passing control would look like. A1 adds: state what the
control's root *is*. A control whose root address is never printed cannot be audited, and both of
these would have been caught by printing one word.

### A2 — a real defect in `vdispatch.py`, fixed, with no observable effect on this image

The POP/LDMIA handler assigned a single `new_sym` inside the loop over restored registers, so only
the **last** popped register with a tracked value kept its symbol; the rest were dropped after step
(3) invalidated them. An object pointer spilled across a call and popped back into a lower-numbered
register lost tracking. The failure direction is false negatives only, never false positives.

Fixed by accumulating `reload_syms` and applying every entry at step (4).

**The fix changes nothing in this image.** Full anchored scans before and after, compared row by row
on `(function, site, slot_off, sub_off, object_origin)`:

| | rows | new | lost |
|---|---:|---:|---:|
| pre-fix (`318cf36`) | 12,933 | — | — |
| post-fix | 12,933 | 0 | 0 |

So 12,933 is exact with respect to this defect, not merely a floor. **No selftest gate was added for
the fix**: no site in the image exercises the multi-register reload path into a later dispatch, so a
control for it cannot succeed, and R15 forbids inventing one. The defect is recorded as a latent
correctness fix — worth landing before anyone cites a `0 sites` negative from this tool, which is
exactly what R14/R15 exist to protect.

### A3 — a class-confirmed R15 positive, from the histogram Wave 25 printed and dropped

`cmd_scan`'s slot histogram is stronger evidence that the scanner works than any of the hand
controls, and S2 did not use it. Slot offsets concentrate at `0x0, 0x4, 0x8, 0xc, 0x10, 0x14, 0x18,
0x1c, 0x20, 0x24, 0x28 …`, 4-aligned and decaying monotonically — the distribution of real vtable
dispatch. A matcher firing on noise would not produce it.

The one bucket that breaks that shape, **slot `+0x904` with 823 sites**, is not a false positive:

- every row's object is `r0@entry` (or a traced return value) in functions tagged
  `N3VDF17SubsystemAccessorE`, `N3VDF21SubsystemExportIfImplE`, `N3VDF14SystemCmdDebugE`;
- `VDF::SubsystemAccessor`'s vtable is `0x646b57b0` and holds **825** methods, so `+0x904`
  is slot 577, inside the table;
- **all 825 slots are populated** with odd (Thumb) pointers into the code range in the raw image;
- `0x646b57b0 + 0x904` = `0x646b60b4` = `0x63cbbb2b` → `0x63cbbb2a`, also tagged
  `N3VDF17SubsystemAccessorE`, 4 bytes long: `adds r0,#4 ; bx lr`.

So slot 577 is a trivial `this+4` sub-object accessor, which is why 823 wrapper methods open with
`ldr r3,[r0] ; ldr.w r3,[r3,#0x904] ; blx r3` and then work at `+0x1a00` off the result.

Both ends are RTTI-named, the slot is populated, and the target resolves — this is a strictly
stronger positive control than anything in S1, and it is now selftest **gate 8**
(`0x6374b6c4`, site `0x6374b6ce`, slot `+0x904`, `sub=0`). `vdispatch.py` selftest is **8 gates, PASS**.

### A4 — the `stream_type` enum, independently double-sourced

Wave 22 decoded the mapper's output enum from one printer (`0x639fd398`). There is a **second,
independent printer** at `0x639fda4c` (`cmp r0,#0x10 ; tbb [pc,r0]`, table at `0x639fda54`). Both
were decoded from their `tbb` tables and the PIC string stubs by
`scripts/enumtab.py` (**9 gates, PASS**), and they are **identical on values 0..15**. They are not
identical beyond that, and the difference is informative rather than a decode error: printer B's
range ends at 15 and its value **16 is the `UNKNOWN` terminator**, while printer A continues through
21 and terminates at 22. So printer B knows only the first sixteen stream types — the streaming and
proxy variants are outside its set.

| st | name | st | name |
|---:|---|---:|---|
| 0 | `MP4` | 9 | `MPEG2_IMX` |
| 1 | `AVCHD` | 10 | `DVCAM_MXF` |
| 2 | `MPEG2` | 11 | `MPEG4_SSTP` |
| 3 | `DV` | 12 | `DNXHD_MXF` |
| 4 | `XAVCS_MP4` | 13 | `PRO_RES_QT` |
| **5** | **`XAVC_MXF_L`** | **14** | **`HEVC_MP4`** |
| 6 | `MPEG2_HD422_MXF` | 15 | `MPEG2_HD_MP4` |
| 7 | `MPEG2_HD420_MXF` | 16–21 | streaming / proxy variants |
| 8 | `XAVC_MXF_I` | 22 | `UNKNOWN` (printer A); printer B terminates at 16 |

This **confirms Wave 24's labels**: `st=5` is `XAVC_MXF_L` and `st=14` is `HEVC_MP4`. It also fixes a
reading trap in the Wave 25 prose: `fileformat == 6` and `fileformat == 0xf` are **inputs** to the
mapper, in a different and wider enum; 6 and 0xf are *not* `XAVC_MXF_L` and `HEVC_MP4` in the table
above (those are 5 and 14). Writing "`fileformat == 6` (`st=5`, XAVC_MXF_L)" invites that collapse.
Keep the two enums named apart: **`fileformat`** (input, `PRM_AVSC_CMD+0x14`) and **`stream_type`**
(output, the table above).

### A5 — the message is named: `McIf::PRM_AVSC_CMD`

The object whose `+0x14` byte is the `fileformat` has a name. `0x6368b7f4` carries the signature
string at `0x63ec9dda`:

```
void sfmc_enc::sfmc_enc_codec_video::open(const McIf::PRM_AVSC_CMD&,
    const DataflowInfra_StdYc::PIN_YC_IMAGE_SIZE_INFO&,
    DataflowInfra_StdYc::PIN_YC_CAPTURE_GAMMA,
    DataflowInfra_StdYc::PIN_YC_COLORIMETRY)
```

with `0x63eb908d` = `'enc/sfmc_enc_codec_video.cpp'` and `0x63eb90c5` =
`'[CODEC V   ]unsupported stream type'` on the mapper itself. `'McIf::PRM_AVSC_CMD'` is at
`0x63ec8e83`. So **`msg` is a `McIf::PRM_AVSC_CMD`**, an AV-stream-codec command parameter block
crossing the `McIf` command interface — a named boundary, where Wave 25 recorded "no queue boundary
is established".

Two cautions, both checked:

- `McIf` is **not** the mapped `av_command_table` channel. `AVSC` appears nowhere in
  `av_command_names.json`, `av_command_strings.json`, `av_command_attrs.json` or
  `av_command_map.json`. The waves 11–12 command map does not cover this path.
- Only four `McIf::` type names exist in the image (`PRM_AVSC_CMD`, `PRM_ENC_SET_QOS_PARAM`,
  `RESULT`, `SA_USECASE`), and `0x63ec8e83`/`0x63ec8e89` have **no** PIC or literal references —
  they are RTTI/signature text, not a runtime registry to walk.

### A6 — the two consumers are one route, not two

Wave 22 treated `0x63689420` (reached from `0x6368b7f4`) as a second, non-virtual consumer of the
`fileformat` byte, and hoped it offered a call-graph route that `0x636b12e4` lacks. It does not.
From `functions.json`'s caller map:

```
0x636b12e4 (vtable 0x646a8648, 0 callers) -> 0x63c641da -> 0x63c4724c -> 0x6368b7f4 -> 0x63689420
0x636b1ca4 (vtable 0x646a8648, 0 callers) -> 0x63c6458c -> 0x63c641da -> (same tail)
```

The "other" consumer sits **below the same virtual entry**. Both entry points are methods of
`0x646a8648` and both have zero static callers, so there is one provenance question, not two, and no
call-graph route into it. This retires the Wave 22 S5 hope explicitly.

### A7 — a producer candidate on the settings side, and why it is not yet an answer

`'LiroSequencerMovieFileFormat : %d'` (`0x63f0e263`, PIC-referenced only from `0x638dbbda`) sits in
`'init_cam_SetCamParam_Common.cpp'` (`0x63f0e243`), inside function **`0x638db9bc`** (574 bytes,
single caller `0x638da4dc`). It is the app→cam movie-file-format converter:

```
0x638db9c0  subs r3, r1, #2        ; r1 = app movie file format
0x638db9c6  cmp  r3, #0xc
0x638db9c8  bhi.w 0x638dbbd0       ; -> the LiroSequencerMovieFileFormat log + assert (line 0x172)
0x638db9cc  tbh  [pc, r3, lsl #1]  ; table at 0x638db9d0, 13 arms
```

Decoded table (index = input − 2, via `enumtab.py decode 0x638db9cc --kind tbh --count 0xc --bias 2`),
writing a 4-byte record through `r5`:

| app input | arm | meaning |
|---:|---|---|
| 2, 3, 4, 7, 9, 10, 11 | `0x638dba3a`, `0x638db9ea`, `0x638dba5c`, `0x638dbb00`, `0x638dbb1c`, `0x638dbb9a`, `0x638dbbb4` | real conversion arms |
| **5, 6, 8** | `0x638dbbd0` | **the invalid/default path** — logs and asserts |
| 12, 13, 14 | `0x638dbbf6` | function epilogue; no-op |

It is tempting to read "input 6 falls to the invalid path" as the answer. **It is not, yet.** This is
the *app movie file format* enum, bounded 2..14, and it writes `[r5+0..3]` — not a byte at `+0x14`.
The `fileformat` value space observed at the consumer (`0x636b12e4` tests 1, 2, 4, 5, 6, 7, 8, 0xf,
0x11, 0x12, 0x30, and Wave 22 names 48/49 arms) runs past 0x31 and therefore **cannot be the same
enum**. Treat A7 as a lead whose precondition is explicit:

> Before the 5/6/8 rejection is evidence about `fileformat`, show that `0x638db9bc`'s output record
> feeds `PRM_AVSC_CMD+0x14`, or find the conversion between the two enums. Until then the overlap at
> the value 6 is a coincidence of numbering.

### Open after the Wave 25 audit

| Item | State |
|---|---|
| `vdispatch.py` R15 controls | **re-opened, then closed differently** — A1 withdraws gates 1/2/4 to shape gates; A3 adds a class-confirmed positive with a resolved target. 8 gates, PASS |
| POP/LDMIA multi-register reload defect | **CLOSED** — fixed; 0 rows changed, so prior counts stand (A2) |
| `stream_type` enum names | **CLOSED** — double-sourced from two independent printers (A4) |
| Identity of the `msg` type | **CLOSED** — `McIf::PRM_AVSC_CMD`; not covered by the waves 11–12 `av_command_table` (A5) |
| A second, non-virtual route to the `fileformat` byte | **CLOSED NEGATIVE** — there is none; both consumers are below `0x646a8648` (A6) |
| Writer of `PRM_AVSC_CMD+0x14`; whether `fileformat` 6 or `0xf` is populated | **OPEN, but redirected.** Not answerable statically on this image (A6, A8). A9 finds the value retained at `this+0x1f4` on an object with a static vtable, so the next step is a read-only camera read: `handoffs/codex-kickoff-wave28-fileformat-live-read.txt`. The remaining static leads (composite allocation above `0x63651ca0`, the `McIf` producer) are deprioritised |
| Relationship between the app movie-file-format enum (2..14) and `fileformat` (to 0x31) | **OPEN — new.** Settling it would make A7 decisive either way |

### Tooling added by this audit

`scripts/enumtab.py` — **9 gates, PASS**. Decodes Thumb-2 `tbb`/`tbh` jump tables and names each arm
when it is an `ldr r0,[pc,#d] ; add r0,pc ; bx lr` string stub, so an arm with no name is
distinguishable from an arm naming something. It carries the three tables this audit relied on as
named constants (`STREAM_TYPE_A`, `STREAM_TYPE_B`, `APP_MOVIE_FMT`) and an R14 negative control: a
table address shifted by `0x40` must not reproduce the enum.

One gate failed on first run and corrected a claim drafted for A4 — "the two printers agree on every
shared value", eyeballed from two printed lists, was false at value 16. The gate is the only reason
it did not ship. Recorded here because it is the same failure mode A1 describes: a result read off a
listing without a control.

### A8 — what the 6/`0xf` question is still for

Wave 20 opened this line to decide whether the dormant `High 4:2:2` / 10-bit AVC rows `[43..65]`
and the HEVC table were live A7 III paths or shared-platform entries (see the Wave 20 entry at the
`st=5`/`st=14` reachability item). **That motivation is now obsolete**, and the next agent should not
re-derive it: `docs/06-real-10bit.md` settled 10-bit independently and on camera on 2026-12-01.
Tests 19–24 were built and run; the verdict is that the A7 III's YC/producer buffers are 8-bit
(`FUN_63d42b14` sizes the uncompressed case at exactly `w*h*2`), the encoder input depth field
(`McAvcYcData + 0x36`) is never written, and the 10-bit levers that exist are disconnected from the
encoder by the 8-bit buffer. 10-bit is architectural, not a flag.

Note also that `docs/04-status-next.md` (2026-11-27) still lists "one cheap test would make it
definitive" for 10-bit. That line predates `docs/06` and tests 19–24 and is stale; doc 06 is the
authority.

So the `fileformat` 6/`0xf` question no longer decides anything about bit depth. What remains of it:

| value | maps to | what reachability would actually mean |
|---:|---|---|
| 6 | `st=5` `XAVC_MXF_L` | an **MXF container** with XAVC Long — a container/wrapper path, not a depth change |
| `0xf` | `st=14` `HEVC_MP4` | **HEVC encoding** on this body — gated by the separate codec blob `vcd_firmware.bin`, which is outside `av-cam.bin` and has not been examined |

Both are worth knowing, neither is worth another five waves of pointer slicing. Whoever picks this
up should decide the value on those terms first. If it is still wanted, the two routes are:

1. **Static, bounded:** the composite allocation above `0x63651ca0` (already on the open list), or
   the `McIf` command producer now that the type is named (A5).
2. **Empirical, decisive:** the `dump` step already reports "the live encoder pin parameter table",
   and the kit has read live encoder state before (`m3og.c` notes AVC row `0x63e341e4` "seen live").
   Extending `dump` to also print the live `PRM_AVSC_CMD` bytes during a movie record would read the
   `fileformat` value directly instead of inferring it. That is a read-only change to a read-only
   step, and it answers the question positively rather than by non-exclusion — which no amount of
   static work on this image can do, because the message is built in RAM at mode-init.

### A9 — the `fileformat` byte is retained at `this+0x1f4`, which makes a live read possible

The reason five waves could not reach the writer is that `fileformat` is an argument, and an argument
is transient. But `0x636b12e4` does not only read it — it **keeps a copy**:

```
0x636b12e4  push.w {r4,r5,r6,r7,r8,sb,sl,fp,lr}
0x636b12ea  mov    r5, r0        ; r5 = this  (the sfmc_enc_timing object, vptr 0x646a8648)
0x636b12ec  mov    sb, r1        ; sb = arg2  (the McIf::PRM_AVSC_CMD message)
...
0x636b166c  ldrb.w r0, [sb,#0x14]   ; the fileformat byte
0x636b1670  str.w  r0, [r5,#0x1f4]  ; retained, zero-extended, as a WORD in the object
```

So the live value survives the call at a **fixed offset in an object whose vtable address
(`0x646a8648`) is static**. The thirteen stores through `r5` in this region give a usable signature
for confirming a real instance rather than a stale heap match:

| offset | store | note |
|---|---|---|
| `+0x1f4` | `str.w` (word) | **the `fileformat` value**, zero-extended from a byte |
| `+0x1f8`, `+0x200` | `strb.w` | both get `0x50` or `0x20` from the same branch on `0x63c4659e` |
| `+0x1f9`, `+0x1fa`, `+0x1fb` | `strb.w` | set on two alternative paths |
| `+0x39c`, `+0x3a0`, `+0x3a4` | `str.w` / `strb.w` | from `[r4+0x48]` / `[r4+0x34]` |

This converts the open question from "find the writer statically" (blocked — the message is built in
RAM at mode-init) into "locate a live instance and read one field", which is a **read-only** camera
operation. See the follow-up kickoff `handoffs/codex-kickoff-wave28-fileformat-live-read.txt`.

**Not yet verified, and the kickoff says so:** whether `0x636b166c` is on an unconditional path
through `0x636b12e4`. If it sits behind a branch, an instance may exist with `+0x1f4` never written,
and a zero there would then be ambiguous rather than meaningful. Establish that before reading a
zero as an answer — this is R15 applied to a camera read instead of a scanner.

---

## Wave 28 — Live `fileformat` read on camera (2026-12-04)

Executed `handoffs/codex-kickoff-wave28-fileformat-live-read.txt` using the pinned 4.04 `av-cam.bin`
(verified SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, `18,449,784`
bytes) and read-only `dump` sessions on the camera.

### Step 0 — `0x636b166c` is unconditional inside `0x636b12e4` (verified in `av-cam.bin`)

Disassembly of `0x636b12e4..0x636b177a` (`1,174` bytes) confirms that the only return is at
`0x636b1776 pop.w {r4, r5, r6, r7, r8, sb, sl, fp, pc}`. Every branch in `0x636b12e4..0x636b1600`
targets `<= 0x636b160a`, and `0x636b160a..0x636b1670` is straight-line code with no branches before:

```
0x636b166c  ldrb.w r0, [sb, #0x14]   ; McIf::PRM_AVSC_CMD+0x14 (fileformat)
0x636b1670  str.w  r0, [r5, #0x1f4]  ; retained unconditionally at this+0x1f4
```

An instance passing the `0x636b12e4` signature (`+0x1f8 == +0x200` in `{0x20, 0x50}`) therefore
always holds a written `fileformat` value at `+0x1f4`.

### Kit changes (read-only `dump` + Linux/USB stability)

- **`windows/tools/camera_tests/K2_open_gate/helper/m3og.c` & `libJit_m3og_dump.so`:**
  Added `dump_sfmc_enc_timing()`, which checks `0x641ae8a4` slots `4..6` (`+0x10..+0x18`, all
  `0xffffffff` once in USB mode) and scans cached DMM/LIRO pools in `64 KiB` chunks for vptr
  `0x646a8648` (`0x11000000..0x12000000` first, falling back to `0x09915000..0x14000000`,
  `0x04046000..0x048c6000`, `0x02e68000..0x035c6000` only if `sig_pass == 0`; `:uc` framebuffer
  regions excluded). Each hit is validated by `inspect_timing_hit()` (`sig`: `vptr == 0x646a8648` and
  `+0x1f8/+0x200` both `0x20` or `0x50`; `xcheck`: `+0x1f8` matches `ff in 6..8 ? 0x50 : 0x20`,
  `+0x39c/+0x3a0` match `[+0x2b8+0x48]` / `[+0x2b8+0x34]`). Rebuilt `libJit_m3og_dump.so`
  (`37,424` bytes, SHA-256 `6c4dd52f44998bf9a38e03eaeb1b5d5d717cd520cc302fb4f4e7678c1f2b70d7`) and
  pinned in `m3og.py`.
- **`windows/tools/camera_tests/K2_open_gate/m3og.py`:** Added `decode_fileformat()`,
  `parse_sfmc_enc_timing()`, summary printing in `say_result()`, and a `selftest()` check decoding
  `0x05 -> XAVCS_MP4`, `0x06 -> XAVC_MXF_L`, `0x0f -> HEVC_MP4` while rejecting `sig FAIL`.
- **`windows/tools/camera_tests/CT1_usb_first_contact/` & `linux/`:** Added Linux USB takeover
  (`take_over_from_linux()` + `/proc/mounts` unmount mirroring macOS `take_over_from_macos()`),
  `linux/run.sh` + `linux/open_gate_dump.sh` mirroring `macos/`, `read_cap = 0x1000` on Linux, and a
  `15,000 ms` timeout + `GenericUsbException` retry counter (`<= 4` stalls) in
  `read_service_answer()` so transient bulk-IN stalls no longer drop the session mid-read.

### Camera results (4K 24p 100M & 1080p 24p 50M)

Decoded via `scripts/enumtab.py decode 0x639fd39c --kind tbb --count 0x16` (`9/9` selftest gates PASS)
and `0x63689420` (`fileformat 0x05 -> stream_type 4 = XAVCS_MP4`):

| Mode | Dump directory | Scan range & counts | Validated instance (`phys` / `comp_phys`) | `+0x1f4` (`fileformat`) | Decoded `stream_type` | `+0x2b8` / signature |
|---|---|---|---|---|---|---|
| **4K 24p 100M** | `windows/camera_private/M3K2_20261204T160423Z_dump` | `memrsv_dmm_11` (`0x11000000..0x12000000`): `3` hits, **`1` sig PASS**, **`2` sig FAIL**, `0` errs | `0x11769ce8` (`0x11769638`) | **`0x05`** | `4` = **`XAVCS_MP4`** | `3840x2160 @ 24fps`, `codec 0x00`, `+0x1f8/+0x200 = 0x20/0x20`, `+0x39c/+0x3a0/+0x3a4 = 0/0/1`, **`sig PASS xcheck PASS`** |
| **1080p 24p 50M** | `windows/camera_private/M3K2_20261204T154108Z_dump` | `memrsv_dmm` (`0x09915000..0x14000000`): `3` hits, **`1` sig PASS**, **`2` sig FAIL**, `0` errs | `0x11769ce8` (`0x11769638`) | **`0x05`** | `4` = **`XAVCS_MP4`** | `1920x1080 @ 24fps`, `codec 0x00`, `+0x1f8/+0x200 = 0x20/0x20`, `+0x39c/+0x3a0/+0x3a4 = 0/0/1`, **`sig PASS xcheck PASS`** |

The two failing hits in both runs (`0x11969ce8` and `0x11b69ce8`, at `+2 MiB` / `+4 MiB` composite
slot offsets) held unconfigured poison (`0xaaaaaaaa` / `0xaaeeaaaa`) and zeroed signature/dimension
bytes (`sig FAIL xcheck FAIL`), confirming the R14 negative signature gate discriminates live/configured
instances from unconfigured slots on camera RAM.

### Open after Wave 28

| Item | State |
|---|---|
| Writer of `PRM_AVSC_CMD+0x14`; live `fileformat` on A7 III 4K & 1080p movie paths | **CLOSED EMPIRICALLY (Wave 28)** — both `4K 24p 100M` and `1080p 24p 50M` populate `fileformat = 0x05` (`XAVCS_MP4`), not `0x06` (`XAVC_MXF_L`) or `0x0f` (`HEVC_MP4`). Non-XAVC modes (AVCHD/MP4/proxy) were not tested |
| Relationship between the app movie-file-format enum (2..14) and `fileformat` (to 0x31) | **DEPRIORITISED / CLOSED AS MOTIVATED** — 10-bit was independently closed on camera (`docs/06-real-10bit.md`), and live standard movie modes are confirmed at `0x05` |
| BIONZ X mod targets (`slog3_ext`, `HD 50->100M`, `movie_nr`, `rcraw`) | **`slog3_ext` MAPPED (Wave 26a); `HD 50->100M` MAPPED (STATIC, Wave 26b); `movie_nr` MAPPED (STATIC, Wave 26c; no verified DATA-only tune); `rcraw` MAPPED STATIC (Wave 26d; no verified DATA-only RAW-mode enable)** — see `docs/11-bionzx-targets-map.md` |
| Structural/audit debt (Q3 Wave-16 re-derivation, empty Wave-3 batches, ORIL/ARM32 + MMIO pages) | **OPEN** — see `handoffs/codex-kickoff-wave27-shards-and-q3.txt` |

---

## Wave 26a — `slog3_ext` / S-Log3 Highlight Clip Static Mapping (`av-cam.bin`, 2026-12-04)

Static read-only analysis using `picmap.json`, `litmap.json`, `functions.json`, Capstone disassembly,
and Ghidra 12.2 headless decompilation (`DecompSelected.java`) verified against A7 III FW 4.04
`av-cam.bin` (`18,449,784` B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`,
`VA = file_offset + 0x635C6000`). All 5 baseline selftests (`picxref.py`, `gotxref.py`, `litmap.py`,
`recscan.py`, `vdispatch.py`) passed before and after this wave, plus positive controls confirming
`0x63e34054` (`config_start_param_avc`, `5` PIC hits in `0x639f1e78`) and `0x63e33e74`
(`config_start_param_hevc`, `5` PIC hits in `0x639f1e78`).

- **Master EC Gamma Table & S-Log3 Record:**
  - `GOT + 0x6e24` (`0x6475a6d8`, file offset `0x11946d8`, loaded by all 4 `0x6e24` literal sites
    `0x63bad536`, `0x63bad94e`, `0x63bae288`, `0x63bae964`) points to **`0x647293a0`** (`.data`,
    file offset `0x11633a0`, `36 × 2` pointers indexed `[gamma_no * 2 + subindex]`).
  - `0x63f8a8d0` (`GOT + 0x452c`) maps `PP_GammaType` index `12` (`0x0c`) to `gamma_no = 0x1f`, whose
    `.data` pointer slot at **`0x6472949c`** (`[0x1f * 2 + 1]`, file offset `0x116349c`) resolves to
    **`0x63e7d90c..0x63e7d9e5`** (`.rodata`, file offset `0x8b790c..0x8b79e5`, `0xda` = `218` B =
    `109 × uint16`).
  - Entries `[0..95]` (`+0x00..+0xbf`) hold Q6 (`10-bit × 64`) Y-values across 9 log2 X-segments
    (`+0xc0..+0xd1`: `(3, 3, 4, 4, 3, 3, 3, 4, 3)` on starts `0x63e7be80` / widths `0x63e7bc2a`),
    followed by metadata `+0xd2..+0xd9`: `(7, 0x1f, 0, 1)`.
  - **`803` Clip Mechanism:** Entries `[87..95]` (`0x63e7d9ba..0x63e7d9cb`, file offset
    `0x8b79ba..0x8b79cb`, covering `X = 3968..7680`) all hold **`0xc8c0`** (`51392 = 803 * 64`).
    Global scans confirm zero copies of `0x63e7d90c`, zero other `5+`-word `0xc8c0` plateaus, and
    zero literal loads of `0x323` (`803`) or `0xc8c0` in `av-cam.bin`.
- **Consumer Pipeline & Persistence Verdict (DATA-ONLY):**
  - `0x63bae268` (curve builder) + `0x63bad560` (validator, early-returns `0` for `gamma == 0x1f`
    before `< 0x3ff` checks) + `0x63bae10c` (interpolator) + `0x63dbeaae`/`0x63dbea82` (1025-entry
    `bgamma` tables `0x647294c0` / `0x64729364`) clamp only at 10-bit max `0x3ff` (`1023`), while
    `0x63bae984` (`<- 0x63bcce84`) -> `0x63bae934` packs full Q6 values (`uVar5 << 2` up to 18-bit
    `0x3fffc`) into ISP registers `0x7807`/`0x7808`/`0x780a` (`0x63d25ab4`/`0x63d25b20`).
  - **Persistence Verdict:** **`slog3_ext` is a safe, DATA-only persistent RAM-kit target** (either
    `.rodata` LUT edit at `0x63e7d98e..0x63e7d9cb` / `0x63e7d9ba..0x63e7d9cb`, or `.data` pointer
    redirect at `0x6472949c`), requiring zero `.text` code patches. Full mapping in
    [`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md).

## Wave 26b — `movie_bitrate` / HD 50→100M Static Mapping (`av-cam.bin`, 2026-12-04)

Read-only analysis used the prebuilt `bionzx_presearch.py --target hd_bitrate` dump, the suggested
Ghidra 12.2 decompilation set, `picxref.py base 0x645ff774`, and the existing FW 4.04 section map
(`VA = file_offset + 0x635C6000`). The startup and final `bionzx_presearch.py selftest` both passed.

- **`st=4` row map (`config_start_param_avc`, stride `0x64`, base `0x63e34054`, file offset
  `0x7e054`):**
  - HD nominal-60M rows 8/9 are at `0x63e34374` (`0x7e374`) and `0x63e343d8` (`0x7e3d8`), target
    `0x000d9700` (57.0 Mbps), peak `0x3937` (120 Mbps), CPB `249999`.
  - HD 50M rows 10–14 and 22–23 are at `0x63e3443c`/`0x7e43c`, `0x63e344a0`/`0x7e4a0`,
    `0x63e34504`/`0x7e504`, `0x63e34568`/`0x7e568`, `0x63e345cc`/`0x7e5cc`,
    `0x63e348ec`/`0x7e8ec`, and `0x63e34950`/`0x7e950`. Each has target `0x000bebc1` (50 Mbps),
    peak `0x3937` (120 Mbps), CPB `249999`.
  - The three `st=4` 4K nominal-100M comparison rows are 0 (`0x63e34054`, `0x7e054`), 1
    (`0x63e340b8`, `0x7e0b8`), and 4 (`0x63e341e4`, `0x7e1e4`): target `0x172068` (97 Mbps),
    peak `0x2fae` (100 Mbps), CPB `203124`. HD rows 6–7 are a separate 97/100M high-frame-rate
    class.
- **Field flow and limits:** `0x639f1e78` selects an AVC row by format/dimensions/timing keys.
  `0x639f12bc` packs row target (`+0x38`), peak/max (`+0x40`), and CPB (`+0x48`) with their scale
  bytes into Imola start-packet fields `+0xac/+0xb0/+0xb4`; the 50M row's existing 120M peak leaves
  static headroom for a 100M target. The `create_ch` table (`0x63e389d8`, 168 × `0x28`) is selected
  separately by `0x639f45c4` and supplies channel geometry/settings, not target/peak/CPB fields.
  QoS conversion (`0x639f3344`, runtime update `0x63d5c6d8`) clips a requested target to an explicit
  runtime maximum (`+0xa4` / encoder-state `+0xe944`) when lower. No hard-coded 50/60M ceiling was
  found, but this pass did not trace that dynamic maximum's initializer back to the ROM row.
- **Menu/state trace:** `SET_MOVIE_FORMAT` (`0x63be4c70`) validates and stores size, frame-rate,
  aspect, proxy, and raw-format state at `0x645ff774+0x20..+0x44`; `CheckSetMovieFormat`
  (`0x63be6120`) compares the core format fields. Its request contains no bitrate. The `+0x110`
  `hsrec_time` field has 2 writes (`0x63be4046`, `0x63bea5c6`) and one checker read
  (`0x63be61ce`), unrelated to bitrate selection.
- **Persistence verdict:** `0x63e34054` is `.rodata`, inside the RAM-kit persistent data range; a
  row-value change persists. No fixed `.text` gate requiring a code patch was found in the mapper,
  start-packet builder, or menu path. The static verdict is **DATA-only**, conditional on the
  separate runtime QoS maximum allowing the higher target. No firmware or mod artifact was built.
  Detailed row table and field map: [`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md) §2.

## Wave 26c — `movie_nr` Static Mapping (`av-cam.bin`, 2026-12-04)

Read-only analysis ran the required `bionzx_presearch.py` selftest and `--target movie_nr`, the
precomputed Ghidra decompilation set, `picxref.py base 0x645ff774`, PIC/GOT tracing, and raw table
pointer inspection. The final `bionzx_presearch.py selftest` passed. No firmware bytes or mod
artifact were changed or built.

- **Command state:** `SET_NR_LEVEL` (`0x63be4530`, file offset `0x61e530`) copies its byte argument
  into request word `0x645ff774+0x87c = 0x645ffff0` (file offset `0x1039ff0`). `CheckSetNRLevel`
  (`0x63be6870`, `0x620870`) reads it; the handler reads it back at `0x63be4552`, and bulk state
  initialization writes it at `0x63beacf0`. At `+0x87c`, `picxref` found exactly two reads and two
  writes. There is no read from this field in the mapped `CAMNRMOV` calculation/consumer path.
- **Still/movie path distinction:** still `CalcNrBase` (`0x6399f8e8` / `0x3d98e8`) and
  `CalcNrLfnr` (`0x639a10ac` / `0x3db0ac`) read runtime BSS roots `0x6433f8e0` / `0xd798e0` and
  `0x64341bf8` / `0xd7bbf8`. Movie `CAMNRMOV::job_YC_CalcParam` (`0x639a7b08` / `0x3e1b08`)
  assembles separate API/sensitivity context and calls `NR::CalcGnr` (`0x639a6428` / `0x3e0428`)
  and `NR::CalcCnr` (`0x639a7204` / `0x3e1204`); `CAMNRMOV::job_YC_SetParam` is `0x639a7cf4` /
  `0x3e1cf4`. Table sampling uses a 32-bit API-indexed pointer vector and ISO/sensitivity-key
  interpolation (`0x63d46ad0`, `0x6396ca80`, `0x6396c9e0`). Exact GNR/CNR GOT slots and vector VAs
  with file offsets are recorded in [`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md) §3.
- **Persistence verdict:** the GNR/CNR vector heads are `.data` and persist, but the inspected
  vector entries point into the zero-filled `.bss` working region (`0x64046115..0x64696c80`), not
  file-resident NR strength values. No known low/off alternate pointer target was found. The movie
  off behavior zeros output under a code branch at `0x639a7c20` / `0x3e1c20`, `beq` at `0x639a7c22`
  / `0x3e1c22`; forcing that path is `.text` and reverts under RAM-kit `test18`. A persistent
  DATA-only lowering is therefore **not established**. Binary labels `Gnr` and `Cnr` are retained;
  this pass did not verify `YNR` or `3DNR` as aliases.

## Wave 26d — `rcraw` / RAW Compression and Bit-Depth Static Mapping (`av-cam.bin`, 2026-12-04)

Read-only analysis used the required `bionzx_presearch.py selftest` and `--target rcraw`, the
printed Ghidra 12.2 decompilation set, `picxref.py base 0x645ff774`, focused decompilation of the
RCRAW/AIF and `ENC4` callees, and direct reads of the referenced `.rodata` tables. The startup
selftest passed; the final requested selftest passed after these notes were updated. No firmware
patch, `.so`/`.bin` build, camera write, or generated binary/map was made.

- **Still-format request state:** `SET_STILL_FORMAT` (`0x63be4400`) stores request bytes `+8..+11`
  to state offsets `+0x5c`, `+0x68`, `+0x6c`, and `+0x74`. `CheckSetStillFormat` (`0x63be7038`)
  labels these `stl_size_type`, `stl_aspect`, `stl_jpg_quality`, and `stl_raw_format`, respectively.
  `picxref.py base 0x645ff774` reported 674 base formations / 2,032 accesses; `+0x74` has one read
  (the checker) and two writes (the handler and bulk initializer `0x63bea53c`). No mapped
  imager/RCRAW/encoder consumer reads this field, so its numeric values cannot be assigned to
  compressed/uncompressed/lossless modes from this request path.
- **RCRAW parameter tables:** `0x6378ce38` validates the runtime spatial selector against `0..2`
  (other values are logged and coerced to `0`) and calls `0x6378bee8`, which selects one of three
  packed 32-bit spatial pairs from `.rodata` `0x63e4c39c`
  (file offset `0x88639c`): `0x00f00160` (`352×240`), `0x00d00180` (`384×208`), and `0x10000020`
  (`32×4096`, as little-endian halfwords). `0x6378c63c` accepts rate arguments `2` and `4`; other
  inputs log an invalid-rate error and take the shift-by-two fallback.
- **RCRAW geometry selection:** `0x6378c240` indexes `.rodata` `0x63e4c378` (file offset
  `0x886378`) as four groups of three dimension pairs, selected by `param4*3 + param3`:
  `(160×106, 160×90, 320×240)`, `(320×212, 320×180, 640×480)`, `(640×424, 640×360, 320×240)`,
  and `(352×240, 384×208, 32×4096)`. It compares requested geometry against the selected pair.
  These tables parameterize spatial/geometry calculations; they do not contain named RAW
  compression-format rows.
- **AIF hardware path:** `0x6378ceb0` conditionally prepares channel 0 and/or 1 using its runtime
  channel mask. `0x6379ba08` and `0x6379ba8c` select AIF register banks through `.rodata` pointer
  arrays `0x63e14d90` (`0xf3020e40`, `0xf3020f40`) and `0x63e14d78` (`0xf3020e00`, `0xf3020f00`).
  The RCRAW/SDEV conflict checker is `0x6378cb94`. Selector slots at `0x641fd3d0` and
  `0x641fd3d4`, plus generated working blocks, are in `.bss` and populated at runtime.
- **ENC4 and bit-count behavior:** `0x6377a428` and `0x6377d1f8` enforce the firmware diagnostic
  “encType must be ENC4 when RAW is precompressed in the imager.” `SetRawBitNum` (`0x636de750`)
  maps selector `0 -> 4`, `1 -> 8`, `2 -> 16` and rejects other inputs with return `0x10`; this
  establishes a bit-count field mapping, not sensor precision or 14-bit continuous RAW. The mapped
  strings/code provide no named `lossless` or compressed/uncompressed RAW selector.
- **DATA-vs-CODE persistence verdict:** the `.rodata` RCRAW geometry/spatial tables and AIF MMIO
  base arrays lie in the RAM kit's persistent data range, so their parameter changes can persist.
  The `stl_raw_format` state, AIF selectors, and RCRAW working blocks are `.bss`; rate handling,
  `SetRawBitNum`, RCRAW parameter construction, and the `ENC4` constraint are `.text` and revert
  under `test18`. No DATA-only RAW-mode enable or alternate depth/compression pointer was found.
  **A7 III feasibility:** the RCRAW implementation exists in `av-cam.bin`, but the persistent tables
  expose geometry/spatial parameters and fixed AIF channel bases, not a mode enable. The
  experimental A6400 enable word and AIF/DMA setup do not establish A7 III portability; a DATA-only
  port for compressed, uncompressed, lossless, or 14-bit continuous RAW is **not established**.

## Wave 29 — S-Log3 Downstream Y=226 Ceiling and Upstream Diff (2026-12-04)

Read-only review of the user-supplied A7 III `C0180`/`C0181`/`C0182` histogram results, the
specified EC/YC Ghidra decompilation set, A7 III `litmap.json`/GOT resolution, and the local
`ivica00/bionz-x-research` clone at commit `e1c78c3`. The camera results were accepted as ground
truth and were not repeated. No camera, firmware, `.so`, or built mod was written.

- **Observed output:** stock `[87..95]=803` peaks at `Y=224`; the A7 III curve extension
  `[65..95]=672..887` peaks at `Y=226` at both ISO 800 and ISO 2000, with only sparse `Y=227`.
  Chroma changes across the two extended clips while the luma ceiling stays fixed, supporting a
  downstream YC/luma cap or shoulder after RGB-derived luma, rather than sensor-channel clipping.
- **Upstream `slog3_ext`:** A6400 record 31 at `0x63E3C9D8` changes only knots `[88..95]` to
  10-bit codes `816,828,839,849,858,867,874,882` (stored as each code × 64 Q6). It changes no YC setup, knee, B8 matrix, Y clip, or
  encoder setting. Its README's `201→221` is based on assumed `round(v/4)`; no measured MP4 Y
  maximum is reported. Upstream's S-Log3 extension ends at 882, not 887/940/1023.
- **Upstream `Arrivederci` / `arri_isp`:** tested A6400 Arrivederci swaps record 31 to a separate
  ARRI curve ending at `0xF780` (990 × 64 in Q6) and changes backup-backed B8 to a fitted Q10 color
  matrix. Optional Sabin filter-file mounts exist in the generated build; the conditional
  RefAdr0/`CC_TUNING=0xffff` bypass is absent from its checked-in A6400 data header. The Movie
  YCbCr 3D-LUT layer is not included, and offline `arri_isp` staging does not establish a live
  Movie consumer. The upstream repo reports no measured MP4 Y ceiling for either look.
- **A7 III YC setup:** `0x63BC8158` / `0x63BC85D0` sets offset 8 and computed gain byte 136 for
  PP-on gamma `0x1F`; it uses unity factor `0x400` and derives correction from `0x3FC00/0xEF`
  (1092). `GOT+0xA25C` at `0x6475DB10` resolves to BSS EC object `0x64184340`. The gain/offset
  path explains why code 803 does not simply become `803/4=201` (nominal about 221–222). The same
  nominal arithmetic would put code 887 around 244–245, but the supplied clip stops at 226; the
  remaining stock difference to measured 224 was not isolated.
- **A7 III knee and YC handoff:** `0x63E45868[0x1F]` is zero (`0x63E458E4`, file offset
  `0x87F8E4`); with PP Knee Mode Auto, `0x63BC8910` selects Knee Point 80 and Knee Slope 64 and
  writes them to BSS EC object `0x64184340+0x163C..0x163D`. `0x63BC7FD4`, `0x63B62FC4`, and
  `0x63BC5298` build/pass YC parameters. The primary and secondary EC curves in `0x63BAE984`
  carry curve descriptors at `0x7807/0x7808/0x780A`; no literal Y=226 clip was found there.
- **Exact clamp status:** evidence localizes the ceiling to the downstream post-RGB YC/luma
  output path. Auto `EC_YCYKnee` (80/64) is the strongest mapped candidate, but static code does
  not prove it imposes the hard 226 ceiling. No exact Y-clip register/table or `0xE2` clamp field
  was identified. The specific hardware/software clamp remains unresolved; standard 8-bit range
  endpoints alone do not explain a maximum of 226.
- **Persistence verdict:** editing the EC curve in `.rodata` or its `.data` pointer persists under
  `test18`, but does not establish output above 226. Values up to 1023 can pass the mapped curve
  builder, yet no evidence says 940/1023 bypasses the downstream ceiling. The knee selector table
  at `0x63E45868` is persistent `.rodata`, but no bypass value is known. `EC_YCSetUp` changes
  require `.text` (restored by `test18`); its `[EC+0x5A6..0x5A9]` fields and knee outputs are BSS
  values rebuilt during setup. A6400's B8 table is backup-backed runtime data; its example VA
  `0x6444B1D4` is inside A7 III `.bss` and does not establish an A7 III file-backed matrix target.
  No A7 III `.rodata`/`.data` YC clip or white-clip table was mapped. Therefore no DATA-only fix
  for recorded luma above 226 is verified, though the exact clip control is still unknown.
- **Full map and Q1–Q3 candidate table:** [`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md)
  §1, “Follow-up: Y = 226 Ceiling & Upstream Diff (Wave 29)”.

## Wave 30 — DEV / DevYcSetter and Downstream Y=226 Trace (2026-12-04)

Read-only analysis of A7 III FW 4.04 `av-cam.bin`, accepting the supplied `C0183.MP4` histogram
as ground truth. The PP8 menu Knee was Manual, Point=max, Slope=+5; the clip retained the same
`Y=226` wall (13.095%, 35,842,561 pixels) and only 0.046% at 227 (about a 286-fold drop). No camera test,
firmware change, `.so` change, or push was performed.

- **DEV/PQD0 map (constructor audit correction in Wave 31b):** RTTI
  `0x646EDF1C` (file `0x1127F1C`; DATA/persistent) and vtable address point `0x646BA068`
  (file `0x10F4068`; DATA/persistent) identify DevYcSetter; RTTI `0x646EDF28`
  (file `0x1127F28`; DATA/persistent) and address point `0x646BA078` (file `0x10F4078`;
  DATA/persistent) identify DevYcpSetter. Their vtables each contain only the complete and
  deleting destructor slots; `0x6378197C` / `0x6378199C` (files `0x1BB97C` / `0x1BB99C`;
  CODE/restored) are complete destructors, not constructor wrappers. The actual constructors
  are `0x637820C0` / `0x637820E0` (files `0x1BC0C0` / `0x1BC0E0`; CODE/restored); they
  initialize the descriptor-handle objects and do not directly write MMIO. The table at
  `0x63E4656C` (file `0x88056C`; `.rodata`, DATA/persistent) has sequential 8-byte descriptor
  rows. The separate A7 III row order, donor-only class grouping, and runtime-payload limits
  are detailed below; direct table-row xrefs and a PP8-specific path into a DEV writer remain
  unproven.
- **Row-layout correction (2026-12-04, post-review):** each row is
  `{ u16 descriptor_id, u16 width_bytes, u32 device_addr }`, not `{ addr, id, width }`. The block
  is delimited by an all-zero 8-byte row at `0x880564` and `0x88096C`; the wrong field order makes
  it appear to start and end with a half-zero row. Corrected values: `DevYcSetter` IDs
  `0x0FD9..0x0FEF` at `0x63E4656C..0x63E46623` (file `0x88056C..0x880623`), `DevYcpSetter` IDs
  `0x0FF0..0x0FF3` at `0x63E46624..0x63E46643` (file `0x880624..0x880643`). The first revision's
  `0xFDA..0xFF0` / `0xFF1..0xFF4` IDs and its row boundaries were each shifted by one row / 4
  bytes; the register address lists were unaffected. The block is **128 contiguous rows**
  (`0xF3015A00..0xF3015BA4`, IDs `0x0FD9..0x1058`, ending `0x63E4696B`) with **no separator at row
  23 or 27**, so the class split is a donor-count match, not a structural boundary. Widths are new
  data: 11 of the 23 `DevYcSetter` rows are 1-byte and 12 are 2-byte (`A0C, A10, A18, A1A, A1C,
  A1E, A2C, A2E, A30, A32, A34, A38`). The A6400 donor audit reports `DevYcSetter` values up to
  9-bit (`0x1FF`); if that range applies to A7 III, any >8-bit Y clip threshold would sit in
  one of those 12 registers. This donor-informed hypothesis gives the narrowest probe set from
  the measured table. Verified independently against `av-cam.bin`;
  conclusions of Wave 30 are unchanged.
- **Movie/EC/YC path:** Movie branches `0x63BB5B08` and `0x63BB7098` call `0x63BC7FD4`,
  `0x63B62FC4`, and `0x63BC5298` to construct and hand off EC/YC parameters. The `[r4+0x0E..0x18]`
  fields are defaults/PP overrides. Accessors `0x63B7D668`, `0x63B86684`, `0x63B877A4`, and
  `0x63B8775C` serialize EC offset/gain/knee bytes into output buffers; their direct bodies do not
  write DEV MMIO or ISP descriptors. The PP-on gamma `0x1F` path still produces offset 8/gain 136.
- **ISP descriptors:** `0x63D25AB4` and `0x63D25B20` update descriptor payload records. The EC
  curve writer `0x63BAE984` programs `0x7807`, `0x7808`, and `0x780A`; other callers use groups
  `0x78A0..0x78DF`, `0x78B0..0x78BF`, `0x78EB..0x78EF`, `0x78F7..0x7920`, and `0x794A/0x794B`.
  `0x63BCD014` calculates one downstream block with fixed-point limits such as `0..0x7800`,
  `0..0x400`, and `0x3CF..0x800`. No tag payload was identified as an 8-bit Y clip or 226/235
  threshold; unresolved tag consumers remain plausible downstream processing stages.
- **Downstream status:** the checked `3DLUT` and anti-clipping anchors yielded no mapped 226
  threshold. `0x639F12BC` builds an Imola encoder-start packet and `0x639E09B0` handles that start
  command; they do not show a per-pixel luma clamp. The A6400 APL0/DCE/DCD donor mapping is not
  proof of A7 III luma-range behavior. Static evidence does not locate the wall in DEV, APL0,
  3DLUT, or IMOLA, and the responsible software or silicon block remains unresolved.
- **Persistence and next target:** the DEV address map at `0x63E46570` is `.rodata` and persists
  under `test18`, but changing an address-to-ID map is not a supported clip edit. The knee gate at
  `0x63E458E4` and S-Log3 record at `0x63E7D90C` also persist; changing either has no demonstrated
  route above the measured wall. Higher curve values can still pass the builder through code 1023,
  but values above 887 are not a verified bypass. Next static falsification target: resolve the
  consumer/payload semantics of `F3015A00..F3015A4A` and ISP descriptor tags `0x78EB..0x7920` and
  check whether any PP8 value encodes a Y limit near 226. No exact clip address or justified patch
  target was found. See [`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md)
  §1, “Follow-up: DEV / DevYcSetter & Downstream Clamp Trace (Wave 30)”.

## Wave 31 — DevYcSetter Table Consumer, Y=226 Falsification, and ISP Tags (2026-12-04)

Read-only analysis of the A7 III FW 4.04 `av-cam.bin` (18,449,784 bytes; SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). No camera test,
firmware or `.so` patch, or push was performed. The mandatory startup and final
`bionzx_presearch.py selftest` passed. Detailed search tables are in
[`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md), §1, Wave 31.

### Wave 31b audit corrections

The independent audit confirmed the qualitative Track C findings below and the DEV row layout,
but corrected one Track A attribution and the Track B scan coverage and counts. Full word dumps,
per-address offsets, count tables, curve ranges, and triage evidence are in
[docs/11-bionzx-targets-map.md](../../docs/11-bionzx-targets-map.md), section 1, Wave 31.

- **Callback/vtable correction:** `0x63ACD120` (file `0x507120`; CODE/restored) tests whether
  r0 is nonzero and tail-calls `0x635E3778` (file `0x1D778`; CODE/restored). That helper uses
  global allocator state loaded through GOT slot `0x6475A218` (file `0x1194218`; DATA/persistent)
  and calls the global allocator object's vtable slot +0x1B0; it does not dispatch through the
  argument's vptr. `0x646BA068` (file `0x10F4068`; DATA/persistent) + `0x1B0` lands at
  `0x646BA218` (file `0x10F4218`; DATA/persistent), the third slot in unrelated FunctionCam
  vtable `0x646BA210` (file `0x10F4210`; DATA/persistent), RTTI `0x646EE468`
  (file `0x1128468`; DATA/persistent). Its Thumb target `0x63CE0540` (file `0x71A540`;
  CODE/restored) returns zero.
- **Setter structure:** DevYcSetter and DevYcpSetter address points are `0x646BA068` /
  `0x646BA078` (files `0x10F4068` / `0x10F4078`; DATA/persistent); each has only two
  little-endian `u32` function-pointer slots: complete destructors `0x6378197C` /
  `0x6378199C` (files `0x1BB97C` / `0x1BB99C`; CODE/restored), then deleting destructors
  `0x63CDDBC0` / `0x63CDDBD2` (files `0x717BC0` / `0x717BD2`; CODE/restored). The former
  Wave 30/31 labels of the complete destructors as constructor wrappers were wrong. Real
  constructors are `0x637820C0` / `0x637820E0` (files `0x1BC0C0` / `0x1BC0E0`; CODE/restored);
  both call base constructor `0x63781BDC` (file `0x1BBBDC`; CODE/restored), which installs the
  two-slot base vtable at `0x646B9A68` (file `0x10F3A68`; DATA/persistent) and initializes
  `{vptr, +4=0, +8=0}`. Caller `0x63CDDD56` (file `0x717D56`; CODE/restored) initializes
  12-byte descriptor handles. GOT slot loads and full class/RTTI word layouts are recorded in
  docs/11.
- **Corrected table xrefs:** the rerun passed getters=getters to picxref.analyse over all
  picxref.funcs_index() functions and checked both formed targets and target-plus-fixed-offset
  accesses against `0x63E46564..0x63E46970` (file `0x880564..0x880970`; DATA/persistent).
  One target formation remains: `0x63BB2E74` (file `0x5ECE74`; CODE/restored) forms
  `0x63E4656C` (file `0x88056C`; DATA/persistent) at `0x63BB33E2` (file `0x5ED3E2`;
  CODE/restored). No getter, thunk, fixed access, or known effective access resolved into the
  span. The nearby-base check found 54 register-indexed loads: one bounded base at
  `0x63E46A94` (file `0x880A94`; DATA/persistent) stays above the span; 53 bases below it have
  unresolved index ranges and remain a coverage limit. The prior claim of zero such accesses
  was incorrect.
- **MMIO address formation:** a little-endian literal at `0x63A57250` (file `0x491250`;
  CODE/restored) forms base `0xF3015000` (MMIO; file offset and test18 persistence N/A), loaded
  at `0x63A57230` (file `0x491230`; CODE/restored) and used by a store at `0x63A57234`
  (file `0x491234`; CODE/restored). No complete literal/MOVW/MOVT address for
  `0xF3015900` (MMIO; file offset N/A; test18 N/A) through `0xF3015C00` (MMIO; file offset N/A; test18 N/A) was found. The actual DEV MMIO addresses `0xF3015A00` (MMIO; file offset N/A; test18 N/A) through `0xF3015BA4` (MMIO; file offset N/A; test18 N/A)
  are offsets +0xA00..+0xBA4 from that base, but the full stub uses the `0xF3015000` base only
  at offset +0. This falsifies the immediate-offset path at the only measured formation. Wave 32
  separately searched concrete non-pool bases, direct call arguments, and statically readable
  global/GOT values; its store results and remaining runtime-pointer scope are below.
- **Q7 and CFG scan correction:** `820..827` is scanned because under
  `Y=8+floor((C>>2)*136/128)`, `820..823` maps to 225 and `824..827` to 226; with +64 rounding
  those groups map to 226 and 227. The corrected scan used CFG code spans from
  structural_map.trace_cfg_lite for all 112,059 functions, deduplicated addresses per function,
  and counted 2,891,039 instructions (raw extents had 2,868,087). It separately reports MOVW,
  2-byte MOV/MOVS imm8, 2-byte CMP imm8, 4-byte CMP.W, 4-byte MOV.W/MOVS.W, MVN
  operand/complement widths, and litmap.json u32 LE values. The corrected E2 CMP imm8 count
  is 3 (not 5). Disassembled CMP.W and newly recovered CFG hits are command IDs, schema fields,
  descriptor/status IDs, or packet dispatch; literal-pool hits are pointer displacements, vptr
  setup, or settings IDs. Detailed sites and classifications are in docs/11.
- **Master gamma pointer coverage:** the 72-entry little-endian u32 vector at
  `0x647293A0..0x647294BF` (file `0x11633A0..0x11634BF`; DATA/persistent) resolves to 36 unique,
  non-null .rodata curves, each 109 little-endian u16 Q6 entries (`0xDA` bytes). This includes
  the S-Log3 target `0x63E7D90C..0x63E7D9E5` (file `0x8B790C..0x8B79E5`; DATA/persistent).
  Candidate byte/u16/Q6 hit counts are tabulated separately for these 36 curves and the
  14 BlackGamma curves; this closes the pointer-following gap without changing Track C.

### ISP tag groups

The Movie direct-call closure from `0x63BB5B08` (file `0x5EFB08`; CODE/restored) and
`0x63BB7098` (file `0x5F1098`; CODE/restored) contains 828 functions and does not reach the
mapped writers, so no listed tag group is proven active on its PP8 gamma-1F route. In
`0x63BCD014` (file `0x607014`; CODE/restored), tags 78EB..78EF carry enable/mode/gain
percentage fields. Tags 78F7..7920 form a mixed block; tags 7909 and 790C receive values
bounded to 0..`0x400`, and nearby generated fields include 0..`0x400` and
`0x3CF..0x800` limits. This is mapped limit behavior without a named Y-clip meaning or
proven PP8 connection. The gamma writer `0x63BAE984` (file `0x5E8984`; CODE/restored)
programs 7807/7808/780A as 96-point curve payloads; other tag groups 78A0..78DF, 78B0..78BF,
and 794A/794B carry runtime parameters whose exact curve/matrix roles remain unproven.


## Wave 32 — Register-Index Bounds, MMIO Store Trace, and CFG Literals (2026-12-04)

Read-only A7 III FW 4.04 `av-cam.bin` remeasurement (same verified image hash as Wave 31). The
full 54-row access table, per-access CFG bound evidence, MMIO disassembly, pool words, corrected
literal negatives, and CFG-only literal triage are in
[`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md), §1, Wave 32.

- **Register-index coverage:** remeasured all 54 `ldr`/`ldrh`/`ldrb` accesses through nearby table
  bases with CFG spans. Tally: 33 proven non-overlapping with the delimiter-inclusive DEV span,
  zero proven overlaps, and 21 unbounded. The formerly bounded access at `0x63E46A94` (file
  `0x880A94`; DATA/persistent) still tops out above the span at `0x63E46ABC` (file `0x880ABC`;
  DATA/persistent). No overlapping consumer was found to trace to a writer.
- **MMIO base offsets:** the unique pool formation of `0xF3015000` (MMIO; file offset N/A;
  test18 N/A) is at `0x63A57230` (file `0x491230`; CODE/restored), pool word
  `0x63A57250` (file `0x491250`; CODE/restored). The 30-byte stub writes it only at `+0`, so
  the `+0xA00..+0xBA4` hypothesis is falsified at this formation. The additional code-derived
  store pass records 11 unique store instructions through F301-range bases; none reaches DEV
  addresses `0xF3015A00` (MMIO; file offset N/A; test18 N/A) through `0xF3015BA4` (MMIO; file offset N/A; test18 N/A). The table's
  `device_addr` values are serialized by its consumer, not used as store destinations in the
  measured path. The scan does not assign an address to arbitrary runtime pointers.
- **Nearest MMIO neighbours:** `0xF3015E00` (MMIO; file offset N/A; test18 N/A) is used by
  word-sized read/modify/write bitfield routines; `0xF3015E1C` through `0xF3015E38` (each MMIO; file offset N/A; test18 N/A) is written by a helper with offsets 0 and 4. The 4A sites
  `0xF3014A00` (MMIO; file offset N/A; test18 N/A) and `0xF3014A0C` (MMIO; file offset N/A; test18 N/A) are read and passed to a
  helper. The firmware does not connect these groups to YC/luma; exact peripheral names remain
  unresolved.
- **`litmap.py` correction:** raw extent mode measured 163,693 literal loads / 125,396 distinct
  values; CFG mode measured 168,452 / 129,108 (+4,759 / +3,712), with 160,672 distinct pool
  slots in CFG mode. CFG mode is the default analysis output left in ignored local `litmap.json`.
  The inclusive `0xF3015900` (MMIO; file offset N/A; test18 N/A) through `0xF3015C00` (MMIO; file offset N/A; test18 N/A) literal negative, DEV-span zero-literal result,
  `who-loads 0x63E4656C` (file `0x88056C`; DATA/persistent) negative, and every zero entry in the Wave 31 candidate `litmap u32 LE`
  column survive. Existing nonzero candidate counts are unchanged. CFG did recover 16
  `0xF3015800` through `0xF3015854` MMIO literal sites (each address MMIO; file offset N/A; test18 N/A); disassembly
  shows peripheral reads serialized to an output buffer, with no DEV write.
- **Track C:** the direct Movie closure was recomputed at 828 functions from roots
  `0x63BB5B08` (file `0x5EFB08`; CODE/restored) and `0x63BB7098` (file `0x5F1098`;
  CODE/restored). It still does not reach `0x63BCD014` (file `0x607014`; CODE/restored); its
  documented limits are unchanged.

The four mandatory script selftests, the CFG literal positive controls, and `git diff --check`
passed. No camera test, firmware or `.so` patch, binary output commit, or push was performed.


## Handoff integration — DevelopController, SplitEncode and AIF (dated 2026-12-06)

The supplied interim bundle is preserved at
[`research/handoffs/A7III_FW404_Gamma_AIF_Research_Handoff_2026-12-06`](../handoffs/A7III_FW404_Gamma_AIF_Research_Handoff_2026-12-06/START_HERE.txt).
It contains 35 original files; its `INTEGRATION.md` links the bundle to this findings log and the
target map. The bundle contains scripts and JSON evidence, but no firmware image or camera payload.
Its listed validation results were preserved without rerunning them.

- The mapped S-Log3 record is still at VA `0x63E7D90C` / file offset `0x8B790C`, with 109 Q6
  `uint16` entries. Greater-than-8-bit coefficient precision is not evidence of a higher-precision
  frame buffer or recording.
- A conditional development request trace reaches RTTI-identified `CamCore::DevelopController`
  and firmware-named `pbl_aif_set_func`. The DevelopController constructor/vtable and its
  initialization virtual are mapped in the bundle. Static, bounded native tests show that paired
  gamma-related and AIF channel bases share bank selectors 0 or 1; the actual request registry
  instance and bank remain unresolved.
- Register setup uses 12-byte records at VA `0x63E33158` / file offset `0x86D158`. The acronym's
  expansion and selected live interface are not established. These addresses/ranges are separate
  from the RCRAW AIF base tables in §4 of the target map.
- A separate larger resource is statically shown receiving JPEG marker/header bytes at
  `base + position`. This identifies an output destination on the traced ready branch; it does
  not establish incoming pixel precision. The SplitEncode/JPEG path is not connected by this
  evidence to AVC movie encoding, still capture or live preview.
- Still open: active controller/bank, image-source fields, pixel format/packing, any precision
  continuity, and a bridge from this route to a photo or preview look. No camera validation or
  firmware modification follows from the handoff.

Full offsets, evidence filenames and bounded test limits are recorded in
[`docs/11-bionzx-targets-map.md`](../../docs/11-bionzx-targets-map.md), §1, “DevelopController /
SplitEncode and AIF route.” The original evidence reports, including `backend-rtti.json`,
`developcontroller-core-link-tests.json`, `aif-active-binding-tests.json` and
`jpeg-output-write-proof.json`, remain in the copied handoff.


## Creative Style request follow-up — ParamList contract (2026-12-06)

Read-only disassembly of A7 III FW 4.04 `viewUnified2.so` and `libObj.so`. The analyzed
`viewUnified2.so` SHA-256 is
`f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129`; `libObj.so` SHA-256 is
`1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23`. Both match their copies
inside the unpacked firmware tree. No camera test or binary modification was performed.

- The Creative Style value handler at `viewUnified2.so` VA `0x00420fb0` sends values 14–19 through
  a shared request tail. At `0x004230aa..0x004230be`, when its `r5` parameter object is present,
  the code calls `ParamList::add(0x17f, r5)` twice with the same pointer. It then conditionally
  adds `0x182`, `0x185`, and `0x188`, and requests model `@M00B`, operation `0x26` at
  `0x004230f0`. The duplicate is two appended list entries pointing at the same object; it is not
  evidence for two separately constructed values.
- `libObj.so` `ParamBase::ParamBase(unsigned long)` at `0x00108c20` stores its constructor argument
  at object offset `+4`. `ParamList::add` at `0x00863c02` stores the numeric list key at the
  `ParamBase` object's `+8` field and writes the current list counter at `+0xc`, then appends the
  pointer. `ParamList::get(key, selector)` at `0x00863894` compares the key against `+8` and its
  second argument against `+4`; it does not use `+0xc` for matching. This narrows the request
  shape, but the numeric keys and constructor selector values are still not mapped to named
  ProColor fields. Because the duplicate adds reuse one pointer, the second append also overwrites
  that object's `+0xc` counter field; downstream handling of the repeated pointer remains open.
- `IdGenerator::Get` at `0x0014518c` parses `@M00B`'s suffix as `0x0b`. Its two-argument form
  passes that value and operation `0x26` to the ID combiner at `0x0013fa08`, which builds
  `0x1200b026` from the model namespace, model number, and operation number. `@M00B` is separately
  registered to `ModelCameraToInstance`. This wrapper encodes the model operation for the queued
  request; it does not itself resolve operation `0x26` to a sequence class.
- `libObj.so` RTTI at `0x0125ecd0` identifies `SequenceSetProcolorMode`; its base-type pointer at
  `0x0125ecd8` resolves to typeinfo `0x0125f578`, named `N3SFW12SequenceBaseE`. That proves the
  sequence class exists and derives from `SFW::SequenceBase`, but no examined registry or dispatch
  site connects it to queued operation `0x1200b026`. The existing ProColor command and
  completion-handler names remain a separate, unjoined path.

**Next static target:** follow the `ModelCameraToInstance` consumer of the queued operation ID to
its operation handler, then determine whether it starts `SequenceSetProcolorMode` or sends
`MSGID_SET_PROCOLOR_MODE_CMD`. In parallel, map the four numeric ParamList keys and their
`ParamBase` selector values from the consuming code. Until those links are established, the native
Creative Style request is a known event shape, not a verified callable contract for a picker.

### Overlay implementation lead (user-reported; source pending)

The user reports that an A7 III implementation currently draws a custom film-look menu through
`fb0` over the preview. The implementation file is not available yet, so this is a lead rather than
independently verified firmware evidence. If confirmed, it provides a separate route for drawing
and operating the picker UI without relying on Sony's native Creative Style view. The source is
still needed to identify how each selection changes the image and whether that result reaches
still JPEG capture as well as the displayed preview.

The existing sibling-project live-picker source is a separate A6400/A6100 implementation: it
finds mapped OSD_A/OSD_B buffers and draws a banner, while its build profiles and hook addresses
are target-specific. Do not treat that code as the reported A7 III `fb0` implementation or reuse
its addresses as A7 III evidence.

## Wave 33 — audit of the 2026-12-06 REA traces; the `0x2044` registry is a notification pump

Driver: `research/deep_analysis/scripts/wave33.py` (`selftest` / `audit` / `registry` / `controls`).
`SELFTEST PASS` (11 gates). The pinned image hash was rechecked:
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.

This wave audits the five REA trace bundles of 2026-12-06 (159 + 289 + 330 + 347 records) and
closes the question they ended on — "the registry owner and runtime dispatch are still unresolved".

### Why REA hit a wall, and why the wall was not in the image

Two method causes, both independent of the firmware:

1. **The import profile.** To get Thumb decoding, REA imported the image with a Cortex-M
   (`armv7-m`) language profile and seeded selected entries. REA said so itself, and correctly
   warned that this "must not be treated as a correct mixed-mode cross-reference database". Every
   "no resolved xref" and "no direct caller" result in those bundles therefore carries no weight —
   including the two that drove the handoff's conclusions.
2. **Searching for a stored pointer.** REA looked for a literal word equal to the table base. Wave
   9 established that this image is position independent and materialises **no** absolute data
   address anywhere; the identical search returns zero for `av_command_table`, whose consumer has
   been known since Wave 9. A zero result from that search is a property of the compiler, not
   evidence about the table.

The project already had the tool for this. One `picmap.py` query answers it.

### N8 — the owner of both `0x2000`-series tables

`picmap.py` resolves the PC-relative (`ldr` literal + `add pc`) channel. Querying the two bases:

| Table | Base | Resolved reference |
|---|---|---|
| init dump | `0x647395c8` | `0x63bdf3da` |
| dirty pump | `0x647397f8` | `0x63bdf44c` |
| `av_command_table` (Wave 9 control) | `0x64739ca0` | `0x63bdf984`, `0x63be4aec`, `0x63be5868`, `0x63be58e2` |

Both sites are in **`0x63bdf3ac`**, which has one caller (`0x63d3e624`). It is a **property-change
notification pump**, and it decides between two tables on a state-epoch comparison
(`[*(0x64356128)+0x998]` against a cached word at `0x645ff4ac`):

- **Init branch** — walks `0x647395c8` with stride 8 and bound `cmp.w r4,#0x230` = **70 rows**.
  Calls every handler with `force=1`, concatenates the payloads at `sp+8`, stamps an 8-byte header
  (`type=6`, `id=0x204e`) and sends `0x59a` bytes through `0x63d3e670`. It asserts the concatenated
  payload is exactly `0x592` bytes and otherwise logs
  `NotifyInitSizeError current[%d] expected[%d]`.
- **Steady branch** — walks `0x647397f8` with stride 8 and bound `cmp.w r4,#0x4a8` = **149 rows**.
  Per row it reads a per-ID dirty byte, calls `handler(ctx, buf, force)`, emits
  `{type=6, id, payload}` through `0x63d3e670` only if the handler returned a non-zero length, then
  clears the dirty byte.

The two loop bounds are the ground truth for both extents, and the selftest pins both `cmp.w`
encodings to bytes. The init table's 70 IDs are a strict subset of the dirty table's 149.

Supporting structure, all newly mapped:

| What | Address | Role |
|---|---|---|
| per-ID dirty byte array | `0x646924aa + id` | one byte per property ID |
| `0x63bdf320` | — | mark dirty (`= 1`); callers `0x63bdf334`, `0x63be4724`, `0x63be477c`, `0x63be4f8c`, `0x63be5040`, `0x63d3fcac` |
| `0x63bdf384` | — | clear dirty (`= 0`), called by the pump after emitting |
| `0x63bdf398` | — | read dirty → the pump's third handler argument |
| per-property value caches | `0x64694408`..`0x64694bf6` | 142 packed blobs, each referenced only by its own handler, twice |
| `0x6394d760` | — | getter returning the pump context `0x64356128` |
| `0x63d3e670` | — | the emitter (tail-calls `0x63926718` with `r2 = 0x20002`) |

### N8b — what the `0x2044` row actually does

`0x63bda810(ctx, dest, force)` is nine instructions:

```
live   = byte[*(ctx + 0x30) + 0x40]
cached = byte[0x646944ef]                  ; = 0x646944e7 + 8
if force == 0 and live == cached:  return 0        ; unchanged -> nothing is sent
cached = live
memcpy(dest, 0x646944e7, 9);       return 9
```

So the row **reports** a value and caches it for change detection. It cannot change one. This also
corrects the REA reading "an input byte at `param1 + 0x30 + 0x40`": the instructions are
`ldr r4,[r3,#0x30]` then `ldrb.w r4,[r4,#0x40]` — a pointer load and then a byte load, so the
address is `*(ctx+0x30) + 0x40`, not a flat `ctx+0x70`.

`0x6396a2dc`, which `SET_MOVIE_FORMAT` calls as `(4, 0x2044, packed, packed)` **only when the
compared format fields changed**, has **223 callers** across the image and returns early unless a
subscriber bit for the category is set. It is a generic publish primitive.

**Conclusion.** `0x2044` is a property-change notification ID. The producer announces that the
movie format changed; the registry row serialises the new value for whoever subscribed. The whole
chain is the report path. It is therefore not a route to sensor geometry, and the handoff's ranking
of it as "the best remaining static lead" is withdrawn. Five trace bundles were spent on the
notification channel.

### N9 — corrections to specific REA claims

| REA claim | Verdict |
|---|---|
| command row at `0x64739ca4` is `0x4000, 0x63be4c71, 0, 0x63be6121` | **Fields right, base off by one word.** The row starts at `0x64739ca0`; `0x64739ca4` is its handler field. It is record 0 of `av_command_table`, mapped in Wave 6, with 16-byte rows `{id, handler, flag, checker}` — so the `0` REA read as a bare separator is the Wave 6 flag word, and it is `1` in 46 of 322 records. |
| 149 rows, ids `0x2000`..`0x20b2`, **17** missing, all pointers odd | Row count, span, ascending order and odd pointers **confirmed**; the gap count is **30**, not 17. |
| aligned `0x2044` words only at `0x637e2398` and `0x64739968` | **Confirmed** (exhaustive, any alignment). |
| `0x64739940` is an interior row (`0x203f`), not the start | **Confirmed.** `0x647397f8` is also not the start of the *structure*: a 70-row sibling table runs `0x647395c8`..`0x647397f8` immediately before it, and `av_command_table` begins immediately after at `0x64739ca0`. REA did not see either neighbour. |
| no stored pointer to the table base or the row | **Confirmed and uninformative**, for the reason above. |
| the size/sizeh lookup is a sparse 7×8 table with the quoted rows | **Confirmed.** Its base is `0x63e48f94` (32-bit words), read by validator `0x63bdf944`, which is called from the **handler**, not the checker. |
| "the registry owner and runtime dispatch are still unresolved" | **Resolved**: `0x63bdf3ac`, see N8. |

### N10 — the movie-format command path, mapped

`SET_MOVIE_FORMAT` (`0x63be4c70`, av command `0x4000`) names its own fields through the log string
`SET_MOVIE_FORMAT[size:%d fr:%d asp:%d sizeh:%d proxy:%d proxysize:%d proxyfr:%d raw:%d rawsize:%d]`.
Request bytes map to state struct `0x645ff774` as `+0x20` size, `+0x24` fr, `+0x2c` asp, `+0x30`
sizeh, `+0x34` proxy, `+0x38` proxyfr, `+0x3c` raw.

Four legality tables gate the request; three of them were not previously mapped:

| Table | Base | Shape | Index | Reached by |
|---|---|---|---|---|
| size × fr | `0x63f939a0` | 7×6 bytes | `6*size + fr` | validator `0x63bdf914` |
| size × sizeh | `0x63e48f94` | 7×8 words | `8*size + sizeh` | validator `0x63bdf944` |
| proxysize × raw | `0x63f93268` | 7×6 bytes | `6*proxysize + raw` | inline at `0x63be4d8a` |
| fr × raw | `0x63f93244` | 6×6 bytes | `6*fr + raw` | inline at `0x63be4daa` |

`0x63bdf944` also **normalises** a zero `sizeh` to the row's default (column 0) and writes it back
through the caller's pointer.

On accept, the handler does not call into imaging. It packs request bytes `[2..7]` and calls
`0x63be4c10(packed, packed, 0x63be40d8)`, a **single-slot deferred-completion poster**: it writes
`{byte flag, u16, u32, fnptr}` into `0x645ff614` and logs
`receive[%d,%d] before comp[%d,%d] (QUEUEING)`. `0x645ff614` has exactly two touchers — that poster
and the drainer `0x63be5770`. The stored callback `0x63be40d8` is a **completion predicate**: it
compares three field pairs between two objects, and on a match writes `0xf000` to a result word and
logs `SET_MOVIE_FORMAT_COMP[0x%x]`. It applies nothing.

There is also a **forced-format override** at `0x63be4e02`..`0x63be4e2c`: when `byte[obj+0x10]` is
set, the handler overwrites the state with `size=4`, `fr=2`, `asp=0`, `sizeh=6` regardless of the
request. That is a lever worth its own trace, since it is the one site that rewrites the accepted
format after validation.

### N10b — a bounded negative on the format fields

From `picxref.py base 0x645ff774` (its own `SELFTEST PASS`, 13 gates): the whole field group
`+0x20..+0x3c` sees **41 accesses in exactly five functions** — `0x63be4afc`, `0x63be4c70`,
`0x63be50bc`, `0x63be6120`, `0x63bea53c`. **No function outside the AV-command module reads any of
them.** Of 739 offsets touched in this struct, only 22 are shared with other modules, and none of
those 22 is a format field. (Counts corrected in Wave 36 after a picxref defect fix; the
field-group figure of 41 accesses in five functions is unchanged.)

Bounds on that negative, stated explicitly:

- `picxref` covers inline PIC, getter thunks and argument thunks — four of the five known
  addressing channels.
- Channel 5 (GOT-slot pointer load, Wave 23) is checked separately: `0x645ff774`, `0x645ff614`,
  `0x64356128`, `0x646924aa` and `0x646944e7` each occur **zero** times as a stored word anywhere in
  the image, with the GOT itself as a positive control (one stored word, at `0x64756d60`). So none
  of these objects is reachable through a statically initialised slot. This does not exclude a slot
  filled at runtime by code that computes the address arithmetically.

So the requested geometry does not travel to the front end by any module reading these fields. The
hand-off is the deferred-completion queue and whatever the drainer `0x63be5770` runs, which is where
the next trace belongs.

### N11 — a control that does NOT pass

The per-property caches are packed, so the gap from one blob to the next should equal that
property's payload length, and the init table's 70 lengths should sum to the `0x592` the pump
asserts. **The control is inconclusive:** 61 of 70 rows map to a PIC-resolved blob, 3 touch more
than one, and the summed gaps reach `0x3b7`, not `0x592`. Nine rows have no resolved blob, so the
sum is over a subset. **`0x592` must not be cited as reproduced.** The row counts do not depend on
it — they come from the pump's own loop bounds, which the selftest pins to bytes.

### Next trace

1. **`0x63be5770`, the completion-queue drainer.** It is the only other toucher of `0x645ff614` and
   it runs the stored callback. Follow what it calls between dequeue and completion; that is where
   the accepted format becomes hardware state.
2. **The forced-format override at `0x63be4e02`.** Identify the object whose `+0x10` byte gates it
   and what `size=4, fr=2, asp=0, sizeh=6` corresponds to.
3. **`asp` downstream.** `asp` is validated by no table (unlike size/fr/sizeh/raw) and is read only
   inside the command module. Determine whether any accepted `asp` value reaches the front end at
   all, which decides whether a 3:2 request is even expressible.
4. Do **not** re-open `0x2044`, the registry at `0x647397f8`, or `0x6396a2dc` as geometry leads.

## Wave 34 — the apply side: the VD_Pre bridge, the state copy graph, and a sixth addressing channel

Driver: `research/deep_analysis/scripts/wave34.py` (`selftest` / `copies` / `vdpre` /
`liveness`). `SELFTEST PASS` (19 gates). Image hash rechecked.

Wave 33 ended on a live question: the AV command module writes the movie format to
`0x645ff774`, no other module reads those fields, so how does the format reach the front
end? This wave answers the structural half, and shows precisely why the field-liveness
half cannot be answered with the repo's current tooling.

### P1 — the bridge is the vertical-drive handler

`0x639526ac` is the SyncTask vertical-drive pre-handler: `SyncTask.cpp`, log strings
`VD_Pre S`, `VD_Pre S_OF`, `VD_Pre: start delayed %dV => %dV %dus`. It has zero direct
callers (a task entry) and 149 callees. Once per vertical drive it:

1. calls the drainer `0x63be5770` with `r0 = 0x640e0998`, which takes lock `0x17`,
   memcpys the whole `0x9dc`-byte AV state record out of `0x645ff774`, and in the same
   critical section moves any pending completion record from `0x645ff614` to `0x64600154`;
2. builds a `0x5c`-byte query record on the stack from the snapshot;
3. builds a pointer **descriptor** at `0x64356310`;
4. calls a chain of eight subsystem appliers, each as `f(descriptor, stack_out, index)`.

### P2 — the record is copied, not shared

| Copy | Address | Written by |
|---|---|---|
| live | `0x645ff774` | the AV command module (Wave 33) |
| VD snapshot | `0x640e0998` | drainer `0x63be5770`, memcpy `0x9dc` |
| VD committed | `0x640e50b8` | `0x63d43916`, a composite copier |
| CaptureManager | `0x6432f40c` (`0x6432f3cc + 0x40`) | `0x638efdc0`, `CaptureManager_FunctionIF.cpp` |

`0x63d43916` copies `0x9dc`, then `+0x9c0` (`0x50`), `+0x2700` (`0xce8`), and the
`+0x3380` / `+0x3400` blocks — so the movie-format record is only the **first region of a
much larger composite state object**. It is called from VD_Pre and from the sibling
high-speed handler `0x63951780` (`HS0_Mai S` / `HS1_Mai S` / `HS2_Mai S`).

The CaptureManager object is reached **only** through GOT+`0x3d84` (Wave 23's channel 5):
15 loaders, all inside its own accessor family `0x638efc7c`..`0x638f0114`. Those accessors
read the copy at exactly one offset — state `+0xd0`, as `[obj+0x110]` — plus their own flag
block `+0xa1c`..`+0xa26`. `0x6432f40c` is never a stored word.

**This explains Wave 33's N10b negative.** No module outside the AV-command module reads
the format fields at `0x645ff774` because downstream code reads a *copy at a different
base*. The negative was correct and was about the wrong object.

### P3 — the query record and its two consumers

At `0x63952f26` VD_Pre zeroes a `0x5c`-byte stack record and fills it from the snapshot:

| record | from |
|---|---|
| `+0x04` | `fr` (state `+0x24`) |
| `+0x10` | `size` (state `+0x20`) |
| `+0x14` | `sizeh` (state `+0x30`) |
| `+0x1c` | `asp` (state `+0x2c`) |
| `+0x44`, `+0x48` | state `+0x114`, `+0x118` |

The record is stored nowhere and consumed by exactly two predicates:
`0x63d4300c` reads `+0x38`, `+0x10`, `+0x04`, `+0x48`; `0x6394cc48` reads `+0x10`, `+0x04`,
`+0x44`, with a 9-entry `tbb` on `byte[0x640e1a4c] >> 4` selecting the row. **Neither reads
`+0x1c`.**

### P4 — the descriptor, and a sixth addressing channel

`0x63d432a6` and its seven sub-builders fill `0x64356310` (VD) and `0x6435606c` (HS) with
pointers into the composite state's regions (`+0`, `+0x9c0+0x1c`, `+0xa20+0xc`, `+0x2700`,
`+0x3380`, `+0x4500+0x44`, …). `0x63d43122` stores the state base itself at `desc[0]`.

So every subsystem downstream of VD_Pre reaches the movie-format record as
**`desc[slot] + offset`**. The appliers are thin wrappers that cache the descriptor and work
through its slots; `0x637cabfc` memcpys `0xbc` bytes of it to `0x6420e0ec` and then
dereferences slots.

**None of `picmap`, `picxref`, `litmap`, `gotxref` or `recscan` resolves that double
indirection.** It is a sixth addressing channel in this image, after Wave 23's GOT-indirect
fifth, and it is the reason no downstream field consumer is visible for *any* format field.

The applier chain, each `f(descriptor, stack_out, index)`:
`0x63bd4b4c`, `0x637cabfc`, `0x63bd7da8`, `0x63ae8c58`, `0x639ce21c`, `0x63c02350`,
`0x6392f644`, `0x63becef8`.

### P5 — field liveness, and the gap stated plainly

| Base | picxref coverage | `asp` |
|---|---|---|
| `0x645ff774` | 674 instances / 1986 accesses / 739 offsets | read 3× — `0x63be4b3e`, `0x63be4ca6`, `0x63be615e`, all in the command module |
| `0x640e0998` | 254 instances / 747 accesses / 233 offsets | read 1× — `0x63952f50`, the marshalling read |
| `0x640e50b8` | 2 instances / 0 field accesses | never field-accessed |
| `0x6432f40c` | GOT-only, invisible to picxref | accessors read state `+0xd0` only |

**This is not a finding that `asp` is dead.** The two well-covered bases are the live record
and the snapshot, both read by the AV/sync modules; everything downstream goes through the
descriptor channel, which hides `size`, `fr`, `asp` and `sizeh` equally. A zero result for
`asp` through these tools carries the same weight as a zero result for `fr`, which certainly
does have consumers. The question is now crisp and bounded: **does any consumer of
`0x64356310` or `0x6435606c` load slot 0 and then read `+0x2c`?**

### P6 — the format path and the receiver-timing path are separate

A forward call-graph walk from VD_Pre reaches 2,341 functions within depth 6 and does **not**
reach the Path A VTOTAL generator `0x63b74f28`, whose only caller remains `0x63b652d0` — the
function `test18` patched. The movie-format apply path and the receiver-timing path are
distinct subsystems, so a lever in one does not imply a lever in the other.

### P7 — the completion machinery is acknowledgement only

The poster `0x63be4c10` serves 16 AV commands. The staging slot `0x645ff614` has exactly two
touchers (poster and drainer); the drainer moves the record to `0x64600154`, which the
`_COMP` predicates poll: `SET_MOVIE_FORMAT_COMP` `0x63be40d8` and `SET_SPOT_METER_FOCUS_COMP`
`0x63be4074` both read `[0x64600154+4]` and compare field pairs. They apply nothing.

### Retracted within this wave

An intermediate reading took `[0x6420e0ec+0x24]` as the `fr` field of an imaging-side copy of
the format record, and concluded that imaging reads `fr` but not `asp`. That is **wrong and
withdrawn**: `0x637cabfc` receives the *descriptor*, not the state base, so `0x6420e0ec` is a
descriptor cache and `+0x24` is slot 9, dereferenced as a pointer at `0x637c972c`. No
imaging-side copy of the format fields was found.

### Next trace

1. **Build the forward descriptor tracker.** For a descriptor base and slot index, find every
   consumer that loads that slot and the offsets it then reads. This unblocks the liveness
   question for all four format fields at once, and it is reusable for every other subsystem
   VD_Pre feeds.
2. With that in hand, answer the `asp` question on `0x64356310` slot 0 `+0x2c`.
3. **The forced-format override** at `0x63be4e02`..`0x63be4e2c` (`size=4, fr=2, asp=0,
   sizeh=6`) still has no identified gate object; it is the only site that rewrites the
   accepted format after validation.
4. The eight appliers are unnamed. `0x637cabfc` sits in the `0x637cxxxx` range next to the
   Path B SGC addresses, so naming them is worth a pass.

## Wave 35 — a forward descriptor-slot tracker, and the aspect field has no consumer

Driver: `research/deep_analysis/scripts/wave35.py` (`selftest` / `slots` / `track` / `asp`).
`SELFTEST PASS` (16 gates). Image hash rechecked.

Wave 34 identified a sixth addressing channel — subsystems reach the movie-format record as
`desc[slot] + offset` — and left the field-liveness question open because no tool resolved it.
This wave builds the tool and answers the question.

### Q1 — the tracker

Two stages, both gated:

1. **Slot recovery.** `0x63d432a6`'s seven sub-builders are straight-line code, so a small
   symbolic evaluator (`r0` = composite state base, `r1` = descriptor) recovers the layout.
   **46 slots are assigned: 30 resolve to `state_base + K`, 16 are pointers loaded out of the
   state** (`*(state+0x4540..0x4558)`) and so are not resolvable from the image at rest.
   `desc+0x00 = state_base + 0` — the movie-format record. Four slot values are pinned to
   hand-decoded answers in the selftest (`+0x00`, `+0x04` = `+0x9dc`, `+0x08` = `+0xa2c`,
   `+0x0c` = `+0x2708`), plus a negative control at an unassigned offset.
2. **Forward dataflow.** Enter a consumer with a register holding the descriptor, propagate
   `desc[slot]` loads into `state_base + K`, record every offset then applied, and invalidate
   registers on write and across calls so no stale base can be carried.

### Q2 — eight descriptor caches, not one

Each of VD_Pre's eight appliers conditionally `memcpy`s `0xbc` bytes — 47 slots — of the
descriptor into its own buffer, then works through that copy:

| Applier | Cache |
|---|---|
| `0x63bd4b4c` | `0x645f38a8` |
| `0x637cabfc` | `0x6420e0ec` |
| `0x63bd7da8` | `0x645ff048` |
| `0x63ae8c58` | `0x643b1658` |
| `0x639ce21c` | `0x64360508` |
| `0x63c02350` | `0x64607ab0` |
| `0x63becef8` | `0x6460188c` |
| `0x6392f644` | `0x64346dcc` |

Each cache is PIC-formed inside its own applier, which the selftest gates for all eight. The
consumer set is therefore the eight appliers plus every function that PIC-forms one of the
caches: **29 frames**.

### Q3 — the result, with its positive control

Across those 29 frames the tracker resolves **27 field accesses at 13 distinct state offsets**:

| State offset | Accesses |
|---|---|
| `+0x0004` | 5 (halfword) |
| `+0x0544` | 1 |
| `+0x09e4`, `+0x09e8` | 1, 6 |
| `+0x0a30`, `+0x0a3c`, `+0x0abc`, `+0x0acf`, `+0x0adc` | 1, 1, 1, 6, 1 |
| `+0x0f54`, `+0x0f69`, `+0x279a`, `+0x3918` | 1 each |

And for the movie-format fields:

| Field | Offset | Accesses |
|---|---|---|
| size | `+0x20` | **0** |
| fr | `+0x24` | **0** |
| asp | `+0x2c` | **0** |
| sizeh | `+0x30` | **0** |
| proxy / proxyfr / raw | `+0x34` / `+0x38` / `+0x3c` | **0** |

**The positive control is built in.** `+0x0004` and `+0x0544` are inside the movie-format
record and are reached through slot 0, six times. Slot 0 is therefore dereferenced and read by
these consumers, so a zero count for the format fields is a property of the code, not a dead
channel or a broken tracker.

### Q4 — the complete consumer set for the aspect field

Collecting Wave 33, Wave 34 and this wave, every read of `asp` in the image is:

| Base | Site | What it is |
|---|---|---|
| `0x645ff774+0x2c` | `0x63be4ca6` | `SET_MOVIE_FORMAT`'s change-compare, to decide whether to notify |
| `0x645ff774+0x2c` | `0x63be4b3e` | the sibling setter `0x63be4afc`, same purpose |
| `0x645ff774+0x2c` | `0x63be615e` | `CheckSetMovieFormat` |
| `0x640e0998+0x2c` | `0x63952f50` | VD_Pre marshalling it into the `0x5c` query record |
| query record `+0x1c` | — | read by neither `0x63d4300c` nor `0x6394cc48` |
| descriptor slot 0 `+0x2c` | — | 0 of 29 tracked frames |
| `0x640e50b8`, `0x6432f40c` | — | no field access / state `+0xd0` only |

**Nothing in this image acts on the value of `asp`.** It is accepted, range-checked by no table
at all, stored, compared for change detection, published as part of notification `0x2044`,
snapshotted once per vertical drive, and marshalled into a query record that ignores it. The
same holds for `sizeh`, `proxy`, `proxyfr` and `raw` on the apply side; `size` and `fr` are the
only two fields with a consumer that reads them (`0x6394cc48` and `0x63d4300c`).

**Consequence for open gate: the aspect field is not a lever.** docs/01's "strongest unresolved
candidate — format aspect to sensor mode" is now answered in the negative, on the apply side,
for this firmware build. Setting `asp` to a 3:2 code cannot change the readout because no code
reads `asp` to select anything.

### Bounds

- The tracker resolves one frame per consumer. It follows a descriptor handed to a callee in
  `r0`-`r3`, but the only such hand-offs in the appliers are to `memcpy` (`0x63ad2a58`), which
  is how the eight caches are filled, so there is nothing further to follow in this channel.
- Each applier also stores *derived* values into its cache at `+0xbc` and beyond. Those
  per-subsystem layouts are a separate analysis; a format field could in principle be
  transformed into one of them by an applier, but no applier reads a format field to begin with,
  which is the point.
- The `+0x144`..`+0x164` "accepted format shadow" group in `0x645ff774` is a different
  representation, written by `0x63be4138`, `0x63be4178`, `0x63be45dc`, `0x63be467c`,
  `0x63be46e0` and read by `0x63be86dc`, `0x63be8710`, `0x63be8744`, `0x63be88b0`,
  `0x63be8d9c`. Those writers belong to **other** AV commands, not to `0x4000`, and none of
  them reads `0x645ff774+0x2c`. It is not an `asp` representation, but it has not been mapped.

### Next trace

1. Map the `+0x144`..`+0x164` shadow group and name the commands that own it, to close the last
   representation of movie-format-like state.
2. `size` and `fr` are the live fields. `0x6394cc48`'s `tbb` selects on
   `byte[0x640e1a4c] >> 4`; identify that object and what its nibble means, since that is what
   decides whether the per-frame path treats a given `size`/`fr` as allowed.
3. The forced-format override at `0x63be4e02` still has no identified gate object.


## Wave 36 — a `picxref` defect: `push`/`pop` modelled as memory accesses

Found while chasing a write to snapshot `+0x10b4` that turned out not to exist. Fix and gate in
`research/deep_analysis/scripts/picxref.py`; `SELFTEST PASS` (15 gates, two new).

### The defect

`picxref.analyse` handled multi-register transfers with one branch:

```python
elif st in ("ldm","ldmia","ldmdb","stm","stmia","stmdb","push","pop") and ops[0].type == ARM_OP_REG:
    b = md.reg_name(ops[0].reg)          # assumed to be the base
```

For `ldm`/`stm` that is right: capstone puts the base in `ops[0]`, then the register list. But
`push` and `pop` are **sp-implicit** and capstone emits **no base operand** for them, so `ops[0]`
is the first *listed* register. Whenever a tracked base happened to be restored by an epilogue,
the branch invented one phantom access per remaining register in the list.

Concrete instance: `pop.w {r4, r5, r6, r7, r8, sb, sl, fp, pc}` at `0x6394e0cc`, the epilogue of
`0x6394db1e`, which held `0x640e0998 + 0x10b0` in `r4`. It produced **8 phantom word writes** at
`+0x10b0`, `+0x10b4`, … that no instruction performs.

### The fix and its gate

`push` and `pop` are removed from the branch, with the reason recorded in a comment. Two gates
were added next to the existing `ldm` gate:

- negative: the `pop.w` at `0x6394e0cc` must contribute **no** rows;
- control: the same function must still report its genuine accesses.

**The gate was verified to catch the bug.** With the defect restored it reports 8 rows and
`SELFTEST FAIL`; with the fix, 0 rows and `PASS`, while the function's genuine access count goes
from 184 to 176 — the 8 phantoms, and nothing else.

### Corrected counts

Phantoms were false positives, never false negatives, so **no negative result in any earlier wave
is weakened** — including Wave 34's and Wave 35's `asp` results, which stand unchanged
(`0x645ff774+0x2c`: 7 accesses, 3 of them reads, at `0x63be4b3e`, `0x63be4ca6`, `0x63be615e`;
`0x640e0998+0x2c`: 1, the marshalling read at `0x63952f50`).

| Query | Was | Now |
|---|---|---|
| `0x645ff774` accesses | 2032 | **1986** |
| `0x645ff774` offsets | 739 | 739 |
| `0x645ff774` offsets shared with other modules (Wave 33 N10b) | 26 | **22** |
| `0x640e0998` accesses | 756 | **747** |
| `0x640e0998` offsets | 234 | **233** |
| `0x63bea53c` seeded-path accesses (picxref's own gate) | 583 | **578** |

Wave 33's N10b field-group figure — 41 accesses in exactly five functions, no format field shared
with any other module — is unchanged, as is Wave 34's copy graph and Wave 35's tracker output
(the tracker is independent of picxref).

Every wave that quoted a `picxref base` access or offset count before this fix overstates it by
the number of epilogues that happened to restore a tracked base. The affected numbers above are
the ones this project's documents cite; others should be re-run rather than trusted.

## Wave 37 — Path B is a reporting path; there is no check to relax

Driver: `research/deep_analysis/scripts/wave37.py` (`selftest` / `flag` / `stages` /
`misfire` / `publish` / `thresholds` / `verdict`). `SELFTEST PASS` (37 gates).

docs/01 Path B proposes making the receiver tolerate the taller frame by patching "the SGC
frame-start predicate (`0x637a8928` / `0x637a8948`, the 'is previous frame started' check) or the
`SetZpdPreOutParams` resource-busy check (`0x637a1e26`) so frame N+1 isn't armed early / the
misfire doesn't trigger." Those addresses were reached from the camlog signature of the freeze.
Decoding them shows the **same error Wave 33 found for `0x2044`: the code that prints the symptom
was taken for the code that decides.**

### Q1 — the "frame started" flag is software bookkeeping

`0x637a8928(obj)` returns bit 0 of a plain word at `obj + 0xa1410`; `0x637a8938(obj, v)`
read-modify-writes that same word with `bfi`. Both are pinned to bytes in the selftest. Nothing
here samples a line counter, a frame length or a VTOTAL — it is a flag the firmware sets and
clears itself (`0x63ce6f16` is the stage reset, which clears this flag and its siblings).

### Q2 — the predicate gates a log call and nothing else

`0x637a8948` is the only in-image user of the getter:

```
lock(obj+4); if (flag_get(obj)) log("imgSGC:Last frame is not started."); unlock(obj+4)
movs r1,#1; pop {r4,lr}; b.w 0x637a8938        <-- set the flag, unconditionally
```

Both arms of the branch converge: the only instructions it skips are a string load and the call
to the logger `0x6396abc0`, which the selftest gates. The flag-set is a **tail call** after the
join, so it runs whichever way the branch goes. Inverting this predicate changes no behaviour; it
only silences a message.

### Q3 — ten stages, one shape

The string `"Last frame is not started."` occurs ten times — `LnkSGC`, `LnkSGC sub`, `RcvSGC`,
`imgSGC`, `nrSGC`, `OfSGC`, `TrsSGC`, `DrvSGC`, `OutSGC`, `ZpdPreSGC` — each referenced from
exactly one site, each site inside a reporter of the same shape. Across all ten there is
**exactly one** write outside a stack frame (`strb r6,[r4,#9]` at `0x637ab9d4`, in the `DrvSGC`
reporter), and **nine of the ten have no branch that gates anything but diagnostics**. `DrvSGC`
is the one that does slightly more, and all of it is bookkeeping: its extra branches gate
`0x637ab648`, `0x637ab6e4` and `0x637ab6f0`, three bit-field setters on `obj + 0xa1108`,
`+0xa112c` and `+0xa1130`.

### Q4 — the misfire arm writes nothing at all

`0x637a3688` (the `SetZpdPreOutParams` tail) tests `zpd_pre_sgc_check` = `0x63ce98b4`, which is
the same shape again: bit 0 of `obj + 0x99110`. On the misfire arm it logs
`"[SetZpdPreOutParams]Last frame misfire?:Resource%d"` and calls two dumpers; the other arm
returns at once. The two dumpers are `0x637a2b50` (`"HVcnt:D%08x,R%08x…"`, `"Fcnt:…"`) and
`0x637a2d5c` (`"Satus:D%x,…"`, `"Start:D%x,…"`) — **the camlog lines this project recorded**,
which confirms the identification. Each makes **zero** stores outside its own stack frame, and
the only non-accessor function either one calls is the logger. `0x637a3688` itself writes
nothing. The whole misfire path is a report.

### Q5 — `0x637a1e26` is not a busy check

```
r3 = got[0x790]; r1 = table[i]; r3 = [obj+0x28]; tst r1, r3; beq skip
r0 = table[i+4]; blx [[r0]+0xc]          ; i += 8; cmp i,#0xe8; bne
```

A 29-entry `{mask, listener}` publish loop that calls vtable slot `0xc` — the same shape as Wave
33's `0x6396a2dc`. The `tst` selects a *recipient*; it does not gate frame arming.

### Q6 — there is no tolerance constant in the region

A tolerance has to be compared against something. Across the whole 64 KiB SGC region
`0x637a0000`..`0x637b0000` there are only **three distinct immediates** in `0x100`..`0x10000`, and
the only comparison at line-count scale is `cmp.w r3,#0x8000` — a range bound. **None** of 3734,
3826, 3300, 3376, 3468, 455, 3840, 2160 or 1080 appears anywhere in it.

**Positive control for that scan:** the same scanner, run over the notification region, finds
Wave 33's two pinned loop bounds at exactly their known addresses — `0x230` at `0x63bdf410` and
`0x4a8` at `0x63bdf482`. The scanner does find real bounds; the SGC region has none.

### Verdict

**Path B is withdrawn.** It is not blocked by test18's code-persistence wall — it is empty: there
is no predicate at these addresses whose outcome changes whether a frame is armed, and no
constant to relax. The SGC layer tracks per-stage "started" flags and reports when one is still
set; the line counting it reports on happens elsewhere. That leaves **Path A (VTOTAL) as the only
software mechanism identified**, and Path A is blocked on camera by test18.

A reusable tool comes out of this: `classify` labels a function *diagnostic-only* when it writes
nothing outside its stack frame and calls only the logger, pure accessors, or functions that are
themselves diagnostic; `no_branch_controls_work` is true when no conditional branch in it gates
anything else. The positive control is `CheckSetMovieFormat` (`0x63be6120`), which the same test
correctly refuses to call diagnostic.

### Bounds

- `classify` is intraprocedural with recursion depth 3 for the callee test, and reads direct
  `bl`/`blx` only. A reporter that reached real work through a function pointer would not be
  caught; none of the ten contains an indirect call.
- The threshold scan covers Thumb decoding of one 64 KiB region and immediates in
  `0x100`..`0x10000`. A threshold held in *data* and loaded at runtime would not appear in it —
  but that is the Path A question (`rt_t18`/`rt_t40`), already answered: VTOTAL is invariant
  across every capture-side patch.
- `0x637a8948` has no callers in `functions.json`: these reporters are reached through the
  per-stage vtables, so the call graph above them is not enumerated here.

## Wave 38 — VTOTAL has a RAM-resident additive override, in .bss

Driver: `research/deep_analysis/scripts/wave38.py` (`selftest` / `chain` / `control`).
`SELFTEST PASS` (28 gates).

Wave 37 left Path A as the only identified mechanism, blocked because test18's lever was an
*instruction immediate* and the camera restores code after recording — while its **data** patch
persisted. So: does VTOTAL have any data-resident input?

### Q1 — the three addends, and which one is an out-parameter

The expression test18 patched, at `0x63b65f30`..`0x63b65f50` inside `0x63b652d0`:

```
VTOTAL = h[sp+0x114] + h[sp+0x10a] + h[sp+0x108] + 0x1000
                                                   ^^^^^^ test18 patched this (-> 0x1140)
```

Of the three addends, `sp+0x108` and `sp+0x10a` are written many times in the function.
**`sp+0x114` is never stored to directly anywhere in its 0x1374 bytes** (gated): its *address*
is passed to callees as an out-parameter. So do `sp+0x116`, `+0xec`, `+0xee` and `+0xf2`.

### Q2 — the filler, and the override

`0x63b74e18` is the callee that fills it:

```
obj = *(GOT + 0x53b4) = 0x643450f8            (channel 5, Wave 23)
r6  = [sp+0x18]                                = the first outgoing stack arg
if (h[obj+0xb0] || h[obj+0xb4]) *r6 = h[obj+0xb0] + h[obj+0xb4]
if (h[obj+0xb2] || h[obj+0xb6]) *r7 = h[obj+0xb2] + h[obj+0xb6]
```

The argument mapping is pinned end to end: the call site at `0x63b65f1e` does
`add r0,sp,#0x114` then `stm.w sp,{r0,r7}`, and `0x63b74e18` pushes six registers (`0x18`
bytes), so its `[sp+0x18]` **is** that argument. `0x63b74c5c`, a sibling filler, carries the
same `0x1000` constant as a `sub.w r3,r3,#0x1000`.

**The store is conditional.** When both halfwords are zero the slot keeps its prior value. They
are zero in the image — and so is the whole object: the first `0x200` bytes are all zero, so
`0x643450f8` lives in **.bss** and the ROM holds no initialiser for it.

So `h[0x643451a8] + h[0x643451ac]` is an **additive bias on VTOTAL, held in RAM, zero by
default** — the same quantity test18 tried to bias, reachable without modifying a single
instruction.

### Q3 — the object

`gotxref.py slot 0x64758c68` gives 42 loads in ~35 functions, all across the receiver/imaging
range `0x63b5xxxx`..`0x63bd6xxx`: a widely shared parameter block. `picxref.py base 0x643450f8`
returns **0** instances — it is reached only through the GOT, which is why no earlier wave saw
it.

### Q4 — nothing in the receiver/imaging code writes it

The first write scan had **no positive control** (zero writes at zero offsets, so a detector that
never fires), and adding displacement tracking through `add`/`sub` changed nothing — 56 reads at
45 offsets, still zero writes. The control came from scanning **sibling GOT slots into the same
.bss region**:

| GOT slot | Points at | Load sites | Reads | Writes |
|---|---|---|---|---|
| `0x64758c68` | obj+0 (this object) | 42 | 61 / 49 offs | **0** |
| `0x647562bc` | obj+0x100 | 27 | 95 / 84 offs | 0 |
| `0x64753c28` | obj+0x500 | 87 | 425 / 358 offs | 0 |
| `0x64759148` | obj+0x1080 | 9 | 31 / 8 offs | **3** |

The last row is the **positive control**: the same detector finds three register-offset stores
(`strb r4,[r2,r1]`) there. So the zeros are now meaningful — across 156 load sites, 581 reads at
491 offsets, this region is **read-only to the receiver/imaging code**.

Two more channels are excluded, each with its own control:

- **Channel 1 (PIC):** `picxref base 0x643450f8` returns 0 instances; `picmap` resolves no site to
  it. Control: `picmap` does resolve the GOT base.
- **Channel 2 (MOVW/MOVT):** zero pairs image-wide produce an address in `0x64345000`..`0x64346000`.
  Control: the same scan finds 127 MOVW/MOVT pairs image-wide, 49 landing in the data region.

**So `obj+0xb0`/`+0xb4` is a dormant hook: read once by `0x63b74e18`, written by nothing this
analysis can reach.** That is a statement about the code, not a proof about runtime — the block is
`.bss`, so something must fill it, by bulk transfer or by a register-offset store whose base a
per-slot tracker cannot attribute. The three pointer hand-offs found were all in `r3`, not the
`r0` of a fill routine.

### Why this matters

test18's finding was that code reverts and data persists. This wave locates a **data** input to
the exact expression test18 biased in code. If the kit can write two halfwords at `0x643451a8`
and `0x643451ac` at the right moment, VTOTAL gains an arbitrary additive bias with no executable
change — which is the one thing known to survive a recording on this camera.

### Next trace

1. **The writer is still unfound, and three channels are now excluded** (PIC, MOVW/MOVT, and the
   GOT slots of this region, each with a control). What remains: a bulk fill whose destination
   register comes from a computed base, or a register-offset store like the control's
   `strb r4,[r2,r1]`. A whole-image scan for stores whose base register traces back to any of the
   12 GOT slots in `0x64345xxx`..`0x64346xxx` would close it.
   **But note the practical asymmetry:** if nothing writes the pair, a RAM poke to it would not be
   overwritten — which makes it a *better* lever, not a worse one. The static case is now strong
   enough to test on camera rather than extend further.
2. Confirm which side of the capture/receiver boundary `sp+0x114` lands on. `rt_t18`/`rt_t40`
   hold 3734 and were invariant across every *capture-side* patch; this wave does not show that
   `0x63b652d0`'s output reaches them.
3. The other out-parameters — `sp+0x116`, `+0xec`, `+0xee`, `+0xf2` — have the same shape and are
   filled by `0x63b74c5c`, `0x63b75b08`, `0x63dbc474`, `0x63dbc3f8`. Map them too.

## Wave 39 — the camera test for the Wave 38 bias: stage 1, read-only

Driver: `research/deep_analysis/scripts/wave39.py` (`selftest` / `plan`). `SELFTEST PASS` (23 gates).
Runner: `linux/vtotal_bias_test.sh`. Kit change: one `DUMP` range, `vt_bias_obj`.

### Why the experiment measures before it perturbs

`0x63b74e18` **replaces** VTOTAL's first addend; it does not add to it. Writing `h[obj+0xb0] = N`
does not make VTOTAL `normal + N` — it makes the first addend exactly `N`. The normal value of
`sp+0x114` is a stack slot, invisible to a RAM dump, so **the effect of a write is not predictable
from the image**. Writing blind could set VTOTAL to any value, including one that needs a battery
pull to clear. Hence two stages.

### Stage 1 (shipped)

A new read-only range in the kit's dump library:

```c
{"vt_bias_obj", 0x643450f8u, 0x100u},   /* .bss, *(r9+0x53b4) with r9 = 0x647538b4 */
```

`N_DUMP` 24 → 25. The dump writes nothing to the camera. It reports the live halfwords at
`+0xb0`/`+0xb2`/`+0xb4`/`+0xb6`, and `rt_t18`/`rt_t40` (the receiver VTOTAL, 3734 stock) were
already in the table.

Reading the result:

- **all four zero** → the pair is dormant live as well as in ROM, `0x63b74e18` skips its store,
  and nothing maintains these fields. Stage 2 is worth building.
- **any non-zero** → something does fill the object, so Wave 38's "written by nothing on any
  channel" bound is incomplete. Find the writer first; stage 2 must preserve the live value.

### Stage 2 (specified, deliberately not shipped)

Set `h[obj+0xb0] = N`, `h[obj+0xb4] = 0`, dump `rt_t18`/`rt_t40` again. The informative quantity
is the delta:

```
VTOTAL_after - VTOTAL_before  =  N - h[sp+0x114]_normal
```

One run both proves the chain is live and measures the addend's normal value. If VTOTAL does not
move at all, this path does not feed `rt_t18`/`rt_t40` and the Wave 38 lever is capture-side —
which is the open caveat Wave 38 recorded.

### Build provenance, and a repo finding

`libJit_m3og_dump.so` was rebuilt with the kit's own pinned toolchain (`ziglang` 0.13.0 from the
project venv) and the kit's exact flags. New SHA-256
`8bcb061bdd345844476a126fc381eb031c7838f82b9d62b8f828578eedea532b`, 37456 bytes (+32), still
inside the 65520-byte single-packet limit; `m3og.py`'s declared hash was updated to match.

**The control for that build:** rebuilding the *unmodified* source reproduced the committed
`libJit_m3og_dump.so` **bit for bit**, and its hash matched the one declared in `m3og.py`. So the
toolchain is right and the only difference in the new library is this change.

That control also turned up something worth recording: of the 29 committed libraries, **only 8
reproduce from the committed source** — `dump`, `putback`, `test19`..`test24`. The other 21,
`test1`..`test18`, `norestart`, `nocheck` and `dfelog`, do not, and building from the
`.pre_test19` sources reproduces only 1, so a stale source is not the explanation; they were
evidently built with an earlier `zig`. **`libJit_m3og_test18.so` is therefore a binary that
cannot be reproduced from this repo at this zig version** — worth knowing before test18's result
is cited again, though it does not affect what that run measured.

### Validation performed

- `m3og.py --selftest`: **0 failed**, including its own gate "every step's library is the pinned
  build and fits one packet", which checks the updated hash.
- `m3og.py dump --dry-run`: sends the new 37456-byte library with the new hash.
- The built library contains **no FP/SIMD instruction** (the kit's flags exist because the core
  may lack NEON). Positive control in `wave39.py`: the same scanner finds >1000 FP mnemonics in
  the camera's own code at `0x63cc6000`, with one pinned instance (`vpush {d8}` at `0x63cca9e0`).
  `0x637a0000`, the SGC code, has none at all — which is why the control names a region instead of
  assuming one.
- `wave39.py` gates the design entry, that the 24 pre-existing ranges survive, the library's
  embedded address and name, the declared-hash match, and a decoy-address negative control.
- The runner's `--decode` parser was tested on synthetic result files in the dump's exact format
  (`== mem <name> va .. len ..`, `0xVA <hex>`, `== end`) for all three branches: all-zero,
  non-zero, and a pre-Wave-39 library with the range absent.

### Not validated

`emu_m3og.py`, the kit's Unicorn harness, needs `windows/tools/modding/designs/og_m3_v2.json` and
an extracted firmware tree under `work/extracted/`, neither of which is in this repo. So the
library has **not** been run, even emulated. What is checked is the design, the build, the
instruction-set constraint, the packet size, and the kit's own selftest.

### Wave 39 run 1 (2026-12-07): the result read-back stalled — a known flake, not the change

First `--go` of stage 1. Everything up to the read-back worked: the camera took the library and
loaded it (`status 0x00000000`), the known-answer `DeviceInfo.xml` check passed, and the library
was confirmed deleted afterwards. The **result read-back** then stalled and the step stopped:

```
StopTest: service answer stalled at 706510 of 353767 bytes
```

**This is pre-existing and intermittent, not caused by the Wave 39 change.** From the session
folders under `windows/camera_private/`:

| Session | Library | Outcome |
|---|---|---|
| `M3K2_20261204T160324Z_dump` | stock, 37424 bytes | **same stall**, `434176 of 350952` |
| `M3K2_20261204T160423Z_dump` | stock, 37424 bytes | **completed**, 351442-byte result |
| `M3K2_20261207T041416Z_dump` | Wave 39, 37456 bytes | same stall, `706510 of 353767` |

The stock library hit the identical failure on 4 December and the retry **one minute later
completed**. So the remedy is to run the step again.

What the transcript actually shows, which the error message obscures: the payload arrived
**exactly 512 bytes short** — 85 reads of 4096, then 3584, then 1511, totalling 353255 against a
declared 353767 — followed by nine zero-length reads. The `got` figure in the message
(`706510 ≈ 2 × 353255`) is an over-count in the reader's accounting, not bytes on the wire; it is
misleading to read it as "more data than expected".

Two practical notes for the next run:

- The failed run unmounted without deleting `/tmp_network/m3og_result.txt`, so a retry may find a
  stale result file. The 4 December retry was not blocked by this, but if the preflight check
  ("no library, no result file, not busy") fails, that is why.
- The five stalls were 15 s apart in this run (75 s of waiting) versus instant on 4 December, so a
  stalled run may sit for over a minute before it gives up.

No conclusion about `vt_bias_obj` yet: the dump never returned. The experiment is unchanged.

### Wave 39 run 2 (2026-12-07): stage 1 SUCCEEDED — the bias pair is dormant live

Session `windows/camera_private/M3K2_20261207T041816Z_dump`, `Stage dump: completed`, result
352408 bytes, `VERDICT READY (stock)`, identity 3 same / 0 differ. The retry worked, as the
4 December precedent predicted.

**The answer, read from `mem_vt_bias_obj_0x643450f8.bin` (256 bytes, live):**

| Field | Live value |
|---|---|
| `+0xb0` | **0** |
| `+0xb2` | **0** |
| `+0xb4` | **0** |
| `+0xb6` | **0** |

All four zero, live exactly as in ROM. So `0x63b74e18` takes its `cbnz`-guarded skip and never
stores: **the pair is dormant on a running camera.**

**And the object is not empty: 52 of its 256 bytes are non-zero.** That matters more than the
zeros do. It means the subsystem owning `0x643450f8` is live and populated at runtime — these
four fields are *dormant*, not dead memory in an unused structure. It also settles the `.bss`
question Wave 38 left open: something does fill this object (so "written by nothing on any
channel" was a bound on the analysis, not on the firmware), yet it leaves `+0xb0`..`+0xb6` at
zero.

Live layout, for the record:

```
+0x00: 00000000 00000000 56003020 30202030      +0x80: 00000000 00000000 00000000 00000000
+0x10: 00000000 00020002 001000ff 00020100      +0x90: 01010201 00000000 00000000 00000000
+0x20: 0300000e 00008403 7805a219 00000000      +0xa0: 002a0000 00010000 00000000 00000000
+0x30: 00040004 00040004 00040004 00000000      +0xb0: 00000000 00000000 00000000 00000000
+0x40: 40201008 20083010 3d000000 00000000      +0xc0..+0xd0: all zero
+0x50: 00021000 00000000 00000000 00000101      +0xe0: 01000000 00000000 00340038 00000000
+0x60..+0x70: all zero                          +0xf0: 00000000 00000000 00070000 00200060
```

**Supporting reads from the same session:**

- `rt_t18` and `rt_t40` each hold **3734 at ten offsets** (`+0x1a4`, `+0x1d8`, `+0x20c`, `+0x240`,
  `+0x274`, `+0x2a8`, `+0x2dc`, `+0x310`, `+0x378`, `+0x5b4`) — the stock receiver VTOTAL, where
  the project has always said it is.
- The live code at the test18 site is **stock**: `mem_vtotal_bias_0x63b65f48.bin` begins
  `01f58051` = `add.w r1, r1, #0x1000`. No leftover patch is confounding the reading.
- Worth noting for later: the dump's own line "Last frame before USB: frame 41.708 ms
  (cycle 455 x 3300)" gives the live drive as **H455 × V3300**, not 3734. The 3734 in
  `rt_t18`/`rt_t40` is a table entry for a mode, not the V count of the frame running at dump
  time. Any stage-2 comparison must read the same quantity before and after.

**Verdict: stage 1 gives stage 2 a green light** — on the dormancy question. Nothing in the
firmware is maintaining the pair, so a RAM write to `+0xb0` should not be overwritten.

### Two bugs in `linux/vtotal_bias_test.sh`, fixed

Both cost a run of failed commands and were mine:

1. **Path resolution.** The script `cd`s to its own directory, so a relative path typed by the
   user resolved against `linux/` instead of their shell's cwd. It now saves `$PWD` first and
   resolves user paths against it, so `--decode` works from anywhere.
2. **Wrong source of truth.** The decoder re-parsed the dump *text*, when the kit also extracts
   every `DUMP` range to its own `.bin` in the session folder. It now prefers
   `mem_vt_bias_obj_0x643450f8.bin` (new `linux/decode_vt_bias.py`) and falls back to the text
   only if that file is absent. `--decode` now accepts either the session folder or the
   `m3og_result.txt` inside it.

Tested on the real session in all four forms: file path and folder path, from `linux/` and from
the repo root, plus the pre-Wave-39 fallback branch.

### Stage 2's safety interlock, now that the live values are known

The kit verifies a block's stock bytes before writing. A stage-2 block should therefore be
**narrow**: 8 bytes at `0x643451a8` (`+0xb0`..`+0xb7`) with stock = eight zero bytes. That turns
the kit's own verification into the interlock — if those fields are ever non-zero on a future
boot, the write refuses by itself rather than clobbering live state. A wide block over the whole
object would be wrong: 52 of its bytes are live and will vary.

## Wave 40: stage 2 built — a two-byte RAM write on the VTOTAL bias, with an interlock

Stage 1 licensed this: the bias pair is dormant on a running camera, in an object that is
otherwise live. Stage 2 sets the first halfword and re-reads VTOTAL.

**The design.** Two new kit levels, neither touching a design block:

| Level | Step | What it does |
|---|---|---|
| 44 | `vtbias` | writes 320 to the halfword at `0x643451a8`, two bytes, read back |
| 45 | `vtbias_off` | writes zeros back — the undo |

320 is deliberately test18's bias, so the two experiments are comparable.

These follow the `GUARD_ONLY` pattern (`norestart`/`nocheck`/`dfelog`), not the block machinery:
`m3og_design.h` is generated from a JSON that does not live in this repo, so adding a 25th column
to every block's `poff[24]`/`npatch[24]` was not an option. A single-purpose level needs no
design change beyond one `#define`.

**The interlock.** Level 44 refuses unless all eight bytes at `0x643451a8` are still zero. This
is the safety property stage 1 made available: if a future build or boot ever fills those fields,
the write declines instead of destroying live state. The write is read back, and rolled back to
the original bytes if the read-back disagrees. Level 45 has no such check — its job is to restore
zeros. Only ever **two** bytes are written.

**Undoing it.** RAM only; nothing is flashed. `vtbias_off`, a restart or a battery pull all clear
it. The kit's `putback` does **not** — it restores design blocks, and this is not one. That is
stated in the step's own description text, which the kit prints before writing.

> **Wave 47 correction (2026-12-07): the claim above that "a restart or a battery pull" clears the
> write is WRONG, and every copy of it in the kit has been fixed.** The write was read back as 320
> on two boots after the one it was made in, the second after a 10-second battery pull. `vtbias_off`
> is the only reliable undo. See Wave 47.

**What it can and cannot establish.** The filler **replaces** the addend rather than adding to
it, and the addend's normal value is a stack slot (`sp+0x114`) no dump can see. So

```
VTOTAL_after - VTOTAL_before  =  320 - (that unknown normal value)
```

The delta is the measurement, and it also recovers the hidden stack value. If VTOTAL lands far
from 3734 the sensor drive may not run; that is recoverable by a battery pull.

### Verification

`research/deep_analysis/scripts/wave40.py` — **37 gates, all PASS**, plus a separate `diffbuild`
mode (2/2). It re-derives from the firmware that the GOT slot still holds the object, that
`VTBIAS_VA` is that object + `0xb0`, and that test18's `0x1000` is still at its site; checks the
source for the interlock, the read-back, the rollback and the two-byte bound; and checks both
libraries for packet fit, declared hashes, and zero FP/SIMD.

`m3og.py --selftest`: **0 failed**, including the two new steps' simulated sessions. This needed
a `canned_result` branch mirroring `write_level`'s output, and `vtbias_off`'s expected outcome
over a stock camera is `NOTHING TO DO` (its fields are already zero), which is what the kit
reports.

**Controls that earned their place:**

- **Stage 1's dump library is byte-identical after this change** (`8bcb061b…`). The levels are
  compile-time isolated, so the already-validated level-1 library is untouched.
- **`diffbuild`**: the committed `vtbias` library rebuilds bit for bit, and moving `VTBIAS_VA` by
  `0x100` changes it. This is what actually pins the address.
- **`--compare` tested on synthetic sessions** across all three branches before the user relies
  on it: VTOTAL moved (it recovered a planted addend of 1200 from a −880 delta), write took but
  VTOTAL unmoved (reports the lever inert), and write never took (reported distinctly).

**Two of my gates were wrong, not the code, and both were fixed rather than loosened:**

1. *"the library embeds the bias address as a little-endian word"* — **false premise**. This
   toolchain emits no `movw/movt` at all and no literal-pool entry for it; the constant is
   assembled arithmetically. The control that showed this was the gate's own fault rather than a
   missing address: **`libJit_m3og_dfelog.so`, which the camera has already run, likewise contains
   no literal for its own target address.** Replaced with the inverted gate plus that control, and
   `diffbuild` added to pin the address properly. Note the contrast with Wave 39's passing
   "OBJ embedded as LE word" gate — true there because the dump's `struct range` table holds the
   VA as *data*; a write level materialises it in *code*.
2. *the FP/SIMD positive control* — two separate mistakes of mine. I disassembled the firmware in
   `CS_MODE_ARM` (it is Thumb-2; the pinned `vpush {d8}` decoded as `blhi`), and I used a `0x8000`
   probe window where Wave 39 used `0x80000`, giving 8 hits against an expected 1000+. With Thumb
   and the right window: 1458. The library scan stays `CS_MODE_ARM`, which is correct — it is
   built `-marm`.

**A repo hazard worth recording:** running `bash build_m3og.sh` rebuilds *every* level and so
overwrote 22 committed `.so` files that do not reproduce at zig 0.13.0 (the known integrity
finding). I restored them with `git checkout`; `libJit_m3og_dump.so` was not among them, having
reproduced bit for bit. **Rebuild selectively, or restore afterwards.**

### `linux/vtotal_bias_stage2.sh`

Each camera interaction is a separate, explicit subcommand rather than an automated sequence:
`--dry-run`, `--baseline`, `--write`, `--after`, `--compare`, `--off`, `--build`. Every step that
touches the camera first runs `wave40.py selftest` and refuses unless it prints `SELFTEST PASS`.
`--compare` reads the two most recent dump sessions and prints the delta. Both of the stage-1
runner's bugs are already avoided here: it resolves user paths against `$CALLER_PWD`, and it
reads the kit's extracted `.bin` files rather than re-parsing dump text.

### Wave 40 run 1 (2026-12-07): the write works, the interlock works, and two things change the protocol

Six sessions. Read in order they are decisive even though two of them stalled.

| Session | Step | Outcome |
|---|---|---|
| `043521Z_dump` | dump | **completed** — baseline: bias `0`, VTOTAL `3734` in all ten slots, code stock |
| `043606Z_vtbias` | vtbias | stalled on read-back, **no result file** |
| `043646Z_vtbias` | vtbias | **completed** — `bias fields before: 4001…`, **NOT DONE: not all zero** |
| `043734Z_vtbias` | vtbias | **completed** — before all zero, after `4001`, **DONE** |
| `043801Z_dump` | dump | stalled on read-back |
| `043943Z_vtbias` | vtbias | interrupted by the user |

**The write mechanism is sound.** `043734` wrote `0x0140` = 320 to `0x643451a8` and read it back:
`DONE: 0x00000002 bytes written in 0x00000001 runs, each read back`.

**The interlock fired on real hardware.** `043646` found `4001 0000 0000 0000` already there and
refused. That value came from `043606`, the session that produced *no result file* — so **the
write had already happened** even though the read-back stalled. Worth remembering: the write
completes before the result is read, so a stall does not mean the write did not happen.

**Two findings that change the protocol:**

1. **A re-plug clears the write.** The bias survived from `043606` to `043646`, 40 s and one whole
   session later. By `043734` it read zero again, the camera having been re-plugged in between.
   So the write and the measurement must be in the **same power cycle**. This is expected for a
   RAM-only write, but it is now measured rather than assumed.
2. **An immediate re-read would prove nothing.** The runtime tables are only rebuilt when the
   camera reconfigures the drive — docs/01 records that test18 was judged from a dump taken
   **after recording**. So something must make the generator re-run while the bias is in place.
   The protocol now says: write, then record a short clip, then check.

**The stall is not a size effect.** I thought it might be, since the 352 KB dumps stalled and the
32 KB `vtbias` results completed — but `043606` stalled with a ~32 KB result too. It is
intermittent at both sizes. Retrying the step is still the remedy.

### Levels 44/45 now report the live VTOTAL themselves

Both levels print the ten VTOTAL slots of `rt_t18` and `rt_t40` either side of the write, so the
measurement rides in the step's own ~32 KB result and no 352 KB dump is needed at all. The
refusal arm prints them too — which makes a second `vtbias` run the natural "check" step: it
refuses (proving the bias survived) *and* reports the current VTOTAL.

New gates in `wave40.py` (**44 total, all PASS**): both table addresses agree with the kit's own
dump ranges, the ten slot offsets are in the source, the readout runs on both sides, and — the
control that matters — **those ten offsets really do read 3734 in the live baseline dump**, while
offsets shifted by two bytes read `0`. `diffbuild` still passes. `m3og.py --selftest`: 0 failed.

Only `libJit_m3og_vtbias.so` and `libJit_m3og_vtbias_off.so` were rebuilt, so the Wave 40 repo
hazard was avoided this time: no committed library that fails to reproduce was touched.

**One bug of mine, found by its own crash:** the new negative-control gate bound its result to
`off`, shadowing the `vtbias_off` library bytes, so the later FP scan was handed a list of
integers. Renamed.

### Wave 40 run 2 (2026-12-07): the data write PERSISTS — and VTOTAL did not move

Three completed sessions, in order:

| Session | Step | Bias before | Outcome | VTOTAL (ten slots, both tables) |
|---|---|---|---|---|
| `044710Z_vtbias` | vtbias | `0000…` | **DONE**, after `4001` | `0x0e96` before **and** after |
| `044754Z_vtbias` | vtbias | **`4001…`** | NOT DONE (refused) | `0x0e96` |
| `044823Z_vtbias_off` | vtbias_off | `4001…` | **DONE**, after `0000` | `0x0e96` |

**Result 1 — the data write persists across a session boundary.** `044754` found `4001` still in
place 44 seconds later, after the camera had left service mode, returned as mass storage, and
been taken into service mode again. **This is the thing test18 could not do.** test18's *code*
patch was restored by the camera; this *data* write is not. docs/01's decisive comparison — data
persists, code reverts — now holds for the bias object specifically, which was the entire reason
Wave 38 went looking for a data-resident lever.

**Result 2 — the undo works.** `044823` took `4001` back to `0000` and read it back.

**Result 3 — VTOTAL did not move.** All ten slots of both `rt_t18` and `rt_t40` read `0x0e96`
(3734) in every session, before and after every write.

**Result 3 is not yet interpretable, and it is important not to over-read it.** The bias is only
consumed when the generator `0x63b652d0` runs, and those tables are only rewritten then. Nothing
in these three sessions shows the generator having run while the bias was set: the camera was in
service mode or mass-storage mode throughout, and the three runs are 44 s and 29 s apart, which
is too tight for an exit to movie mode and a recording. So the honest reading is:

- **Established:** the write lands, reads back, survives a service-mode round trip, and undoes.
- **Not established:** whether a bias in place *while the drive is reconfigured* reaches VTOTAL.
  An unchanged table is the expected output either way until the generator re-runs.

This is the same trap Wave 33 and Wave 37 fell into from the other side — reading a quantity that
reports a computation rather than the computation itself. An unchanged `rt_t18` here is evidence
about the *table*, not yet about the *lever*.

**The structural tension to solve next.** The write can only be made in service mode; the
generator only runs in normal camera operation; and returning to service mode afterwards may need
a re-plug, which clears RAM (Wave 40 run 1). The window that run 2 proves exists —
service → mass storage → service, with RAM intact — is the window a recording has to fit inside.
Whether a clip can be recorded without a re-plug is a question about camera handling, not
firmware, and it decides whether this route is testable at all by this method.

Two further notes:

- The `vtbias` result does **not** carry the camera log or the "last frame" line; those belong to
  the dump level's reporting. So the result file itself cannot confirm whether a recording
  happened. If the levels should answer that question themselves, they need the dump's frame
  readout added.
- `044629Z_vtbias` failed with "the camera did not come back as a service device", the same mode
  I had logged on 4 December. It is a third intermittent failure mode, distinct from the
  read-back stall.

### Wave 40 run 3 (2026-12-07): a clip WAS recorded — and my instrument was too narrow

The user confirms a clip was recorded between `044710Z_vtbias` (the write) and `044754Z_vtbias`
(the check). So the premise of run 2's caveat is settled: **the bias was in place while the camera
recorded**, and `044754`'s refusal proves it was still `4001` afterwards. That is a stronger
result than run 2 could claim — the data write survives not just a service-mode round trip but an
actual recording.

**But the measurement I printed was ten halfwords, and that is not enough to close the question.**
Those ten slots hold 3734. The dump's own frame line reads `cycle 455 x 3300` — the live drive is
**V3300**, not 3734 — and 3300 sits elsewhere in the same table (`rt_t18 +0x52c`, `+0x52e`). So
the ten slots are a mode-table entry that the recorded mode need not touch. Their staying at 3734
is consistent both with an inert lever and with a live lever writing a different row. **This was
my error of instrument design, not a camera result:** I pinned ten offsets from Wave 39 and read
only those, when the table has 1222 halfwords and the relevant row was never identified.

**The fix is to compare everything, and the noise floor turns out to be almost zero.** Two
independent dumps of a stock camera (`041816Z_dump` and `043521Z_dump`) were compared across all
52 extracted ranges:

| | |
|---|---|
| ranges byte-identical | **49 of 52** |
| `sync_stamps` | 71 of 1248 bytes differ (free-running timestamps) |
| `cam_core_state` | 31 of 15616 bytes differ |
| `image_page` | 6 of 4096 bytes differ (live pixel data) |

`rt_t18`, `rt_t40` and `vt_bias_obj` are **byte-identical between independent sessions**. So
outside those three volatile ranges, any difference whatsoever is signal. This makes a full dump a
far better instrument than the ten slots: it would catch a VTOTAL change in *any* row, and also
in `timing_*`, `size_*`, `readout_*`, `pin_param_table` and the rest.

`linux/diff_dump.py` (new, with its own `--selftest` gating exactly this noise floor) diffs every
range of two sessions, separates the three known-volatile ranges from real signal, and refuses a
self-comparison. Wired into the runner as `--diff`, which defaults the baseline to `043521Z_dump`
and will not auto-select that same session as the "after".

**So the state of the question is:** the write lands, reads back, persists through a recording,
and undoes cleanly — all established. Whether it reaches VTOTAL is **still open**, because the
only post-recording measurement taken so far covered ten of 1222 halfwords in a row the recorded
mode need not use. The next run is `--write`, record, `--after` (a full dump), `--diff`.

### Wave 41 (2026-12-07): `rt_t18` is a 47 x 52 mode table, and the live V is not the column we read

Wave 40 run 3 ended with the instrument discredited but not replaced: ten pinned halfword offsets
held 3734 while the camera's own transcript reported the live drive as `cycle 455 x 3300`, and
3300 sat somewhere else in the same range. This wave read the structure instead of guessing at
offsets, and the answer is unambiguous.

**`rt_t18` (`0x641fece8`) and `rt_t40` (`0x641ff674`) are each exactly 2444 bytes, and
2444 = 47 x 52 with no remainder.** Decoded as 47 rows of 26 little-endian halfwords from byte 0,
every repeating value in the dump lines up in a column:

| | |
|---|---|
| `c1 c3 c5 c17 c20 c23` | zero in all 47 rows |
| `c15 == c16 == 4096` | in all 47 rows |
| `c22 == 513` | in all 47 rows |
| `c12 == c13` | in all 47 rows — the drive V, duplicated |
| `c2` | the per-mode-group V: 2987, 3734, 3236, 3129, 9245, 7965, 4530, 5689, 6827 |
| `c0` | the mode base constant — **4758** for 24p/NTSC |

**And the columns reproduce a derivation the project got from the code.** docs/01 records that
`FUN_63b74f28` selects base `0x1296` (4758) in 24p/NTSC and computes `VTOTAL = 4758 − 0x400 =
3734`, with a sibling `3478 = 4758 − 0x500`. Eight rows carry 4758 in `c0`, and in every one of
them `c2 = 3734` and `c21 = 3478`, exactly. Two independent routes — a literal scan of the
disassembly in 2026-11, and a blind column decode of a live dump now — agree on the same
arithmetic, which is the strongest confirmation available that the decode is right and that `c2`
is the quantity the project has always called the receiver VTOTAL.

That the two tables are adjacent is not a coincidence either: `rt_t40 - rt_t18 = 0x98c = 2444`,
and `rt_t14` (`0x64200000`) sits one further table along at `rt_t40 + 0x98c`. Each has exactly one
pointer anywhere in the image (`rt_t18` at `0x647594cc` = GOT+`0x5c18`, `rt_t40` at GOT+`0x289c`,
`rt_t14` at GOT+`0x494c`), and `gotxref` finds the `rt_t18` slot loaded at exactly one site:
`0x637b2df4`, inside `0x637b2dc0`. The other two slots are loaded in that same function
(`0x637b2de2` and `0x637b2e2e`), and all three are pushed onto the stack as arguments to one
registration call at `0x637b2e44` → `0x637b4a2c`. So they are registered together, as a family of
same-shaped tables.

**The two consequences for the experiment:**

1. **The ten Wave 39 offsets are one column of ten rows** — `c2` of rows 8, 9, 10, 11, 12, 13,
   14, 15, 17 and 28 — not ten independent VTOTAL slots. Reading them is reading one quantity.
2. **The live frame's V is a different column of a different row.** V3300 occurs in `rt_t18`
   **only** at `r25 c12` and `r25 c13`, and nowhere in `c2` at all; row 25's own `c2` is 3236. So
   `c2` and the drive V are different quantities, and the Wave 39 instrument could not have
   answered the question whichever way it read. Run 3 called this an error of instrument design;
   it was worse than that — the instrument was pointed at the wrong column.

`rt_t18` is a genuine runtime product, not a RAM copy of a ROM table: neither the full 2444 bytes
nor any single row of it appears anywhere in `av-cam.bin`. It is byte-identical across independent
sessions because the generator is deterministic, which is exactly what makes it a usable
instrument.

#### But the generator does not write `rt_t18` — it writes its fourth argument

Tracing the store, not the value. In `0x63b652d0`, `r4 = r3` at `0x63b652ea` (the fourth
argument) and is never reassigned — the one apparent later write, `ldr r4,[r5,r3]` at
`0x63b65bb4`, is a literal-pool word misdecoded by a linear sweep, not an instruction; it is the
`0xbee5ca` that `0x63b652d8` loads. The computed VTOTAL goes to that struct:

```
[r4+0x4e] = h[sp+0x114]                  <-- the bias-fed addend itself, raw
[r4+0x50] = h[sp+0x116]                  <-- the second one
[r4+0x56] = [r4+0x58] = 0x1000           <-- the baseline, stored as data
[r4+0x5a] [r4+0x5c] [r4+0x5e] [r4+0x60]  <-- the other addends
[r4+0x72] = [r4+0x76] = X1 + A1 + B1 + 0x1000     uxth
[r4+0x74] = [r4+0x78] = X2 + A2 + B2 + 0x1000     uxth
```

The second block at `0x63b660f0`..`0x63b661c6` is the same code with the two halves exchanged, and
the two paths join at `0x63b661bc`, which is where `+0x76`/`+0x78` are written. `0x63b652d0`
stores through `r4` at 64 distinct offsets up to `+0x1b0`, and its sole caller — `0x63b7086c`,
inside `0x63b70xxx` — does `add.w r0, r4, #0x1b2` a few instructions later. **So the destination is
a caller-supplied descriptor of at least `0x1b2` bytes, not a 52-byte row of a mode table.**

This matters for how a null result must be read:

- **A change in `rt_t18`/`rt_t40` after a biased recording is sufficient** evidence the lever
  works.
- **No change is not evidence it failed.** `rt_t18` is downstream of the generator by at least one
  copy, and that copy is unproven. The project has never shown that `0x63b652d0`'s output reaches
  these tables — Wave 38's own "next trace" item 2 asked exactly this and it is still open.

The direct instrument would be the descriptor itself: `+0x72`/`+0x74` is literally the quantity the
bias feeds, and `+0x4e` would show the bias arriving. Finding that struct's runtime address is one
more level of tracing through `0x63b70xxx`, and is the obvious next static wave.

#### New tooling

`linux/rt_table.py`, with a 37-gate selftest, all passing:

- both tables, in both reference stock dumps, are 2444 bytes and decode to 47 rows;
- the ten Wave 39 offsets map to exactly `(row, c2)` for the ten rows above, and all read 3734;
- `c12 == c13`, the six zero columns, and `c15/c16/c22` hold in every row of every table of both
  sessions;
- `rt_t18` and `rt_t40` differ **only** in `c6, c7, c21, c25` (`c6:c7` is one 32-bit field), which
  is why both held 3734 at the same ten offsets;
- the eight rows holding base 4758 in `c0` all satisfy `c2 = c0 − 0x400` and `c21 = c0 − 0x500`;
- the control that matters: each session's own transcript line is parsed, gives `(455, 3300)`,
  and V3300 is found at `r25 c12`/`c13` **and nowhere else**, never in `c2`, with `r25 c2 = 3236`;
- negative controls: shifting the row base by two bytes breaks `c12 == c13`, and a 50- or 54-byte
  row does not hold the invariants. The alignment and stride are not arbitrary.

`linux/diff_dump.py` now reports `rt_t18`/`rt_t40` differences as `(row, column)` with the column's
meaning, keeps the ten Wave 39 offsets as a continuity line, prints each session's own last-frame
geometry, and folds `rt_table.py`'s gates into its `--selftest`. `vtotal_bias_stage2.sh` gains
`--table`, which prints one session's decoded table or the changed cells of two.

`wave40.py selftest`: 44 passed, 0 failed, unchanged. No library was rebuilt.

#### Two sessions from after run 3, not previously read

- `045532Z_vtbias` — failed at the unmount with `USBError: No such device`. Nothing was sent.
- `045611Z_vtbias` — the library **was** sent and run (`write_status 0`, `/tmp/jiritsu/libJit.so`
  confirmed deleted), the 32435-byte result **was** read back in full after one 15 s stall, and the
  work area was unmounted — and then the run was interrupted (`KeyboardInterrupt`) before the
  result was written to disk. So the write almost certainly happened, with the bias at `0000`
  beforehand and the interlock therefore satisfied, but **the result text is lost**: the transcript
  records only the first twelve bytes of each 4 KB chunk. Nothing from that run is measurable.

So the pending camera run is unchanged, and begins from whatever state the camera is in now: a
power cycle since then would have cleared the write, and `--write` reports the before-state either
way.

### Wave 42 (2026-12-07): three runs lost to one bug in the reader, and the stale file it left behind

Three camera runs in a row produced nothing, and the cause is in our own code, not the camera.

| Session | Step | Outcome |
|---|---|---|
| `150015Z_vtbias` | vtbias | library sent and loaded (`write_status 0`, `libJit.so` deleted), then `stalled at 58514 of 32329 bytes` |
| `150222Z_dump` | dump | USB timeout during authentication — the known flake, nothing sent |
| `150233Z_dump` | dump | mounted, known-answer read passed, then `stalled at 56466 of 32329 bytes` — and **`library_sent: false`** |

**What actually happened in `150015`.** The helper ran and wrote a 32329-byte result. The camera
sent it; the host's first 4096-byte read timed out after 15 s and libusb cancelled that transfer,
so the chunk was lost. The remaining 28233 bytes arrived in seven reads. The part was then 4096
bytes short, so the loop asked five more times, each timing out, and gave up. **`read_service_answer`
then threw those 28233 bytes away** — the session folder has a manifest and a transcript and no
result. So we do not know whether the write landed or the interlock refused, even though the
helper certainly ran.

**And `56466 of 32329` was never the camera over-sending.** The arithmetic in the message was
wrong: `len(out) + got` double-counts, because `out` already holds the current part. The real
numbers are **28233 of 32329** in `150233` and **29257 of 32329** in `150015`. The printed figure
being nearly twice the declared total is what made this look like a camera fault.

**Why the third run never even sent its library.** `150015` left its 32329-byte result on the
camera at `../../tmp_network/m3og_result.txt`. `m3og.steps()` opens with a pre-flight that reads
any stale result, saves it, and deletes it — but the read raised from inside `read()` **before**
the save and the delete. So the step died in the pre-flight, the file stayed, and the next run was
set up to trip over the same file again. One lost chunk in `150015` was enough to block every
run after it.

#### Three fixes, with gates

1. **A stalled read no longer discards what arrived.** The partial bytes ride on the `StopTest` as
   `.partial`, and `Session.__exit__` writes them to the session folder as `partial_answer.txt`.
   A stalled read genuinely cannot be resumed — the cancelled transfer's bytes are gone — but a
   32329-byte text answer that is 4096 bytes short is still most of a measurement.
2. **The message now reports the honest count.** `len(out)`, not `len(out) + got`.
3. **A stalled read of a *stale* result no longer ends the run.** The pre-flight catches it, saves
   whatever arrived as `old_result_0.txt`, deletes the file anyway, and goes on to send its
   library. The channel is known to survive a stall: in `150233` the `JIRITSU_MOUNT` unmount
   issued right after the five timeouts answered `00000000` on the expected sequence.

`linux/test_partial_answer.py`, 8 gates, all passing. It drives the real `read_service_answer`
with a fake driver that loses chunk 0 of a 32329-byte body — the exact 2026-12-07 shape — and
gates the honest `28233 of 32329`, the absence of the double-counted `56466`, the partial bytes on
the exception and in `partial_answer.txt`, that a stop rule is still a clean end, a negative
control that a completed stage saves no partial, and a positive control that a whole answer still
arrives whole. The eighth gate drives the real `m3og.steps()` with a stalling read of the stale
result path and requires `library_sent is True`, the file deleted, `old_result_0.txt` saved, and
`Checks passed` said — all four of which fail before the fix.

`m3og.py --selftest`: 0 failed, unchanged. `wave40.py selftest`: 44 passed, 0 failed.
`vtotal_bias_stage2.sh` now runs the salvage gates in `verify()`, before every camera step.

#### What is recoverable on the camera right now

`150015`'s 32329-byte result should **still be** at `../../tmp_network/m3og_result.txt`:
`150233` raised before deleting it, and that path is a RAM tmpfs, so its survival also means the
camera has not been restarted since. With the pre-flight fix, the next step of any kind will read
it, save it as `old_result_0.txt` and delete it — recovering `150015`'s measurement, including
whether the bias write landed. If the camera has been power-cycled since, the file is gone and so
is the write, and the sequence starts again from `--write`.

### Wave 43 (2026-12-07): the salvage worked, the write is 10 hours old, and the slowness was ours

`151128Z_vtbias` **completed** — the first clean finish since `044823` — and it answered three
things at once.

**1. The Wave 42 salvage recovered `150015`'s lost result.** The pre-flight read of the stale file
stalled again, 30281 of 32329 bytes arrived, and this time they were saved as `old_result_0.txt`
and the file was deleted, so the step went on and sent its library. The hole is 2048 bytes at file
offset 4092, holding page hashes, the `tv system` line and three `block` lines. **The bias lines
survived it**, at recovered offset 16105.

**2. `150015` did not write the bias — it refused, because the bias was already set.** The
recovered text reads:

```
== write level 0x2c
bias fields before: 0x643451a8 4001000000000000
vtotal rt_t18 before: 0x0e96 x10
vtotal rt_t40 before: 0x0e96 x10
NOT DONE: the bias fields are not all zero, so something live owns them; nothing is written
```

and `151128` says exactly the same. `4001` little-endian is **320**, the value stage 2 writes. So
the write that is in place now was made by **`045611Z_vtbias`** — the run that was interrupted
before its result reached disk — since `044823Z_vtbias_off` had zeroed the pair and nothing else
ran in between. **The bias has therefore been live since about 04:56 UTC, roughly ten hours, and
the camera has not been power-cycled or re-plugged in that time** (the write is RAM-only, and the
result file's survival in `tmp_network` says the same). What is *not* known is whether the
generator has run in those ten hours — that needs a recording, and no full dump has completed
since the bias went in.

**3. The "45 seconds to a minute a run" was never the mass-storage round trip.** Phase timings
across the last twelve sessions:

| phase | time |
|---|---|
| let go of the Linux mass-storage driver | 0.11 – 0.24 s |
| mass storage → service mode | **1.14 – 1.26 s**, every run |
| the actual work, clean | **0.55 s** |
| tail sleep after the stop request | a flat **3.00 s** |
| **a clean run, end to end** | **4.7 s** (`044710`: 4.79 s, `044823`: 4.72 s) |

Every slow run is explained by the 15-second read timeout alone: one stall = 19.7 s (`044754`),
two = 34.4 s (`043943`), four = 72.5 s (`043801`), six = 94.6 s (`150015`, `150233`, `151128`).
The mass-storage phase is also not optional — the camera exposes the service interface
(`054c:0336`) only after `START_SENSER` goes over the mass-storage interface, so a session has to
begin there. The two 28.8 s and 34.2 s "let go" outliers were `045532`/`045611`, where the camera
had actually been disconnected.

#### What changed

- **The read timeout is now measured, not guessed.** Across every session — 545 parts, 935 reads
  after the first in a part — the slowest gap between consecutive successful reads inside a part
  is **8.8 ms**, the median 0.2 ms, and the slowest first read of a part 33 ms. The flat 15 s was
  about 1700x the worst healthy gap. It is now 15 s for the **first attempt** of a part and 2 s
  for retries (still ~230x the worst healthy gap), so a broken part costs 25 s instead of 90.
- **The 3 s tail sleep is a poll**, same cap, returns as soon as the camera is back as
  `054c:0C02` — in practice milliseconds.
- **A salvaged partial is now status-stripped.** `.partial` is the raw answer and `command()`
  strips the 4-byte status word; the first salvage did not, so `old_result_0.txt` in
  `151128Z_vtbias` carries a 4-byte prefix of its own status word. Later ones will not.

**One fix deliberately not made.** "A non-zero short read ends the transfer" would have cut the
dead waiting to nothing, and it is **wrong on this device**: three archived sessions
(`041416Z_dump`, `043801Z_dump`, `043943Z_vtbias`) contain a non-zero short read followed by more
data in the same part. All three had already stalled, so the rule may hold for healthy transfers,
but the evidence does not support acting on it. Zero-length reads are different and already
handled — successful 352 KB dumps contain exactly ten of them, one every 32 KB.

`linux/test_partial_answer.py` is now 13 gates, all passing, including that the first attempt asks
for the long timeout and no later one does, that the six waits of a broken part total 25 s, that
the tail poll returns immediately when the camera is back and still honours its cap when it is
not, and that a salvaged partial is status-stripped. `m3og.py --selftest`: 0 failed.

#### The run that is still outstanding

The bias is already set, so no `--write` is needed. Record a clip without unplugging or powering
off, then `--after` and `--diff`. If the camera does get restarted first, the bias goes with it
and the sequence starts again from `--write`.

### Wave 44 (2026-12-07): the first real measurement of the lever — and it reads inert

`152137Z_dump` **completed**: 352245 bytes, a full 52-range dump taken with the bias at 320. This
is the measurement the last six waves were building towards.

**The write is confirmed in place by the diff itself:** `vt_bias_obj` differs from the stock
baseline in exactly two bytes, `+0xb0` and `+0xb1`, and the bias halfword reads `0 -> 320`.

**Four ranges changed outside the three known-volatile ones:**

| Range | Bytes differing | Reading |
|---|---|---|
| `vt_bias_obj` (`0x643450f8`) | 2 of 256, at `+0xb0`/`+0xb1` | **the write itself** |
| `enc_state_yc` (`0x64134f20`) | 38 of 128 | movie-mode encoder state |
| `refresh_state` (`0x64354780`) | 9 of 384 | movie-mode refresh state |
| `staging` (`0x64745700`) | 9 of 1856 | movie-mode staging |

The three non-bias ranges are the camera being in 4K24 XAVC S where the baseline was not: this
dump's `sfmc_enc_timing` reports `sig_pass 1` with a live descriptor at `0x11769ce8` —
`fileformat=0x05 -> stream_type=4 (XAVCS_MP4), 3840x2160 @ 24fps, xcheck=PASS` — while
`043521Z`'s reported `sig_pass 0, sig_fail 3`, no descriptor at all. So the camera did configure a
movie drive in the interval.

**And nothing about the drive moved.**

- **`sgc1_param` is byte-identical** — the same SHA-256 as `041816Z`, `043521Z` and
  `20261204T160423Z`. This is the strongest instrument in the kit and it had not been named as
  one: `sgc1_param +0x38`/`+0x3c` is where `m3og` itself reads the `cycle H x V` it prints, so it
  is the hardware's own drive geometry, **independent of `rt_t18`/`rt_t40` entirely**. It reads
  **H455 x V3300** in every dump ever taken, bias or no bias.
- `rt_t18` and `rt_t40`: **zero cells changed**, across all 47 rows x 26 columns of each.
- Every `timing_*`, `size_*`, `readout_*`, `dfe_*` range and `pin_param_table`: byte-identical.

`linux/diff_dump.py` now prints the live drive geometry from `sgc1_param` every run, before the
mode tables, whether it moved or not.

#### What this does and does not establish

**Established.** A 320 bias sat in `0x643451a8` while the camera configured a 4K24 movie drive,
and afterwards the live drive geometry and every table that describes it were byte-identical to
stock. The lever, as written, does not move VTOTAL by any route this dump can see.

**Two gaps remain, and they are not small.**

1. **We cannot show that `0x63b652d0` ran.** Its only call site, `0x63b7086c`, sits on the third
   of at least three guarded branches: `cbz r6` at `0x63b7084e` goes to `0x63b6ed18` instead,
   `ldr r3,[r5,#0x6b4]` then `cbnz r3` goes on to `cmp r3,#1` and `0x63b69920` at `0x63b70886`.
   So the movie-format apply path has siblings, and which one runs for 4K24 XAVC S is unknown. A
   bias on a generator that never ran would produce exactly this result.
2. **Its output goes somewhere no dump range covers.** Wave 41: the computed VTOTAL is stored into
   the fourth argument at `+0x72`/`+0x74`/`+0x76`/`+0x78` of a descriptor at least `0x1b2` bytes
   long, and `+0x4e` holds the bias-fed addend raw. If the bias reached that descriptor and
   something downstream clamped or ignored it, every range we dump would look exactly as it does.

**So the next work is static, and it is well defined:** find the descriptor's runtime address —
`+0x4e` would show the bias arriving and `+0x72` what VTOTAL was computed to be, which separates
"the generator never ran", "it ran and the bias did not reach it" and "it ran, the bias reached it,
and something downstream discarded the result". Those three are indistinguishable from today's
dump and call for completely different responses. Tracing `0x63b70xxx` for the descriptor and for
which branch 4K24 takes is one wave's work and needs no camera.

**One confound to close first, which only the operator can answer:** whether the movie drive was
configured *after* the bias went in at `045611Z` (≈04:56 UTC) or before it. `043521Z` is the last
dump with no encoder descriptor and it predates the write; a clip was recorded around `044710`,
which also predates it. If no movie-mode entry has happened since `045611`, the drive was never
reconfigured with the bias in place and this dump proves nothing about the lever.

### Wave 45 (2026-12-07): the generator is one arm of four, behind a single byte

Wave 44's null is ambiguous in a way worth naming precisely: *a bias on a generator that never ran
looks exactly like a bias that was computed and ignored.* This wave reads the generator's only
call site and finds that the first of those is a live possibility.

`0x63b7081c` is the sole caller of `0x63b652d0`, and it is a function start (`push.w {r4..lr}`).
Its opening is a guarded four-way dispatch:

```
sb = the GOT, 0x647538b4
r3 = *(sb + 0x25a4)      = 0x64616546        two words in the image point here
r6 = BYTE [r3 + 6]       = byte 0x6461654c
if r6 != 0               -> 0x63b6ed18   and 0x63b652d0 NEVER RUNS
m  = [arg1 + 0x6b4]
if m == 0                -> 0x63b652d0   the Path A VTOTAL generator
elif m == 1              -> 0x63b69920
elif m == 2              -> 0x63b6c238
else                     -> nothing at all
```

So **one byte decides whether the Wave 38 lever sits on a live path.** It is `.bss` — the object
reads zero across its whole `0x20` bytes in `av-cam.bin`, so the ROM holds no initialiser and its
live value is unknown. That is precisely the shape of the question Wave 39 answered for the bias
pair itself, and it gets the same answer: **a new read-only `DUMP` range, `mode_sel` at
`0x64616546`, `0x20` bytes.** `+6` is the byte.

The object is widely shared: `gotxref slot 0x64755e58` gives **20 load sites** across
`0x63b63b94`..`0x63bc975c`, so this is a mode word the whole receiver/imaging layer consults, not
a local flag.

#### The descriptor is the same object on every arm — which is the real lead

Worth recording for the next wave, because it collapses four questions into one: `r4`, the
descriptor the generator writes its VTOTAL into, is **argument 4 to both `0x63b6ed18` and
`0x63b652d0`**, and a stack argument to `0x63b69920` and `0x63b6c238`. In `0x63b7081c` it is
`[sp,#0xe4]` — the **sixth argument** (9 registers pushed, `sub sp,#0xbc`, so incoming stack args
start at `sp+0xe0`). So whichever arm runs, the answer lands in the same place, and finding that
one address would read out all four paths at once: `+0x4e` shows the bias arriving raw, and
`+0x72`/`+0x74`/`+0x76`/`+0x78` what VTOTAL was computed to be.

At its caller `0x63bb5574` that argument is the caller's `[sp+0x24]`, a forwarded pointer, so it
is not a static address and one more level of tracing is needed.

**A second lever, noticed in passing and not yet pursued.** At `0x63bb5546`, just before that
call, the caller does `mov.w r2,#0x1000` then `strh.w r2,[r4,#0x74]` — writing **4096 into the
state object as data**, where `0x63b652d0` later reads `h[r5+0x74]`. test18 patched four
instruction immediates of `0x1000` and the camera restored the code. This one is a store into RAM.

#### Verification

`research/deep_analysis/scripts/wave45.py`, **25 gates, all passing**:

- the only two words in the image pointing at the selector object are `0x64707f6c` and the GOT
  slot `0x64755e58`, and that slot holds `0x64616546` — the address was derived, not guessed;
- the object reads zero across `0x20` bytes in ROM, so it is `.bss`;
- the literal the dispatch loads really is the slot displacement `0x25a4`; `0x63b70842` is
  `ldrb r6,[r3,#6]`; `0x63b7084e` is `cbz r6` past the generator's arm; `0x63b7085e` is
  `ldr.w r3,[r5,#0x6b4]`;
- all four arms resolve to the four named functions, and the generator has **exactly one** call
  site in the whole image;
- the generator's `r4` is `mov r4,r3` (argument 4), and the apparent later `ldr r4,[r5,r3]` at
  `0x63b65bb4` is a literal-pool word **the function itself loads** (from `0x63b6558a`) — the
  control for Wave 41's "never reassigned";
- the design declares the range only under `#if LEVEL == 1`, `N_DUMP` is 26 for the dump level and
  25 for the rest, the runner pins the rebuilt library, the old hash is kept so a leftover copy is
  still recognised, and the library fits one upload packet (37484 of 65520).

`wave45.py diffbuild`: the committed dump library **rebuilds bit for bit**, and moving `mode_sel`'s
address by `0x100` changes it — so the address really is baked in.

#### The repo hazard, measured rather than feared

Editing `m3og_design.h` rebuilds every library, and Wave 40 warned about replacing committed
binaries that do not reproduce. Measured: from the **unchanged** repo, `libJit_m3og_dump.so`,
`libJit_m3og_vtbias.so`, `libJit_m3og_vtbias_off.so` and `libJit_m3og_putback.so` rebuild bit for
bit; the other **21 do not**, and did not before this wave — a pre-existing condition consistent
with docs/01's note on `test18`. The new range is therefore declared under `#if LEVEL == 1`, so
the write levels' bytes are untouched and only `libJit_m3og_dump.so` changed. Confirmed: after the
rebuild, `git status` lists only that library and the header.

#### Two stale gates in `wave40.py`, fixed

Both failed on a *correct* camera once the world moved past them:

1. "stage 1's dump library is untouched by this change" pinned the v14 dump hash. Wave 45 changed
   that library deliberately; the gate now pins the Wave 45 build and says which one it expects.
2. "the live bias halfwords were all zero" read **the newest** dump session. Once Wave 44 dumped a
   camera that had a write in place, the newest session held 320 and the gate failed. Stage 1's
   reading is a fact about one named session, so it now reads the stock `043521Z` — and the write
   side is gated too: any later session carrying a write must read exactly `[320, 0, 0, 0]`.
   `wave40.py selftest` is now **45 passed, 0 failed**, and stronger than before.

#### The next camera step

`--after` alone, read-only, no write needed: the dump now carries `mode_sel`, and `+6` says
whether the generator is reachable. If it is non-zero, the Wave 38 lever has been on a dead branch
all along and Wave 44's null is fully explained. If it is zero, the question moves to
`[arg1+0x6b4]` and to the descriptor.

### Wave 46 (2026-12-07): the guard byte is zero, the salvage paid for itself, and the reset did not clear the write

`153655Z_dump` stalled **1024 bytes short** of 352474 — and the Wave 42 salvage turned that from a
lost run into the best dump of the day. `partial_answer.txt` holds 351450 bytes, and on inspection
**all 53 ranges are byte-complete except `image_page`**, which is one of the three that vary on
their own anyway. The helper's own closing `== done, bytes before this line: 0x000560cb` had
arrived too. The 1024-byte hole fell inside a single volatile range.

**The answer Wave 45 asked for: `mode_sel` reads all zeros, `+6` included.**

```
mode_sel @ 0x64616546: 0000000000000000000000000000000000000000000000000000000000000000
mode_sel +6 (the guard byte): 0
```

So `cbz r6` at `0x63b7084e` is **taken**, `0x63b6ed18` is not called, and **the generator is not
blocked by that byte.** One of the two explanations for Wave 44's null is now ruled out — with the
same caveat Wave 38 earned the hard way: this is the byte's value at dump time, with the camera in
service mode, not a proof of its value at the moment the drive was configured. It is zero in ROM
and zero live, and no writer to it has been looked for yet.

What remains of the branch question is `m = [arg1 + 0x6b4]`: `0` reaches the generator, `1` goes to
`0x63b69920`, `2` to `0x63b6c238`, anything else nowhere. That field is in the state object whose
address we still do not have — the same object that holds `+0x74`, where the caller writes **4096
as data** (Wave 45). So one address now answers three questions: which arm runs, whether the
second `0x1000` baseline is writable, and — via the descriptor — what VTOTAL was computed to be.

#### The reset did not clear the bias

The operator reset the camera before this run. The bias **still reads 320**:

| | `043521Z` (stock) | `152137Z` (bias, recorded) | `153655Z` (bias, after the reset) |
|---|---|---|---|
| `vt_bias_obj +0xb0` | 0 | **320** | **320** |
| `mode_sel +6` | (not dumped) | (not dumped) | **0** |
| `sgc1_param` H x V | 455 x 3300 | 455 x 3300 | 455 x 3300 |
| `enc_state_yc` | baseline | 38 of 128 differ | **back to baseline** |

This needs stating carefully, because it cuts against Wave 40 run 1, which showed a re-plug
clearing the write. Two readings fit:

- the reset was not a power cycle of the camera's application, so `.bss` was never
  reinitialised — the likeliest reading, since `.bss` is zeroed at process start; **or**
- the write survives more than a re-plug, which would be a significant change to what
  docs/01 records.

**The discriminating evidence is in the table:** `enc_state_yc` went *back to the stock baseline*
while the bias did not. So the reset did re-run some initialisation — enough to clear the movie
encoder state — and still left the `.bss` bias standing. That is a partial reinitialisation, not a
boot. Which kind of reset it was is a question for the operator; until it is answered, "a restart
clears the bias" should be treated as **unverified for this kind of reset**, and `--off` as the
only reliable undo.

And a third null, with the drive unchanged again: `sgc1_param` byte-identical, `rt_t18`/`rt_t40`
byte-identical, in a dump where the bias was in place and the camera had been reset.

#### Two tools, both from mistakes this run exposed

**`linux/extract_result.py`** (6 gates, all passing) turns any m3og result text — complete or
salvaged — into the kit's `mem_*.bin` files, named exactly as the kit names them, so `diff_dump.py`
and `rt_table.py` work on a stalled run unchanged. It checks every block's hex against its declared
length and writes only the complete ones. Gates:

- the control that matters: parsing the **completed** `152137Z` result reproduces all 52 of the
  kit's own `.bin` files **byte for byte**;
- every block's hex matches its declared length;
- negative control: a text cut in half reports a short block and writes nothing for it — **this
  control found a real bug**, that a hole can land mid-hex-line and leave an odd number of
  nibbles, which `bytes.fromhex` rejects. Such a line is now dropped and the range reported short;
- and the real salvage is complete in every range but `image_page`.

**`--diff` no longer quietly compares the wrong sessions.** It picked the newest session holding
extracted ranges, so when `153655Z` stalled and had none, it silently fell back to `152137Z` and
printed a result that read as fresh — the operator's `--diff` output this run was a repeat of the
previous one, with nothing to say so. It now prints `comparing <before> -> <after>` and, when a
newer session holds a result text but no extracted ranges, says so and gives the
`extract_result.py` line to fix it.

Every selftest green: `wave40` 45/0, `wave45` 25/0, `m3og.py` 0 failed, `rt_table` 37/37,
`diff_dump`, `extract_result` 6/6, `test_partial_answer` 13/13.

### Wave 47 (2026-12-07): the write survives a power cycle — the camera resumes a saved RAM image

The operator pulled the battery for 10 seconds before the `153655Z` run. **The bias still read
320.** That is not what the kit said would happen, and chasing it down corrected a wrong belief
that had been in this project since Wave 38 and in five places in the kit.

#### The boot fingerprint

A free-running counter was not good enough to settle whether the camera had rebooted: `camv` went
from 2,673,958,683 to 20,616,359 between the two sessions, which looks like a restart but is also
within reach of a u32 wrap over the 15 minutes between them. So the evidence is taken from the
kernel log instead. Every session's klog begins **mid-resume**, and the first six printk stamps
after `WARMBOOT` differ between boots by tens of microseconds while being identical within a boot:

| session | boot fingerprint | bias at `+0xb0` |
|---|---|---|
| `041816Z_dump` | `84aa12d1` | 0 |
| `043521Z_dump` | `84aa12d1` (same boot) | 0 |
| `152137Z_dump` | `e4f67743` | **320** |
| `153655Z_dump` | `333f920a` (after the battery pull) | **320** |

Three distinct boots, with the morning pair sharing one as a positive control. **The `045611Z`
write was read back on two subsequent boots, the second after a full battery pull.**

#### Why: this camera does not initialise at power-on, it resumes

```
[    0.661989] WARMBOOT
[    0.662029] PM: Low-level resume complete.
[    0.662217] Enabling non-boot CPUs ...
[    0.674279] PM: Waking up from system sleep.
[    0.674570] PM: early resume of devices complete after 0.265 msecs
[    0.687169] UDIF: resume start: unified drivers
```

Every driver **resumes**; none probes. The log never contains an early boot — it starts at 0.62 s,
already inside the resume. So "RAM only, nothing is flashed" was true and still misleading: a
power-on restores a saved RAM image, `.bss` is never re-zeroed because the process never restarts,
and a write that got into that image comes back on every boot.

The mechanism is a hypothesis, not a measurement: most likely a clean power-down after `045611Z`
saved an image that contained the 320, and every boot since has restored it. What is measured is
the persistence itself. It also explains why persistence looked inconsistent earlier: in the
morning, `043646Z` refused (bias already set) and then `043734Z` succeeded (bias zero again), so
*that* re-plug did clear it — consistent with no new image having been saved after that write.

#### The correction, in five places

The claim "`vtbias_off`, **a restart or a battery pull** all clear it" was in `m3og.py`'s step
description (which the kit prints to the operator before writing), `m3og.c`, `vtotal_bias_stage2.sh`,
`wave40.py`'s design text, and Wave 38's FINDINGS section. All five now say **`--off` is the only
reliable undo**, and give the measurement. The FINDINGS copy keeps the original sentence with an
explicit correction beside it, so the record of what was believed is not quietly rewritten.
`m3og.c`'s change is a comment only, so no library was rebuilt and all pinned hashes still match.

`research/deep_analysis/scripts/wave47.py`, **16 gates, all passing**: the four resume lines; that
every session carries a fingerprint; the positive control that one boot fingerprints the same
twice; that the two later sessions are each a different boot; that the bias was zero before and 320
on both later boots; and — the gate that protects the future — that **no live copy of the wrong
wording is left in the repo**, in each of its four spellings, with the FINDINGS correction present.

#### What this does to the open-gate problem

This is the best explanation yet of three consecutive nulls, and it is not "the bias does not
work". **If power-on resumes a snapshot instead of configuring the sensor drive, the generator
never runs at power-on.** The drive's `455 x 3300` was computed on some boot long ago and has been
restored from flash ever since; the bias has never been present at a moment when anything
recomputed VTOTAL. Recording a clip in a mode the camera is already in does not necessarily
recompute it either — which is exactly what Wave 44 tested.

So the next camera experiment is cheap, needs no new code, and does not need a write (**the bias is
already in place and persistent**): **change the movie record setting to a genuinely different
drive** — a different frame rate or resolution, e.g. 4K 24p to FHD 120p — then dump. A real mode
change should force the receiver to reconfigure, and that is the moment the generator would read
the bias. If `sgc1_param` or `rt_t18`/`rt_t40` move then, the lever works and has simply never been
given a chance to act.

It also raises the standing of the `0x63bb5546` lead (`strh.w r2,[r4,#0x74]`, 4096 as data): a
value that lives in a resumed RAM image is reachable by the same kind of write, and unlike an
instruction immediate the camera has no reason to restore it.

### Wave 48 (2026-12-07): the fourth null retires the bias, and the live VTOTAL turns out to be a table cell

Wave 47 predicted that forcing a genuine drive reconfiguration would give the Wave 38 bias its
first honest chance. The operator did it — **4K 24p → HD 120p → 4K 24p**, bias live at 320
throughout — and this is the run that settles it.

**The reconfiguration really happened.** The encoder is left configured for `1920x1080 @ 120fps`,
and 120 fps cannot be served by a 41.708 ms frame. The sensor drive must have been torn down and
rebuilt, twice. (`dfe_last_mode`, `mov_mode_info` and `yc_mode_table` are byte-identical to the
previous session, which is exactly right: the camera ended in the mode it started in. Only
`enc_state_yc` moved, by 41 bytes.)

**And the drive came back to exactly stock.** `sgc1_param` `455 x 3300`; not one cell of
`rt_t18`/`rt_t40` changed, in any of the 47 rows. That is the **fourth** null, and the first that
cannot be explained by "nothing recomputed VTOTAL" — because something demonstrably did.

So the Wave 38 lever is retired. The bias at `0x643451a8` is written, read back, persistent across
boots, and has now survived a real reconfiguration without moving the drive by one line.

#### Where the live VTOTAL actually is

The same dump answers it. In **both** `rt_t18` and `rt_t40`, row 25:

```
c8 = 3299      c12 = 3300      c13 = 3300
sgc1_param +0x3c (the camera's own V) = 3300
```

and the shape holds across the whole table: **`c8 = V-1`, `c12 = c13 = V`** in 37 of 47 rows, with
four rows (5, 6, 13, 14) using `V-3` and rows 41–46 unused and *marked* as such (`c8 = 0xffff`,
`c12 = 0`). The distinct V values read exactly like a sensor-drive table — 190, 260, 286, 340, 357,
462, 572, 660, 715, 1144, 1320, 1430, 1630, 1650, 2250, 2640, 2730, 2860, 3300 — and **V = 3300
occurs exactly once in all 47 rows, at row 25.** Row 24 is 2640 and row 26 is 2730, each with its
own `V-1` in c8.

The gate that matters most: **in every one of the nine dump sessions that carry both ranges —
spanning 2026-12-04 and 2026-12-07, four different boots — `rt_t18` row 25 c12 equals the
hardware's own V.** The table cell tracks the hardware without exception.

This is a lever that does not involve the generator, the four-way dispatch, the guard byte or the
descriptor at all. Wave 39's "VTOTAL slots" were column **2** of rows 8–17 and 28, holding 3734 —
a different column of different rows, never the live drive. Wave 41 said as much; this run names
the cell that is.

#### The tables are installed by one function

Each table has **exactly one** aligned pointer in the whole image, and it is a GOT slot:
`rt_t18` → `*0x647594cc`, `rt_t40` → `*0x64756150`, `rt_t14` → `*0x64758200`. All three slots are
loaded by **the same function, `0x637b2dc0`**, at `0x637b2dec`/`0x637b2df4`/`0x637b2e30`. It is a
function start, it passes `movs r1, #0x2f` = **47, the row count**, it builds a 13-slot stack
argument list of pointers with the tables among them, and calls `0x637b4a2c` once. So it is the
table *installer*, run during initialisation — which fits Wave 47's picture exactly: installed once
on a cold init that this camera, booting by resume, may never perform again.

It also has `mov.w r7, #0x1000` at `0x637b2e64` — a third 4096, in the installer.

`research/deep_analysis/scripts/wave48.py`, **29 gates, all passing.**

#### The next lever, and why it is a better one

Write `rt_t18` and `rt_t40` row 25 directly: `c12`/`c13` at `+0x52c`/`+0x52e` and `c8` at `+0x524`.
Same mechanism the kit already uses for the bias — a small write with a read-back and an interlock —
but aimed at the value the hardware has provably followed in nine sessions across four boots,
instead of at an addend feeding a generator that may never run.

The honest uncertainty: these tables may be read **only** when a mode is entered, and the write
would then need a mode change after it to take effect — which Wave 48 has just shown the operator
can force on demand. That makes the experiment a clean one: write the cells, force 4K 24p → HD 120p
→ 4K 24p, dump, and read `sgc1_param +0x3c`. If it moves off 3300, open gate has its lever.

Design notes for that level: write **three** halfwords per table (`c8`, `c12`, `c13`), in **both**
tables, since they agree byte for byte on the live row and it is not yet known which the runtime
reads; keep `c8 = c12 - 1`; refuse unless the cells still read exactly `3299/3300/3300`, so the
step cannot fire twice or on an unexpected state; and provide the exact inverse as the undo, since
Wave 47 established that a restart will not do it.

### Wave 49 (2026-12-07): levels 46/47 — writing the cell the hardware follows

Wave 48 named the lever; this builds it. Two new helper levels:

| level | step | what it does |
|---|---|---|
| 46 | `vrow` | `rt_t18` and `rt_t40` row 25: `c8 = 3619`, `c12 = c13 = 3620` (3300 **+320**) |
| 47 | `vrow_off` | puts back the stock `3299/3300/3300` — the **only** undo |

Six halfwords in all, each read back. `+320` is the step test18 and the Wave 38 bias both used, so
the three experiments are comparable, and **a larger VTOTAL is the safe direction**: it lengthens
the frame (41.708 ms → about 45.76 ms, 21.9 fps) rather than overclocking the sensor.

**The interlock.** Level 46 reads all six cells *before deciding anything* and refuses unless every
one reads exactly `3299/3300/3300`. So it cannot fire twice, cannot act on a camera in another
mode, and cannot half-apply — nothing is written until all six have been read and checked. Each
write is read back, and if any read-back fails, every byte written in that run is put back, newest
first, and the row is printed again. Level 47 requires the six to hold what 46 wrote and says
`NOTHING TO DO` if they are already stock. Both levels print the live drive geometry
(`sgc1_param +0x38/+0x3c`) either side of the write, so the measurement rides in the step's own
small result instead of needing a 352 KB dump read back.

Level 46 also prints, in its own result, the thing most likely to be misread as failure:

> `NOTE: the drive above may not have moved yet -- the tables are installed once, so force a mode
> change (4K 24p -> HD 120p -> 4K 24p) and dump to see whether the hardware follows.`

Operator flags: `--vrow-dry`, `--vrow`, `--vrow-off`, documented in the script's header under a
section that states plainly that the bias is retired and why.

#### Verification

`research/deep_analysis/scripts/wave49.py`, **33 gates**, and `diffbuild`, **5 gates**, all passing.

The gates check the design against the **camera**, not against themselves: each offset is checked
as `25*52 + 2*c` for its column, the header's stock V against the dumps, and — the one that would
catch a transcription slip — **in all nine dump sessions both tables read exactly the
`3299/3300/3300` that level 46 demands, and the hardware's own V equals that cell in every one.**

The two libraries are pinned at `e514ab20…` (`vrow`, 62752 bytes) and `34a9c287…` (`vrow_off`,
62768 bytes), both within one 65,520-byte packet, both reproducible bit for bit, and both audited
through `emu_m3og.audit`: **no FP/SIMD instruction and no import** (9818 instructions). The
interlock is checked in the *built bytes*, not the source: the refusal text, the roll-back text,
the drive read-out, the mode-change note, all three offsets in both libraries, and a negative
control that a decoy offset 0x40 past c12 is in neither.

`diffbuild` proves the addresses are baked in — moving c12's offset changes both libraries — and it
does so by copying the helper directory to a temporary folder and building **there**. The first
version patched `m3og_design.h` in place and restored it with `git checkout`, which is a
destructive way to ask a read-only question: a crash mid-build would leave the repo holding a moved
offset. The scratch copy answers the same question and cannot damage anything. A gate confirms the
repo's own libraries were never touched.

**The repo hazard, handled as in Wave 45.** The build rebuilds all 33 libraries; the same 21 that
do not reproduce from this repo were restored, and `dump`, `putback`, `vtbias` and `vtbias_off`
rebuilt to their committed hashes untouched. Only the two new libraries are added.

#### A stale gate in `wave40.py`, fixed properly

Widening the level guard from a list to a range (`!(LEVEL >= 41 && LEVEL <= 47)`) broke the gate
"levels 44 and 45 are both accepted by the level guard", which matched the old spelling literally
and so failed on a *correct* guard. It now **evaluates** the guard's condition: 44 and 45 must be
accepted, and 2, 12, 48 and 100 must all still be rejected. That tests what it means to test and
survives the next rewording. `wave40.py` is **46 passed, 0 failed**.

#### The experiment

```
./linux/vtotal_bias_stage2.sh --vrow --firmware-shown 4.04
  (then 4K 24p -> HD 120p -> 4K 24p on the camera)
./linux/vtotal_bias_stage2.sh --after --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --diff
```

`sgc1_param +0x3c` moving from 3300 to 3620 is the result that matters, and `--diff` prints it
first. If the row reverts to 3300 instead, that is also informative: it would mean something
rewrites the table on a mode change, and the write would need to be made *while* the new mode is
being configured rather than before it.

The honest uncertainty remains that these tables may be read only when a mode is entered — which
is why the mode change is part of the procedure rather than an afterthought.

### Wave 50 (2026-12-07): rt_t18/rt_t40 **disconfirmed**, and rt_t14 carries both of the drive's numbers

The operator wrote row 25, then cycled 4K 24p → HD 120p → 4K 24p **recording in each mode**, then
dumped. The write was still there — `3619/3620/3620` in both tables, unchanged by three
reconfigurations — and the drive was still `455 x 3300`.

This is the first result in this project that **disconfirms** a candidate rather than failing to
confirm one. Wave 48's correlation (row 25 c12 equalled the hardware's V in nine sessions) was
real but not causal: those tables are a copy, and the copy has now been moved away from the
hardware while the hardware stayed put.

(An earlier run, `162213Z`, could not say this: it was taken 76 s after the write with no mode
change, so the drive had had no opportunity to follow. `--diff` now prints each session's encoder
configuration and says outright when no mode change is evident between two sessions, which is the
confound that cost that run.)

#### rt_t14 is the better candidate, and the tell was there all along

`rt_t14` is **47 entries of `0x78`**, and it is the only one of the three tables that carries **H as
well as V**:

```
rt_t14 entry 25 (0x64200000 + 25*0x78):  +8 = 455 (H)   +0xc = 3300 (V)
sgc1_param:                              +0x38 = 455    +0x3c = 3300
rt_t18 row 25:                           c12 = 3300, and 455 occurs NOWHERE in the table
```

I missed that in Wave 48: `rt_t18` row 25 had V but no H, which should have been a warning that it
describes something other than the drive. Decoded with the right stride, `rt_t14` reads exactly
like a drive table — entries 18/21/24 are `(455, 2640)`, 20/23 `(455, 1320)`, 19/22/25
`(455, 3300)`, 26 `(440, 2730)`, 28 `(525, 2860)`.

The evidence for `rt_t14`:

- entry 25's `(H, V)` equals the hardware's `(H, V)` in **11 of 11** dump sessions;
- **including the two where `rt_t18` had been written away from it** — `rt_t14` stayed 3300 while
  `rt_t18` read 3620, and the hardware followed `rt_t14`;
- exactly three entries in the whole table carry the live V, and they are the three the new level
  writes.

#### Levels 48/49

| level | step | what it writes |
|---|---|---|
| 48 | `vrow14` | V `3300 → 3620` in `rt_t14` entries 19, 22, 25 (one `u32` each, `+0xc`) |
| 49 | `vrow14_off` | V back to 3300 — the **only** undo |

All three entries are `(455, 3300)`, copies of the same drive, so whichever the runtime selects will
respond. **H is read as a sanity check and never written** — a gate checks there is no store to the
H offset in the source.

**The interlock encodes the experimental design.** Level 48 refuses unless each entry is exactly
`(455, 3300)`, *and* unless `rt_t18`/`rt_t40` row 25 is back at stock — so the run changes one
thing only, and the refusal names the step to run first:

> `NOT DONE: rt_t18/rt_t40 row 25 still holds 0e24/0e24 and not the stock 0ce4`
> `Run the vrow_off step first, so this experiment changes one thing only.`

`research/deep_analysis/scripts/wave50.py`, **28 gates, all passing**, including the disconfirmation
itself as two gates (the write was in place in both tables; the hardware did not follow), that H
occurs nowhere in `rt_t18` at any offset or alignment, and both libraries pinned, packet-sized and
audited free of FP/SIMD and imports.

#### Three stale gates, all of them my own errors

The world moving on broke three waves' gates, and each was a real defect in the gate rather than in
the camera:

1. **`wave40`**: "still rejects levels that do not exist — 2, 12, **48**, 100". Wave 50 *added*
   level 48, so the probe became a real level. The probes are now 2, 12, 50, 100, and a new gate
   checks that the probes genuinely lie outside every accepted range, so this cannot recur.
2. **`wave48`**: "in EVERY session, row 25 c12 equals the hardware's own V". Wave 50 broke that
   correlation **on purpose**. It now states the durable claim — wherever the cell was still stock
   it equalled the hardware — plus the dissociation as its own gate, which is the stronger finding.
3. **`wave49`**: the same "every session" problem, and two gates that matched the level guard's
   text literally (`LEVEL <= 47`) and failed when Wave 50 widened it to 49. Those now **evaluate**
   the guard's condition, as `wave40`'s already does.

All green: `wave40` 47/0, `wave45` 25/0, `wave47` 16/0, `wave48` 30/0, `wave49` 33/0, `wave50` 28/0,
`m3og.py` 0 failed, plus `rt_table`, `diff_dump`, `extract_result`, `test_partial_answer`.

#### The experiment

```
./linux/vtotal_bias_stage2.sh --vrow-off --firmware-shown 4.04     # single-variable; 48 insists
./linux/vtotal_bias_stage2.sh --vrow14  --firmware-shown 4.04
  (then 4K 24p -> HD 120p -> 4K 24p, recording in each)
./linux/vtotal_bias_stage2.sh --after   --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --diff
```

If `sgc1_param +0x3c` reads 3620, the open-gate lever is found. If `rt_t14` reverts to 3300 on the
mode change, the table is rebuilt from something further upstream and that something is the next
target — `rt_t10`, `rt_t1c`, `rt_t44`, `timing_rt_ntsc`, `size_rt_ntsc` and `timing_derived_ntsc`
are all already in the dump, so the next wave can be read out of a session we already have.

### Wave 51 (2026-12-07): **the lever works — rt_t14 drives the hardware's VTOTAL**

```
sgc1_param +0x38/+0x3c    H455 x V3300   ->   H455 x V3620
last frame before USB      41.708 ms     ->    45.753 ms
```

Writing `V = 3620` into `rt_t14` entries 19, 22 and 25 moved the camera's own sensor drive. After
thirteen waves and four nulls on the wrong lever, **VTOTAL is changeable from RAM.**

#### Why this is the real thing and not a coincidence

The arithmetic closes exactly:

| | H × V clocks | frame | implied clock | fps |
|---|---|---|---|---|
| before | 455 × 3300 = 1,501,500 | 41.708 ms | **36.000 MHz** | 23.976 |
| after | 455 × 3620 = 1,647,100 | 45.753 ms | **36.000 MHz** | 21.856 |

The implied pixel clock is **unchanged, and it is a round 36.000 MHz** — so the frame lengthened in
exact proportion to V and nothing else moved. The frame time predicted from V alone is 45.752 ms
against a measured 45.753 ms. A spurious correlation does not land on a round clock twice.

**It is single-variable.** `rt_t18`/`rt_t40` were put back to stock first — level 48 refuses
otherwise — and both are now **byte-identical** to the stock baseline. Exactly **six bytes** of
`rt_t14` differ from stock, and they are precisely the V words of entries 19, 22 and 25. H is
untouched at 455, as the level promised.

The camera also logged a drive event it had never logged before — `DrvSGC0:Last frame is not
started` — and the camera log grew from 77 to 811 bytes. The output sync moved from 1.638 ms to
7.325 ms after frame start. The drive noticed.

#### The salvage paid for itself again

The `vrow14` step stalled at 31457 of 32481 bytes. Its result was recovered on the next run as
`old_result_0.txt` (32477 bytes), and it answers a question the dump alone could not:

```
t14[0x13] before: H0x000001c7 V0x00000ce4     ... after: V0x00000e24
t14[0x16] before: ...                          ... after: V0x00000e24
t14[0x19] before: ...                          ... after: V0x00000e24
drive before: H0x000001c7 V0x00000ce4
drive after:  H0x000001c7 V0x00000ce4          <-- still 3300 at write time
DONE: 0x0000000c bytes written in 0x00000003 runs, each read back
```

**The drive had not moved at write time.** It followed later, in the 92 s before the dump. So the
table is consulted when the drive is next set up, not continuously — consistent with Wave 48's
finding that `0x637b2dc0` installs these tables once and the runtime reads from them.

`research/deep_analysis/scripts/wave51.py`, **22 gates, all passing.**

#### The loose end, closed by the operator

The operator confirms they cycled 4K 24p → HD 120p → 4K 24p **and recorded a clip in each mode**
in the 92 s between the write and the dump. So a mode change was **sufficient** to make the drive
pick up the new table value. Whether it is **necessary** is still open — the step's own result
proves the drive had not moved at write time, so something between the two made it follow, and a
mode cycle was present. One run would settle necessity: write, wait, dump, touching nothing.
That decides how usable the lever is in practice, not whether it works.

#### What this does and does not achieve

It achieves the stated Wave-1 goal: the receiver's VTOTAL is changeable, so the frame can be made
taller. It does **not** yet give open gate, because the extra 320 lines went into *blanking* — the
encoder is still configured for 3840x2160 and the recorded picture is unchanged. VTOTAL is the
frame period; what open gate needs is the **active readout height**, and that lives somewhere else.

Two concrete leads, both already in the dumps and needing no camera:

- `rt_t18` row 25 `c2 = 3236` and `c14 = 2566`, in the table that carries V but **not** H. That is
  now a positive reading of Wave 50's negative result: `rt_t18` describes the *active* geometry,
  which is why writing its VTOTAL copy changed nothing while `rt_t14`'s changed the drive.
- `size_rt_ntsc`, `size_rows_27_28`, `size_rom_ntsc`, `timing_rt_ntsc`, `timing_derived_ntsc`,
  `readout_a_ntsc`/`readout_b_ntsc`, `dfe_img0`/`dfe_img1` and `avc_row4` are all dumped already.

The headroom question is also now measurable rather than theoretical: V can be raised and the
camera keeps running (`lost sync seen: no`), so the next experiment can ask how far — and whether
the active window can be opened into the room VTOTAL has just made.

### Wave 52 (2026-12-07): the rt_t14 entry map, and the active geometry is already in the table

Static, from the dumps already taken. The operator confirms the 4K → 120p → 4K cycle with a clip
recorded in each mode preceded the Wave 51 dump, so a mode change was **sufficient** for the drive
to pick up the new table value; necessity is still open.

#### The entry map

`rt_t14` is 47 entries of `0x78` = 30 words. Reading entries whose geometry is known and different
pins the fields without any guesswork:

| entry | w0 id | w2 H | w3 V | w12 width | w20 height |
|---|---|---|---|---|---|
| 21 | 50 | 455 | 2640 | 1920 | 1080 |
| 24 | 76 | 455 | 2640 | 3840 | 2160 |
| **25** | **77** | **455** | **3300 → 3620** | **3840** | **2160** |
| 26 | 19 | 440 | 2730 | 5012 | 2820 |
| 27 | 137 | 1 | 1 | 6000 | 3376 |
| 28 | 31 | 525 | 2860 | 6000 | 3376 |

**`e24` and `e25` are identical in all 30 words but two** — the mode id and `w3`. Two entries for
the same `3840 x 2160` output differing only in frame length is independent evidence that `w3` is
V, arrived at without touching the camera. And Wave 51's write moved `w3` and **nothing else** in
the entry.

**`e28` already describes `6000 x 3376`.** Open gate does not need a geometry this firmware has
never seen — it needs the 4K entry pointed at a taller window. `2560`, the 3:2 height for a 3840
width, is also already present, in `pin_param_table +0x26` and `+0x2e`.

#### sgc1_param carries two row copies of rt_t18/rt_t40 — and they are stale

`sgc1_param +0xa8` and `+0xfc` are each a 52-byte row in **rt_t18's exact column layout**, taken
from row 25 of `rt_t18` and `rt_t40` respectively:

- columns 0, 2, 4, 14, 15, 16 copied **verbatim** (4502, 3236, 128, 2566, 4096, 4096);
- columns 12, 13, 18, 19 copied at **half** value (3300→1650, 3300→1650, 60502→30251, 162→81);
- **c8 is the halved V minus 1, recomputed** — 1649, not 3299/2 = 1649.5. So this is a
  recomputation, not a memcpy with a shift. The gate that checks this caught my first attempt at
  stating the relation, which had c8 simply halved.

So `rt_t18` is not inert — its row feeds a parameter block. But **the copies are stale**: in the
two sessions where `rt_t18` row 25 held 3620, the copy still held 1650, half of the *old* 3300; and
in the Wave 51 session the drive is at 3620 while the copy is still 1650. A mode cycle with three
recordings did not refresh them. So they were built once, and `rt_t18`'s role remains unsettled —
this wave makes the question sharper without answering it.

`research/deep_analysis/scripts/wave52.py`, **29 gates, all passing.**

#### The next experiment, and the thing to be careful about

The obvious move is `e25 w20`: raise the height from 2160, with a matching rise in `w3` so the
frame has room for the extra lines. Wave 51 already showed V can be raised and the camera keeps
running (`lost sync seen: no`), so the headroom is real rather than theoretical. For a 3:2 frame at
3840 wide the target is 2560, which needs V ≈ 3300 × 2560/2160 ≈ 3911.

What to be careful about: **the output geometry is asserted in at least six more places**, and the
encoder chain has to agree or the frame is produced and then mis-encoded. The census, all from
ranges already dumped:

| where | holds |
|---|---|
| `rt_t14` e24/e25 w12/w20 | 3840 x 2160 |
| `enc_state_yc` +0x18/+0x1a, +0x20/+0x22, +0x28/+0x2a | 3840 x 2160, three times |
| `yc_mode_table` +0x8c/+0x8e, +0x96/+0x98 | 3840 x 2160 |
| `avc_row4` +0x4/+0x6 | 3840 x 2160 |
| `create_ch_23976` +0x18/+0x1a | 3840 x 2160 |
| `size_rt_ntsc`, `size_rom_ntsc`, `dfe_drv`, `fe_rec_0a`, `fe_rec_19` | 3376 (the sensor side) |
| `pin_param_table` +0x26, +0x2e | **2560** |

So the honest expectation for a `w20` write alone is *not* a taller recording: it is a readout and
an encoder that disagree. That is still worth measuring — it would show whether `w20` is live at
all, which is the same question `w3` faced — but the experiment should be framed as "is `w20`
live", not "does this give open gate", and the undo must be exact.

A cheaper first question, needing no write: whether raising V alone changed anything downstream in
those encoder ranges. The Wave 51 dump can answer it, and the next wave should start there.

### Wave 53 (2026-12-07): the VTOTAL lever is isolated — good news and bad news

Asked of the Wave 51 dump with no camera time: **did raising V alone move anything downstream?**

**No.** All **23** encoder and readout ranges are byte-identical to the previous session —
`enc_state_yc`, `yc_mode_table`, `avc_row4`, `create_ch_23976`, `mov_mode_info`,
`pin_param_table`, `dfe_img0`/`dfe_img1`, `dfe_drv`, `size_rt_ntsc`, `size_rom_ntsc`,
`size_rows_27_28`, `timing_rt_ntsc`, `timing_derived_ntsc`, `timing_ntsc_27_28`,
`readout_a_ntsc`/`readout_b_ntsc`, `rt_t10`, `rt_t1c`, `rt_t44`, `reglist`, `fe_rec_0a`,
`fe_rec_19`. Not one byte.

The whole causal chain for VTOTAL is **three links**:

```
rt_t14 e25 w3   ->   sgc1_param +0x3c   ->   the sensor drive
```

`rt_t14` changed by exactly six bytes, `sgc1_param` by exactly two (at `+0x3c`), and nothing else
outside the volatile set moved. The comparison is not vacuous: the volatile ranges did move, so
these are genuinely two different sessions.

**Good news.** The lever perturbs nothing. The camera simply runs a longer frame; no downstream
state has to agree. That is precisely why it worked where the Wave 38 bias did not — and it means
V is a safe knob to explore, including how far it can go.

**Bad news for open gate.** The active height is **not** derived from V. `e24` and `e25` carry the
same `w20 = 2160` with different `w3` (2640 and 3300), and `rt_t18` rows 24 and 25 likewise share
`c2 = 3236` while their VTOTAL differs. Height and frame length are independent fields. **More
frame time does not buy more picture** — the height fields must be written too, and the six places
that assert `3840 x 2160` will not follow on their own.

`research/deep_analysis/scripts/wave53.py`, **15 gates, all passing.**

#### Two gates I had to correct, both my own sloppiness

1. "The new value appears nowhere else" **failed on `dfe_lnk0+0x1b8`.** That reads 7240 = `0x1c48`
   — the low half of the address word `0xfc0a1c48` in a table of 4-byte (address, value) pairs. It
   is a scanning artifact of reading u16 at every 2-byte offset, and the **stock** dump holds it
   too. Asking "does 3620 appear anywhere else" was the wrong question; the gate now asks whether
   the write made a trace value appear somewhere it was **not already**, which is the real one.
2. Then "and none lost one either" failed, correctly: six sites *did* lose a trace value, and they
   are exactly the `rt_t18`/`rt_t40` row-25 cells that `--vrow-off` reverted before the `rt_t14`
   write. That is the documented single-variable preparation, so the gate now names those six.

#### Where this leaves open gate

The lever is real but it is a *timing* lever. Getting a taller picture needs the height side, and
Wave 52's census says that means agreeing changes in `rt_t14 w20` plus the encoder's own
assertions. Two orders of business, in this order:

1. **Is `w20` live at all?** The same question `w3` faced, answered the same way: write it, force a
   mode change, dump. Expect a readout and an encoder that disagree rather than a taller
   recording — the point is liveness, not a usable frame. `rt_t14 e25 w20` and a matching `w3`
   rise, with an exact inverse as the undo.
2. **How far can V go?** Free to ask alongside, and it bounds what any height change can cost in
   frame time. `lost sync seen: no` at 3620 says there is headroom; nobody has measured the edge.

### Wave 54 (2026-12-07): levels 64/65 — is rt_t14's HEIGHT word live?

`w3` drives the hardware (Wave 51) and that lever is isolated (Wave 53), so the next question is
`w20`, the height, which is what open gate actually needs. Two new levels:

| level | step | what it writes |
|---|---|---|
| 64 | `vheight` | `rt_t14` **e25 only**: height `2160 → 2560`, V `→ 3620` |
| 65 | `vheight_off` | height `→ 2160`, V `→ 3300` — the **only** undo |

Two corrections to the obvious design, both from reading the table rather than assuming:

- **Only e25.** Wave 51 wrote V in e19, e22 *and* e25 because all three are `H455 V3300` — the 24p
  timing — but their **geometry differs**: e19 is `2000x1124`, e22 is `1920x1080`. Writing their
  height would change unrelated modes. (This also means Wave 51's attribution is not airtight:
  three entries were written and the drive followed, and the camera was in 4K 24p, so e25 is the
  likely source but e19/e22 are not excluded. A one-entry write would settle it.)
- **64/65, not 50/51.** Levels 51–63 are already `test12`–`test24`.

And one deduction fixes the V to pair with it. **e24 is the 4K 30p mode** — the same 2160 output
lines in `V=2640`, i.e. **1.222 line-times per output line, the tightest case on record.** 2560
lines at that rate need 3129, so the 3620 Wave 51 proved runs is ample. The frame time was deduced,
not guessed.

**The level says plainly, in its own result, what not to expect:**

> `NOTE: expect the readout and the encoder to DISAGREE -- 3840x2160 is asserted in six other`
> `places that this does not touch. The question is only whether the drive follows the height at`
> `all.`

The interlock refuses unless e25 reads `(H455, W3840, Ht2160)` with V either 3300 or 3620, *and*
unless e19/e22 are back at V3300 so e25 is the only modified entry. Width is read as a check and
never written. Both words are read back; a failure restores both.

`research/deep_analysis/scripts/wave54.py`, **35 gates, all passing**, including that each offset
equals `4 ×` the word index Wave 52 pinned, that the siblings really are 2000x1124 and 1920x1080,
the line-time deduction, and the warning text present in the built bytes.

#### The same stale gate, twice more — and it is now a better gate

`wave48` and `wave49` both failed again on "the cell equalled the hardware's V in every session".
The cause is the **opposite** of last time: Wave 51 wrote `rt_t14`, so the hardware moved to 3620
while `rt_t18` sat at its stock 3300. So that claim has now been broken in both directions, and
both breaks say the same thing:

| | rt_t18 c12 | hardware V | |
|---|---|---|---|
| 9 sessions, neither table written | 3300 | 3300 | equal |
| `162213Z`, `162458Z` — rt_t18 written | **3620** | 3300 | **writing it does nothing** |
| `163533Z` — rt_t14 written | 3300 | **3620** | **the hardware moves without it** |

`wave48` now carries those as two named dissociation gates instead of one brittle universal, which
is a stronger statement than the correlation it replaced: `rt_t18` row 25 c12 is not causal, shown
both ways round. This is the third time a gate of mine has failed because it asserted "in every
session" about a quantity an experiment was about to change on purpose; the pattern is worth
naming, and the fix is always to state which sessions the claim is about.

All green: `wave40` 47/0, `wave45` 25/0, `wave47` 16/0, `wave48` 32/0, `wave49` 34/0, `wave50`
28/0, `wave51` 22/0, `wave52` 29/0, `wave53` 15/0, `wave54` 35/0, `m3og.py` 0 failed, plus
`rt_table`, `diff_dump`, `extract_result`, `test_partial_answer`.

#### The run

```
./linux/vtotal_bias_stage2.sh --vrow14-off --firmware-shown 4.04   # level 64 insists
./linux/vtotal_bias_stage2.sh --vheight    --firmware-shown 4.04
  (then 4K 24p -> HD 120p -> 4K 24p, recording in each)
./linux/vtotal_bias_stage2.sh --after      --firmware-shown 4.04
./linux/vtotal_bias_stage2.sh --diff
```

What to read: **`sgc1_param +0x3c` should go to 3620 as before — that is the control.** The new
question is whether anything reflects 2560: a changed byte in `dfe_img0`/`dfe_img1`, `size_rt_ntsc`,
`enc_state_yc`, or a new value in `sgc1_param`'s untouched fields. Wave 53 established that a V
change alone moves **nothing** in 23 ranges, so any downstream movement at all is attributable to
the height.

### Wave 55 (2026-12-07): the height write landed; the run cannot answer liveness

Three things happened in the `165959Z` session and only the first was intended.

**1. The write landed exactly as designed.** `rt_t14` differs from stock in **four bytes** —
e25's V and height, nothing else — and the siblings are at stock, so one entry changed:

| | e19 V | e22 V | e25 V | e25 height | drive V |
|---|---|---|---|---|---|
| `163533Z` (Wave 51) | 3620 | 3620 | 3620 | 2160 | **3620** |
| `165959Z` (this run) | 3300 | 3300 | **3620** | **2560** | 3300 |

**2. The camera restarted** between the two runs — uptime fell **941 s → 118 s** — and the
installer rebuilt `rt_t14` from firmware. That is why `--vrow14-off` reported `NOTHING TO DO` and
why the drive was back at 3300 *before* the write. Proof independent of timestamps: level 64
refuses unless e19/e22 read stock, and it reported `DONE`.

**3. No mode change followed the write** (67 s, no cycling), so the drive was never re-latched.
**Liveness is untested. This is not a negative result.**

`2560` appears **nowhere** it did not already appear, in the camera's entire dumped memory.

#### Two things the `--diff` against stock got wrong

- **`enc_state_yc`'s "38 of 128 bytes differ" is not signal.** It differs from stock by 37–41
  bytes in **ten** sessions, including ones recorded before any write existed. **Stock is the
  outlier**: it is one of only three dumps taken before the camera had configured an encoder
  (`041816Z`, `043521Z`, `153655Z` are all-zero).
- Against the Wave 51 session only **3** bytes differ, and all three lie in one word at `+0x58`
  which holds a **pointer** — `0x60a5da00`, `0x60a5dd00`, `0x65d5fd00`, `0x68ea3a00` across
  sessions. A buffer address, not geometry.

Both are now fixed in the tool rather than left as lore. `diff_dump.py` reports `enc_state_yc`
in its own category with the reason, and **prints whether the uptime fell between the two dumps** —
the check that would have caught the restart immediately. `vtotal_bias_stage2.sh` now says, in
the recipe itself, not to restart between the write and the mode cycle.

#### Two persistence classes — Wave 47 refined, not contradicted

| object | across the `16:58:01` restart |
|---|---|
| `vt_bias_obj +0xb0` (`.bss`) | **survived**: 320 before and after |
| `rt_t14` e25 V (a table) | **lost**: 3620 → stock 3300 |

"A restart clears it" is **true of the tables and false of `.bss`**. The installer re-runs at boot
and rebuilds `rt_t18`/`rt_t40`/`rt_t14`; `.bss` is carried through. Both earlier findings were
right about different objects.

#### The most interesting gate failure yet

"In EVERY session" broke for the **fourth** time, and this break earned its keep. `165959Z` holds
a **written** e25 (V3620) with the hardware still at 3300. So the table and the drive agree in
every session *except* one where a write had not yet been latched — which is itself the evidence
that **the drive copies the table at a mode change rather than reading it continuously**, and
explains why Wave 51 needed the 4K → 120p → 4K cycle. `wave50` now states that and names the
exception; `wave48`'s dissociation gate became existential; `wave49`'s exclusion counts rather
than assumes one.

`research/deep_analysis/scripts/wave55.py`, **21 gates, all passing.** All green: `wave40` 47/0,
`wave45` 25/0, `wave47` 16/0, `wave48` 33/0, `wave49` 34/0, `wave50` 31/0, `wave51` 22/0,
`wave52` 29/0, `wave53` 15/0, `wave54` 35/0, `wave55` 21/0, `m3og.py` 0 failed, plus `rt_table`,
`diff_dump`, `extract_result`, `test_partial_answer`.

#### The re-run, which now answers two questions at once

Because only e25 was written this time, the cycle tests **both** open questions together:

- **Is e25 the live entry?** Wave 51 wrote e19, e22 *and* e25, so its attribution was never
  airtight (Wave 54 said so). If the drive reaches 3620 from e25 alone, it is settled.
- **Is the height live?** The same run shows whether anything reflects 2560.

If the drive stays at 3300 after a real mode cycle, the live entry is e19 or e22 and Wave 51's
attribution needs correcting.

### Wave 56 (2026-12-07): **e19 is the live timing row, and it is the only one**

Three single-entry writes, three before/after pairs, each with the drive confirmed to have run
in between. Together they finish what Wave 51 started:

| write | pair | table after | live V | verdict |
|---|---|---|---|---|
| e25 V + height | `182648Z` → `182816Z` | e25 3620, Ht 2560 | **3300** | NOT live |
| e19 V (the undo) | `222121Z` → `222434Z` | e19 3620 → 3300 | **3620 → 3300** | **LIVE** |
| e22 V | `222434Z` → `222952Z` | e22 3620 | **3300** | NOT live |

So Wave 51's three-entry write moved the hardware **because of e19 alone**. The 4K geometry row
e25 does not supply the drive's timing, and neither does e22. `rt_t14` → `sgc1_param +0x3c` is a
one-row relationship, and the row is 19.

#### The e19 pair is single-variable, which the morning's run was not

On `190556Z` → `190926Z` the VTOTAL bias also changed **320 → 0** (`vt_bias_obj +0xb0`), so
attribution had an open confound and the handoff said so. By `222121Z` the bias was already 0 and
stayed 0, so the undo moved exactly one 32-bit word. The diff is two bytes of `rt_t14` at
`+0x8f4` — e19's V halfword, `19 × 0x78 + 0xc` — and two bytes of `sgc1_param` at `+0x3c`.
Nothing else outside the volatile set, so **Wave 53's isolation holds a third time**:
`enc_state_yc`, `avc_row4`, `create_ch_23976`, `yc_mode_table`, `rt_t18` and `rt_t40` are all
byte-identical across it.

The e19 patch had also survived **three idle hours** — written at `190819Z`, still live at
`222121Z` with the drive running 455 × 3620. Nothing rebuilt it because nothing restarted.

#### Why the two nulls are real nulls

A table write does nothing until a mode change, so a null proves nothing unless the drive
actually ran, and §5 records two runs wasted on exactly that. Both of today's after-dumps
stalled, and a stall truncates the tail of the result — which is where the encoder summary and
the klog live. **The evidence survives in `refresh_state` instead.** `+0x14` and `+0x48` are an
`(n, n+1)` pair that climbs with drive activity inside a boot and **resets at boot**:

```
e25 pair   390 -> 5344    (+4954)
e19 pair 10670 -> 47984   (+37314)
e22 pair 47984 -> 63304   (+15320)
```

In all three the drive ran between the write and the dump. In the e19 pair the live V changed at
all, which by itself proves a re-latch, since the drive only re-reads the table on a mode change.

That counter also answers what `diff_dump.py` reported as "cannot tell" whenever a session has no
klog: **a decrease between two dumps marks a restart.** `diff_dump.py` now falls back to it and
prints both the restart verdict and the activity delta, so a null can be judged from a stalled
dump. It is 16-bit; `222952Z` sits at 63304, close to a wrap, and a wrap would read as a decrease.

#### Four gates I had to correct, and one tool that was lying

Four earlier gates failed on a correct camera, all for the same reason §5 warns about: a
universal claim over a session set that keeps growing. **None was weakened to match** — each kept
its property and gained a gate for the exception, because the exception is the finding.

- **wave48** classified a session by e25's V alone, so a session with e19 written but e25 stock
  landed in "neither table written" while its drive had moved. It now reads all three rows, and
  **dissociation 3** asserts the exception directly: e25 and `rt_t18` stock, drive moved, because
  e19 was written.
- **wave49** excluded a session only when e25 was written; it now excludes any written row.
- **wave50**'s "exactly one session has e25 disagreeing with the hardware" is now **two kinds**:
  *table ahead of drive* (e25 written, drive unmoved) and *drive ahead of a stock e25* (e19 is
  live). The second kind is Wave 56.
- **wave55**'s "one of only three dumps where `enc_state_yc` is all zero" counted a set that
  grows with every pre-recording dump. The durable claim is that **stock is not special** — it is
  one of several — and that is what it now asserts.

And `diff_dump.py` was reporting **`staging` as signal** in every diff. It differs by a handful of
scattered single bytes at repeating offsets between pairs with nothing else in common, including
`190556Z`/`190926Z` and `182648Z`/`182816Z`. It is volatile bookkeeping and is now in `VOLATILE`.
Its selftest asserted equality against that set; since `staging` only moves when the drive has
run and nothing separates the two reference stock dumps, it now asserts that everything differing
is volatile and that at least the original three do.

#### What this does and does not buy for open gate

It pins the timing path completely: **e19 is the only row worth writing for 4K 24p timing**, which
retires the e22 and e25 branches and means the e19 height and H fields are the ones to try next.
It buys **no picture**. Wave 53 already proved the V lever is isolated, and this wave confirms it
again on two more pairs. The height path remains untested, and codex's static trace
(`STAGING_TRACE.md`) could not say which row reaches the drive — the fill of the staging block
sits behind an unresolved indirect callback. **Static analysis could not choose row 19 or 25; the
camera did.**

`research/deep_analysis/scripts/wave56.py`, **35 gates, all passing.**

### Wave 57 (2026-12-08): **`sgc1_param +0x30` is a byte-exact image of `rt_t14` row 19**

No new disassembly, no new camera time. It fell out of the 20 sessions already
under `windows/camera_private/`, after the operator's film-sim pack prompted a
search of every dumped range for e19's timing values.

`sgc1_param + 0x30 + k == rt_t14[19] + k`, for the full `0x78` of the row, in
**every one of 21 dumps**, and row 19 is the **only one of the 47** that matches.
The mapping is a constant shift:

| `rt_t14` | field | `sgc1_param` |
|---|---|---|
| w2 `+0x08` | hmax 455 | `+0x38` |
| w3 `+0x0c` | vmax 3300 | `+0x3c` |
| w12 `+0x30` | width 2000 | `+0x60` |
| w20 `+0x50` | height 1124 | `+0x80` |
| w26 `+0x68` | hmax2 910 | `+0x98` |
| w27 `+0x6c` | **readout lines 1154** | **`+0x9c`** |

Three consequences.

**Row 19 is confirmed live by an independent route.** Wave 56 proved it by
writing the row and watching the drive follow. This proves it structurally,
across sessions including untouched stock ones, and 11 of the 30 words carry
values that tell e19 apart from e22 and e25 — so the match identifies the row
rather than reflecting values its siblings share. The image is live, not a
boot-time snapshot: all three sessions where we raised e19's V to 3620 carry
3620 in the image, and every other session carries 3300.

**w27 reaches the live drive block.** Whatever consumes `sgc1_param` sees it.
This substantially answers the question two static passes declined to answer —
`w27` is not an orphan field, and the whole row propagates, not a chosen few.
It does not establish what the hardware *does* with it; it establishes that it
arrives.

**It explains Wave 52.** The image spans `+0x30`..`+0xa8`, so the `+0xa8` that
Wave 52 found stale while `+0x3c` tracked live V is the first byte *past* the
image — a neighbouring field, not a stale copy of one. The puzzle was an
off-by-one in our model of the block, not a dissociation in the firmware.

**Falsifiable prediction for level 74.** It writes e19 w27 `1154 -> 1362` and
nothing else. After the 4K 24p -> HD 120p -> 4K 24p cycle, `sgc1_param +0x9c`
must read **1362**. If it reads 1154, the image is not refreshed by a mode
change and this model is wrong. Gated in `scripts/wave57.py` (17 gates).

### Wave 58 (2026-12-08): **the object at `0x641fec38` is the master index of the sensor timing system**

One 176-byte read on the camera (`--context`, session
`M3K2_20261208T025348Z_context`) settled every open question about the row
accessor's object at once. Until now the accessor `FUN_637b4920`
(`ldr r3,[r0,#4]`; `cmp r1,r3`; `ldr r3,[r0,#0x14]`; `movs r0,#0x78`;
`mla r0,r0,r1,r3`) was proven to be a `0x78`-stride, bound-checked row reader
that is vtable-dispatched — the words at `0x646bb260` and `0x646bb3b0` both hold
`0x637b4921` — but the runtime object it reads from had never been in a dumped
range. A whole-dump search for the word `0x64200000` had returned **zero** hits
for want of coverage, not for want of truth.

The `--context` read covered `[0x641fec38, 0x641fece8)` and resolved it. **Four
predictions made before the camera was touched all held, from the raw bytes:**

| field | value | meaning |
|---|---|---|
| `+0x00` | `0x646bb248` | **vtable A** — slot 6 (`+0x18`) is `0x646bb260` = `0x637b4921`, the `rt_t14` accessor |
| `+0x04` | `0x0000002f` | the row **bound, 47** |
| `+0x14` | `0x64200000` | **`rt_t14`** base (ours, Wave 56/57) |
| `+0x18` | `0x641fece8` | `rt_t18` base (bionz-x's recorded value) |
| `+0x40` | `0x641ff674` | `rt_t40` base |

Verified against `av-cam.bin`: the object sits in the loaded image region but
its `0x641fec38` bytes are **all zero in the image** — it is BSS the boot
installer fills, which is why a table/object write here does not survive a
restart (consistent with Wave 55's two persistence classes). Vtable A
(`0x646bb248`) is in-image and holds twelve in-image Thumb pointers; slot 6 is
the accessor.

**The object is the index of the whole table family.** Besides the three built
runtime tables (`rt_t10`/`t14`/`t18`/`t40`/`t1c` at `+0x10`/`+0x14`/`+0x18`/
`+0x40`/`+0x1c`) it holds the **source tables** the installer builds `rt_t14`
from: `+0x38 = 0x63e20f58` (timing source, stride `0x18`) and
`+0x34 = 0x63e21840` (geometry source, stride `0x4c`) — the two addresses the
mode-descriptor notes already named. Four independent `base + 47*stride ==
stored_limit` arithmetic checks hold (ID list stride 4, timing source `0x18`,
geometry source `0x4c`, `table_0x20` stride 8), and `rt_t14` ends exactly where
the stride-`0x30` table at `0x64201608` begins. It also independently confirms
bionz-x's "Clock C" (`+0x24 = 0x63e4e79c`) and "Descriptor D"
(`+0x28 = 0x63e22724`).

**The hook question is now concrete, not inferred.** The object dispatches
through vtable A, so the single 4-byte word at `0x646bb260` is the `rt_t14` row
accessor it actually calls. That is a far smaller and safer redirect surface
than a code trampoline. What is still *not* shown is that a call reaches this
slot on the sensor-drive path specifically — the structure is confirmed; a live
call through it is not. Gated in `scripts/wave58.py` (18 gates).

### Wave 59 (2026-12-08): **the LIRO tail is read, and it looks free — a decayed `0xAA` fill**

`HOOK_PLAN.md` Step 0 asked one read-only question before any code injection: is
the window the film-sim pack treats as free actually free on *this* body? Our
dumps had never reached it — the highest VA we dumped was `0x64745700`, and the
image ends at `0x6475e578` — so "free" rested on the pack's word. The operator
ran six read-only levels (78/83/79/80/81/84) covering `[0x6481b300, 0x648c5ffd)`
**exactly** (699,645 bytes) in one power-on, including the pack's SHM
(`0x64860000`) and injected-code (`0x64864000`) windows.

All six ranges are the **same thing**: ~57% of bytes are exactly `0xAA`, and
~98% are within two bit-flips of `0xAA`. The deviations are dominated by the
single-bit neighbours of `0xAA` (`0xEA`/`0xAE`/`0xA8`/`0x8A`) — the decay of an
un-refreshed `0xAA` poison fill, not structure. Across all 174,911 words there
are **3** that happen to fall in the image VA span (density `1.7e-5`); each is
itself `0xaa`-family garbage (`0x63aa82ba` and the like), none is adjacent to
another, none is a real base. No code, no pointers, no table.

**What this establishes:**
- the window is above the image and holds nothing — consistent with unused DRAM;
- the two windows the pack writes are the same poison as their neighbours, so
  the pack is **not resident** — the camera was in a stock-ish state for these
  reads.

**Stability across a restart — resolved the same session.** The operator
restarted the camera and re-dumped the SHM and code windows
(`031804Z`/`031830Z`, ~22 min after `025618Z`/`025702Z`). A freeness read needs
no mode cycle; the restart is the stronger test, because it shows nothing claims
the window across a boot. The two reads differ in ~5% of bytes, but the change
is `0xAA`-family flicker, **not** structured use: ≥96% of changed bytes are
within 3 bits of `0xAA` in *both* reads, the longest consecutive changed run is
**3 bytes**, and **no** new in-image pointer appears. So the window stays free
poison across a restart — but it is **not byte-stable**: ~5% idle bit-flip means
anything written here must be read back and verified, as the helper already does
on every write. It is also not zero. These ten gates are in `wave59.py`.

Session-state caveat (not a freeness fact): the Step-0 baseline dump
`M3K2_20261208T025306Z_dump` was taken with `rt_t14` e22 V still reading **3620**
(a residual `--ve22` patch); e19/e24/e25, the VTOTAL-bias bytes and the live
drive (V3300) were stock. `rt_t14` lives far below this tail, so it does not bear
on freeness, but this dump is not a clean stock baseline.

Gated in `scripts/wave59.py` (42 gates).

### Wave 61 (2026-12-08): **the e19 reversal, run on a verified-clean baseline**

The pending §0b action, finally run — and it produced an unexpected result that
is more interesting than the one it was designed to get.
`M3K2_20261208T211455Z_ve19` wrote e19 V 3300 → 3620 at 21:14:55Z;
`M3K2_20261208T211557Z_dump` followed at 21:15:57Z, 62 seconds later.

**[Proven-from-camera] No recording happened in between, so the propagation to
`sgc1_param` did not need one.** The card holds **zero** files written after
21:14:00Z, checked by `find -newermt` across the whole volume. The three newest
clips (`C0218`–`C0220`) are from **17:27:16–40Z**, about 3 h 47 m *before* the
write. They are a textbook mode cycle — 4K24 (96 frames), HD120 (540), 4K24
(120), 4–5 s each — but they belong to an earlier session, not this one. An
initial draft of this section claimed the operator cycled and recorded between
the two steps; the card falsifies that and the claim is withdrawn.

So `sgc1_param +0x3c` moved to 3620 within 62 seconds of the RAM write, with no
clip recorded and no restart. **[Inferred] The trigger is not identified.** The
candidates are the refresh loop — the `ve19` step itself reported
`Refresh-loop switch: flag byte 0x40  refresh loop on, NO FORCED RESTART` — a
mode change without recording, or the imaging path resuming when the helper
session released the camera. Distinguishing them needs the stage-C logger, and
this is good news for that plan: **if the copy path re-runs on its own, the
logger can observe it without the operator driving the camera through modes.**

**The baseline was clean, and this is checkable rather than assumed.**
`rt_t14` e22 V read **3620** in the previous session
(`M3K2_20261208T025306Z_dump`, a residual `--ve22` patch) and reads **3300**
here. Only a power cycle clears that, so the tables were rebuilt from ROM
between the two sessions and the write landed on stock values. The level's own
preconditions also passed (e22/e25 stock, e25 height 2160, rt_t18/rt_t40 row 25
stock, all eight VTOTAL-bias bytes zero) and the step reported
`DONE: 0x00000004 bytes written in 0x00000001 run, read back`.

**[Proven-from-camera] The staging block tracks e19 specifically, not any row
edit.** Across the 23 sessions that carry `mem_sgc1_param_0x64326dc4.bin`:

| session | `t14[19]` V | `t14[22]` V | `sgc1_param +0x3c` V |
|---|---:|---:|---:|
| `20261207T190926Z` | 3620 | 3300 | **3620** |
| `20261207T222121Z` | 3620 | 3300 | **3620** |
| `20261207T222434Z` | 3300 | 3300 | 3300 |
| `20261207T222952Z` | 3300 | 3620 | **3300** |
| `20261208T025306Z` | 3300 | 3620 | **3300** |
| `20261208T211557Z` | **3620** | 3300 | **3620** |

e19 patched → `sgc1_param` V is 3620, now **three** times. e22 patched alone →
`sgc1_param` V stays 3300, in **two** separate sessions. `20261207T222434Z` is
the reversal direction from Dec 7: e19 back to 3300, `sgc1_param` back to 3300.
So the correspondence is specific to row 19 and moves in both directions.

Taken with Wave 57 (`sgc1_param +0x30` is a byte-exact image of `rt_t14` row 19)
and Wave 60 (one producer builds the block from seven tables at one index,
matching at five offsets, three of them uniquely row 19), the read path from e19
to the published staging block is as well evidenced as dumps can make it.

**[NOT established] That the sensor drive changed.** This shows the staging
block carries the patched V, not that recorded frames differ. **There is no clip
recorded under the patch** — the card proves none was made — so this cannot be
checked from existing footage, and the comparison still needs a camera session:
patch e19, record 4K 24p, then compare against stock.

**A usable stock control already exists for that comparison.** `C0218`
(4K24, 96 frames), `C0219` (HD120, 540) and `C0220` (4K24, 120), 17:27Z
2026-12-08, were recorded while the live 4K24 drive was V3300 — at worst e22 was
still patched, and e22 is proven not to reach `sgc1_param` (two sessions). A
matching patched triple would make a fair pair. Framing was not controlled, so
treat field-of-view comparisons as indicative rather than decisive, and prefer
holding the camera fixed for the next pair.

**[Note] The dump stalled** at 350,845 of 353,917 bytes — the known Wave 39
flake. `linux/extract_result.py` salvaged **43 of 44** ranges; only `dfe_mux0`
(40 of 200 bytes) was dropped, and it does not bear on this result.

### Wave 62 (2026-12-08): **the patched timing survives a 16 s recording — and my `rt_t24`/`rt_t28` prediction is falsified**

Two results from one session, one positive and one a correction of my own work.

#### 1. [Proven-from-camera] e19 V=3620 is sustained through a full 4K 24p recording

Sequence, all on one power-on: `--baseline` (stock) → 10 s 4K24 clip (`C0222`)
→ `--ve19` (`M3K2_20261208T223800Z_ve19`, `identity 3 same / 0 differ`,
`DONE: 0x00000004 bytes written in 0x00000001 run, read back`) → **16 s 4K24
clip** (`C0223`, 384 frames) → `--after`
(`M3K2_20261208T224629Z_dump`, salvaged, 53 ranges).

After the recording:

```
rt_t14[19] +0x0c (V) = 3620      rt_t14[22] +0x0c (V) = 3300
sgc1_param +0x3c  (V) = 3620     sgc1_param +0x38  (H) = 455
```

**The firmware did not revert the patch.** `m3og.py:85` records that the loop
raises `S-Ele Refresh ng force exception` after ten refreshes of a lost output
sync and *puts the 4.04 bytes back*. At the observed rate that threshold is
about a second. Sixteen seconds of recording passed without it firing.

**[Proven-from-camera] The refresh loop shows no distress.** Comparing the stock
baseline against the post-recording dump:

| range | result |
|---|---|
| `refresh_latch` (`0x64688a80`) | **0 of 24 words differ** — no fault latched |
| `refresh_state +0x14` | `0x180` → `0x244a` (**+8906**) |
| `refresh_state +0x48` | `0x181` → `0x244b` (**+8906**) |

The two counters advanced by the same 8,906 and remain **exactly one apart** —
the healthy signature `m3og.py:66` documents. So roughly 8,900 refresh
iterations ran across the patched recording with no latched error and no
divergence. (8,906 counts over the 612 s between dumps is ~14.6/s, somewhat
above the "about nine times a second" in `m3og.py:66`; the rate may vary with
mode. Noted, not resolved.)

This is positive evidence the patched timing was **accepted**, not merely
tolerated for an instant. It still does **not** show the sensor readout changed:
that needs the clips, and `C0222` (stock, 10 s) versus `C0223` (patched, 16 s)
is the controlled pair for it, shot back to back on one power-on. The operator
confirms the only flicker is Christmas lighting, not the sensor.

#### 2. [Falsified] `sgc1_param +0x0fc` and `+0x130` do NOT come from `0x63e4e79c` / `0x63e22724`

Wave 60 predicted these two offsets were sourced from context fields `+0x24` and
`+0x28`, with bases `0x63e4e79c` and `0x63e22724`. Stage F added both as
read-only ranges and this session dumped them. **The prediction is wrong:**

```
sgc1_param +0x0fc (0x34 bytes) searched in rt_t24 (2444 bytes): 0 occurrences
sgc1_param +0x130 (0x12 bytes) searched in rt_t28  (846 bytes): 0 occurrences
```

Not at row boundaries and **not at any alignment**. Both tables hold live data
(68.4% and 41.3% nonzero), so the addresses are real — they are simply not these
sources.

**The error was mine and it was a sourcing error, not a codex one.** I took the
two bases from a *single* session's context dump (`M3K2_20261208T025348Z_context`)
and wrote in Wave 60 that the values were "constant across all 22 sessions". The
context object `0x641fec38` is dumped in only that one session, so that claim had
no support. The stage-E and stage-F briefs inherited it and codex implemented it
faithfully.

**So Wave 60 stands at five of seven, with the remaining two now disproven rather
than merely untested.** The fix is one more read-only range: **dump the context
object `0x641fec38` in the same session as `sgc1_param`**, so its fields are read
instead of assumed.

#### 3. The five proven offsets reproduce in two further sessions

Both of today's dumps re-tested, bringing the total to 24 sessions:

| `sgc1_param` | source | rows matched | unique to 19 |
|---|---|---|---|
| `+0x000` | `rt_t10[19]` | {18, 19} | no |
| `+0x030` | `rt_t14[19]` | {19} | **yes** |
| `+0x0a8` | `rt_t18[19]` | {19} | **yes** |
| `+0x0dc` | `rt_t1c[19]` | {19} | **yes** |

Identical in the stock baseline and the patched session.

#### Operational notes

`sudo ./linux/vtotal_bias_stage2.sh --baseline` leaves its session folder
**root-owned**, which blocks `extract_result.py`. `linux/run.sh` restores
ownership only when it invokes `sudo` itself; invoked as root it takes the direct
`exec` path at `run.sh:34-36` and the `chown -R` never runs. Worth fixing to
chown back via `SUDO_UID` even when already root.

Both dumps stalled near the end again (359,462 of 362,534 and 356,304 of
~356,695) and both salvaged cleanly — 53 and 55 ranges, losing only `reglist`
and nothing load-bearing.

#### 4. The clip pair: clean footage, no distortion, FOV not measurable

`C0222` (stock, 10 s) and `C0223` (patched, 16 s). Container parameters are
identical: 3840x2160 coded 3840x2160, 24000/1001, 240 frames / 10.010 s versus
384 frames / 16.016 s, 98.4 Mb/s versus 97.2 Mb/s.

**[Proven-from-camera] The patched clip is clean.** No tearing, banding or
corruption; frame count matches duration exactly; `ffmpeg` reports no dropped or
duplicated frames. A 16-second 4K 24p recording completed normally with
`rt_t14` e19 V = 3620 live.

**[Proven-from-camera] Neither clip shows aspect distortion.** Both frame the
same subject with normal proportions. Had the *active* readout height changed
while the output kept 2160 lines, vertical squash or stretch is the expected
artefact. None is present.

**[NOT established] Field of view.** Framing differs between takes -- the
subject is larger and higher in `C0223` -- because the camera was repositioned
after `C0221` was re-shot for focus. The pair is not a controlled FOV
comparison and no readout-height conclusion can be drawn from it.

**This is the expected outcome, not a null result.** V is VTOTAL, total lines
including blanking; active height is the separate `T14_HEIGHT_VALUE 2560`.
Raising VTOTAL adds blanking, not scene, so unchanged FOV is what this patch
should produce. What the clips establish is that the sensor accepted ~9.7% more
total lines for 16 seconds of continuous 4K 24p with no latched fault -- the
timing headroom a taller active readout would require.

A decisive FOV test needs the *active height* moved, not VTOTAL, with a
controlled pair: tripod, identical framing and focus, ideally a ruled target in
frame so vertical coverage can be measured rather than eyeballed.

### Wave 63 (2026-12-08): **e19 height IS live to the staging block, but does NOT change the recording**

The decisive height experiment, `ve19ht`, run for the first time. It writes two
words to `rt_t14` e19: w20 1124 -> 1332 (`0x64200938`) and V 3300 -> 3911
(`0x642008f4`). Write confirmed: `DONE: 0x00000008 bytes written in 0x00000002
runs, each read back`. Sequence on one power-on: `--baseline` + stock 4K24 clip
(`C0224`) -> `--ve19ht` + patched 4K24 clip (`C0225`) -> `--after`.

#### [Proven-from-camera] Both words propagate to the staging block

| | `rt_t14` e19 V | e19 w20 | `sgc1_param +0x3c` | `sgc1_param +0x80` |
|---|---:|---:|---:|---:|
| baseline (before) | 3300 | 1124 | 3300 | 1124 |
| after ve19ht + rec | **3911** | **1332** | **3911** | **1332** |

The w20 word lands at `sgc1_param +0x80` because the whole e19 row is mirrored to
`sgc1_param +0x30` (Wave 57), and `0x30 + (w20 offset 0x50) = 0x80`. The full
`+0x30` block still equals `rt_t14[19]` byte-for-byte. So e19's height word is
**live** in the sense that matters structurally: it flows through the same
producer/staging path as V, and it held through the mode cycle and recording.

#### [Proven-from-camera] The recorded field of view did NOT change

`C0224` (stock) and `C0225` (patched) were shot on a tripod, same framing, same
room scene. Quantitative comparison of a t=3 s frame from each (downscaled
grayscale, row-wise horizontal-edge profile, cross-correlated for vertical
shift/scale):

- best vertical lag: **0 rows**, correlation **0.996**
- strongest horizontal-edge rows identical in both: 10, 120, 180, 190, 980, 990 px

No vertical shift, no vertical scaling. Had the active readout grown, a taller
scene mapped into the same 2160 output would show as vertical compression or a
feature shift. There is none. Both clips are clean 3840x2160 24000/1001, no
corruption, frame count matching duration.

#### The conclusion: rt_t14 height is necessary but not sufficient

The `ve19ht` level warned it exactly: *"it does not promise a taller recording,
because output geometry is asserted elsewhere, including baked ROM u16 heights."*
This run proves that warning on hardware. **Patching `rt_t14`'s source height is
live all the way to `sgc1_param`, yet the output geometry is clamped downstream.**
The level names the likely clamps: baked ROM u16 heights at `avc_row4`
(`0x63e341ea`) and `create_ch_23976` (`0x63e38a92`). Those are the next targets:
the open-gate goal now needs the *downstream* height assertion moved, not just
the `rt_t14` source. A `rt_t14` height patch alone is confirmed insufficient.

#### Note

All three sessions were `sudo`-run and left root-owned (the `run.sh:34-36`
chown-skip bug, still unfixed). All salvaged cleanly after a `chown`: the
after-dump dropped only `image_page` and `rt_t1c`, neither load-bearing here.

### Wave 64 (2026-12-09): **the 4K output height is a ROM-code immediate — stage G verdict and a RAM lead**

Stage G (`HEIGHT_CLAMP_TRACE.md`) chased the downstream clamp Wave 63 exposed.
Verdict `UNRESOLVED`, verified here rather than relayed.

#### [Proven-from-firmware] The 4K channel height is a hardcoded instruction immediate

At `0x639f4564`, verified byte-for-byte:

```
0x639f4564  4ff47063  mov.w r3, #0xf00   ; 3840 width
0x639f4568  2380      strh  r3, [r4]
0x639f456a  4ff40763  mov.w r3, #0x870   ; 2160 height  <-- the clamp
0x639f456e  6380      strh  r3, [r4, #2]
```

The 4K geometry (3840x2160) is **baked into the instruction stream as immediates**,
not read from a RAM table. Changing it at this source is a **code patch**
(`4ff40763` re-encoded), not the `/dev/mem` data write every lever so far has
used. This is why the `avc_row4` / `create_ch_23976` ROM rows have no direct
references (Wave 63): the operative 4K height does not come from those rows at
all — it is this immediate. G confirmed `create_ch`'s `row+0x1a` height is read
three times but only **compared** against `open_param` (a matcher/validator), not
used as the emitted height.

#### [Proven-from-camera] But it is written into a RAM struct, and RAM holds 2160

`strh r3, [r4, #2]` writes the 2160 into a RAM structure. G named untraced RAM
BSS height fields; two of them are already in a dumped range
(`yc_mode_table` `0x6433a2ec`):

| field | stock baseline | ve19ht + recording |
|---|---:|---:|
| `0x6433a37a` | 2160 | 2160 |
| `0x6433a384` | 2160 | 2160 |

Both hold **2160 in RAM** and did **not** track the `rt_t14` e19 height change —
consistent with an independent downstream assertion, exactly the behaviour
Wave 63 saw in the recording. **These are candidate RAM-patchable clamps:** if
the output path reads height from one of them (rather than re-reading the ROM
immediate), a helper could overwrite it live. G did not resolve whether they are
the operative read — that is the open question.

#### What this means and the next moves

- **[Inferred]** Open-gate height is asserted at least partly by ROM code, so a
  pure `/dev/mem` lever may not be sufficient — unless one of the RAM BSS 2160
  fields is the operative encoder height.
- Three more untraced fields (`0x64134f3a`/`+0x42`/`+0x4a`) are **not dumped**;
  they need read-only ranges to check, same shape as the Wave 62 context gap.
- The decisive static question G left open: does the output/encoder path read its
  height from `0x6433a37a`/`0x6433a384` (RAM, patchable) or from the `0x639f456a`
  immediate / a register copy (ROM, code-patch only)? That picks the entire
  strategy and is the next brief.

Searched channels (G, bounded negative): anchored CFG spans, `picxref`
object-offset model with `0x10000` cap, `gotxref` aligned-word/GOT-load scans.
Computed dispatch and runtime callbacks remain outside the negative.
Gate suite after G: selector/`hook_harness`/`wave40`/`wave45`/`m3og` all green,
66 gates in the G additions.

### Wave 65 (2026-12-09): **CORRECTION — e19 is the standby/Live-View row; the 4K24 record drive is slot 28**

An external workspace review (treated as leads, every claim re-verified here
against `av-cam.bin` and the dumps) surfaced a model error running back to
Wave 56. Our waves centered `rt_t14` **row 19** as "the live 4K24 timing row."
It is not. Row 19 is the **binned standby / Live-View** drive that is active
whenever the helper dumps over USB; the actual **4K full-frame recording drive
is slot/row 28**. Three independent confirmations, all checked here:

1. **The helper has said so all along.** `m3og`'s own result prints
   `4K full-frame drive: 59.94 (slot 28)` in **34 sessions**. We read past it.
2. **`rt_t14` row 28 is the full readout.** From `M3K2_20261208T225544Z_dump`:
   row 28 `id=0x1f` (31), `w20 (+0x50) = 3376`; row 27 `id=137`, `w20=3376`.
   Row 19 `id=7` is `w20=1124` (patched 1332 in ve19ht), rows 24/25 `id=76/77`
   are `w20=2160`. So 28 carries the tall (3376) readout, distinct from the
   2160 output rows and the 1124 standby row.
3. **`rt_t18` row 28 holds the documented freeze ceiling.** Row 28 =
   `[4758, _, 3734, …]`; `3734` is exactly the receiver VTOTAL freeze named in
   `docs/01-open-gate.md:19` ("the receiver's VTOTAL is **3734**"). Row 28 is
   the drive the open-gate freeze docs are about.

**What was right and what was wrong.** The camera *data* from Waves 56–63 stands
— e19 patches did exactly what the dumps show. The *interpretation* was wrong:
`sgc1_param` reflects standby geometry (row 19) because the dump is taken in
standby, so Wave 56's "e19 moved the drive" measured the **standby** drive, and
Wave 63's unchanged 4K24 FOV is explained simply — **we patched the standby row,
never the record drive (28)**. No downstream-clamp story is needed for that part.

**Reconciliation with the kit.** `m3og.py`'s own test sequence (tests 1–16,
`docs/01-open-gate.md`) already works the *recording* drive: it moves the sensor
window, both front-end records and the timing pair together on the taller drive,
and hits the 3734 freeze (`SetZpdPreOutParams`). The kit was on the right drive;
our deep-analysis waves diverged onto the e19 standby lever. This corrects course
back to the kit's target.

**Consequence for the open-gate path.** The target is **row 28**, and the walls,
now all tied to one drive:
- `rt_t18[28]` VTOTAL **3734** freeze (RAM/.data, dumped — a patchable lever).
- Stage H's output-height clamp `0x639f456a` `mov.w r3,#0x870` (2160).
- **[Inferred, from the review — to confirm] a persistence trap on Stage H's
  verdict:** `0x639f456a` is in `.text` (`0x639fxxxx`), the same memory class as
  test18's vtotal_bias code patch (`0x63b65f48`) that **reverted on camera**,
  while `.rodata`/`.data` patches (`0x63e3xxxx`, reglist, rt_t14) persisted
  (`docs/01-open-gate.md:81-94`). So a `/dev/mem` write to `0x639f456a` would
  likely revert, and a persistent code change needs the LIRO hook — which is
  Stage E's still-BLOCKED I-cache question. A code-immediate clamp may be the
  hardest of the three walls, not the easiest.

Next: re-point the experiment at row 28 (sensor window + FE records + timing pair
+ the 3734 freeze), per the kit's own test line, not row 19.

### Wave 66 (2026-12-09): **a verified pure-RAM movie-mode override at 0x6433aa50 — the most promising lever yet**

From the second external review (prism-woven), verified here. Two claims checked;
one confirmed strongly, one failed — recording both.

#### [Proven-from-firmware] 0x6433aa50 is a dormant, RAM-writable movie-mode override

Disassembly at `0x63937abc` (inside `FUN_63937a30`, a movie-mode/geometry
selector that writes to output pointers `[r1]`/`[r2]`), exact:
```
0x63937abc  ldr r2,[pc,#0x10]   ; 0x4298
0x63937abe  ldr r3,[r3,r2]      ; [0x647538b4+0x4298]=[0x64757b4c]=0x6433aa40 (cam_status)
0x63937ac0  ldr r3,[r3,#0x10]   ; *(0x6433aa50)
0x63937ac2  cbz r3,0x63937ac6   ; if zero, skip
0x63937ac4  str r3,[r1]         ; else OVERRIDE the selector's [r1] with *(0x6433aa50)
```
The GOT slot resolves exactly (`0x64757b4c -> 0x6433aa40`), and **`*(0x6433aa50)`
reads `0x0` in the stock dump** (`mem_cam_status_0x6433aa40.bin +0x10`). So this
is a stock firmware override hook: dormant at zero, and when written nonzero it
forces whatever `[r1]` carries in this selector.

**Why it matters more than everything in Waves 63–65:** it is `.data`/BSS in
`cam_status` (already a dumped range), so a `/dev/mem` write **persists** like
test19–24 — it does **not** hit test18's `.text` revert, the Stage E I-cache
block, or (if it selects a <=3376-line mode) the rt_t18[28] 3734 freeze or Stage
H's `0x870` clamp. It is a lever that sidesteps all three walls at once.

**[NOT yet established]** what `[r1]` controls and which value to write. The
review calls it "the 4K movie sensor mode code"; that is plausible given the
function and the cam_status source, but the caller of `FUN_63937a30` and the
meaning/validity of `[r1]` values (e.g. is `0x44` = the 2000×1332 full-FOV drive
a legal write) are untraced. That trace is the next task, and the result is
directly camera-testable: write a candidate mode code to `0x6433aa50`, dump/record.

#### [Proven-from-firmware, CORRECTED] the 3240x2160 DMM/VDF canvas IS present

First recorded here as falsified — that was my error: I read only the first 8
u16 at the table base `0x63de8e78` (a `[640,480]` header) instead of its entries.
Scanning the table region confirms the review: `0x63de8f08 = 3240`,
`0x63de8f0c = 2160`, `0x63de8f10 = 3264` (buffer stride) — the `[6] 3240x2160`
entry; also `0x63de8ec0 = 1620` / `+0x08 = 1664` (`[3] 1620x1080`) and
`0x63de8ed8 = 3840x2160` (`[4]`). So a **native 3240x2160 3:2 canvas exists in
ROM** next to the stock 3840x2160, keeping height = 2160 (`0x870`, so Stage H
does not block) and sensor lines <= 3376 (so no 3734 freeze). The remaining
question is whether buf_sel (`0x63caf9a2`) can be steered to that entry by a
data/RAM change rather than a `.text` patch.

#### Strategic note (from the review, consistent with our data)

The review's thesis: prism pivoted *away* from ">3376-line taller readout"
because the vertical ceiling is a hardware/FE boundary (our own test1–14 hit the
3734 freeze on silicon; their IMX284 CAMOUT_V crash past ~3445). Their shipping
strategy keeps height = 2160 and sensor lines <= 3376 and gets 3:2 by horizontal
or binned geometry instead. Combined with Wave 65, the near-term, lowest-risk
open-gate probe is **the 0x6433aa50 RAM override**, not a taller readout.

### Wave 67 (2026-12-09): **the two RAM levers resolved — A is live and testable, B is closed**

Antigravity's handoff (`RAM_LEVERS_TRACE.md`, 267 lines) completed; claims
re-verified here against `av-cam.bin` and the dumps.

#### Track A — 0x6433aa50 driver-mode override: LIVE, with a corrected safe-mode set

[Proven-from-firmware] verified here:
- `FUN_63937a30` is the reader of `*(0x6433aa50)`; its sole BL caller is at
  `0x63953cfa` (`bl 0x63937a30`, confirmed). Chain:
  `FUN_639526ac -> FUN_63937910 -> 0x639336dc -> 0x63933290`.
- The override lands **before** the APS-C/S35 remap: `0x63d42290` is the remap
  dispatch (`cmp r0,#0x44`, `cmp r0,#0x13`, identity cases verified), and
  `0x63933290` calls it before `str r0,[r4]`.
- `*(0x6433aa50)` is `0x0` in both dumps — dormant, writable.

[Inferred, antigravity, structurally consistent] the FE sub-channel gate
`0x637872c4` returns records only for 7 modes (`0x1f,0x89,0x13,0x4c,0x4d,0x46,
0x59`); **`0x44` (the earlier full-FOV candidate) returns NULL** — so antigravity
retracted its own `0x44` suggestion. Writing `0x44` would starve the FE path.

**Safe first camera test (when the operator is back):** write **`0x4c`** (76,
3840x2160) to `0x6433aa50` — APS-C-invariant, sub-records present, freeze-safe
(2160<=3376) and Stage-H-safe (height stays 2160). It is a **control**: proves
the hook switches the drive without changing geometry. Then **`0x13`**
(5012x2820, APS-C off, 2820<=3376). Avoid `0xac` (6000x4000, 4000>3376, V=1) and
`0x89` (H=1/V=1). This is the first open-gate lever in the whole project that
needs **zero `.text` edits** and dodges every known wall.

#### Track B — the 3240x2160 3:2 canvas: CLOSED to RAM-only

[Proven-from-firmware] verified here: the canvas exists (`DMM[6]=3240x2160`,
Wave 66) but is unreachable by `/dev/mem` data alone:
- `SA_PARAM_ASPECT` at `0x635dbdd6`: `cbz` accepts aspect 0 (4:3), `cmp #2; bne`
  accepts 2 (16:9), **everything else — including 1 (3:2) — branches to the
  reject path.** 3:2 is explicitly refused.
- The IMOLA `create_ch` `.rodata` table (`0x63e389d8`, 168 rows): **zero** rows
  carry width 3240 (14 carry 3840). The encoder has no 3:2 entry.
- The aspect selector `r2` originates transiently on the stack from IPC
  `msg_id==0xd1` (`SystemCmdSysv::Execute 0x6374ef76 -> 0x63750220`), not a
  writable RAM table.

So 3240x2160 needs `.text`/libmpr edits (aspect-reject bypass + an IMOLA table
entry) — the same class as Stage H's `.text` wall and prism's failed A6400 3:2
output path. **Not pursued as a RAM lever.**

#### Net

The project now has **one clean RAM-only open-gate lever to test on camera**
(`0x6433aa50`, control `0x4c` then `0x13`), and the competing 3:2-canvas path is
closed with evidence. Both outcomes verified against firmware, not relayed.

### Wave 68 (2026-12-09): APS-C/S35 remap table resolved (design input for the 0x6433aa50 test)

[Proven-from-firmware] `FUN_63d42290` runs **only when the APS-C/S35 flag
(`[sp,#0x48]` at `0x63933290`) is set**. When it runs, it remaps the mode code;
in full-frame it does not run and the code passes through. Resolved leaves:
`0x13->0x4c`, `0x89->0x4c`, `0x1f->0x4d`, `0x44->0x45`, `0x46->0x59`;
`0x4c->0x4c` (identity). Since the `0x6433aa50` override writes the **pre-remap**
code, the test implications are:
- `0x4c` (control): identity in both FF and S35 -> geometry-safe anywhere.
- `0x13` (probe, 5012x2820): survives **only in full-frame**; in Super35 it
  collapses to `0x4c` (3840x2160, no gain). **The 0x13 run must be shot
  full-frame (APS-C/S35 OFF).**


**Wave 68 addendum (design fix, [Proven-from-firmware]):** the override is NOT
4K-gated. `bl 0x63937a30` at `0x63953cfa` sits on the general movie-mode update
path (sets `[r1,#0x688]`, the mode field) and is called unconditionally; the
override tail applies `*(0x6433aa50)` on a bare nonzero check. So while `0x4c`/
`0x13` is armed, **recording in HD 120p would force the 4K drive code (w1=3 SLVS)
onto HD 120p (w1=0)** -- a mismatch. The mode-reentry cycle must stay in the 4K
family: **4K 24p -> 4K 30p -> 4K 24p, record in the 4K modes only** (or pass
through HD 120p without recording). This corrects the ve19ht-style recipe for the
modeov levels.
### Wave 69 (2026-12-09): **CAMERA-CONFIRMED -- 0x6433aa50 override is a live record-path lever, but insufficient alone**

First camera run of the RAM-only mode override (sessions M3K2_20261209T021551Z
_modeov4c, _021846Z_modeov13, _021955Z_dump; clips C0226-C0231; operator).

#### [Proven-from-camera] The override fires on the 4K-movie record path
Both writes took: `modeov4c` wrote `0x4c`, `modeov13` wrote `0x13` to `0x6433aa50`
("DONE: 4 bytes written, read back"). The post-record dump still read
`*(0x6433aa50)=0x13` -- **the RAM write persisted across the record session and a
USB disconnect/reconnect**, confirming the .data/cam_status persistence class.

#### [Proven-from-camera] Effect: frame-rate collapse, output geometry unchanged
All six clips are **3840x2160** (containers stamp nominal 23.976/29.97), but
mpdecimate shows the encoder padded with duplicates -- the sensor delivered far
fewer UNIQUE frames:
- `modeov4c` (0x4c), C0226-0228: ~9/8/6 unique in 11/8.5/7 s  => **~0.85 unique-fps**
- `modeov13` (0x13), C0229-0231: ~22/24/20 unique in 9/7.5/8 s => **~2.7 unique-fps**
Stock 4K24 is 24 fps. So forcing either code broke the pipeline timing; neither
produced a taller file. (Control nailed down: stock clips C0224/C0225 are 264/264 and
252/252 UNIQUE frames; override clips are 9/264 and 22/216 -- the duplicate
collapse is caused by the override, not the scene. Files are valid XAVC-S with no
freeze or crash: the sensor simply delivered ~1-3 unique frames/sec.) (Clip->step mapping from session order + clip clusters;
camera clock runs ~70 min off UTC but relative grouping is unambiguous.)

#### [Inferred] Why: the override redirects the drive CODE only, not its matched config
The stock full-frame 4K drive is `0x1f` (6000x3376 oversampled -> 2160). The
override swaps the drive code the selector emits, but the matching FE record
(0x637872c4 -> 0x63e0a318), timing row (rt_t14/rt_t18) and P2S/front-end config
stay on the mode's original drive. The sensor is driven to one geometry while the
rest of the pipeline expects another -> desync -> ~1-3 unique fps. Severity is not
monotonic in readout height (0x4c/2160 stuttered worse than 0x13/2820),
consistent with "mismatch against the current 0x1f config" rather than "readout
too tall". **The single-word override is a real lever but insufficient by itself.**

#### Consequence for open-gate
Two independent walls are now both confirmed on silicon:
1. Output height is clamped downstream to 2160 regardless of sensor drive (Stage H
   0x639f456a + IMOLA create_ch, Wave 67) -- confirmed: every clip stayed 2160.
2. A drive swap must be *coordinated* with its FE record + timing row + P2S config,
   or the pipeline desyncs. The override alone cannot supply that.
[Proven-from-camera] The drive code reached live state: mem_cam_core_state
(0x640e0998) +0x1014 (VA 0x640e19ac) read 0x02 across all 25 prior dumps, 0x4c
after modeov4c, 0x14 after modeov13 (copied at 0x6394c0ec). The post-remap drive
code is committed by `str r0,[r4]` at 0x639332cc; [r4] (antigravity: 0x64356498)
is NOT in the dump range -- adding it, plus a FIXED-TRIPOD modeov4c/modeov13/stock
comparison, would show the on-sensor crop switch directly (clips so far were
handheld, so crop factor is unmeasured).

A RAM-only open-gate path would need the coordinated drive+FE+timing set AND a way
past the downstream 2160 clamp (which is .text -- the hard wall). Redirecting the
sensor drive by itself does not deliver open-gate.

### Wave 70 (2026-12-09): **BREAKTHROUGH -- the 2160 "wall" is data, not .text; the record resolution is set in Linux user-space (libmpr.so). Full byte-verified Tier-1A patch plan.**

A ~13-round external-model collaboration (detailed round-by-round disassembly lives in
the gitignored OPENGATE_HANDOFF_REPLY1..13.md on disk; every claim below was
re-verified here against av-cam.bin / libmpr.so before acceptance). This wave OVERTURNS
the Wave 64/69 conclusion that the 2160 output is an unbreakable `.text` immediate.

#### Goal fixed: TRUE open-gate only
A taller raster with MORE real vertical pixels (3:2), NOT anamorphic-squeezed-into-
3840x2160 (which adds no vertical pixels; de-squeeze is upscale). Tier-1 pulls 2304-2432
real lines from the 3376 the stock 0x1f drive already reads -- no Wall-1/VTOTAL touch.

#### [Proven-from-firmware] Wall 2 is a 3-way dispatch, not a clamp
`FUN_639f44ec` is three-way: Branch 1 reads out.w/out.h from an IMOLA `create_ch`
.rodata table; Branch 3 is the 3840x2160 immediate (0x639f456a) -- a FALLBACK, not an
unconditional clamp. `action_open_command` (0x639f45c4, in `enc/imola_enc_state.cpp`)
receives the open request `req` in r5: **req[+0x08]=picture_width, req[+0x0a]=picture_
height** (logged at 0x639f4654 / 0x639f4684). It searches TWO .rodata tables, both with
format-5 (XAVC-S) 4K rows at indices 37-42:
  - Table-1 0x63e389d8 (stride 0x28): w@+0x18, h@+0x1a. 3-pass search; Pass 3 keys on
    (format, HEIGHT) only -- width is free.
  - Table-2 0x63e34054 (stride 0x64): w@+0x04, h@+0x06, matched on W AND H. Gate
    `FUN_63d5c682` returns nonzero for format in {0,1,4,5,8,...}, so format-5 XAVC-S
    DOES consult this table (no free bypass).
Both tables return height = the matched row's stored value, so raising the output needs
BOTH tables' format-5 rows patched AND req[+0x0a] steered past 2160.

#### [Proven-from-firmware] The request resolution is BORN IN LINUX USER-SPACE -- no Route F
The `action_open_command` caller is built at runtime (no static pointer/branch/offset/
adr reaches 0x639f45c4), so the SENDER is user-space. The Linux layer is unpacked at
`nflasha15_ext/`; `lib/libmpr.so` (12.5 MB, FULL symbol table) carries the resolution:
  - .rodata resolution table @0x94f884 (stride 0x0c: {packed WxH, var, id}); the two 4K
    rows are 0x94f884 (3840x2160 var0 id13) and 0x94f890 (var1 id14). var0=interlaced,
    var1=progressive (720p only var1; SD/1080 both) -> progressive 4K uses id14.
  - symbol chain: `MprLibCore::GetPictureSize(VResolution,u16*w,u16*h)` -> `MprIf::
    SetRecDefinition(VResolutionParam*)` -> the 0x88-byte command forwarded to av-cam.
This is where req[+0x0a] is set, and it is mprotect-writable -- defeating the Route-F
I-cache blocker entirely. (codex is tracing GetPictureSize->SetRecDefinition to confirm
the exact id and that no intermediate ==2160 reject exists.)

#### [Proven-from-firmware] Supporting map
  - DMM canvas: 3 sibling tables, idx-4 entry each (0x63de8ed8 / 0x63de8f80 /
    0x63de9028), u32[6] = {W, H, Hstride, Vstride, flag=1, pool=665}. BOTH height words
    (+0x04, +0x0c) are 2160 and must move. Pool-id 665 (byte capacity) is a fixed preset
    (FUN_63729e60), fine for the smaller Tier-1A frame.
  - RTOS mode table 0x63e08b3c/0x63e08b4c: {packed WxH, 1, fps-tag 2|3, col4}. Col4 is
    NOT a sensor drive code (the IMX410 setter 0x637b41a4 rejects drive 0, which row
    0x63e08b3c carries) -- it is a mode/preset enum. Patch the resolution word only.
  - IMOLA FUN_639db6d4 is a pure async enqueuer -- no height/MaxFS check in firmware;
    the H.264 Level 5.1/5.2 MaxFS 36,864 ceiling is hardware-enforced (why targets stay
    under it). Still/aspect table 0x63e6726a already lists full-width 3:2 (3840x2560),
    proving the front-end geometry supports 3:2 readout.
  - Route A (0x6433aa50, Wave 66-69) RETIRED: FUN_63937ad4 tests it as a <=1/>1 boolean,
    not a drive code.

#### [Proven-from-firmware] Byte-verified Tier-1A patch sheet (3456x2304; 28 u32 writes)
Targets 3456x2304 (3:2, 31,104 MBs, -4% vs 4K: fits the stock ~2376-line FE output and
pool 665 unchanged -- NO FE-register or pool edits). Every stock word below was read and
confirmed = 0x08700f00 (or [3840,2160,3840,2160] for DMM). PA = VA - 0x60000000.
  RTOS (av-cam, .rodata/.data persist; /dev/mem pread/pwrite helper):
    IMOLA T1 +0x18: 0x63e38fb8/fe0/0x63e39008/030/058/080  0x08700f00 -> 0x09000d80
    IMOLA T2 +0x04: 0x63e34ecc/f30/f94/0x63e34ff8/0x63e3505c/0c0  0x08700f00 -> 0x09000d80
    DMM idx-4 (+0x00/+0x04/+0x08/+0x0c) x3: 0x63de8ed8/0x63de8f80/0x63de9028
       3840,2160,3840,2160 -> 3456,2304,3456,2304 ; pool 665 untouched
    RTOS mode tbl 0x63e08b3c (+0x63e08b4c for 4K30): res word -> 0x09000d80; col4 kept
  USER-SPACE (libmpr.so, per owning PID):
    0x94f884 & 0x94f890 (same 4 KB page 0x94f000): 0x08700f00 -> 0x09000d80
    method: if helper host != libmpr owner -> ptrace POKEDATA (raw NR 26; detach on every
    path, preserve signals); if host == owner -> mprotect the 0x94f000 page (RWX->write->
    restore RX). .rodata is PT_LOAD#1 (p_offset==p_vaddr==0, R-E) so VA=map_base+file_off.
Tier-1B (3648x2432, 34,656 MBs, packed 0x09800e40) adds ~35 FE vertical regs (rec[10]/
[26] +0x20a/+0x20e) and a pool-665 capacity check (FUN_63729a6c).

#### Open gates before the first silicon run
  1. codex LIBMPR_RESOLUTION_TRACE.md: confirm the 4K row/id, the GetPictureSize->
     SetRecDefinition->0x88 path (no ==2160 reject), whether 0x63e08b3c is read by (w,h)
     on the record path, and pool-665 capacity (Tier 1B).
  2. Camera Branch-1 probe (6 Table-1 words 3840->3264 in FF 4K24 XAVC-S): a sheared/
     3264-wide clip or an IMOLA 0x1f1 error = Branch 1 reachable (PASS); a clean 4K clip
     = Branch 3. Dump 0x646bb138, an unused 0x647xxxxx BSS tail, and 0x641dc0d4.
Then compile the two helpers and run Tier-1A 3456x2304. **Net: open-gate flipped from a
.text dead-end (Wave 69) to a byte-verified, mostly-RAM/user-space table-edit plan.**

### Wave 71 (2026-12-09): **codex libmpr trace -- CORRECTION to Wave 70's libmpr lever; RTOS edits confirmed required; user-space sender unresolved**

codex ran the full static trace of libmpr.so (research/deep_analysis/
LIBMPR_RESOLUTION_TRACE.md); every claim below was re-verified against the binary here.

#### [Proven] The libmpr 4K lever is .text immediates, NOT the 0x94f884 .rodata table
`MprLibCore::GetPictureSize` (0x85d798) is a `tbb [pc,r0]` enum switch (`cmp r0,#0xc;
bhi err`), not a table read. The enum-3 (4K) case HARD-CODES the output:
  0x85d7d2 `mov.w r3,#0xf00` (3840) -> strh [r1];  0x85d7d8 `mov.w r3,#0x870` (2160) ->
  strh [r2]@0x85d818.
It never references 0x94f884 (that table is read by a separate helper 0x26d8c8 NOT proven
on the movie path). **So Wave-70's "patch the 0x94f884 .rodata row" is superseded:** the
libmpr lever is the enum-3 immediate pair, a .TEXT patch (userspace mprotect+cacheflush
work -- not the RTOS I-cache blocker). Verified encodings: 3456=#0xd80 (4f f4 58 63),
2304=#0x900 (4f f4 10 63), 3648=#0xe40 (4f f4 64 63), 2432=#0x980 (4f f4 18 63).

#### [Proven] RTOS table edits are REQUIRED and match the Wave-70 sheet byte-for-byte
action_open_command matches req+8/+0xa against BOTH format-5 tables (create_ch rows 37-42
+0x18/+0x1a via FUN_639f44ec; config_start_param_avc rows 37-42 +0x04/+0x06 via
FUN_639f1e78@0x639f4622). codex's VA/file-offset table for all 6 rows x2 matches Wave 70.
This is the solid, fully-verified core; libmpr alone cannot satisfy the format-5 open.

#### [Lead] The user-space 0x88 sender is UNRESOLVED -- the real remaining unknown
codex could not connect GetPictureSize/SetRecDefinition to the av-cam 0x88 request or name
the IPC sender. `MprIf::SetRecDefinition` forwards an 8-byte key/ENUM record (FeaCore stores
the enum at core+0x164c), NOT width/height. `MprLibCore::EncOpen` (0x85db9c) builds a local
geometry record (w/h at local +0x3c/+0x3e) and hands it to internal 0x35ea08, but it is NOT
proven this becomes req+8/+0xa. So patching GetPictureSize's immediates is a CANDIDATE, not
a proven way to change req+0xa. **Static analysis has hit its limit on the sender; the
decisive next step is empirical** -- apply the proven RTOS edits (+ the libmpr immediate
patch) and observe whether req+0xa follows on silicon.

#### [Proven] Loose ends codex closed/clarified
Pool 665 capacity UNRESOLVED (FUN_63729a6c is a message-header helper, tag 0x0059000e, no
size table). Aspect byte is SEPARATE (GetPictureAspectForCodecDrv 0x85d6c4, enum->2/3/0 at
local +0x4f; GetPictureSize doesn't touch it). RTOS mode lookup FUN_6396c230->FUN_637791b8
confirmed a (w,h)->row+0xc lookup over the 0x63e08b3c/4c table (col4 = mode enum, not a
drive code), but NOT proven on the action_open_command edge -- a separate candidate gate.
The 4K24 sub-row among 37-42 is still not statically pinned (req-field writer untraced).

### Wave 72 (2026-12-09): **st=4/Branch-3 verified; user-space->RTOS 0x88 sender closed; Option 1 (fileformat 5->6) vs Option 2 (Route F) resolved**

Follow-up disassembly across `av-cam.bin` and `libmpr.so` closing all three static pulls
from `research/handoffs/antigravity_opengate_pickup_2026-12-09.md`.

#### [Proven-from-firmware] Stock 4K XAVC-S uses `stream_type = 4` -> Branch 3 (not Branch 1 / rows 37-42)
- `0x63689420` (`tbb [pc, r1]` at `0x6368942c` after `subs r1,#1`):
  - `fileformat = 5` (XAVC-S, `PRM_AVSC_CMD+0x14`) -> byte at `0x63689434` (`0x1d`) -> `0x63689430 + 2*0x1d = 0x6368946a` (`movs r0,#4`, `stream_type = 4`).
  - `fileformat = 6` -> byte at `0x63689435` (`0x1f`) -> `0x6368946e` (`movs r0,#5`, `stream_type = 5`).
  - `fileformat = 0xf` -> byte at `0x6368943e` (`0x31`) -> `0x63689492` (`movs r0,#0xe`, `stream_type = 14`).
- `FUN_639f44ec` (`0x639f4526`): `ldr r3,[r6,#0x14]; subs r3,#5; cmp r3,#2; bhi 0x639f4550` -> Branch 1 (reading `out.w/out.h` from `create_ch` `0x63e389d8`) runs **only for `stream_type` in `{5,6,7}`**. `st=4` falls through `0x639f4550` (`[r6,#0x20]` in `{6..9}` -> 1920x1080) to Branch 3 hardcoded `mov.w r3,#0xf00` (`0x639f4564`) / `mov.w r3,#0x870` (`0x639f456a`).
- **Consequence:** Editing `create_ch`/`config_start_param_avc` rows 37-42 (`st=5`) has zero effect while `fileformat=5` (`st=4`). Editing rows 0-5 (`st=4`) geometry also fails because Branch 3 ignores `create_ch` width/height.

#### [Proven-from-firmware] End-to-end user-space -> RTOS `0x88` request path CLOSED
- **`libmpr.so` (`MprLibCore::EncOpen` `0x85db9c` -> `0x35ea08` -> `0x35a48c` -> `0x3567bc`):**
  - `EncOpen` calls `MprLibCore::GetPictureSize` (`0x85d798`) writing `u16 w, h` to `r7+0x3c` / `r7+0x3e`, which are offsets **`+0x38` / `+0x3a`** inside the `0x5c`-byte per-stream struct at `r7+4`.
  - `EncOpen` (`0x85dc88`) calls `MprLibCore::GetCodecInfoForCodecDrv` (`0x85d574`) with `MPR::ContentType` (`[r5,#4]`): for `0x100`/`0x200000` (XAVC-S), `0x85d62e` writes `CodecType = 0x20` (`[r7,#0x64]`) and **`CodecDrv::FileFormat = 5`** (`0x20 - 0x1b` at `0x85d632`: `1b 3b`, `subs r3,#0x1b`) into `[r7,#0x60]`.
  - `0x35ea08` calls `0x35a48c` to build `McIf::PRM_AVSC_CMD` (`[r4+4]` = IPC copy of the `0x5c`-byte `r7+4` struct via `0x18da20`; **`[r4+0x14] = FileFormat`** at `0x35a4c2`), then sends via **`0x3567bc`** (corrected in Wave 75; `0x3707bc` is a debug-gated hex-dump printer, not the sender).
- **`av-cam.bin` (`sfmc_enc_codec_video::open` `0x6368b7f4` -> `0x6368b72c` -> `0x63c47550` -> `0x63abd5b0`):**
  - Receives `McIf::PRM_AVSC_CMD&` in `r1` (`r7`), `PIN_YC_IMAGE_SIZE_INFO&` in `r2` (`r8`), with `r5 = [r7,#4]` (`0x68`-byte sub-struct copied to `this+0x360`).
  - `open_param + 0x08` (`[sp+0x28]`) and `+0x0a` (`[sp+0x2a]`) are copied **directly from `*(u16*)(r5+0x38)` and `*(u16*)(r5+0x3a)`** (`0x6368b924..0x6368b93c`; height halved only if `this+0x3a9 == 0`, interlaced). **`PIN_YC_IMAGE_SIZE_INFO` is NOT used for `+0x08/+0x0a`** (it populates `open_param + 0x3c..+0x7f` via `0x636898d0`).
  - `open_param + 0x14` (`stream_type`) is `0x63689420(this, [r7+0x14], *(u8*)(r5+0x36))` (`0x6368b8ae..0x6368b8c2`).
  - Zero `==3840`/`==2160` (`0xf00`/`0x870`) checks exist in `0x63689200..0x6368ba00` or `0x63c47000..0x63c47800`.
- **Conclusion:** Patching `GetPictureSize` enum-3 immediates (`0x85d7d2`/`0x85d7d8`) **directly controls** `action_open_command` `req+0x08/+0x0a`.

#### [Proven-from-firmware] Option 1 (`fileformat 5->6`, `st 4->5`) feasibility & diffs
- **Linux MP4 muxer NOT affected by `FileFormat`:** `GetCodecInfoForCodecDrv` (`0x85d574`) has only 3 callers (`0x85d934`, `0x85dc88`, `0x85de60`), all forwarding `CodecDrv::FileFormat` solely to RTOS CodecDrv IPC (`0x35ec04`/`0x35ea08`/`0x35e5ec`). Linux MP4 muxing (`MMgrMp4IfoAcsr`, `MovieEncoderMgr`, etc.) keys on `MPR::ContentType`, not `CodecDrv::FileFormat`. On RTOS, `XAVCS_MP4` (`0x63f5aaa7`) and `XAVC_MXF_L` (`0x63f5aab1`) have no static pointer xrefs in `av-cam.bin`.
- **`sfmc_enc_timing_setup` (`0x636b1436..0x636b1684`) & `sfmc_enc` checks:**
  - `0x636c` bitmask `0x6368977c` (`0x00020260` = bits `5,6,9,17`) and lookup tables `0x63689e84` (`0x63de3460`), `0x63689ea4` (`0x63eca412`) treat `fileformat=5` and `6` identically.
  - `0x636b1436` sets `r7=1` (`ff=5`) vs `r7=6` (`ff=6`) for `0x63c642f4`: for 4K 24p/25p/30p (`r6=0, r8=4` or `r8=2`, and `r6=3,4`), `0x63c642f4` writes the **identical** timing object pointer (`this+0x50` / `this+0x3c` / `this+0xcc`) for both `r7=1` and `r7=6`.
  - `0x63c4659e` flips `sfmc_enc_ctrl +0x1f8/+0x200` from `0x20` (`ff=5`) to `0x50` (`ff=6`); in metadata callbacks (`0x63d61458`, `0x639fe8c0`), `+0x1f8` is tested only for nonzero (`cbz r0`). `0x636b1a8c` checks `fileformat==5` only when `[r4,#0x2ff]==2 && [r4,#0x2fa]==0x10` (MPEG2 path).
- **Table diff `st=4` (rows 0-5) vs `st=5` (rows 37-42) — CRITICAL DETAILS:**
  - Matched pairs by `(fps, res_tag)` are `(0,37)`, `(1,39)`, `(2,38)`, `(3,40)`, `(4,41)`, `(5,42)` (`38`/`39` are swapped relative to `1`/`2`).
  - `create_ch` (`0x63e389d8`): matched pairs differ **only** in `+0x00` (`4` vs `5`) and `+0x14` (`2..7` vs `8..0xd`).
  - `config_start_param_avc` (`0x63e34054`): matched pairs differ in **4 fields**: `+0x00` (`4` vs `5`), `+0x18` (`2..7` vs `8..0xd`), **`+0x20` u16** (`0x0018`/`0x001e` (`24`/`30`) in `st=4` vs `0x3840`/`0x4650` (`14400`/`18000`) in `st=5`, read by `create_imola_enc_start_param` `0x639f15f6` -> `+0x9a` and `0x639f28f2` -> `[r4,#0x7f4]` -> `0x63d5d506`), and **`+0x60` u8** (`0` in `st=4` vs `8` in `st=5`, indexing the `0x118`-stride table `0x63e37a88` at `0x639f1828->0x639f1bda->0x63d60dd2`, where row 0 vs row 8 differ at `+0x020`, `+0x050`, `+0x0b8`, `+0x114`).
- **Corrected Option 1 plan (no Route F / no RTOS `.text`):**
  1. **`libmpr.so` `.text` (3 sites, same page/mprotect+cacheflush or ptrace POKEDATA):**
     - `0x85d632`: `1b 3b` -> `1a 3b` (`subs r3,#0x1b` -> `#0x1a`; flips XAVC-S `FileFormat` `5->6` -> `st=5` -> Branch 1).
     - `0x85d7d2`: `4f f4 70 63` -> `4f f4 58 63` (`3840->3456` for Tier-1A; `64 63` for `3648`).
     - `0x85d7d8`: `4f f4 07 63` -> `4f f4 10 63` (`2160->2304` for Tier-1A; `18 63` for `2432`).
  2. **`av-cam.bin` `.rodata` (RTOS RAM):**
     - `create_ch` rows 37-42 `+0x18` (`0x63e38fb8/fe0/0x63e39008/030/058/080`): `0x08700f00` -> `0x09000d80`.
     - `config_start_param_avc` rows 37-42 `+0x04` (`0x63e34ecc/f30/f94/0x63e34ff8/0x63e3505c/0c0`): `0x08700f00` -> `0x09000d80`.
     - **Recommended clean alignment on rows 37-42:** also align `config_start_param_avc` rows 37-42 `+0x20` (`0x08004650->0x0800001e` on rows 37-38, `0x08003840->0x08000018` on rows 39-42) and `+0x60` (`8->0` on rows 37-42) to match `st=4` so ONLY the Branch-1 geometry path changes.
     - DMM idx-4 (`0x63de8ed8/0x63de8f80/0x63de9028` `+0x00..+0x0c`): `3840,2160,3840,2160` -> `3456,2304,3456,2304`.
     - RTOS mode table (`0x63e08b3c`, `0x63e08b4c` res words): `0x08700f00` -> `0x09000d80` (if `FUN_6396c230` sits on this path).
  3. **Cheapest silicon sanity check before full Tier-1A:** flip ONLY `0x85d632` (`5->6`) + `create_ch` rows 37-42 `+0x18` `3840->3264` (keeping `2160`) to verify `FileFormat 5->6` produces a clean/sheared 3264x2160 MP4 without breaking muxing or timing (or hits Option 2 Route F fallback if MXF/timing objects reject).

### Wave 73 (2026-12-09): **Wave 72 independently byte-verified; height-halving branch read precisely (progressive 24p is safe)**

Second-pass verification of Wave 72's three load-bearing claims directly against
`av-cam.bin` (BASE `0x635c6000`) and `libmpr.so` — the verify-don't-trust gate before
these feed a patch plan. All three confirmed; one caveat sharpened.

#### [Proven-from-firmware] The three Wave-72 pillars reproduce byte-for-byte
- **Mapper arms:** tbb table at `0x63689430`: byte[idx4]=`0x1d` -> `0x6368946a` `movs r0,#4`
  (`ff=5 -> st=4`); byte[idx5]=`0x1f` -> `0x6368946e` `movs r0,#5` (`ff=6 -> st=5`). Confirms
  the `fileformat 5->6` lever flips `stream_type 4->5` into Branch 1.
- **End-to-end copy:** `0x6368b924 ldrh r3,[r5,#0x38]` / `0x6368b92c ldrh r3,[r5,#0x3a]`
  -> `strh [sp,#0x28]`/`[sp,#0x2a]` (= `open_param+0x08`/`+0x0a`). Width/height provably
  sourced from `+0x38/+0x3a` of the `PRM_AVSC_CMD+4` struct that `GetPictureSize` writes;
  `PIN_YC_IMAGE_SIZE_INFO` is NOT the source. The `GetPictureSize` `.text` immediate patch
  therefore reaches `action_open_command req+0x08/+0x0a`. **Dataflow gap (open since codex's
  LIBMPR_RESOLUTION_TRACE and Reply 14) is now CLOSED and confirmed by two independent passes.**
- **Table diff:** `config_start_param_avc` `0x63e34054` row0 (`st4`) `+0x20=0x001e`, `+0x60=0`
  vs row37 (`st5`) `+0x20=0x4650`, `+0x60=8`. Confirms the two extra `st5->st4` alignment
  edits in the Wave-72 Option-1 sheet are real and `.rodata`-patchable.

#### [Proven-from-firmware] Height-halving branch is interlace-gated — progressive 4K24p takes the UNHALVED path
Exact branch at `0x6368b920..0x6368b93c`:
```
0x6368b920  bl 0x63c47420          ; r0 = scan-mode probe (interlace flag; cf. this+0x3a9, Wave 72)
0x6368b924  ldrh r3,[r5,#0x38]      ; width
0x6368b926  cbz r0,0x6368b936      ; r0 == 0  -> UNHALVED path
0x6368b928  strh [sp,#0x28]         ; (r0!=0) open_param+8 = width
0x6368b92c  ldrh r3,[r5,#0x3a]
0x6368b92e  lsrs r3,r3,#1           ; (r0!=0) height >> 1   <-- HALVED
0x6368b930  strh [sp,#0x2a]         ;         open_param+0xa = height/2
0x6368b936  ldrh r5,[r5,#0x3a]      ; (r0==0) height
0x6368b93c  strh [sp,#0x2a]         ;         open_param+0xa = height (UNHALVED)
```
So height is halved **only when `0x63c47420` returns nonzero** (interlaced per Wave 72's
`this+0x3a9` read). Progressive 4K 24p/25p/30p — the open-gate target — takes the `r0==0`
branch and stores `+0x3a` **unhalved**, so the patched `GetPictureSize` height lands intact.
- **Residual (camera-only):** confirm `0x63c47420` returns 0 for the exact 4K24p XAVC-S open.
  If it unexpectedly returns nonzero, the recorded height would be half the patched value and
  `GetPictureSize`'s height immediate would need pre-doubling (e.g. `#0x900*2` for 2304) — a
  trivial fix, but only a capture reveals which branch fires.

#### Static status
With Wave 72 + this pass, the Option-1 (`fileformat 5->6`) path is a complete, byte-verified,
Route-F-free recipe end to end (libmpr `.text` x3 + av-cam `.rodata`). Remaining unknowns are
all silicon-only: the `0x63c47420` scan-mode branch for 24p, MP4-muxer behaviour under `st=5`,
and pool-665 byte capacity (Tier-1B). Next action is the Wave-72 step-3 cheap sanity capture.

### Wave 74 (2026-12-09): **libmpr is dlopen-only — no executable links it; `im.elf` and `libMWF.so` are the only two dlopen callers. Process-enumeration experiment specified; a zero-code USB path to `/proc` found.**

Post-camera-test analysis of the failed Option-1 probe (patches applied in `im.elf` pid 163,
recorded 4K geometry unchanged at 3840x2160). Everything below is from the extracted firmware
and the mods repo; the on-silicon questions it raises are specified in
`briefs/k_libmpr_process_enum.md`.

#### [Proven-from-binary] libmpr enters a process only by `dlopen` — this is hypothesis 1's mechanism
- Transitive `DT_NEEDED` closure over all **326 ELF32 files** in `nflasha15_ext` reaching
  `libmpr.so`: **14 files, 0 of them ET_EXEC**. No executable in the rootfs links libmpr at load
  time, so every libmpr mapping is a runtime `dlopen`.
- Closure: `libmpr.so` <- `libmprctrl.so` <- `libObj.so` (and `libObj.so` -> `libmpr.so`
  directly); plus `libNetCommon.so`, `libIMDB.so` (string ref), and five service-mode
  `scenario/MPR_SCN_*.so` plugins (`FORMAT`, `GET_CONTENT_COUNT`, `GET_TOTAL_LOG`,
  `FLASH_BACKUP_INIT`, `SET_FACTORY_MODE`).
- `libObj.so` is `DT_NEEDED` by **nothing**; exactly two files carry it as a literal string, i.e.
  are its `dlopen` callers: **`bin/im.elf`** (`/usr/lib/libObj.so`) and **`lib/libMWF.so`**.
  `libMWF.so` is itself `DT_NEEDED` by ~30 `libInfra*`/`libNet*`/`libBizFw*` framework libraries.
- `im.elf` is 23 KB and links `libIMDB.so`, `libosal_uipc.so`, `libosal_utm.so`,
  `libSTMcmdexecute.so` — a thin host that dlopens the object framework. This explains the
  observed runtime libmpr base `0x0744e000` in `im.elf` (dlopen, not load-time).
- [inferred] Since `libMWF.so` — the library the whole application framework depends on — is one
  of only two dlopen callers of `libObj.so`, **a second libmpr-hosting process is likely**, and
  it would hold a stock `.text` page while our COW write sat in `im.elf`. This is exactly
  hypothesis 1 and is now the leading explanation of the failed capture. It is decided by the
  Experiment-1 enumeration, not by more static work.

#### [Proven-from-binary] Supporting facts
- `libmpr.so` has one `R E` PT_LOAD at `p_offset 0 / p_vaddr 0` (`FileSiz 0xbc9124`): **file
  offset == VA** for all three patch sites, and a mapping's patch VA is
  `map_base + (site - pgoff)`. Stock bytes: `0x85d630` = `0b 60 1b 3b`, `0x85d7d2` =
  `4f f4 70 63`, `0x85d7d8` = `4f f4 07 63`.
- `MprLibCore::GetCodecInfoForCodecDrv` (`0x85d575`) is a GLOBAL export, and **no other file in
  the rootfs references the symbol name** — called only from inside libmpr, consistent with
  Wave 72's three internal callers (`0x85d934`, `0x85dc88`, `0x85de60`).
- `scenario/CAMERA_SCN_MOVIE_REC_START.so` links **only** `libosal_uipc.so` (+ libc family): the
  record-start scenario is a thin UIPC sender, so the record host cannot be identified from link
  data. The Linux process inventory is not derivable from the firmware at all — it needs a
  camera-side `/proc` read.
- Partition layout: `nflasha7` is the Linux root (`/bin`, `/etc`, `/lib`, `/tmp_bt`, `/usr`) and
  `nflasha15` mounts at `/usr`; `nflasha3` holds `av-cam.bin`, `vmlinux.bin`, `initrd.img`.
  `/bin` has `busybox` (433 KB), a real `ps` (73 KB) and `vmstat` — so an on-camera shell, if one
  can be opened, answers the topology question directly.

#### [Proven-from-binary] A zero-code route to `/proc` exists in the runner we already use
`run_a7m3_ram_test.py --fetch-logs` is a **generic arbitrary-path file reader**:
`JIRITSU_SET_FILE_PATH` (`0x400F`) with `b"\x00" + via + path + b"\x00"` then `JIRITSU_GET_FILE2`
(`0x4011`) with `b"\x00\xff\x00"`, `via` in `("../..", "/tmp/jiritsu/../..")`. Nothing restricts
the path to `/tmp_bt`, so `/proc/<pid>/maps` and `/proc/<pid>/comm` are likely readable over the
existing transport with **no camera-side code**. The one unknown is whether `GET_FILE2` can read
a zero-`st_size` pseudo-file; one probe of `/proc/version` settles it.
Also unexercised: `pmca/platform/backend/senser.py` implements `interactiveShell` over
`setTerminalEnable` + `readTerminal`/`writeTerminal`, plus `readFile`/`readMemory`. Untested on
4.04; if the terminal comes up, `ps` and `grep libmpr /proc/*/maps` end the experiment outright.
**Caveat:** `--fetch-logs` re-enters service mode (0C02 -> 0336), so a USB-side `/proc` read
samples the *service-mode* process table. It can prove ">1 process maps libmpr" but cannot prove
the negative; a single-process result still needs the in-camera mod to confirm.

#### Correction carried forward
`LIBMPR_RESOLUTION_TRACE.md` and Wave 71 state the user-space -> RTOS sender is unresolved. That
is **superseded by Waves 72/73**, which name it (`0x35ea08` -> `0x35a48c` builds
`McIf::PRM_AVSC_CMD`, `[r4+0x14] = FileFormat` at `0x35a4c2`, send at **`0x3567bc`**). The older
file is historical for the *sender-unresolved* claim only.
**Wave 75 corrects this entry twice over:** (a) the send is at `0x3567bc`, not `0x3707bc`
(`0x3707bc` is a debug-gated hex-dump printer); and (b) per Wave 76, `MprLibCore::EncOpen` is NOT
on the live 4K path at all, so this chain is not the one that runs on a 4K clip.
**Any conclusion previously drawn from the `0x3707bc` address SHOULD be re-opened** — the earlier
"do not re-open that gap" instruction was itself based on the wrong sender and is withdrawn.

#### Next action
`briefs/k_libmpr_process_enum.md`: Phase 0 is the host-side `/proc` read over the existing
transport (no camera code); Phase 1 is `LibmprEnum.mod`, a pure read-only SMOD v2 toggle that
enumerates every libmpr-mapping pid and `pread64`s the three patch sites out of
`/proc/<pid>/mem`, giving the per-process COW differential plus a `yama/ptrace_scope` read that
pre-checks the v2 ptrace path. Decision tree for both outcomes is in §5 of the brief.


### Wave 75 (2026-12-09): **CORRECTION — the McIf sender is `0x3567bc`, not `0x3707bc`**
Full detail: `OPENGATE_HANDOFF_REPLY19.md` §1.2.
- `0x3707bc` is a **debug-gated hex-dump printer**. Its first act is `ldr r6,[r7,#0x48]; cmp r6,#1;
  bne 0x37095c` on a stack argument supplied by the debug-flag getter `0x356794`, and its entire
  body (`0x3707bc..0x370962`) contains **zero** calls to `osal_valloc_msg_wait@plt` /
  `osal_snd_msg@plt` / `memcpy`.
- The real sender is **`0x3567bc`**: `osal_valloc_msg_wait@plt` (`0x18bd60`) -> memcpy thunk
  (`0x18da20` -> `memcpy@plt` `0x18b87c`, length `0x24`) -> `osal_snd_msg@plt` (`0x18c914`),
  taking the `0x24`-byte message in `r0`.
- The EncOpen builder settles it: `0x35ea6e bl 0x35a48c` (build) -> `0x35ea78 bl 0x18da20` (memcpy)
  -> `0x35ea7c bl 0x356794` (debug flag) -> `0x35ea8a bl 0x3707bc` (hex-dump) ->
  **`0x35eab0 bl 0x3567bc` (the send)**.
- Caller counts: `0x35a48c` = 64, `0x3567bc` = 65, `0x3707bc` = 49.

### Wave 76 (2026-12-09): **Step 3B silicon — `MprLibCore::EncOpen` is NOT on the live path; the builder is entered by a `MovieEncoderIf` vtable thunk**
Full detail: `OPENGATE_HANDOFF_REPLY19.md`, `REPLY20.md` §2. Camera log `camera_logs/20261209_132502`.
- `LibmprTrace.mod` armed 4 detours in `im.elf`; clean run (`lt_armed … h=4`,
  `lt_unarmed restored=4`, `drops=0`). Counters: `seq=15 h1=1 h2=7 h3=7 h4=0`.
- **`GetCodecInfoForCodecDrv` (`0x85d574`) fired exactly once, `lr=0x0085d939`** = the call site
  `0x85d934` inside `MprLibCore::PreProc` (`0x85d84c`, symbol confirmed, `lr` at `+0xed`). EncOpen's
  site (`0x85dc88`) and EncStart's (`0x85de60`) **never fired**. `FeaIf::EncOpen` (`0x5373d8`):
  `h4 = 0`.
- Yet both builders ran with `FileFormat = 5` (`seq=3` via `0x35ea08`, `seq=10` via `0x35e5ec`).
  Resolution: our caller scans had only looked for `BL`. A **`B.W`** scan finds a second entry —
  `0x35ea08` <- `b.w` from `0x5505b0`, `0x35e5ec` <- `b.w` from `0x550558` — argument-shuffling
  thunks reached **only** as function pointers from the vtable at `0xa12838..0xa128ac`.
- **The vtable class is `MovieEncoderIf : BaseFilter`** (RTTI at `0xa12944` ->
  `"14MovieEncoderIf"`, base `"10BaseFilter"`; `_ZTV` stripped). 30 slots; the live ones are
  `+0x3c` (EncOpen, msg `0x3002`), `+0x4c` (EncStart, `0x3005`), `+0x58` (`0x3007`).
- **Therefore the `0x85d632` patch was on a dead path *for the EncOpen/EncStart route*** — this is
  the complete explanation for Step 3A's "18/18 `.rodata` words patched, still `ff=00000005`".
  **Precision added 2026-12-09:** "dead path" must not be read as "dead everywhere". `0x85d632` is
  bypassed by the `MovieEncoderIf` vtable route, but it is **live for `MprLibCore::PreProc`** —
  the one call site Step 3B did observe (`h=1`, `tid=365`, `lr=0x0085d939`, `r0=0x100`). Keeping it
  armed in Run 1 therefore aligns that fourth `FileFormat`-bearing send at `6` as well, and is not
  merely a control.
- Thread split: `tid 365` = the `MprLibCore` route (PreProc), `tid 1135` = the vtable route.
- **METHOD LESSON: a `BL`-only caller scan is unsound.** Always include `B.W` (tail calls) and
  function-pointer/vtable references.

### Wave 77 (2026-12-09): **the `FileFormat` lever, corrected twice; `ff=6 -> st=5` proven through the `tbb` mapper**
Full detail: `OPENGATE_HANDOFF_REPLY20.md` §0-1, `REPLY21.md` §0-1.
- **Do NOT patch the thunks' `ldrb r4,[r7,#0xc]`.** That byte is the builder's **4th** argument =
  the McIf **command-tag selector** (`0x35ea3c cbnz r5`: `0` -> tag `0x210`/`0x1610`, non-zero ->
  `0x1520`), and `r5` is then reused as the payload length (`movs r5,#0x5c`). Silicon proves it:
  `seq=3` logged `r0=0x210` and `sp0=0x5c`, reachable only with arg3 `== 0` and `sb == 1`, while
  `FileFormat` was `5`. Patching it would leave `ff=5` and flip the command id.
- **`FileFormat` is the builder's 3rd argument**: `mov fp, r2` … `mov r3, fp` ->
  `0x35a4c2 strb.w sb,[r4,#0x14]`. The lever is `mov r3, fp` -> `movs r3, #6`:
  | builder | msg | site | aligned word | before -> after |
  |---|---|---|---|---|
  | `0x35ea08` | `0x3002` | `0x35ea60` | `0x35ea60` | `0xf107465b` -> `0xf1072306` |
  | `0x35e5ec` | `0x3005` | `0x35e64e` | `0x35e64c` | `0x465b9304` -> `0x23069304` |
  | `0x35e2c8` | `0x3007` | `0x35e32a` | `0x35e328` | `0x465b9304` -> `0x23069304` |
  Each is one aligned 32-bit read-modify-write; APSR-inert; covers **both** routes.
- **`[r6+0x14]` in `FUN_639f44ec` is `stream_type`, not `FileFormat`.** `0x6368b8ae
  ldrb r1,[r7,#0x14]` -> `bl 0x63689420` (a `tbb` mapper, table at `0x63689430`). Decoded:
  `ff=5 -> st=4` (tbl `0x1d` -> `0x6368946a movs r0,#4`), **`ff=6 -> st=5`** (tbl `0x1f` ->
  `0x6368946e movs r0,#5`).
- So stock `ff=5` -> `st=4` fails `FUN_639f44ec`'s `(st-5) <= 2` test, skips Branch 1, and falls
  into the **`.text` hardcoded `3840x2160`** at `0x639f4564`/`0x639f456a`. With `ff=6 -> st=5`,
  Branch 1 runs and that `.text` pair becomes dead code.
- `create_ch` = `0x63e389d8`, stride `0x28`, **168 rows** (`0x639f483c cmp r6,#0xa8`), W/H as `u16`
  at `+0x18`/`+0x1a`. `row[+0x00]` census: idx 0..36 = `st 4`; **idx 37..42 = `st 5`, `3840x2160`**;
  idx 43..51 = `st 5` HD/FHD. **Patch rows 37..42 only.** The twelve `u16` addresses are
  W `0x63e38fb8 / fe0 / 0x63e39008 / 030 / 058 / 080` and H at each `+2`.
  (Note: `0x63e38fb8..0x63e39080` are the **`+0x18` field** addresses, not row bases — row bases
  are `0x63e38fa0..0x63e39068`.)
- `action_open_command` Pass 3 (`0x639f47f6`) matches on **`(stream_type, row[+0x1a])` only** and
  ignores width; a total miss branches to `0x639f48ae`, bypassing `FUN_639f44ec`. So never move
  `+0x1a` ahead of `req[+0x0a]`; a width-only `3264x2160` probe is the valid Branch-1 test.

### Wave 78 (2026-12-09): **SSYC Entry 0 — the VDF path is eliminated; the setter block was misidentified**
Full detail: `OPENGATE_HANDOFF_REPLY23.md`.
- **Accessor census for `C_DataflowInfra_Entry_ImageSizeInfo` (`E = payload_off + 0x14`):** the
  geometry slice **payload `+0x18..+0x2a`** is written by the ten `strh` accessors
  **`0x63d8ce3c..0x63d8cede`** (obj `+0x2c..+0x3e`). The block `0x63d8cf04..0x63d8cf40` writes obj
  `+0x42..+0x48` = payload `+0x2e..+0x34` — `strb` **flag** setters, *past* the geometry slice.
  (Waves 20-21 are **not** invalidated: they only ever examined that tail, for `YcCompress` /
  `StripWidth` / absent `SetData_YcBitDepth`.)
- `0x6371ecfc` forwards `[r4+0x120]` -> payload `+0x04` and `[r4+0x124]` -> payload `+0x08`;
  **neither is W/H.** It calls all seven flag setters with small constants and delegates geometry
  to `0x63ca6aa0`.
- **`0x63ca6aa0` (size `0x3f0`) has nine arms, none 4K**, all `.text` immediates, selector
  `[r0+0x10]`, `tbh` table at `0x63ca6ab4`: 1 = 1920x1080, 2/3 = 720x480, 4 = 1024x768,
  5 = 1024x684, 6 = 800x600, 7 = 960x540, 8 = 720x540, 9 = 1024x576. **The default path
  (`0x63ca6e2c`) writes `0` to all ten geometry fields.** (This corrects Wave-era notes recording
  the arms as "1920x1080 cases 1..4 / 720x540 cases 5..9".)
- The ten setters have exactly **two** callers: `0x63ca6aa0` and `0x636203dc` (which hardcodes
  **640x480**). **Per-field `SetData_*` is therefore structurally excluded as the 4K path**, forcing
  the bulk `0x3c`-byte copy via `0x63d8cd96` (callers `0x639563c0`, `0x63922c7c`, `0x63c2f012`).
- `0x63955c24` is **`0x674` bytes, not `0x24`** — an early-return truncation bug in an ad-hoc
  extent walker. It is a pure copier: `src+0x24/26 -> row+0x18`, `src+0x2c/2e -> row+0x20`,
  `src+0x34/36 -> row+0x28`; no immediates, no table.
- **METHOD LESSON: never derive a function extent by "stop at the first `pop {…pc}`."** It
  truncated `0x63955c24` 46x and *over-ran* `0x63c2f012` 5x (real size `0x36`). Use the
  `functions.json` CFG extents from Waves 16/19.

### Wave 79 (2026-12-09): **the 4K SSYC geometry is a RAM field — `[r4+0x14e]`/`[r4+0x150]` in `0x639475f8` (REC pin)**
Full detail: `OPENGATE_HANDOFF_REPLY24.md`.
- **Pin index mapping, verified** from the `cmp r5` chain at `0x63956ba6` in `0x639563c0`:
  **`0 = EE, 1 = REC, 2 = PROXY, 3 = 4K EE`**.
- `0x63956380` is **not** a caller of `0x63955c24` — it is an 8-byte **PIC veneer**
  (`ldr r2,[pc,#4]; add r2,pc; b.w 0x63955c24`) with 16 callers. Wave 17 S6's "three callers" is
  two real callers plus this veneer.
- **`0x63944628` and `0x63944f78` both pass `pin_index = 0` (EE), not REC.** The REC-pin caller is
  **`0x639475f8`** (size `0x19dc`, tag `Sequence`), at `0x639485ca` (`movs r0,#1`) and
  `0x63948ede` (REC or PROXY per `[r4+0x2fc] == 3`).
- `src` is a **stack struct** (`sp+0x170`, `sp+0x68`), zeroed by `0x63d42474` =
  `memset(r0, 0, 0x108)`, then filled from live object fields:
  ```
  0x63948072  ldrh.w r0,[r4,#0x14e]   ; WIDTH
  0x63948088  ldrh.w r1,[r4,#0x150]   ; HEIGHT
  0x63948094/96  -> src+0x24/+0x26
  0x639480c8/0x63948098 -> src+0x2c/+0x2e
  0x639480ca/0x6394809a -> src+0x34/+0x36
  ```
  Exactly the three pairs `0x63955c24` forwards.
- **`[r4+0x14e]` independently corroborated as width:** `0x63958a18` does
  `ldrh.w r1,[r6,#0x14e]; cmp.w r1,#0xf00` (3840), and its callers are `0x639475f8` and
  `0x63949358`.
- **Consequence for Tier-1A: the encoded-raster lever is a RAM write at `[r4+0x14e]`/`[r4+0x150]`
  (or at their upstream writer) — not a `.rodata` edit and not a `.text` patch.** Closer in shape
  to the Wave 66-69 RAM levers. Route F remains not required.
- **Open:** who writes `[r4+0x14e]`/`[r4+0x150]`.


### Wave 80 (2026-12-09): **Check A CLOSED — the W/H origin is a `.bss` descriptor at `*(0x64755058)+0x68`; 3456 passes `0x63958a18`; a SECOND W/H pair feeds the EE/PROXY pins; two clamps found**
Full detail: `OPENGATE_HANDOFF_REPLY25.md`.
- **Origin chain:** `*(0x64755058)` = `0x6433a2ec` (live pointer table) `+ 0x68` = `0x6433a354`,
  a descriptor sitting in a **`0x64336354..0x6433e354` zero run = `.bss`** (populated at
  runtime, NOT `.rodata`). The copier is **`0x63d41680`** (size `0x60`, exactly one caller):
  `memcpy(obj+0x14e, src+0x0a, 4)` -> W/H pair 1; `memcpy(obj+0x152, src+0x16, 4)` -> W/H
  pair 2; `str [obj+0x168] = src[0]` -> mirror. Source pointer is GOT-resolved inside
  `ImageParam_Sync.cpp`: `0x639345e2 ldr.w r6,[pc,#0x9bc]; add r6,pc` (r6 = `0x647538b4`) and
  `0x63934a40 ldr.w r3,[pc,#0x564]` (= `0x17a4`), slot = `0x64755058`.
- **`0x63958a18` and width 3456:** gated by `cmp r2,#0` at `0x63958bc4` (5th arg); then
  `0x63958bc8 ldrh.w r1,[r6,#0x14e]`, `== 0xf00` -> arm A `0x63958bda`, `== 0x1000` -> arm B
  `0x63958c02`, else -> arm C `0x63958c2a`. **Arm C logs `'SyncUtilitySpc: split size error: %d'`
  via the generic logger `0x6396abc0` (2748 callers, non-fatal), then resolves the SAME pointer
  `0x63e2fac8` that arm A (3840) uses, and joins the common tail at `0x63958c84`.** It does NOT
  call the FATAL helper `0x639383a4`. **3456 therefore passes cleanly with 3840's parameters.**
  Arm B uses `0x63e2fb48` (`+0x80`). Separately `0x63958b92 cmp.w r2,#0x438` (1080) on
  `[r6+0x150]` treats 2304 exactly as 2160.
- **A SECOND W/H pair:** Site B (`sp+0x68`, serving pin 0 EE at `0x63948eba` and pin 1 REC / pin 2
  PROXY at `0x63948ede`) reads **`[r4+0x152]`/`[r4+0x154]`**, not `+0x14e`/`+0x150`
  (`0x63948daa`/`0x63948dbc` -> `sp+0x8c/0x8e`, `+0x94/0x96`, `+0x9c/0x9e`).
  **Tier-1A must patch BOTH pairs**, or both descriptor pairs (`src+0x0a` and `src+0x16`).
- **Two clamps (Tier-1A hazards)** — every `strh` to `+0x14e`/`+0x150` in the image is a
  read-modify-write clamp, never an origin (66 paired hits across 52 functions):
  (a) `0x63947820..0x63947842` in `Sequence_MovieSplit`: if `[r4+0xe58]` in {1,6} and W > 1920,
      **force 1920x1080**; (b) `0x63934a04..0x63934a2c` and `0x63934a4c..0x63934a74` in
  `ImageParam_Sync`: if `[r4+0x1ac]==2` and W*H > `0xe1000` (921600), **force 1024x684** — the
  same geometry as the `0x63ca6aa0` sel-5 arm (Wave 78). Also `0x639349f0`: unconditional
  `lsrs r3,#1` halving of `+0x150` when `[[r5+8]+0x5dd] != 0`. And `0x63934a78` =
  `memcpy(r4+0x168, r4+0x14e, 4)`, so `+0x168/+0x16a` mirrors the primary pair automatically.
- **New identities** (none previously on file): `0x639475f8` = `Sequence_MovieSplit.cpp`
  (`0x19dc`, 0 direct callers); `0x63949358` = `Sequence_ShsMovie.cpp` (`0xf18`);
  `0x63958a18` = `SyncUtilitySpc` width dispatch (`0x292`, 2 callers);
  `0x639345d8` = `ImageParam_Sync.cpp` (`0xea4`, 0 direct callers);
  `0x63d41680` = ImageParam initializer (`0x60`, 1 caller); `0x63ad2a58` = memcpy;
  `0x6396abc0` = generic logger; `0x639383a4` = FATAL helper.
  **`0x63d2c33e` is NOT a singleton getter** — it is a 4-byte generic deref
  (`ldr r0,[r0]; bx lr`) with 346 callers, so `r4 = *(arg0)` in `0x639475f8`.
  The object is neither the VD_Pre descriptor `0x64356310` nor composite state `0x640e0998`.
- **METHOD LESSON: linear disassembly of `0x639475f8` desyncs on an interior literal pool.** A
  single-pass scan of that function silently returned zero Site-B hits. Use a multi-anchor resync
  scan (restart at every 2-byte offset, keep agreeing decodes) on any function this large.
- **Open:** the values of `[r4+0xe58]` and `[r4+0x1ac]` during 4K REC (they gate the two clamps),
  and who populates the `.bss` descriptor `0x6433a2ec`.


### Wave 81 (2026-12-09): **`gotxref` on slot `0x64755058` — 48 loaders, NONE writes the W/H fields; the `0xe58` clamp gate is latched by a one-byte `.bss` flag at `0x64688b25`**
Full detail: `OPENGATE_HANDOFF_REPLY26.md`.
- `scripts/gotxref.py slot 0x64755058` (selftest 6/6 PASS, GOT base `0x647538b4` confirmed
  independently): **67 load sites across 48 functions, all reg-offset, all holding `0x6433a2ec`.**
  One symbol-named: `0x63926f28` = `N6Camera8Function15ExecModeHandlerE`
  (`Camera::Function::ExecModeHandler`).
- **Negative result that matters:** across all 48 loaders, descriptor-window stores hit struct
  `+0x00` (`0x63941b58`, `0x63949df2`), `+0x04`, `+0x08`, `+0x0c`, `+0x10` (`0x6391ce6c`),
  `+0x14`, `+0x28`/`+0x2c`/`+0x30` (`0x6391be50..0x6391be7a`) — **never `+0x0a` or `+0x16`**, the
  two W/H pairs. No bulk `memcpy`/`memset` with `r0 = base+0x68` either. The writer therefore
  receives the pointer as an argument; `0x63941720` and `0x63949358` both `mov r1, r5` at their
  store cluster and pass it on.
- **Static tracing is exhausted at this hop:** an image-wide paired scan for both `+0x72` and
  `+0x7e` on a shared base yields **55** functions; the struct-relative `+0x0a`/`+0x16` pair yields
  **366**. Those offsets carry no discriminating power. Settling Case 1 vs 2 vs 3 now **requires**
  the live dump (`0x6433a2ec` len `0x100`).
- **RETRACTION:** Wave 80's "it is Case 2" was an overclaim. `.bss` residency rules out
  `.rodata`-resident storage but says nothing about what fills `0x6433a35e`/`0x6433a36a` or when.
  Cases 1 (table-seeded), 2 (mode-init) and 3 (recomputed per Record) all remain open.
- **CORRECTION to the clamp analysis (Wave 80 item (a)):** `[r4+0xe58]` is **written four
  instructions before it is tested**. `0x639475f8` does `0x6394781c bl 0x6395830c` then
  `0x63947820 ldr.w r3,[r4,#0xe58]`. `0x6395830c` (size `0x40`; callers `0x639475f8`,
  `0x63949358`, `0x6394a278`) is a **latch**: if its predicate is true **and** `[r4+0xe58]` is in
  `{2,3,4,5}`, it sets `[r4+0xe58] := 1` — one of the two values that arms the 1920x1080 clamp.
  So "4K24p is not clamped, therefore `e58` is outside `{1,6}`" is an observation about the
  predicate, not an invariant of the state.
- **The predicate is one `.bss` byte.** `0x63957624` (size `0x8`, exactly one caller) is
  `ldr r3,[pc,#4]; add r3,pc; ldrb r0,[r3]; bx lr` -> **flag global `0x64688b25`, statically
  `0x00`**. `cbz r0` means flag `0` => the latch never runs, which is why stock 4K24p is never
  clamped. **If `ff=6` ever flips it, the clamp dies to a single-byte RAM write
  (`0x64688b25 = 0`)** — no RTOS `.text` hook needed. `0x64688b25` has exactly one reader, so its
  writer is the whole story.
- `0x6395830c` also increments a counter at `0x64356f54` and its skip path calls `0x6396a2dc`
  with `movw r1,#0x2048`. **`0x64356f54` is 4 bytes below the `0x64356f58/5c/60` trio** that all
  three width arms of `0x63958a18` use (Wave 80) — the same control block.
- `[r4+0x1ac]`: **116** store sites image-wide, too generic to attribute. The only one on this
  object is `0x6393469a` in `ImageParam_Sync` (`ldr.w r7,[r0,#0xb4]; str.w r7,[r4,#0x1ac]`).
- Alignment confirmed for any future poke: `0x6433a35e % 4 == 2` and `0x6433a36a % 4 == 2`; both
  W/H pairs straddle 4-byte boundaries (hence `0x63d41680`'s `memcpy(...,4)`). Use 2-byte writes
  or aligned RMW over `0x6433a35c..0x6433a363` and `0x6433a368..0x6433a36f`.
- **Dump list for the Run-1 follow-up:** `0x6433a2ec` len `0x100` (`PA 0x0433a2ec`) and the single
  byte `0x64688b25` (`PA 0x04688b25`).


### Wave 82 (2026-12-09): **the MovieSplit `1920x1080` clamp chain is fully static and CLOSED — `0x64688b25` is written only by `SyncYCOut.cpp` on the EE pin path, set iff the EE pin row's `+0x04` is 802 or 811**
Full detail: `OPENGATE_HANDOFF_REPLY27.md`. (`picxref.py` / `gotxref.py` selftests PASS before
each query.)
- `picxref.py base 0x64688b25` -> **2 accesses total**: the only writer is **`0x639563c0`
  (`SyncYCOut.cpp`) at `0x63956e8c` (`strb`)**, and the only reader is `0x63957624` at
  `0x63957628` (`ldrb`).
- **The store sits on the EE arm only.** `0x63956e64 cmp r5,#2 (PROXY) / 0x63956e68 cmp r5,#3
  (4K EE) / 0x63956e6c cmp r5,#1 (REC)` all branch away; the fall-through (`r5 == 0` = **EE**)
  runs `0x63956e76 bl 0x638e5b90` (EE send), and only on success (`cbnz r0` skips) reaches:
  `0x63956e82 ldr r0,[r3,#4]` with `r3` = **`0x64356e58`** (the SyncYCOut pin row table) ->
  `0x63956e84 bl 0x63d43ada` -> `0x63956e8c strb r0,[0x64688b25]`. Both PIC targets resolve
  exactly (`0x63956e80 -> 0x64356e58`, `0x63956e8a -> 0x64688b25`).
- **`0x63d43ada` (size `0x18`, 1 caller) is a two-value test:** returns 1 iff its argument is
  `802 (0x322)` or `811 (0x32b)`, else 0. So
  **`0x64688b25 = 1` iff `*(0x64356e5c)` in {802, 811}.**
- **Full chain:** EE-pin success -> `0x64688b25 := (*(0x64356e5c) in {802,811})` ->
  `0x63957624` -> `0x6395830c` latches `[r4+0xe58] := 1` when flag != 0 and `e58` in `{2,3,4,5}`
  -> `0x639475f8` forces `1920x1080` when `e58` in `{1,6}` and `W > 1920`.
- **Tier-1A consequence:** the clamp is driven by the **EE (monitor/live-view) pin format id**, not
  by geometry. The REC arm (`0x63956e90`) never reaches the store, so `FileFormat 5 -> 6` on the
  REC path is very unlikely to arm it. Upgrades Wave 81's "inert unless flipped" to **"inert
  unless the EE pin's `+0x04` is 802/811"**, which the Run-1 dump reads directly.
- `picxref base 0x64356e58`: `+0x04` has **1 reader, 0 writers** — `0x63955c24`'s two writes to
  this table (`0x63955d0c`, `0x6395627c`) land at *register-computed* offsets (`pin_index*0x3c`)
  and cannot be attributed statically. `+0x04` is therefore populated from `0x63955c24`'s `src`.
- **`0x6394a278` identified** (third caller of `0x6395830c`): size `0x53e`, tag `SHS`, strings
  `'Sequence Stage Error!'` and **`'SHS dummy2 pin: rec[%d-%d]'`** -> High-Speed (HFR/S&Q) **movie**,
  not stills. `0x63949358 + 0xf18 = 0x6394a270`, 8 bytes before it. The `0x6395830c` latch is thus
  confined to the movie sequence family; FF 4K24p runs on `Sequence_MovieSplit`.
- Neighbourhood arithmetic confirmed: `0x64688cbd - 0x64688b25 = 0x198` (the per-channel
  `SET_MOVIE_FORMAT` serializer table, Wave 11 N5); `0x64356f54 - 0x64356e58 = 0xfc`;
  `0x64356e58 + 4*0x3c = 0x64356f48`. `0x64356f54` therefore sits immediately after the four
  `0x3c` `SyncYCOut` pin rows, and `0x639563c0` owns both ends of that `.bss` block.
- `0x6396a2dc(..., 0x2048)` accepted as a Wave-33 publish-primitive sibling notification id
  (`0x2044` = `SET_MOVIE_FORMAT`, `0x2049` = `SET_STREAMING_FORMAT`), not a control path. It is
  called on `0x6395830c`'s **skip** path only.
- **Run-1 dump target list, FINAL (spec: `briefs/k4_step3a_dump_targets.md`, for codex) — three
  ranges:** `PA 0x0433a2ec` len `0x100` (descriptor + both W/H pairs); `PA 0x04688b20` len `0x10`
  (the latch byte); **`PA 0x04356e58` len `0x120`** (`0x120/16 = 18` exact, so no short-tail case;
  35 `rawblk` lines total) — a single merged block superseding the earlier
  separate `0x40` + `0x20` entries, covering **all four** `0x3c` `SyncYCOut` pin rows plus
  `0x64356f54..0x64356f63`: row 0 EE (`+0x04` @`0x64356e5c` = the 802/811 latch source), row 1 REC
  (geometry `+0x18..+0x2a` @`0x64356eac..0x64356ebe`, which cross-checks the descriptor against the
  live REC row), rows 2/3 PROXY and 4K EE, then the `0x6395830c` counter and the
  `0x64356f58/5c/60` trio. End = `0x64356f78`.
- **Run-1 expected readings:** `s3a_stagea patched=12/18 stock=6 other=0 rerr=0` — `BLK[18]` is 6
  `create_ch` rows 37..42 (left at stock `3840x2160`) plus 12 `config_start_param_avc` alignment
  words (the only ones Run 1 patches); `18/18` would be a mistake, not a success.
  `FileFormat=6` is confirmed by `s3a_timing ... ff=00000006 f1f8=50 f200=50`, **not** by the new
  entry hooks: `0x35ea08`/`0x35e5ec` entry precedes the patch sites `0x35ea60`/`0x35e64e` in the
  same bodies, so they correctly log `r2=00000005`, `r3=00000000` even on success. The
  `r3=00000006` reading belongs to Hook 2 on `0x35a48c` (`lr` = `0x35ea73` / `0x35e657`, returns
  from `bl` at `0x35ea6e` / `0x35e652`, both after the patch sites). `step3a_dump.c`'s `PHYS_DELTA` is `0x60000000`.
- **Pre-flight verification of the four userspace patch words against `libmpr.so` (12,516,292 B),
  2026-12-09 — all 4-byte aligned, all pre-images MATCH:** `0x35ea60` `0xf107465b` ->
  `0xf1072306`; `0x35e64c` `0x465b9304` -> `0x23069304`; `0x35e328` `0x465b9304` ->
  `0x23069304`; `0x85d630` `0x3b1b600b` -> `0x3b1a600b` (one byte at `0x85d632`:
  `subs r3,#0x1b` -> `subs r3,#0x1a`, i.e. `0x20-0x1b=5` -> `0x20-0x1a=6`; the Wave-76 dead path,
  kept armed as a control).

### Wave 83 (2026-12-11): **the `libmpr.so` resolution table at `0x94d584` is NOT a width allowlist and NOT on the XAVC-S path — a single xref, a benign miss, and `C0247.MP4` already disproved the blocker reading**

Raised after reading the A6400 sibling project `AlphaPrism-dev/prism-research`
(`docs/avcam-map/og-*.md`), whose `og-mpr-dim-source-spec.md` reports that on **ILCE-6400 2.00**
`libmpr.so`, `mp4FileLib_Rec::CreateNewMovieResource` (`+0x7C9AD8`) and
`AddAVCSeqParamSet` (`+0x7CB288`) switch container width against
`{480, 640, 800, 1280, 1440, 1920, 3840}` and return `0xB0810001` for anything else. A table
holding exactly those seven widths does exist in our A7 III 4.04 `libmpr.so`. **It is not the
same mechanism, and it gates nothing we do.** Recorded here because the coincidence is strong
enough that the next reader will re-raise it as a Stage 3B-1 blocker otherwise.

#### [Proven-from-binary] One xref in the whole binary, and the structure is three u32s — not u16 width pairs

- The table is at **file offset / VA `0x94d584`** (`.rodata` has `sh_addr == sh_offset == 0x932620`
  in this `.so`, so the two coincide). **Exactly one** word anywhere in the 12,516,292-byte image
  points into its body (`0x94d584..0x94d5cb`): the literal-pool slot at **`0x27a200`**.
- That slot is loaded by **`ldr r1, [pc, #0x48]` at `0x27a1b6`**, inside the function entered at
  **`0x27a1a8`** (`push {r4,r5,r6,r7,lr}; sub sp,#0x5c; add r7,sp,#0`). The function `memcpy`s
  (`blx 0x18b87c`) **`0x54` = 84 B = 7 rows x 12 B** of the table onto its own stack frame.
- **Each row is three `u32`s, and `word0` is a packed `(w << 16) | h`** — the earlier reading of
  the bytes as `(u16 h, u16 w, u32, u32)` pairs was wrong and is retracted:

| offset | `word0` | decoded | `word1` | `word2` |
|---|---|---|---:|---:|
| `0x0094d584` | `0x05a00438` | `1440x1080` | 0 | 1 |
| `0x0094d590` | `0x050002d0` | `1280x720` | 2 | 1 |
| `0x0094d59c` | `0x028001e0` | `640x480` | 2 | 0 |
| `0x0094d5a8` | `0x07800438` | `1920x1080` | 2 | 1 |
| `0x0094d5b4` | `0x032001e0` | `800x480` | 2 | 3 |
| `0x0094d5c0` | `0x0f000870` | `3840x2160` | 2 | 1 |
| `0x0094d5cc` | `0x00000000` | — | 5 | 5 |

  Row 7 is the **zero terminator**: the walk at `0x27a1c4`/`0x27a1c6`
  (`ldr r1,[r0,r3]; cbnz r1`) exits on `word0 == 0`.

#### [Proven-from-binary] It is an attribute lookup whose miss path is benign — there is no `0xB0810001`

- Matching is **two-key**: `cmp r5, r1` at `0x27a1cc` tests arg1 against `word0`, then
  `ldr r0,[r4]; ldr r1,[r1,#4]; cmp r0, r1` at `0x27a1d2..0x27a1d6` tests `*arg2` against `word1`.
- On a hit (`0x27a1da..0x27a1e8`): `movs r3,#0xc` (the 12-byte stride),
  `mla r2, r3, r2, r1`, `ldr r3,[r2,#-0x4c]` — i.e. `word2` of the matched row — then
  `str r3,[r4]`, writing it back through arg2.
- On a miss the loop simply terminates and `strb r1,[r6]` (`0x27a1c8`) stores **zero** to the
  arg3 found-byte. **No error constant is produced and no error branch exists.** The
  `0xB0810001` family does occur 229 times elsewhere in this image, but **not** on this
  function's paths.
- The `640x480` / `800x480` / `1440x1080` membership marks this as **legacy SD/VGA-era container
  metadata**, not an XAVC-S gate.

#### [Proven-hardware] `C0247.MP4` already falsified the blocker reading

Stage 2B (`20261210_205052`, Wave-level record in `REPLY32`) recorded **`C0247.MP4` at
`3264x2160`** — `width=3264` in the MP4 track **and** `coded_width=3264` in the H.264 SPS,
`display_aspect_ratio=68:45`, 108 frames, 23.976 fps, 98.7 Mbps, High@L5.1 — on stock `st=4`,
with `0x94d584` **unpatched**. `3264x2160` is absent from the table above. A real clip therefore
already proves the table does not gate active-size on the XAVC-S recording path. Our width comes
from the code site `0x85d7d4..db` (`0x85d7d2`: `mov.w r3,#0xf00` = 3840; `0x85d7d8`:
`mov.w r3,#0x870` = 2160), not from this lookup.

#### Consequence for Stage 3B-1, and the one thing still open

- **Do not add a `0x94d584` patch to Stage 3B-1.** It is dead on our path and a miss is harmless.
- `[lead]` A benign miss **here** says nothing about whether some *other* site checks
  `H = 2304` specifically. Stage 3B-1 drives `ValidSizeY = 2304`, and Stage 3A's reset on Record
  press is still unexplained; a height-specific gate elsewhere remains unexcluded. Keep it on the
  3B-1 question list as a lead, not as a patch target.

#### [Proven-from-binary] What does transfer from the A6400 project, and what does not

- **Nothing address-level transfers.** Different body, sensor and encoder: ILCE-6400 / IMX284 /
  ZIMA versus ILCE-7M3 4.04 / IMX410 / IMOLA. Their `REGLIST_1` (`0x6454C484`), `SyncRCCalc`
  (`0x6392F93E`) and 177-site Patch B v3 are specific to builds `dd8f8d0c` / `90d515cf`.
- **The `(h << 16) | w` packing is confirmed independently.** They identify the encoder
  write-unit descriptor `[unit+0x2C]` as `(height << 16) | width`, which is the same encoding our
  geometry constants use: `0x08700f00` = `3840x2160`, `0x08700cc0` = `3264x2160`,
  `0x08700d80` = `3456x2160`, `0x09000d80` = `3456x2304`.
- `[Inferred]` **RTOS L1 cache coherency is a real mechanism for us, in two specific places.**
  `/dev/mem` `O_SYNC` writes reach DRAM without cleaning or invalidating the RTOS Cortex-A5's L1
  D-cache or I-cache. (1) **L1 I-cache on the cold `.bss` stub window** `0x64695d00..0x6469617f`:
  on a cold boot those lines have never been fetched, so a stub executes cleanly — but re-arming
  a *different* stub at the same address without a full power cycle could execute stale
  instructions even after DRAM is rewritten. Cold boot / battery pull is therefore a
  **correctness** requirement, not only DRAM hygiene. (2) **L1 D-cache on live tables**: arming in
  4K Movie Standby is *not* equivalent to their LiveView-then-Movie (`0x03 -> 0x1F`) transition,
  because VDF is already pumping DMM idx-4 continuously and it is hot in cache. This is why the
  Stage 3B-2 out-of-mode rule (Stills/1080p -> patch -> 4K Movie) and the Wave 51/56 mode cycle
  (4K -> 120p -> 4K to re-latch `rt_t14`) exist. Stale D-cache on `table[4]` (`st3vsy`) or
  `table[9]` (`st3cch`) is a plausible contributor to the Stage 3A reset, and 3B-0 on a cold boot
  with zero geometry writes tests it directly.
- `[lead]` Their front-end work (sensor `Y_START`/`Y_SIZE`, CamPig/CamCore `in_h`, resizer
  `v_step_q12`, and the `SyncRCCalc` 16:9 crop guard that a single `beq -> nop` defeats) is the
  better roadmap **if and when** Wall B (past `6000x3376` / VTOTAL 3734) is revisited. It is
  orthogonal to Wall A (`H = 2304`), which is what 3B-0/3B-1 are settling.

### Wave 84 (2026-12-11): **Stage 3B-0 PASSED ON SILICON — Cause 4 is eliminated; the four hooks survive Record press, and the slot census splits exactly along `create_ch` (one-shot) vs `proc_vsync` (per-frame)**

First camera run of `RouteFStage3B0.mod`. Two sessions:
`camera_logs/20261211_194832` (arm + one clip, fetched before the OFF toggle) and
`camera_logs/20261211_195300` (the complete ON -> capture -> OFF cycle, after re-reading the
same armed session). Artifacts: `RouteFStage3B0.mod` **14,180 B**
`748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494`; `Step3ADump.mod` **7,140 B**
`0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf`; `MLV2.TAR` **337,920 B**
`fcbba12e7cf893aa8de57c1ab4bb0579fb9ef56a0dde5816d2ef866463fc171a`.

#### [Proven-hardware] The hooks survive Record press — Stage 3A's reset was the geometry write, not the mechanism

The full lifecycle logged clean, with **zero geometry writes**:

```
rfs3b0_precheck_zero=PASS (0x480 B)
route_f_stage3b0_on=PASS geometry_writes=0
rfs3b0_armed=7/7
...
off pointers restored before snapshots and blob clearing
off snapshots fsync=PASS slots=4 latch=0x40
route_f_stage3b0_off=PASS snapshots_preserved=1
```

All 7 `.data` pointers read `stock` before arming, published to the cold `.bss` stubs
(`64695d01`, `64695e41`, `64695e4d`, `64695f01/29/51/79` — Thumb bit set on every one), and came
back `restored-stock` on OFF; all 3 blobs `clear=PASS`. The live-DRAM `0x480`-byte zero gate over
`0x64695d00..0x6469617f` **passed on first arm**, so the window really is quiescent on a cold
boot. **No reset occurred.** Stage 3A reset the body on Record press and wiped RAM and every log;
3B-0, differing only in that it writes no geometry, did not. **Cause 4 is eliminated** — the
read-only trampoline mechanism, with `{r0-r4, r12, lr}` + APSR preservation and disjoint scratch,
is sound on silicon.

A secondary confirmation from the first session: the ON-sequence lines were still present in the
**volatile** mirror `/tmp_bt/mods/route_f_stage3b0.log` *after* the clip was recorded. Had the
body reset during Record, that file would have been cleared before anything else ran.

#### [Proven-hardware] Slot firing census — the `st3cch` / `st3vsy` semantics are now measured, not inferred

Each slot header is magic `0x13373b` with the slot index in the low byte; the counter is the
`u32` at `+0x04`:

| slot | VA | header | counter | reading |
|---|---|---|---:|---|
| `st3cch[6]` | `0x64696000` | `0x13373b00` | **1** | fired **once** — one-shot, per channel creation |
| `st3cch[7]` | `0x64696050` | `0x13373b01` | 0 | never fired |
| `st3vsy[6]` | `0x646960a0` | `0x13373b02` | 0 | never fired |
| `st3vsy[7]` | `0x646960f0` | `0x13373b03` | **3432** (`0xd68`) | fired **per frame** — continuous vsync |

The one-shot / per-frame split matches the `create_ch` and `proc_vsync` names that `REPLY39`
carried only as `[Inferred]` from a READY/ACTIVE reading. **The firing pattern confirms the
semantics independently of the table contents** — which matters, because Wave 83 established the
table cells are three Thumb code pointers and can never label their own events. `3432` is a
genuine count, not a saturation artifact: there is no cap constant in `route_f_stage3b0.c` (the
counter logic lives in the hand-assembled `STAGE3B0_TRAMPS` blobs) and `3432` is not a round cap.

**Consequence:** the live pair is **`st3cch[6]` + `st3vsy[7]`**. The 2-slot `st3cch[6,7]`-only
bisect that `REPLY39 §5` reserved for an instant-reset outcome is **unnecessary** — slots
`st3cch[7]` and `st3vsy[6]` are dead on the FF 4K24p Record path.

#### [Proven-hardware] The live `create_ch` geometry word, captured in flight

`st3cch[6]`'s first-hit latch captured a full record. At **`+0x38`**:

```
0x64696000  13373b00 00000001 643827cc 64374c70
0x64696010  00000001 00000001 00000001 00000000
0x64696020  64143104 ffffffff 646be400 00000000
0x64696030  00000000 00000000 08700f00 03010100
0x64696040  01000705 00000000 64134790 646be3e8
```

`+0x38` = **`0x08700f00`** = `(0x0870 << 16) | 0x0f00` = **`3840x2160`** — stock, in the
`(h << 16) | w` packing (Wave 83). This is the word the Route-F chain ultimately has to change,
now proven observable in flight at a known offset in a known slot.

**CORRECTED — the whole record is `Q` and the active `elem`, not merely "pointer-shaped" words.**
This entry first dismissed `+0x08`..`+0x4c` as pointer-shaped and listed `Q = M + 0xb8c0` and the
active `elem` as *unobserved*. **They were captured all along, in this same slot**; the reviewer
decoded the layout:

| slot off | value | field |
|---|---|---|
| `+0x08` | `0x643827cc` | `r0` = `S_sm` |
| `+0x0c` | `0x64374c70` | `M = *(u32*)r0` |
| `+0x10` | `0x00000001` | write-once latched flag |
| `+0x14` | `0x00000001` | `Q + 0x00` — `count` = 1 |
| `+0x18` | `0x00000001` | `Q + 0x04` — `write_idx` = 1 |
| `+0x1c` | `0x00000000` | `Q + 0x08` — `read_idx` = 0 |
| `+0x20` | `0x64143104` | `Q + 0x0c` — `elems[0]`, the **active elem** |
| `+0x24` | `0xffffffff` | `Q + 0x10` — `elems[1]`, empty |
| `+0x28` | `0x646be400` | `elem + 0x00` — header/vptr |
| `+0x2c` | `0x00000000` | `elem + 0x04` — `mode` = 0 (encode) |
| `+0x30` | `0x00000000` | `elem + 0x08` — **DMM `Adr` = 0** |
| `+0x34` | `0x00000000` | `elem + 0x0c` — **DMM `Size` = 0** |
| `+0x38` | `0x08700f00` | `elem + 0x10` — W/H, stock `3840x2160` |
| `+0x3c` | `0x03010100` | `elem + 0x14` |
| `+0x40` | `0x01000705` | `elem + 0x18` |
| `+0x48` | `0x64134790` | `elem + 0x20` — `r4_enc` |
| `+0x4c` | `0x646be3e8` | `elem + 0x24` — sibling/vptr |

`+0x14..+0x27` is a `0x14`-byte copy of the `Q` header; `+0x28..+0x4f` a `0x28`-byte copy of the
pre-write `elem`. **The decode is self-validating:** `elem + 0x20` (`0x64134790`) `+ 0xe974` =
**`0x64143104`**, exactly the elem pointer stored at `Q + 0x0c`. And `M = 0x64374c70` gives
`Q = M + 0xb8c0 = 0x64380530`.

**The load-bearing result: `elem + 0x08` (`Adr`) and `elem + 0x0c` (`Size`) are both `0x00000000`
on live stock 4K24p.** `ImolaCreateCh` is therefore **not** handed a pre-sized DMM buffer from
pool 665 in `elem + 0x0c`, so rewriting `elem + 0x10` alone **cannot** create a `Size`-field
mismatch inside the elem. That closes the k11 Item-3 overrun worry and materially de-risks
Stage 3B-1.

`[Inferred]` **Logging defect to fix in 3B-1:** the OFF hex logger prints each individual byte as
an 8-digit `%08x` word (`0x13373b00` emitted as `000000000000003b0000003700000013`), which is what
obscured the `Q`/`elem` structure in the first place. Emit clean `u32` words, four per line, as
`Step3ADump`'s `rawblk` lines already do.

#### [Proven-hardware] Independently cross-checked, and DMM idx-4 is coherent

`Step3ADump`'s read-only `/dev/mem` dump reproduces the slot bytes **identically** through a
different code path — `rawblk st3b0 64696000 13373b00 00000001 643827cc 64374c70` and
`08700f00` at `+0x38`. Two independent observers, same bytes.

All three DMM idx-4 blocks are identical and stock:

```
rawblk dmm4a  63de8ed8 00000f00 00000870 00000f00 00000870
rawblk dmm4a  63de8ee8 00000001 00000299 00000b40 00000870
```

`0xf00`/`0x870` = 3840/2160 twice (size and valid size), `0xb40` = 2880, `0x299` = **665** (the
pool-665 reference). `dmm4b` (`0x63de8f80`) and `dmm4c` (`0x63de9028`) read the same.

#### [Proven-hardware] The `P+0x7c` latch is `0x40` bytes, not `0x3c` — open question closed

`off snapshots fsync=PASS slots=4 latch=0x40`. The dumped block spans
`0x64696140..0x6469617f` and holds **three `0x14`-byte records** each tagged `0x71769658`, with
pointer-shaped words into `0x646a----` (the same region as `vt_sfmc_timing` at `0x646a8650`), and
a trailing `0x00000001` at `+0x3c`. This settles the `0x3c`-vs-`0x40` discrepancy between the
reviewer's answer and `REPLY39`: **`0x40` is correct**, which is what makes the `st3b0` `0x180`
span and the `0x480` window both end on `0x6469617f`.

#### [Proven-hardware] The clip is stock on both writer paths — `C0248.MP4`

```
width=3840   coded_width=3840    sample_aspect_ratio=1:1
height=2160  coded_height=2160   display_aspect_ratio=16:9
profile=High level=51  r_frame_rate=24000/1001  nb_frames=132  duration=5.5055
bit_rate=101020490   format bit_rate=103532728   size=71308167
major_brand=XAVC  compatible_brands=XAVCmp42iso2
```

The MP4 track header and the H.264 SPS are written by **different** code paths, and both read
3840 — corroborating `geometry_writes=0` from the other side. (Stage 2B's `C0247.MP4` is the
contrast: `width=3264` **and** `coded_width=3264` when geometry *was* being driven.) Container is
healthy: normal `pcm_s16be` audio and `rtmd` timecode tracks, no wrap, no black rows, no
corruption. `ffprobe`'s edit-list / `timestamp 1001` warnings are standard for Sony XAVC-S.
Note the clip ran **5.5 s**, not the 3 s the runbook specifies, and `creation_time`
(`2026-12-12T01:58:50Z`) comes from the **camera's** clock and must not be used to order events
against host log times; `C0248` following Stage 2B's `C0247` is the provenance evidence.

#### Two defects this run exposed

- **The log sink landed on internal flash.** `sink mount=/tmp source=/dev/nflasha10 fs=vfat
  opts=rw,sync,dirsync,noatime,...`. `nflasha*` is internal NAND (`av-cam.bin` comes from
  `nflasha3`, `libmpr.so` from `nflasha15`), so the k13b `removable_fs()` allowlist
  (`vfat`/`exfat`/`msdos`) **cannot distinguish the SD card from vfat-formatted NAND**. The
  type-only filter was the wrong design; a device-source exclusion (`/dev/nflasha*`) is required.
  It cost nothing here because there was no reset and the `/tmp_bt` mirror was fetchable, but it
  must be fixed before any run whose conclusion depends on reset survival. 1,778 B were written
  to internal flash.
- **CORRECTED — `s3a_timing` is NOT dead; the mid-run USB fetch tore down Movie state.** This
  entry first recorded `s3a_timing` as a dead instrument needing re-basing. **That conclusion was
  wrong**, and the reviewer identified the real cause. `s3a_timing_done hits=3 sig_pass=0 rerrs=0`
  with all three hits `sig=FAIL` and zeroed `w`/`h`/`fps`/`f1f8`/`f200` — but the scan **found the
  live object** at `phys=11769ce8` reading `ff=00000005`, exactly where prior `sig=PASS` runs found
  it. Three independent anomalies in the same dump explain it:
  1. **`s3a_vt1 va=646a8650 636b12e5 … 636b17ad` and `va=646a8680 636b199d`** — the three
     `vt_sfmc_timing` pointers read **stock**, even though `Step3ADump` ran *before* the 3B-0 OFF
     toggle and should have seen `64695d01` / `64695e41` / `64695e4d`.
  2. **`rawblk pintab 64356e98..64356ec8` is all zeros** — the REC pin row
     (`0x64356e94..0x64356ecf`) was wiped, while row 0 still holds `08700f00` at `0x64356e6c` and
     the 4K EE row holds it at `0x64356f18`. Movie state specifically, not the whole block.
  3. **`st3vsy[7]` froze at `0xd68`** — identical in both logs, i.e. the vsync hook stopped firing.
  The sequence was: arm -> record (hooks fire, `st3cch[6]` latches) -> **intermediate USB fetch
  (`camera_logs/20261211_194832`)** -> `Step3ADump` ON -> 3B-0 OFF. Entering/leaving USB service
  mode evidently tore down Movie recording state and **restored the RTOS `.data` vtables**, while
  leaving Linux `/tmp_bt` and the RTOS cold `.bss` (`0x64695d00..0x6469617f`) intact — which is why
  the latched snapshot survived and stays trustworthy, while every *live* reading taken afterwards
  is post-teardown. **Do not re-base the scan.** Run Stage 3B-1 in a single pass with **no
  intermediate USB fetch before `Step3ADump` ON**, and confirm `s3a_timing` returns to `sig=PASS`.

#### Next

Stage 3B-1 (`ImolaCreateCh`-only, `H = 2304`, `ValidSize = 3456x2160`) now has both prerequisites:
a hook mechanism proven on silicon, and the live `create_ch` geometry word observable at
`st3cch[6]+0x38`. `[lead]` Wave 83's open question stands — a benign miss at `0x94d584` says
nothing about whether some other site gates `H = 2304` specifically, and Stage 3A's reset is now
attributable to write incoherence rather than to hooking, which sharpens but does not answer it.

### Wave 85 (2026-12-12): Stage 3B-1b built offline — one `st3cch[6]` hook tests `ImolaCreateCh` at 3840x2304

#### [Verified-offline] One pointer, one 0x180-byte cold window, no other firmware targets

`RouteFStage3B1b.mod` publishes only `st3cch[6]` at VA `0x64717b58` / PA `0x04717b58`,
stock `0x63d56f21` to Thumb target `0x64695f01`. Its 256-byte trampoline is at
`0x64695f00..0x64695fff`; the scratch block is at `0x64696000..0x6469605f` and remains inside
`Step3ADump`'s existing `st3b0` read range. ON refuses unless the entire `0x180`-byte window
`0x64695f00..0x6469607f` is zero and the pointer is stock. It writes/verifies the trampoline,
then scratch magic `0x13373b1b`, then publishes/verifies the one pointer. Error rollback restores
the pointer and clears the whole cold window. OFF restores the pointer before logging six
four-word scratch lines and clearing only the code bytes; all `0x60` scratch bytes are preserved.

The queue trampoline matches only `elem + 0x10 == 0x08700f00` and changes it to
`0x09000f00` (`3840x2304`). It leaves `elem + 0x08/+0x0c` untouched and records the pre-write
element, queue header, pre/post W/H, rewrite count, and sentinel `0x1337d001`. No rodata,
`libmpr.so`, `vt_sfmc_timing`, other `.data` pointer, DMM idx-4, or Slot-1 target is changed.
The strict removable-SD mount filter accepts only `vfat`/`exfat`/`msdos`, `rw`, and `/dev/mmcblk*`
or `/dev/sd*` sources, while rejecting internal flash and blocked system mountpoints. In Movie
Standby, `NON-DURABLE` is the expected sink because the RTOS owns the SD card; the RAM mirror log
is `/tmp_bt/mods/route_f_stage3b1b.log`, with `O_SYNC` and fsync after each line.

#### [Verified-offline] Build, Unicorn, and bundle gates pass

The pinned `av-cam.bin` is 18,449,784 B, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; file offset `0x1151b58`
contains stock pointer `0x63d56f21`. The builder also checked the three earlier staged module
hashes, zero forbidden ELF relocations, empty `.bss`/`.data`, a maximum named lifecycle call path
of 1,636 B, and the compiled-source Capstone contract: no FP/SIMD, exactly 32 B RTOS stack depth,
tail target `0x63d56f21`, and rewrite target `0x09000f00`.

The resulting zero-hook, zero-BSS module is 7,460 B,
SHA-256 `d26ae24c633f8e5eb26aab2d747419aad034da9648eb35b52290e958d5d43d3e`. All 9/9 Unicorn
groups pass, including the 1920x1080/non-encode/empty-queue/null-pointer guards, dirty final byte
refusal at `0x6469607f`, mount filtering, exact ON/OFF order, idempotence, pointer restoration,
scratch preservation, and full-window rollback on injected failures.

The private bundle was rebuilt offline. `MLV2.TAR` is 358,400 B,
SHA-256 `2fad21cad3dd7f4e01285c36e37fbfd570bf96fca8d43a7ae570cde974a3c579`; `libJit.so` is
17,116 B, SHA-256 `da691b0d9b6787a189d55f08d860350bd8fa2c6ed0aed7a636d2e63d64cb8e05` (60-byte
digest-only change). `verify_bundle(Path("."))` passes. The staged `Step3ADump.mod`,
`RouteFStage3B0.mod`, and `RouteFStage3B1.mod` remain at their pinned sizes and hashes.

#### [UNTESTED ON CAMERA] Wall A remains open

No camera run was performed for 3B-1b. A clean 3840x2160 clip with
`rewrite_count=1` and `post_wh=0x09000f00` will establish Wall A (`ImolaCreateCh H=2304` at full
3840 width). A freeze at `STBY` lasting more than 10 seconds after Record isolates failure to
`ImolaCreateCh(3840x2304)`; the next height bisect is 3840x2176. The single-pass sequence and
recovery conditions are in `STAGE3B1B_OPERATOR_RUNBOOK.md`; no intermediate USB fetch belongs
between arming and enabling `Step 3A Dump`.

### Wave 86 (2026-12-12): initial YUV trace — superseded by Wave 87

The first probe build and bundle described in the original Wave 86 note are stale. The 2026-12-13
11:42 log reports `picture_info_dump_skipped_invalid_base=0x71772ed8`; that address is aligned and
belongs to the configured DMM virtual/physical window. The old module's range check rejected it.
Do not use the Wave 86 module hash or bundle hash for a camera run. Wave 87 and
[WALL_B_TRACE.md](WALL_B_TRACE.md) contain the corrected pointer arithmetic, bounded record
snapshot plan, and current standalone-module preflight.

### Wave 87 (2026-12-13): Wall A confirmed; corrected picture-info trace and Wall B map

#### [Verified on camera] 3840x2304 encodes cleanly

The supplied C0252 `ffprobe` reports H.264 High@L5.1, 3840x2304, 132 frames, 5.5055 s, and
103,768,923 bit/s. The operator reports C0251 at 3840x2304 with 144 frames and says rows 2160–2303
wrap into the adjacent YUV ring. The combined logs show the VCD gate patched and restored, the
`create_ch` and start-event dimensions rewritten once to 3840x2304, and the B1b, B2, and YUV probe
hooks restored cleanly. This is a successful encoded raster with a reported bottom-row wrap; it
does not show that the backing Y/UV allocation has 2304 lines.

#### [Proven from firmware] The effective picture-info base is `object+0x788`

Command-table index 136 at `0x64718df4` points to `0x63d5f031`. Its thunk chain reaches caller
`0x639f7dd0`, which calls `0x639f7144` (`encode_picture_loop` / `enc_a_picture`). CFG decoding shows
that the loop forms `state = object + 0x10`. The getter at `0x63d5c0a0` adds `0x760` and `0x0c`; the
caller then loads `[result+0x0c]`. Thus the array pointer is `[state+0x778]`, equivalently
`[object+0x788]`. The loop indexes it at stride `0xb3c`.

The separate `0x63d5c0f6` copy helper also uses a `0xb3c` stride, but copies record bytes
`+0x654..+0x8db` and reads a 12-byte value at `+0x72c`; it is not the loop getter. The loop reads
selected-record words `+0x174` and `+0x178`, then passes them to `0x63d61140`, which adds them and
masks off the top byte. Their meaning is still unresolved, so they are recorded as candidate fields,
not labeled Y/UV pointers.

The 11:42 telemetry contains `object=0x64134790`, `state=0x641347a0`, and array base
`0x71772ed8`. The latter maps through the observed DMM delta to PA `0x11772ed8`. The “invalid base”
line is from the older module's stale range guard, not evidence that the base is wrong. The rebuilt
probe accepts that DMM range and logs `+0x174/+0x178` alongside the first eight bounded records'
raw payloads. The selected record index remains internal to the loop.

#### [Open] The 2160-line DMM descriptor and the reported wrap

The three captured 4K DMM idx-4 descriptors remain 3840x2160 with H/V stride 3840/2160 and pool
selector 665. Extending a 3840-wide luma plane from 2160 to 2304 lines adds 552,960 samples (144
rows); if the format is NV12, the total allocation estimate rises from 12,441,600 to 13,271,040
bytes. The pool field is an ID, not its byte capacity. These records identify the geometry boundary,
but the exact live Y/UV ring pointers and the writer that wraps rows are still open pending a fresh
record dump.

The YC/image-parameter BSS root at `0x6433a2ec` is loaded through GOT slot `0x64755058` (67 GOT
loads). Its captured dump ends at `0x6433a3eb`, so only part of the requested
`0x6433a38c..0x6433a41b` range is available; candidate slots at `0x6433a3f4` and `0x6433a414`
are missing. `0x6433a38c` contains `1`, but it is eight bytes before the next candidate row start,
not a proven height field. The YC table is not the pixel backing store.

Mode ID `0x1f` selects sensor-side 6000x3376 records (`0x63e0d798` / `0x63e12b98`); raw record
halfwords include `+0x12=3376` and repeated 2376 values. Their individual field names remain
unknown without the sibling headers. The cited FE addresses `0x63e0f718` and `0x63e10198` are
instead mode IDs `0x4c/0x4d`, with raw vertical values of 2160. The mode-1f path has geometry above
2160, but current static evidence does not locate the hardware write responsible for the wrap.

#### [Correction] Why C0247 was 68:45

Stage 2B deliberately set active width to 3264 and kept height at 2160; the resulting ratio
`3264/2160` reduces by 48 to `68/45`. The 3264 value also equals the horizontal stride of Sony's
idx-6 row (`logical W=3240`, H=2160, Hstride=3264), but that match was not a stride copied into
`ValidSizeX`. It was a deliberate 64-aligned width choice near 3:2 at height 2160. C0247 is a
horizontal crop of the 3840-wide input, not additional sensor area. The earlier stride-mix-up
explanation in `OPENGATE_HANDOFF_REPLY35.md` was explicitly withdrawn in
`OPENGATE_HANDOFF_REPLY36.md`.

#### [Historical; superseded by Wave 88] Earlier standalone-module preflight

The preceding probe build was 4,660 bytes, SHA-256
`aabb1c95b1cbca8c38f93e87b5cdcb4480bca53c6a74d098297d7a0689c0dabe`. Its builder verifies the
firmware trace through `functions.json` CFG spans, SMOD `f34=0`, zero BSS, 135 direct branches/calls
with zero out-of-bounds targets, and a disassembled 128-byte trampoline with balanced stack.

`RouteFStage3B2.mod` is 2,568 bytes, SHA-256
`3166ed5ca9ec2643a01f68863f01c8ed87a7cffb64e66326f8cfe7804ca94cb9`. Its builder verifies `f34=0`,
zero BSS, 71 direct branches/calls with zero out-of-bounds targets, a balanced 112-byte trampoline
(92 bytes of code), and scratch disjointness from Stage3B1b and VcdPatch2304.

The private pack at `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`
was rebuilt offline with that earlier YUV module. `MLV2.TAR` is 378,880 bytes, SHA-256
`6f229d4912167e8b87720201bc8df5f23bb224a580e89bb82e52557d4d843ee6`; `libJit.so` is 17,116
bytes, SHA-256 `9034e55581b481216692e5b5d3e8535b8e6d561f54ff240aac3c190b768699a0`. The pack
builder and `verify_bundle(Path("."))` passed, and the archive member is byte-identical to the
preflighted standalone module. This build and bundle were superseded by the Wave 88 artifacts
below; neither version was staged to the camera.

### Wave 88 (2026-12-13): active picture-info snapshot and Wall B capture plan

#### [Operator-reported] The second probe run confirms the active rows

The operator reports `picture_info` base `0x71772ed8` / PA `0x11772ed8`, stride `0xb3c`, rows 0–6
with `flag438=1`, `slot533=0`, and `+0x178=2`, plus row 7 zeroed. That newer raw
`route_f_yuv_probe_2.log` is not present in this checkout, so its unreported words are not treated
as locally inspected evidence. The old `+0x654..+0x8db` data repeats the `ILCE` / `-7M3` header.

#### [Verified offline] The probe now dumps active rows at `+0x00..+0x17f`

The rebuilt [RouteFYuvProbe source](route_f_yuv_probe_mod/route_f_yuv_probe.c) scans eight rows,
checks the activity byte at `+0x438`, retains `slot533` and explicit `+0x174/+0x178` summaries, and
dumps 96 words only for rows with `flag438 == 1`. Its scratch window
`0x64696300..0x646963ff` is checked disjoint from Stage3B1b, VCD Patch 2304, and Stage3B2. The
existing lifecycle, stack, branch, `f34=0`, zero-BSS, and observation-only gates remain active.

CFG spans show `encode_picture_loop` reads row fields `+0x174/+0x178` for cursor arithmetic, but
do not prove they are Y/UV bases. The `0x63d5c0f6` helper copies a separate `+0x654` identity/config
block and a 12-byte value at `+0x72c`. No named Y base, UV base, plane stride, or 2160/`0x870`
height is established in the first `0x180` bytes or linked to `m_open_param` / `m_start_param`.

The upstream map has distinct 2160 reports: idx-4 DMM descriptors, REC pin geometry propagated
through `Sequence_MovieSplit` / `SyncYCOut`, and mode 0x4c/0x4d FE records. Sensor mode 0x1f
selects a separate 3376/2376 geometry record family. The requested YC/ImageParam BSS tail remains
unavailable in the previous live dump; `picmap` direct references to the queried addresses are
empty, while `gotxref` still finds 67 GOT loads to root `0x6433a2ec`. This narrows the producer
problem, but does not yet identify a field safe to change.

#### [Verified offline] Module and bundle pins

`RouteFYuvProbe.mod` is 5,052 bytes, SHA-256
`58cccca3cd237a538b6b6a731d7ac842dd312aba769b1b2b0e12498ff4510be6`. Its preflight passes with
SMOD `f34=0`, BSS 0, 147 branches/calls and no out-of-bounds targets, a 128-byte trampoline with
balanced stack, and compiler stack max/sum of 384/872 bytes. The private bundle contains the exact
module. `MLV2.TAR` is 378,880 bytes, SHA-256
`6c6a07851f32cbdd80aa6e80f84cd384b7e551854843b2e588290feda086559d`; `libJit.so` is 17,116
bytes, SHA-256 `f2dee4bf7fbaaf93e9e17b03257461efdaf9add1e6f00250860c52f36b93e068`. The offline
bundle verifier passed. No camera staging or capture used these artifacts.

The next four-module Wall B sequence is in [WALL_B_OPERATOR_RUNBOOK.md](WALL_B_OPERATOR_RUNBOOK.md).

### Wave 89 (2026-12-13): probe-3 row contents and high-offset survey

#### [Operator-reported] C0251–C0254 extend verified Wall A

The operator reports four clean 3840x2304 High@L5.1 captures, C0251–C0254,
with ON/OFF/restore PASS for VcdPatch2304, RouteFStage3B1b, RouteFStage3B2,
and RouteFYuvProbe. The supplied C0252 `ffprobe` reports 132 frames, 5.5055 s,
and 103,768,923 bit/s. Output rows 2160–2303 reportedly wrap into the
neighboring YUV ring slot.

The operator's `route_f_yuv_probe_3.log` summary supersedes Wave 88's seven-row
activity pattern: all eight records at base `0x71772ed8` (PA `0x11772ed8`,
stride `0xb3c`) were active (`flag438=1`, `slot533=0`). The reported
`0x08700f00` values at `+0x18/+0x24/+0x2c` encode 3840x2160; `+0x08` is
`0x2d9`, `+0x14` is `2`, `+0x3c..+0x15f` is zero, and counters/loop fields
occupy `+0x168..+0x178`. No frame-pointer-like values or Y/UV strides were
reported in `+0x00..+0x17f`. The raw third-run log is not in this checkout.

#### [CFG-traced] Picture-info does not identify the pixel planes

In the complete `functions.json` CFG span for `encode_picture_loop`
(`0x639f7144..0x639f7d3e`, 0xbfa bytes), the selected `0xb3c` row is read at
`+0x174/+0x178` at `0x639f73b2/b6` and again at `0x639f78b2/b6`. These feed
24-bit cursor arithmetic in `0x63d61140`, `0x63d61150`, and `0x63d61188`.
At `0x639f73e6/0x639f78e2`, `sl` becomes `sp+0x20`; the later `sl+0x10`
access is local scratch. No direct row reads in this span establish Y/UV
bases or strides. Indirect callback consumers remain outside this bounded
negative result.

The separate `0x63d5c0f6` path copies row `+0x654..+0x8db` (0x288 bytes) and
12 bytes from `+0x72c`; the operator reports the former region repeats
`ILCE` / `-7M3` metadata. That path reads open height from
`state+0x6ee` (`m_open_param+0x0a`, `0x0870`) and stores it at `state+0x428`
through `0x63d60d82` / `0x63d6210c`. This reaches an encoder config field but
does not prove a YUV allocation or upstream-writer connection.

#### [CFG-traced] 2160 descriptors and FE modes do not expose ring capacity

The DMM idx-4 descriptors at `0x63de8ed8`, `0x63de8f80`, and `0x63de9028`
remain `{3840,2160,3840,2160,1,665}`; `0x299` is pool ID 665, not an address
or byte capacity. The inspected `0x63729e60`/`0x63729a6c` path constructs a
message object and does not resolve the pool allocation size.

`Sequence_MovieSplit` reads sequence W/H at `+0x14e/+0x150` and builds an SSYC
record. `0x63955c24` populates the pin rows at `0x64356e58`. Correction:
`SyncYCOut` (`0x639563c0`) consumes a selected row and copies it out via
`0x63d8cd96`; it does not write those rows. `ImageParam_Sync` uses GOT slot
`0x64755058` to reach BSS root `0x6433a2ec`, then copies descriptor W/H pairs
into image-object fields. The code that populates those BSS dimensions and the
live dump tail `0x6433a3ec..0x6433a41b` remain unresolved.

Mode `0x1f` returns FE records `0x63e0d798` and `0x63e12b98`, with active
dimensions 3156x3376 and 3164x3376. Their repeated 2376 halfwords are distinct
fields, not evidence of a 2376-line YUV allocation. Mode `0x4c/0x4d` FE
records `0x63e0f718` / `0x63e10198` have active dimensions 2164x2160 and
2188x2160. The private sixk header switches the HD 24p selector at
`0x63937d84` to `0x1f` but also changes a 4K YC composite setting; v7h changes
FE `0x0870` to `0x0438` for a 1080p59.94 path. Neither supplies a clean
2304-line 4K route.

#### [Verified offline] Updated observation build and next capture

Because probe 3 only covered the first 0x180 bytes, `RouteFYuvProbe.mod` now
surveys `+0x180..+0x653` for active rows and stops before the reported
metadata at `+0x654`. The CFG found no direct loop reads in that interval, so
any pointer-looking value remains a candidate until its consumer is traced.
The module remains observation-only and keeps the existing scratch window.

The rebuilt module is 5,092 bytes, SHA-256
`0007d5a0da025c974a715c6229a66d1739decb26bed5cee8c9a1e4025a70b2e5`. Static
preflight passed: `f34=0`, BSS 0, 146 branches/calls with no out-of-bounds
targets, balanced 128-byte trampoline, compiler stack max/sum 392/880 bytes.
The private bundle was rebuilt and verified; `MLV2.TAR` is 378,880 bytes,
SHA-256 `87e1fc23b018cb458ca32a411af52b26bc748ac4d5c2b956c393b6700584c8c3`,
and `libJit.so` is 17,116 bytes, SHA-256
`402710d79de14947271720e035e7d5e88b2fb41ea7d5b1b3e2eedf817281c903`. The
archive member matches the standalone module byte-for-byte. Nothing was
staged to the camera; see [WALL_B_OPERATOR_RUNBOOK.md](WALL_B_OPERATOR_RUNBOOK.md)
for the next capture.

### Wave 90 (2026-12-13): Wall B root-cause correction

The YC BSS table rooted at `0x6433a2ec` begins at `0x6433a2fc` and uses
`0x24` row spacing; the prior `0x20` interpretation is withdrawn. The live
4K fields are 3840x2160, DMM unit `0x02d9`, and `YcCompress=1`.
`picture_info+0x04..+0x3f` matches `McAvcYcData`; its geometry words name
record, canvas, valid, and target sizes, not Y/UV addresses. The typed
`+0x3c` field is `CamFreqCharH=101`, revising Wave 89's untyped zero-range note.

The `0x02d9` package leaf budget is 8,294,400 B, but live allocation capacity,
slot count, and its link to `ImolaEncAPicture` planes remain unproven. Mode
`0x1f` offers 3376-line source records, yet no active DMA height field is
traced. No stock timed video mode above 3376 active lines at 24 fps or faster
was found, so Wall C needs a changed sensor/receiver vertical timing mode.
The operator reports clean C0251–C0255 captures for Wall A.
Next: a read-only silicon probe of the selected handle, resolved APicture
addresses, and live `0x02d9` extent before any geometry write. Details and
address/persistence table: [WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 91 (2026-12-13): 3456x2304 is a conditional DMM fit; writer gate still open

The `0x6433a378` active W/H value is in `.bss`, but its initializer is still
unresolved. An alias-aware audit of the 67 GOT-load references found no
CFG-visible store through the root into `root+0x10..+0x140`; the bounded search
does not exclude indirect callbacks or unrecovered aliases. `ImageParam_Sync`
uses the distinct descriptor at `0x6433a354`, so direct propagation from the
table W/H to all `McAvcYcData` size fields has not been proven.

The `0x02d9` DmmConfig leaf is 8,294,400 B per configured alternative. A
3456x2304 luma raster is 7,962,624 pixels and its uncompressed NV12 form is
11,943,936 B. The luma count is below the configured number, but no evidence
shows `YcCompress=1` is exactly 1 B/pixel or that this is the live per-slot
capacity. Width 3456 is divisible by the configured 64-pixel strip width, but
AIC overhead/alignment has not been traced.

The reviewed path now records mode `0x1f` FE source records, pin geometry,
Sequence_Movie/VFX parameter flow, exact APL lookup rows and bank tables, DMM
configuration loading, `McAvcYcData`, and `ImolaEncAPicture` constructor copies.
No active pixel-writer 2160 clamp was located, APL has no 3456x2304 row, and
the `McAvcYcData.UnitHandle` -> APicture address link remains open. Existing
Wall-A width constants are 3840; VCD's CREATE_CH edit only changes height.
No geometry experiment is justified yet. Recommended sequence: resolve the
existing RouteFYuvProbe callback's relation to the APicture packet offline,
then make the next silicon capture read-only and correlate handle, descriptor,
packet words, resolver returns, and live DMM extent. No code was compiled and
no camera was touched in this pass. Full gate and persistence table:
[WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 92 (2026-12-13): APicture snapshot path verified; extended probe rebuilt

This supersedes Wave 91's claim that `0x6433a354` is a distinct descriptor with
no relation to the live 4K row. The YC array uses `0x24`-byte rows:
`0x6433a354` is row 0, and row 1 at `0x6433a378` is exactly `+0x24`. Separate
`ImageParam_Sync` branches pass row 0 and row 1 to `0x63d41680`; the BSS row
initializer and propagation of a changed row into all four `McAvcYcData` size
pairs remain unknown.

The APicture owner is reached as `*(enc_obj+0xe970)`. `encode_picture_loop`
passes its 0x20c-byte packet through `0x639e3080`, which copies it to
`owner+0x4bc8`; four descriptor words pass through selector 1 of
`0x63c0cddc` and are written back. Selector-1 address type and plane semantics
remain unresolved. The slot-136 wrapper now snapshots the first 24 packet
words immediately after the stock callback returns, so it does not rely on
that object buffer surviving until OFF.

The probe also logs each active row's `McAvcYcData` header and seven full
`0x24`-byte YC rows (`0x6433a354..0x6433a44f`). The bank table at
`0x63e05150` gives `0x1fe00=3840*34` and `0x22000=4096*34`; 34 equals
`ceil(2160/64)` for those 4K rows, but other entries do not follow one universal
formula. `Sequence_Movie` reads W/H from `+0x14e/+0x150`; VFX directly selects
H from `+0x150/+0x154` and duplicates it into paired arguments. No active pixel-writer 2160 clamp was
located; APL/DMA tables are configuration evidence, not proof of a height
limit. The data-only 3456x2304 experiment remains premature.

Rebuilt `RouteFYuvProbe.mod` is 5,620 B, SHA-256
`8273f65acd4d8da20b226c2be575c91027b176325100a5c932919bf0be0c9447`.
Preflight passed: 124-byte trampoline, balanced stack, `f34=0`, BSS 0, 164
in-bounds branches/calls, compiler stack max/sum 168/672 B. The post-call
guard retries the latch when the encoder or APicture owner pointer is null.
The refreshed offline bundle passed `verify_bundle()` and the archive member
matches the standalone module byte-for-byte. `MLV2.TAR` SHA-256 is
`aa9661522e2dc9ce2646293f2018684ccde808ea069f660a13376ce0f00b3ff4`;
`libJit.so` SHA-256 is
`f044687d4f57abbc74172ccc1960d820d3bdd5e8b83a33f796c8cb9f4d2850ec`.
The observation build is ready for the next read-only camera capture with the
known Wall-A modules. Nothing was staged or run on the camera. See
[WALL_B_OPERATOR_RUNBOOK.md](WALL_B_OPERATOR_RUNBOOK.md).

### Wave 93 (2026-12-13): YC row source unresolved at the time; first-populated APicture probe is compact

#### [Operator-reported] C0256 shows the callback precedes packet construction

C0256 is reported as a clean 3840x2304 High@L5.1 capture (168 frames,
7.007 s, 105.4 Mb/s) with all Wall-A/probe modules restored. The first
slot-136 snapshot was all zero at owner buffer `0x64379844` on call 1. CFG
tracing explains this: `0x639e08c8` zeroes `owner+0x4bc8..+0x4dd3` at
construction; `0x639e3080` copies the packet there only after queue and
validation gates. `encode_picture_loop` can skip that helper on an early state
path. The exact C0256 early gate remains unknown.

#### [CFG-traced] Wave 93 had not identified the YC initializer

The seven `0x24`-byte rows at `0x6433a354..0x6433a44f` are zero in the image
at offsets `0xd74354..0xd7444f`, hence runtime `.bss`. `gotxref` finds 67
sites across 48 CFG functions for slot `0x64755058`. The Wave 93 store audit
missed a call-through initializer; see Wave 94. `ImageParam_Sync` reads row 0
or row 1 into
`0x63d41680`. Row 1 at `0x6433a378` has first ID `0x02d7` and second ID
`0x02d9`; its `+0x0a/+0x0c` W/H pair (3840/2160) is copied to sequence
`+0x14e/+0x150`. ROM ID entries at `0x63e3cdb4` and `0x63e3cdcc` have no
proven path to the BSS rows. The mapped prefix is `+0x00/+0x02` W1/H1,
`+0x04` unit ID 0, `+0x08` flag, `+0x0a/+0x0c` W2/H2, `+0x10` unit ID 1,
and `+0x14/+0x15` compression/scan bytes. `0x63d41680` also copies
`+0x16/+0x18` to sequence `+0x152/+0x154`; trailing `+0x1a..+0x23` labels
are unresolved.

Pinned `DmmConfig.bin` records unit `0x02d7` as extent `0x3ef`, Rule 0 only,
two configured records (starts `0x6670`, `0x6684`) with `0x8dd800` / 9,295,872
B each. Unit `0x02d9` is extent `0x3f1`, Rule 0 only, six configured records
at `0x7e9000` / 8,294,400 B each. Counts are not evidence of live allocation
slot counts or of the `0x02d7` buffer's role. For `(kind 0x10, sub 1)`,
`0x63c0cddc` returns its input `r0` unchanged. Thus the four APicture words
passed through by `0x639e3080` are not converted to PAs by this selector.

#### [CFG-traced] Runtime snapshot bounds and probe correction

Bank state `[0x641f0974,0x641f0994)` and eight port rows
`[0x641ef754,0x641ef914)` are mutable `.bss` inside
`0x64045400..0x64696c00`. `apl_mov_set_dma_addr` (`0x63777a34`) writes the
port rows. The observer bounds-checks both spans and maps each with
`PROT_READ`; their raw pitch/address field semantics remain open. Sequence
fields `+0x14e/+0x150` and `+0x152/+0x154` feed movie/VFX parameters, but no
active 2160 pixel-writer clamp has been found.

The updated slot-136 trampoline retries unless APicture dword 0 equals
`0x000000ff`. Stock construction writes byte `+0=0xff` and clears the
halfword at `+2`, so that dword is the populated sentinel. The probe atomically
counts all slot calls, records the ordinal when the first packet is copied, saves the source
VA at telemetry `+0x34`, and snapshots 24 words before publishing DONE. The
old `picrec_hi` survey is removed; OFF now logs active `+0x00..+0x3f` heads,
seven full YC rows, the packet, and bounded APL snapshots. Expected log size
with eight active records is 4–6 KB.

#### [Verified offline] Rebuilt probe and bundle

`RouteFYuvProbe.mod` is 6,280 B, SHA-256
`2aa0fe383f5eaa87b7246514e7a599df1fe98770f545130495435df2fdda7785`. Static
preflight passes with a 128-byte balanced trampoline, atomic call counter,
192 in-bounds branch/call sites, `f34=0`, BSS 0, and stack max/sum 280/984 B.
The private bundle was refreshed offline; `verify_bundle()` passes and the
archive member matches the standalone module byte-for-byte. `MLV2.TAR` is
378,880 B, SHA-256
`46aec88d4e557f4acd71cad73c626abec1792206bc62152bd8aa4ad29e02590a`;
`libJit.so` is 17,116 B, SHA-256
`ee32c9c1fc694d50e9ce9e24c4a8d1b779c9a5a416715a17409ee2680eb59297`.
The next camera step remains a read-only capture alongside the verified
Wall-A modules; no geometry test, staging, or camera run was done.

### Wave 94 (2026-12-13): VCD, FE, YC initializer, and Wall C static pass

- MIPS `CREATE_CH` subtracts `0x60` before its bounds checks: width is 96–4096;
  height is 96–2160, raised to 2304 by the existing immediate patch at
  `vcd_firmware.bin+0x118ae8`. Width 3456 passes; `ENC_START` additionally
  checks 64-pixel stride rounding and 16-byte alignment. Actual ARM geometry
  remains 3840 wide, and AIC UV-offset/strip-count derivation is unresolved.
- `ENC_A_PICTURE` CmdNum `0x1f` reads aligned MBUS-window addresses and control
  bytes. Packet `+0x0c` is a selector, `+0x10` is an address, `+0x14` is not
  read as an outer command field, and `+0x18` is conditional. No Y/UV plane or
  pitch semantics are established; ARM `ImolaEncAPicture` words are not proven
  to be the same offsets in the MIPS command packet.
- Mode `0x1f` FE `.rodata` rows carry 3376-line dimensions and repeated
  1968x2376 pairs. The traced consumers copy these into runtime config but
  show no 2160 trim or proven link to the active pixel writer.
- `rt_t14` has 6000x3376 movie mode `0x1f` at 23.976 fps; 6000x4000 records
  are still sentinels, while timed 4000-line rows are 2000 pixels wide and
  below 24 fps. IMX410/FE/receiver timing coordination is required for Wall C;
  physical line-time semantics remain unresolved.
- **Wave 93 correction:** `.bss` YC rows are written by `.text` initializer
  `0x6392a844` through store helper `0x63d40200`. It loads root
  `0x6433a2ec` from GOT slot `0x64755058` after spilling the GOT base to stack.
  The 4K row at `0x6433a378` is initialized to IDs `0x02d7/0x02d9`,
  3840x2160 in both size pairs, compression 1. The exact initializer trigger
  remains unknown.
- Read-only static analysis only: no `.mod` build, bundle change, camera script
  change, staging, or camera run was performed. Full details are in
  [WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 95 (2026-12-13): Wall B1 `3456x2304` gate map

- `apl_mov_get_table` has no `3456x2304` row. It returns status 1 and profile
  ID `-1`; its caller does not check that status immediately. The selected APL
  bank's `kind=2` is a two-slot bound and `0x1fe00` is a byte step in DMA
  address calculation, not a proven frame size. A new profile also needs a
  3456 width mapping and a verified bank step; no minimal data-only edit is
  established.
- StaticSetInfo's `.text` initializer `0x6392a844` writes YC row `.bss`, but
  its invocation timing is unresolved. `ImageParam_Sync` can force `1024x684`
  when a mode field is 2 and area exceeds `0xe1000`; `Sequence_MovieSplit`
  conditionally clamps to `1920x1080` for selector 1/6 and width above 1920.
  Neither branch's activity is known for the target recording path.
- Open-time codec dimensions come from the PRM request (`3840x2160` stock),
  while Imola start valid size comes from YC/start parameters. Builder
  `0x639f12bc` maps valid W/H to packet `+0x14/+0x18`, CanvasSizeX/line-pitch
  input to `+0x1c`, and `YcCompress=1` to InputFormat byte `+0x50=3`.
- VCD nested geometry bounds accept even `3456x2304` with stride 3456 and zero
  X offset. The existing MIPS patch raises CREATE_CH's height limit to 2304;
  ARM-to-MIPS format-field mapping and the `+0x1c` live pitch remain unproven.
  Both Wall-A Stage3 geometry values currently inject `3840x2304`; target value
  is `0x09000d80`.
- Unit `0x02d9`'s 8,294,400-B configured leaf exceeds the target's pixel count,
  but does not prove AIC output capacity. The read-only RouteFYuvProbe capture
  should correlate all four YC sizes, APL ID/bank values, start packet fields,
  and Y/UV bases/strides before any geometry test.
- Static only: no module or bundle build/edit, camera script change, staging,
  or camera run. File offsets and unresolved joins are recorded in
  [WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 96 (2026-12-13): VFX / APL / ARM-to-MIPS closure

- ARM `ImolaEncStart` packet bytes are copied from `+0x08` to the shared MIPS
  block: ARM `+0x14/+0x18/+0x1c/+0x50` map to nested MIPS
  `+0x0c/+0x10/+0x14/+0x48` (width/height/stride/format). Format 3's numeric
  checks accept `3456x2304`, stride 3456, zero X offset.
- APL profile miss returns ID `-1`, which reaches an unchecked
  `base+0x38*id` config read. No `3456x2304` row or safe data-only extension is
  established. Bank step `0x1fe00` is slot-address arithmetic; its frame
  geometry meaning remains unknown.
- StaticSetInfo's trigger lifetime and full YC-size propagation remain open.
  VFX forwards sequence heights through IPC, but its final hardware sink is
  unresolved; the pool-665 descriptors are on VDF paths and are not linked to
  the movie REC pixel writer.
- Static analysis only. No camera artifacts were rebuilt, repacked, deployed,
  or changed. Full addresses, file offsets, and limits are in
  [WALL_B_TRACE.md](WALL_B_TRACE.md).
- Added the stdlib-only probe log parser at
  [decode_yuv_probe.py](scripts/decode_yuv_probe.py); its synthetic
  `--selftest` passes.

### Wave 97 (2026-12-14): C0260 APL port evidence and Wall B1 readiness

- C0260 shows the live `0x02d9` slot step `0x7e9000`: Port 0 base
  `0x24000000`, Port 1 right-half candidate `0x247e9780` (= next slot plus
  `0x780`), and APicture `+0x0c` equal to slot 2 base `0x24fd2000`. The
  `3456x2304` byte count `0x798000` is 331,776 B below the configured leaf;
  the target right-half delta `0x6c0` remains an arithmetic inference.
- Decoded `.rodata` APL config rows at `0x63e052a0` are 0x38-byte templates
  copied unchanged by `0x63779004`; rows 0/1/3/`0x13` all contain `0x21c`
  in words 11 and 13. Port writes at `0x641ef754` are produced by
  `0x63777a34`, but the runtime right-half input and other field semantics
  remain open.
- VFX sends operation `0x10` through `0x63a4af18` / `0x63a4914c`; the service
  receiver and pixel-writer sink were not identified. YC W2/H2 feeds sequence
  `+0x14e/+0x150`; W1/H1 and the zero secondary pair feed different fields,
  and automatic propagation to all four `McAvcYcData` sizes is unproven.
- **Not ready to build the first Wall B1 test module:** APL lookup miss still
  indexes ID `-1`, width selection is a `.text` immediate `0xf00`, secondary
  YC/VFX geometry and StaticSetInfo lifetime are unresolved, and Stage3 target
  words plus CanvasSizeX need separate verified updates. Static analysis only;
  no module, bundle, camera script, or camera state was changed. Full gate
  table and raw row values are in [WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 98 (2026-12-14): route comparison and remaining writer blocker

- C0260 runtime blocks at `0x641ef7c4` and `0x641ef7fc` exactly copy APL
  `.rodata` profile IDs 0 and `0x13`. The `0x21c` words equal 540, but no
  consumer proves `4*540` is the hardware write height. `0x641ef83c..8a0`
  writer/source and the `+0x780` input calculation remain unresolved.
- VFX op `0x10`/route `0x01300000` has no identified receiver. A single stored
  Thumb pointer to the StaticSetInfo veneer exists at `0x646c7654`, but its
  registration consumer and boot-versus-mode/REC lifetime remain unknown.
- `0x63955c24` pin rows source Record/Canvas/Valid/Target from per-pin object
  offsets `+0x96/+0x98`, `+0x92/+0x94`, `+0x96/+0x98`, `+0x96/+0x98`; the
  fallback uses `r4+0x20`, `+0x24`, `+0x2c`, `+0x34`. YC Row 1 is not proven
  to supply these fields. CanvasSizeX-to-`start_event+0x2c` also remains open.
- DMM census found no compatible larger registered unit: `0x02d7` has two
  `0x8dd800` records, while `0x02d9` has six `0x7e9000` records. Larger units
  `0x50504` and `0x369` have enough configured records/bytes but no bounded
  registry hit or verified parent compatibility.
- Route 1 (`3840x2304`) avoids width-specific edits but lacks a verified
  larger DMM ring and height-field mapping. Route 2 (`3456x2304`) fits the
  live `0x02d9` leaf numerically, but needs the `0xf00->0xd80` width path,
  Stage3 target retuning, and verified `+0x6c0` offset. Neither route is fully
  mapped; the shared blocker is the missing APL/VFX-to-pixel-writer geometry
  chain. No module or camera action was performed. Details in
  [WALL_B_TRACE.md](WALL_B_TRACE.md).

### Wave 99 (2026-12-14): test A/B go-no-go

- `apl_mov_set_dma_addr` maps `[seq+0x24]` through the resolver into Port 1's
  `+0x30`; this is the input for C0260's `+0x780`, but its producer is unknown.
  Profile row words `+0x2c/+0x34` reach MMIO at `0xf3851c00`,
  `0xf3951c38`, and `0xf3951c40`; their height/line-count semantics are not
  established. The repeated BSS config block has no writer in the audited APL
  range.
- The StaticSetInfo pointer at `0x646c7654` is in an untyped linked record;
  its consumer and invocation lifetime remain unresolved. The YC pin writer
  sources Record/Valid/Target from object `+0x96/+0x98` and Canvas from
  `+0x92/+0x94`; YC Row 1 is not proven to feed those object fields. The
  `sp+0x50` CanvasSize copy is not connected to state `+0x798` / event `+0x2c`.
- VFX op `0x10` is sent through an RTOS vtable slot `+0x1d4`; the receiver is
  unknown and no 2160 ceiling was found in the bounded sender path. Both test
  sizes miss the current exact-size APL lookup and would reach unchecked
  profile index `-1` without lookup/profile handling.
- **Test A (`3840x2048`): NO-GO.** It preserves width and `0x02d9` capacity;
  candidate height inputs are row-1 W/H pairs, exact-size lookup rows,
  geometry rows (`2160->2048`, `540->512`), profile words (`0x21c->0x200`),
  and Stage3 targets `0x08000f00`. These fields are not proven to control
  active write height.
- **Test B (`3456x2304`): NO-GO.** Keep `0x02d9`; candidate gates are YC and
  APL size/profile rows, `.text` width mapping `0xf00->0xd80`, Stage3 targets
  `0x09000d80`, the right-half `+0x780->+0x6c0`, and CanvasSizeX/YC pin sizes.
  The remaining shared gate is the missing end-to-end APL/VFX-to-pixel-writer
  geometry map; B also has unresolved width/pitch propagation. No artifacts
  were rebuilt and no camera test was run.

### Wave 100 (2026-12-14): APL 2048 shrink-only diagnostic prepared

- Built `WallB1Apl2048.mod` to patch four 32-bit `0x21c` profile words to
  `0x200`, two 16-bit `0x870` geometry heights to `0x800`, and two 16-bit
  `0x21c` fields to `0x200`. Firmware bytes and offsets are pinned in
  `WALL_B_TRACE.md`; all eight prechecks/readbacks are guarded in the module.
- The `0x641ef83c..0x641ef8a0` BSS writer remains unresolved. Candidate
  templates at `0x63e08c7c` / `0x63e09058` are not proven initializer sources.
- Static build gates passed: zero hooks/BSS, `f34=0`, 80-byte lifecycle frame
  (112-byte maximum frame), and no out-of-bounds direct branch/call. The
  refreshed `MLV2.TAR` SHA-256 is
  `3c6e6ede6216a0b5a97fbf4f131ae9df7850da66c308af789222baa93e8b4ed0` and
  `libJit.so` is `b54d75ca6707f06cb28eed21ea4479f67027d122170bacd955bee90ec4e01bb5`;
  the four existing modules remained unchanged. `verify_bundle()` passed; no
  camera action occurred.
