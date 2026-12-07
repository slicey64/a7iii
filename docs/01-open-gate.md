# 01 — Open gate

## Status
The K2 kit's **receiver-VTOTAL route is blocked**: test18 showed that the camera restores the executable
code patch after recording, while its data patch persists. There is no confirmed full-height recording.
The receiver timing is software-generated, so this is not proof of a hardware limit.

**As of Wave 37 there is no open software route.** The movie-format aspect request — long the strongest
candidate — is withdrawn: Wave 35 showed that **nothing in this image reads `asp`**. The `0x2044` event
route is withdrawn (Wave 33: a notification pump). Path B is withdrawn (Wave 37: a reporting path with no
predicate to invert and no constant to relax). Path A (VTOTAL regeneration at Movie-mode init) is the only
mechanism identified, and test18 blocked it on camera by restoring the code patch. The open question is no
longer *which predicate* but **whether any executable change can persist on this camera at all**. Film-look
menus, preview overlays, and the JPEG/AIF work do not connect to movie sensor geometry.

## The mechanism (why it freezes)
- The taller frame *does* arrive whole — a frozen clip is a complete frame, no noise at the bottom.
- The freeze is **timing**: the receiver expects a fixed number of lines per frame (VTOTAL). With the taller
  capture, the front end emits ~3826 lines but the receiver's VTOTAL is **3734**, so frame 1 never "completes"
  → the per-stage SGC "start" never arms frame 2 → `SetZpdPreOutParams` misfires.
- camlog signature: `misfire?:Resource61`, `imgSGC/ZpdPreSGC: Last frame is not started`,
  `DrvSgc0Start … H455,V3300`.

## What the kit proved [verified]
- `rt_t18` (`0x641fece8`) / `rt_t40` (`0x641ff674`) hold VTOTAL **3734** and it is **invariant** across stock,
  test14, and a size-row raise to 3468. The receiver never follows any capture-side patch.
- `3734`, `3376`, `358` appear as no code immediate; every ROM copy of picture-height 3376 is inside a block
  the kit already patches. There was no un-patched descriptor left for the receiver to read → dead end for
  capture-side patching.

## Path A — the VTOTAL generator (K2 code-patch route blocked) [verified + decomp]
The reason capture patches don't move VTOTAL is that **VTOTAL is regenerated in software at Movie-mode
init**, from its own source — not copied from the capture tables. This is a real software mechanism, but
test18 showed that the K2 kit cannot keep a patch to its executable code in place.

Chain of evidence:
1. `rt_t18`/`rt_t40` are **zero at rest** in the image → built in RAM at mode-init. [verified]
2. `rt_t18` is an array of **52-byte (0x34) V-timing entries**, 10 of them; each holds VTOTAL `3734` (`0x0e96`)
   plus siblings `3478` (`0x0d96`) and `4758` (`0x1296`). [verified, from your dump]
3. That entry's byte signature **does not exist anywhere in the image** → it's computed/assembled at runtime,
   not a verbatim ROM copy. [verified]
4. **The generator is `FUN_63b74f28`.** [decomp] It selects **mode base constants** and writes ~20 timing
   fields into an entry at `r8`. In 24p/NTSC the chosen base is `0x1296` = **4758**, hard-literal at
   `0x63b7536c`, `0x63b7539c`, `0x63b75414` (the `0x14xx` family is the other TV system).
5. The arithmetic closes against the dump:
   - **VTOTAL 3734 = 4758 − 1024** (`0x1296 − 0x400`)
   - 3478 = 4758 − 1280
   So VTOTAL is a fixed delta off a ROM-code constant. Directly changing that code was proposed before
   test18; the K2 kit did not retain its code edit. [verified arithmetic + decomp]

### Remaining question for any separate firmware-code route
The saved decompilation did not pin which exact field from `FUN_63b74f28` is consumed as receiver VTOTAL,
or whether `0x1296` comes from a literal or an upstream mode table. That mapping remains useful only if a
separate way to change executable firmware is ever studied. It does not reopen the K2 camera-test plan:
test18 showed that the K2 code edit reverts, so the proposed K2 tests below this point are superseded.

## Path B — receiver-side SGC checks (WITHDRAWN — see §Wave 37 below)

> **WITHDRAWN on evidence (2026-12-06, Wave 37).** Not merely doubtful: empty. The three
> addresses below are the firmware's *reporting* of the freeze, not its cause. `0x637a8928` reads
> bit 0 of a software bookkeeping word; its only caller logs a message and then sets that flag
> **unconditionally**, on both arms of the branch. The `SetZpdPreOutParams` misfire arm logs one
> line and calls two dumpers that make zero stores outside their own stack frames. `0x637a1e26`
> is a 29-entry publish loop, not a busy check. And the whole 64 KiB SGC region contains no
> comparison against any line-count-scale constant. There is no predicate here to invert and no
> tolerance to relax. See §Wave 37 and `FINDINGS.md` §Wave 37.


Instead of growing VTOTAL, make the receiver tolerate the longer frame: patch the SGC frame-start predicate
(`0x637a8928` / `0x637a8948`, the "is previous frame started" check) or the `SetZpdPreOutParams` resource-busy
check (`0x637a1e26`) so frame N+1 isn't armed early / the misfire doesn't trigger. No test or trace shows
this fixes the freeze. Since these are executable-code edits, test18 makes them doubtful with the current
K2 patch method; do not count this as an available route unless persistence is separately demonstrated.

## What already works (fallback result)
A 4-byte sensor-window patch (reglist `0x646f0320 +0x10aa/+0x10c2/+0x10da/+0x10f2`) repositions the 4K frame
~9% vertically — clean, normal color, reversible. Not open gate, but a real, shippable tweak.

---

## UPDATE 2026-11-28 — Path A hit a hard wall (code is not RAM-patchable here)

Built `test18`: a kit step that biases the receiver V-total baseline by +320 (patches the four
`add rX,rX,#0x1000` → `#0x1140` at `0x63b65f48/0x63b65f60/0x63b66126/0x63b6613e`). On-camera result,
read from the dumps:

- **Apply worked:** `block vtotal_bias va 0x63b65f48 … DONE: 4 bytes written, each read back` → state
  `TEST18`. The patch mechanism is sound.
- **But the code patch does not persist.** With the no-forced-restart flag held (confirmed: the dump still
  shows `GUARD 0x40`), the dump taken after recording shows the `vtotal_bias` block back to **STOCK** and
  `rt_t18` byte-identical to stock (VTOTAL still 3734). The recorded video was identical to stock.
- **Decisive comparison:** in the *same* apply, the **data** byte (guard flag `0x40`) persisted while the
  **code** bytes reverted. So executable code in `0x63b6xxxx` is restored by the camera (cached/protected
  execution copy; the service DMA path writes a shadow that is refreshed), independent of the restart flag.

**Conclusion:** VTOTAL is genuinely software-computed (`0x1000` baseline + geometry deltas, assembled in
`FUN_63b652d0`, deltas from `FUN_63b74f28`/`FUN_63b74e18`) — *not* a hardware-fixed value. This specific
VTOTAL strategy has no persistent **data** seed, and its K2 code edit reverts. So the K2 receiver-VTOTAL
route is blocked. That does not rule out a separate mode-selection route through the movie-format aspect
state described below.

A firmware-code change to the VTOTAL generator was the older theoretical alternative. It is outside the
current K2 RAM-patch route and has not been pursued.

---

## Reassessment against newer routes (2026-12-06)

### Routes that do not currently help open-gate

- **Film-look menu over `fb0`:** user-reported, implementation source pending. Drawing a menu over preview
  can provide controls, but it does not by itself alter sensor readout, frame height, or receiver VTOTAL. The
  selection could call into an image-processing path, but there is no evidence that it changes movie geometry.
- **Creative Style request:** the saved trace maps a request shape through `viewUnified2.so` and `libObj.so`.
  It remains unjoined to the consuming sequence and describes a color-style control, not a sensor-mode change.
- **DevelopController / SplitEncode / AIF:** the 2026-12-06 handoff maps a development/JPEG-related route;
  it does not connect that path to AVC movie encoding or live sensor readout.

### The strongest unresolved candidate: format aspect to sensor mode

> **ANSWERED IN THE NEGATIVE — see §Wave 33 and §Wave 35 below (2026-12-06, later passes).**
> Two separate withdrawals. `0x2044` is a property-change *notification* ID, and its handler
> registry is a reporting pump (`0x63bdf3ac`), not an event consumer on the way to geometry
> (Wave 33). And the aspect field itself has **no consumer that reads its value** anywhere in
> this image (Wave 35), so setting `asp` to a 3:2 code cannot change the readout. The
> `SET_MOVIE_FORMAT` field layout below is confirmed; the route is not.

`SET_MOVIE_FORMAT` (`0x63be4c70`) stores requested size, frame-rate, aspect, proxy, and raw-format fields
under `0x645ff774+0x20..+0x44`; `CheckSetMovieFormat` (`0x63be6120`) checks size, frame-rate, aspect, and
sizeh. The stronger saved trace shows the aspect byte (`[0xa]`) packed with size, frame-rate, and sizeh
into event `0x2044` through helper `0x6396a2dc`. This is a real route into the format-change pipeline, not
yet a route into sensor-mode selection: the event consumer/dispatch path has not been identified, and the
aspect field has not been traced to ExlHelper, an A7 III sensor drive mode, front-end geometry, or
`libmpr.so::EncOpen`. If it selects a native 3:2 readout, it could avoid stretching the 16:9 timing path
that caused the VTOTAL mismatch; we have not established that such a usable A7 III mode exists or is
selectable through this field.

The ExlHelper result is also narrower than the older summary in [07-opengate-vs-bionzx.md](07-opengate-vs-bionzx.md):
saved REA results show exact xrefs for some aspect-related strings at `0x637808d0`, `0x63780930`, and
`0x63780a4e`; the exact xref query for string `0x63ef3d33` is empty. The Channel 5 check did not resolve
the string-table base/reader or connect those references to `SET_MOVIE_FORMAT`. These xrefs keep the
ExlHelper route investigable, but do not prove a callable aspect override or a sensor-mode transition.

The A6400 comparison supports only the general idea of using a native 3:2 sensor mode plus matching
encoder geometry. Its reported result is simulation-only, its sensor and front end differ, and its mode
addresses do not port to the A7 III.

### Feasibility ranking and next trace

1. ~~**Aspect request → event `0x2044` → candidate handler registry → mode/readout → MPR canvas**~~
   **— WITHDRAWN (Wave 33).** The registry owner is `0x63bdf3ac`, a property-change notification
   pump; the `0x2044` row only serialises a cached byte for subscribers, and `0x6396a2dc` is a
   223-caller publish primitive gated on a subscriber bit. This is the report path, not a control
   path. Replaced by the completion-queue drainer `0x63be5770`; see §Wave 33.
2. **`INT SYS HS` mode-state path near `0x636fcfbc`:** a new mode-control lead that writes key `0x2044`
   and posts `0xc2`; no relation to movie-format event or sensor geometry is established.
3. **K2 patch to VTOTAL generator or SGC code:** blocked by test18 code restoration; Path B is also
   unverified and executable-code based.
4. **Preview overlay / film-look menu and JPEG/AIF routes:** separate UI or still-image work, with no
   demonstrated movie-geometry effect.

The next trace should identify the owner/dispatcher of the registry beginning at `0x647397f8`. Its
row at `0x64739968` pairs ID `0x2044` with Thumb pointer `0x63bda811` (entry `0x63bda810`). REA
matched that ID to the `SET_MOVIE_FORMAT` event producer, but did not resolve runtime dispatch. The
selected-entry decompilation shows a one-byte state comparison/update and a 9-byte copy; it does not
show geometry. The next trace should connect the registry owner to the producer payload, then follow
any mode-selection call into ExlHelper, sensor readout, and the MPR canvas. REA verified the producer
in an ephemeral import of the image with SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`: `SET_MOVIE_FORMAT` calls
`FUN_6396a2dc(4, 0x2044, packed format fields, request word)` when its compared format fields change.
The helper constructs a message record and uses queue/allocation helpers. Evidence is in
[`open_gate_rea_final_checkpoint_2026-12-06.json`](../research/handoffs/open_gate_rea_final_checkpoint_2026-12-06.json).

### REA follow-up — 2026-12-06

The original ARM import used Ghidra language `ARM:LE:32:v7` with `TMode=0` at `0x636fcfbc`; it had no
listing there, so it could not test that saved candidate. A diagnostic Thumb-only import of the same bytes
decoded the nearby code. This is useful local evidence, but it applies a Cortex-M Thumb profile to an
ARM/Thumb camera image and does not provide valid whole-image references across both instruction modes.
The saved Ghidra projects were not opened or changed.

That local decode changes how to read the two old `0x2044` hits:

- `0x636fcfbc` is an `INT SYS HS` mode-control routine (its strings mention `PreVfc`, `vfc_main`, and
  “Change Mode”). It reads a mode table; on a matching flagged entry it calls a setter with key `0x2044`
  and the table value. On mode transitions the routine also updates state and posts an internal `0xc2`
  message. The call at `0x636fd17e`
  reaches thunk `0x63d6cf7e`, which branches through `0x63d6c986` to a setter at `0x63a19a64`.
- The setter subtracts `0x0cc00000` from its first argument and writes the second argument through the
  resulting pointer and a shared pointer. For key `0x2044`, the computed address is `0xf3402044`, outside
  the loaded image. Its runtime meaning is unknown.
- `0x636fd238` is a separate initializer, not part of `0x636fcfbc`. It sets keys `0x204c` and
  `0x2050` to 1 and key `0x2044` to 0 through the same setter. This supports treating `0x2044` as a
  state key in this subsystem. It does not show that this setter consumes the `SET_MOVIE_FORMAT` event,
  which uses the different queue helper `0x6396a2dc`.

The internal HS mode path is a new mode-state lead, but no call or data flow connects it to a 3:2 sensor
readout, front-end geometry, ExlHelper, or `libmpr.so::EncOpen`. The `0x2044` table's dispatcher and
connection to the movie-format producer remain unidentified, and no usable native 3:2 A7 III mode has
been established.

The REA tool surface used here cannot set a per-range Thumb context in a raw ARM import; its Thumb-only
Cortex-M profile is diagnostic, not a whole-image substitute. The [REA handoff](../research/handoffs/open_gate_rea_inventory_2026-12-06.md)
records this boundary and the next mixed-mode trace. The final REA checkpoint contains 80 Evidence records;
the saved `.gpr` copies remain untouched.

### REA follow-up — command-table checker and format-state latch (2026-12-06)

REA's byte search found the stored setter pointer at `0x64739ca4`. The surrounding row at
`0x64739ca0` matches the command-table layout: command `0x4000`, setter `0x63be4c70`
(`SET_MOVIE_FORMAT`), and companion checker `0x63be6120`. REA decoded the checker
after opening the same firmware with `0x63be6120` as a Thumb entry. When its second argument is 1,
it compares the request's `size`, `fr`, `asp`, and `sizeh` bytes at offsets `+8`, `+9`, `+0xa`,
and `+0xd` with stored state. On a change it calls `0x639254e0(0x4000)` and then
`0x639250b4`.

`0x639254e0` writes the two bytes of `0x4000` to `0x64685c0d` and `0x64685c0e`. The resolved
references in this seeded profile lead back to that writer and to two data-pointer fields at
`0x64705c4c` and `0x64705c50`; they do not identify a code reader. `0x639250b4` copies two
8-byte state records selected by channel/profile checks. Its local body contains no sensor-geometry
or MPR call.

A focused REA profile then traced the table updated by `0x639250b4`. It selects one 8-byte record for
each of channels 0 and 1 and calls `0x63968cec`, which copies the bytes into
`0x64688cbd + channel*8` when the byte at `0x64688cfd` is zero. `0x637be404` reads those same
per-channel entries, collects enabled records, computes a checksum through `0x63cee6d6`, and passes
the data to serializer helper `0x637c57c4`. Its caller `0x637bd794` references the log strings
`N6Camera6Imager18ZitZphDefectBufferE` and `BinLog0/1` markers. Those strings place this path in an
imager/defect-buffer context, but do not name the 8-byte record fields. This is a shared-data bridge
from the format checker's refresh into an imager-related serializer; it does not establish changed
sensor dimensions, readout mode, front-end geometry, or MPR canvas. The current xref profile still
has no code reader for latch bytes `0x64685c0d/e`.

The setter's `size`/`sizeh` check uses a 7-by-8 lookup table. Nonzero cells are:

```text
size 0: 2 1 2 . . . . .
size 1: 3 . . 3 . . . .
size 2: 4 . . . 4 . . .
size 3: 5 . . . . 5 . .
size 4: 6 . . . . . 6 .
size 5: 7 . . . . . . 7
size 6: 5 . . . . 5 . .
```

This bounds the accepted `sizeh` selectors and normalizes the zero/default column; it does not map
those codes or `asp` to physical width/height. The command-table ID `0x4000` and queued message ID
`0x2044` are distinct. No reference connects this checker to the `0x2044` queue consumer, sensor
readout, front-end geometry, or `libmpr.so::EncOpen`. Thus the new trace improves the format-control
route but still does not establish a native 3:2 recording mode.

Evidence is in the [159-record seeded queue trace bundle](../research/handoffs/open_gate_rea_queue_trace_2026-12-06.json):
command row `ev_910ec9304a95afcbb59e6a7eb98bae045dba9e645e50664e6de6a5c294c86a3a`, checker
`ev_59c9e4318df16250eb5fe183f81bb0a0206fdef74dbb8d9e1916c880005768c4`, latch references
`ev_9d108f01b1c89a6371ef06c9c5dd6a207b5004d2f1072acf942db85f03ae0287`, and size/sizeh table
`ev_b7132afb65f87d6f6acee86934a2a2b280885869a27fa2f02fdd891a46acc378`.

The [289-record latch-follow-up bundle](../research/handoffs/open_gate_rea_latch_trace_2026-12-06.json)
adds the shared-table path: checker update `ev_0198d78b0f9b4b8fdb433d788e3c5c05c44fd1633629547b74e6236b2f5d05b8`,
copy helper `ev_e209c058fc9bf72bc4ee3086aea6acb3e55b7c505b26a0f755b12ba909414234`, consumer
`ev_2a8e27f63ecb89df4eb3cf7676bf47bceeb9c6f9b7573f76c9299d67ac168aa6`, and consumer context
`ev_597c284d81e0f2f46d4e29fdcaa9871f6b65d71ad295f94a8b4f7f054eb45aaf`. Xrefs to the shared buffer
and its pointer slot are `ev_2631f9b687f9f63b459ef1f8791b9e4f49ddbe6fc3e3a11b98d74e2a38713757` and
`ev_3ce9013bc3450f7d469229c1928d79200307f32839ee74c3979ed1b558720b19`.

### REA follow-up — candidate `0x2044` handler table (2026-12-06)

REA searched the complete initialized 18,449,784-byte image for little-endian `0x2044`; it found
two occurrences, at `0x637e2398` and `0x64739968`. The initial 128-byte window at `0x64739940` was an interior slice of the larger registry. It
contains 32-bit values alternating between IDs and odd code pointers. For example,
`0x2043 -> 0x63bda7c5`, `0x2044 -> 0x63bda811`, `0x2045 -> 0x63bda84d`, and
`0x2046 -> 0x63bda899`. The odd low bits are consistent with Thumb function pointers, and the
surrounding ID/pointer pairs make an event-dispatch table a plausible interpretation; its owner is
not identified. Evidence: complete search `ev_7cfc75d6fbc1027674d91a900a3f6eec6b5cb57fdd336348f50f06c5dc9c84af`,
table bytes `ev_f22a72f8ff9016ccc2c6df10d3f08774aaa2b19e311452ac08c5bfdc3f843dca`, and focused row
bytes `ev_00e3a79387e3d577efee8c8874452c3fff254e4eddc4a63bcf801e1cc18652dd`.

A separate REA profile used `0x63bda810` as its Thumb entry and decompiled that candidate. When its
third argument is zero and an input byte at `param1 + 0x30 + 0x40` differs from the byte computed at
`0x646944ef`, it updates that byte, copies 9 bytes from the block at `0x646944e7` to `param2`, and
returns 9. Its only resolved callee, `0x63ad2a58`, is a byte-copy routine; the function has no
geometry or MPR call. The loaded 32-byte state window beginning at `0x646944e0` is zero-filled in
the firmware image, which does not establish its runtime value.

Ghidra resolved no direct caller for `0x63bda810` and no xref to the candidate table in this
selected-entry profile. Neighboring table pointers were not defined as functions in that profile.
The table-to-handler mapping is therefore directly observed as data, while its role and connection
to the queued `SET_MOVIE_FORMAT` message remain inferred. No path from it to ExlHelper, sensor
readout, front-end geometry, or `libmpr.so::EncOpen` is established. Evidence is in the
[330-record REA handler trace bundle](../research/handoffs/open_gate_rea_2044_handler_trace_2026-12-06.json):
handler dossier `ev_86f95a35923de19a52bc92067a4b8105c51ae78538a9727a5c0222e3cd2fcfe8`, pseudocode
view `ev_8c2aecd6cf05ba2f19821cb07bda7b89ab7cccd2ed8d1cdf3c3f9acc07e9b19d`, copy-routine dossier
`ev_49ca97b9cd0af6763429fc5c1aed056a5e25719d25df5feac470688ade253af8`, no-caller observation
`ev_36da2bbb9969f92d9d96b9f8b54a7f0b76859c2ed545f8470387582172e4f8f2`, and table xrefs
`ev_9197085ed5b5656d5a6e6f55bb68981ab2974fb678b2f30ddfd549fd8d970aea`.

### REA follow-up — expanded `0x2044` registry trace (2026-12-06)

A focused 1,192-byte read beginning at `0x647397f8` contains 149 consecutive 8-byte ID/pointer
entries, with IDs in ascending order from `0x2000` to `0x20b2` and 17 skipped IDs. All 149 pointers
have the Thumb bit set. The `0x2044` row is at `0x64739968` and points to `0x63bda811` (entry
`0x63bda810`); neighboring rows include `0x2043 -> 0x63bda7c5`, `0x2045 -> 0x63bda84d`, and
`0x2046 -> 0x63bda899`. Address `0x64739940` is an interior row (`0x203f`), not the registry start.

This gives a strong static ID match: `SET_MOVIE_FORMAT` posts event `0x2044`, and the registry
contains a corresponding handler pointer. A complete initialized-memory scan found the literal
handler pointer only at `0x6473996c`; scans found no literal pointer to registry start `0x647397f8`
or row address `0x64739968`. The selected-entry Ghidra profile also has no resolved xref to the
registry and no direct caller for `0x63bda810`. These observations support an event-handler registry
interpretation, but do not establish the runtime dispatcher or prove that this handler receives the
movie-format payload. The decompiled handler only compares and updates a byte and copies 9 bytes; it
contains no geometry or MPR operation. The other `0x2044` hit at `0x637e2398` has no containing
function or resolved xref in this selected-entry profile, so its role remains unknown.

The best next REA view is the existing combined Ghidra project opened read-only, so its prior
mixed-mode analysis can be checked for the table owner and dispatcher. REA requires startup settings
`REA_GHIDRA_PROJECT_PATH=/home/brennan/a7iii/ghidra_work/a7iii_opengate.gpr` and
`REA_GHIDRA_PROGRAM_NAME="av-cam with 0x635c6000 base"`, followed by an MCP restart. The current
session remains the raw selected-entry diagnostic profile.

Evidence is in the [347-record REA registry trace bundle](../research/handoffs/open_gate_rea_registry_trace_2026-12-06.json):
the full table read is `ev_c4b65e5ed63f26028435c049b7effd2ee1a1172986e749e313f009fab43bb2ac`,
the expanded surrounding bytes are `ev_087fec99d2bf416d77ceea3f1a998b58206b4c2be9c0b209b641bb11bd0e7e2e`,
the absent literal reference to the table start is `ev_fe9d31023efc042493ffc62636f2718265cd96c9b89ef3721abf2644d5e39171`,
the handler-pointer scan is `ev_a49b9c8c32d5bc2b0aca4eba2d9f25737c9746ea77bdb303423267d352c501ee`,
and the row-address scan is `ev_cf82de21fb8d3de59f4d013ab1a6eee71714f0db82b27f200979a60147963127`.

---

## Wave 33 — the `0x2044` route is the report path, not a control path (2026-12-06, later pass)

Driver: `research/deep_analysis/scripts/wave33.py` (`selftest`, 11 gates, `PASS`). Full record in
[`research/deep_analysis/FINDINGS.md`](../research/deep_analysis/FINDINGS.md) §Wave 33.

**What the earlier REA pass could not see, and why.** It imported `av-cam.bin` with a Cortex-M
(`armv7-m`) profile to force Thumb decoding — a wrong cross-reference model for this mixed ARM/Thumb
image, as the REA notes themselves warned — and it looked for a *stored pointer* to the registry
base. This firmware is position independent and materialises no absolute data address anywhere, so
that search returns zero for every table in the image, `av_command_table` included. Both "no xref"
results were method artefacts. `picmap.py` (Wave 9) resolves the channel that is actually used.

**The registry owner.** `0x647397f8` is referenced from `0x63bdf44c`, and its 70-row sibling
`0x647395c8` from `0x63bdf3da`. Both sites are in **`0x63bdf3ac`**, a property-change notification
pump with one caller:

- **init branch** — 70 rows (bound `cmp.w r4,#0x230`), every handler forced, payloads concatenated
  into one `{type=6, id=0x204e}` packet of `0x59a` bytes, with the assertion log
  `NotifyInitSizeError current[%d] expected[%d]`;
- **steady branch** — 149 rows (bound `cmp.w r4,#0x4a8`), driven by a per-ID dirty byte at
  `0x646924aa + id` (set by `0x63bdf320`, read by `0x63bdf398`, cleared by `0x63bdf384`), emitting
  one `{type=6, id, payload}` packet per changed property.

**The `0x2044` row.** `0x63bda810` reads `live = byte[*(ctx+0x30)+0x40]`, compares it with the cached
byte at `0x646944ef`, returns `0` when unchanged, and otherwise updates the cache, copies 9 bytes
from `0x646944e7` and returns `9`. It reports a value; it cannot change one. `0x6396a2dc`, the
"event post", has **223 callers** and returns early unless a subscriber bit for the category is set.

So `0x2044` is a property-change notification ID. **The route is withdrawn as an open-gate lead.**

**What replaces it.** `SET_MOVIE_FORMAT` (`0x63be4c70`) validates the request against four legality
tables, writes the fields to `0x645ff774+0x20..+0x3c`, and then — instead of calling into imaging —
posts a deferred-completion record `{flag, u16, u32, fnptr}` into `0x645ff614`, logging
`receive[%d,%d] before comp[%d,%d] (QUEUEING)`. The stored callback `0x63be40d8` is only a
completion predicate (`SET_MOVIE_FORMAT_COMP[0x%x]`). `0x645ff614` has exactly two touchers: that
poster and the **drainer `0x63be5770`**, which is the next thing to trace.

A bounded negative supports this: across the whole `0x645ff774` struct (739 offsets touched), the
format field group `+0x20..+0x3c` sees 41 accesses in exactly five functions, all inside the
AV-command module. No other module reads size, fr, asp or sizeh. That negative covers four of the
five known addressing channels; the fifth is excluded separately, because none of these objects ever
appears as a stored word in the image (positive control: the GOT does, once).

**Also newly mapped, and worth its own trace:** a forced-format override at
`0x63be4e02`..`0x63be4e2c` overwrites the accepted state with `size=4, fr=2, asp=0, sizeh=6` when
`byte[obj+0x10]` is set — the only site that rewrites the format after validation.

---

## Wave 34 — the apply side: the VD_Pre bridge, and what still blocks the aspect question

Driver: `research/deep_analysis/scripts/wave34.py` (`selftest`, 19 gates, `PASS`). Full record
in [`research/deep_analysis/FINDINGS.md`](../research/deep_analysis/FINDINGS.md) §Wave 34.

Wave 33 withdrew the `0x2044` notification route and left one live question: the command module
writes the movie format and nothing else reads those fields, so how does the format reach the
front end? The answer is that **nothing reads the fields in place — the record is copied.**

**The bridge is `0x639526ac`**, the SyncTask vertical-drive pre-handler (`SyncTask.cpp`, log
`VD_Pre S`). Once per vertical drive it memcpys the whole `0x9dc`-byte format record out of
`0x645ff774` into `0x640e0998`, moves any pending completion record from `0x645ff614` to
`0x64600154` in the same critical section, builds a `0x5c`-byte query record, builds a pointer
descriptor at `0x64356310`, and calls eight subsystem appliers. The record is copied again to
`0x640e50b8` (previous frame) and, separately, into the CaptureManager object at
`0x6432f3cc + 0x40` — reached only through GOT+`0x3d84`. Wave 33's "no cross-module reader"
negative was correct and was about the wrong object.

**The aspect field still has no demonstrated consumer, and that is not yet a verdict.** `asp` is
read three times in the command module (change-compare and checker) and once in VD_Pre, where it
is marshalled into the query record — whose two consumers (`0x63d4300c`, `0x6394cc48`) read
`size`, `fr` and two other fields but not `asp`. Downstream of that, every subsystem reaches the
record as **`desc[slot] + offset`**, a double indirection that none of `picmap`, `picxref`,
`litmap`, `gotxref` or `recscan` resolves. That is a sixth addressing channel, after Wave 23's
GOT-indirect fifth, and it hides `size`, `fr`, `asp` and `sizeh` equally — so a zero result for
`asp` here carries no more weight than a zero result for `fr`, which certainly has consumers.

The question is now crisp: **does any consumer of `0x64356310` or `0x6435606c` load slot 0 and
then read `+0x2c`?** Answering it needs a forward descriptor-slot tracker, which the repo does
not yet have; `ptrslice.py` only walks backward.

**A separation result that bears on Path A.** A forward call-graph walk from VD_Pre reaches 2,341
functions within depth 6 and does **not** reach the VTOTAL generator `0x63b74f28`, whose only
caller remains `0x63b652d0` — the function `test18` patched. The movie-format apply path and the
receiver-timing path are distinct subsystems, so a lever found in one does not imply a lever in
the other.

The completion machinery (`0x63be4c10` poster, `0x645ff614`, `0x64600154`, and the `_COMP`
predicates `0x63be40d8` / `0x63be4074`) is command acknowledgement only; it applies nothing.

---

## Wave 35 — the aspect field has no consumer

Driver: `research/deep_analysis/scripts/wave35.py` (`selftest`, 16 gates, `PASS`). Full record in
[`research/deep_analysis/FINDINGS.md`](../research/deep_analysis/FINDINGS.md) §Wave 35.

Wave 34 left the aspect question open because no tool resolved the `desc[slot] + offset` channel.
This wave builds that tool — a forward descriptor-slot tracker — and answers it.

The descriptor layout recovers to **46 slots, 30 of them `state_base + K`**, with
`desc+0x00 = state_base + 0`, the movie-format record. Each of VD_Pre's eight appliers `memcpy`s
`0xbc` bytes (47 slots) of the descriptor into its own cache (`0x645f38a8`, `0x6420e0ec`,
`0x645ff048`, `0x643b1658`, `0x64360508`, `0x64607ab0`, `0x6460188c`, `0x64346dcc`), so the
consumer set is those eight plus every function that forms one of the caches — **29 frames**.

Across those 29 frames the tracker resolves 27 field accesses at 13 distinct state offsets, and
**zero** at `+0x20` (size), `+0x24` (fr), `+0x2c` (asp), `+0x30` (sizeh), `+0x34`, `+0x38` or
`+0x3c`. The positive control is built in: `+0x4` and `+0x544` are inside the format record and
are read through slot 0 six times, so slot 0 is genuinely dereferenced and the zero counts are a
property of the code, not a dead channel.

**Every read of `asp` in the image** is now accounted for: three in the command module
(`0x63be4ca6`, `0x63be4b3e`, `0x63be615e` — change-compare and checker), and one in VD_Pre
(`0x63952f50`) that marshals it into a `0x5c` query record whose two consumers ignore it.
Nothing acts on its value. `sizeh`, `proxy`, `proxyfr` and `raw` are in the same position;
`size` and `fr` are the only format fields with a real consumer.

**So the aspect route is closed.** It is accepted, stored, compared, published in notification
`0x2044`, snapshotted and marshalled — and never acted on. Of the four candidates this document
ranked, the `0x2044` event route and the aspect route are both now withdrawn on evidence, Path A
is blocked on camera, and Path B remains untested.

---

## Wave 37 — Path B is a reporting path, not a control path

Driver: `research/deep_analysis/scripts/wave37.py` (`selftest`, 37 gates, `PASS`). Full record in
[`research/deep_analysis/FINDINGS.md`](../research/deep_analysis/FINDINGS.md) §Wave 37.

Path B was built from the camlog signature of the freeze — `imgSGC/ZpdPreSGC: Last frame is not
started.` and `misfire?:Resource61`. Decoding the code that emits those lines shows it is the
same mistake Wave 33 found for `0x2044`: **the code that prints the symptom was taken for the
code that decides.**

| Path B target | What it actually is |
|---|---|
| `0x637a8928` | returns bit 0 of a plain word at `obj + 0xa1410`; `0x637a8938` sets it with `bfi`. Software bookkeeping, not a status register. |
| `0x637a8948` | locks, reads the flag, logs if set, unlocks — then `movs r1,#1; b.w 0x637a8938`. The flag-set is a tail call **after** the branch join, so it runs either way. The branch skips only a string load and the logger. |
| `0x637a3688` (misfire) | logs one line, then calls `0x637a2b50` (`HVcnt`/`Fcnt`) and `0x637a2d5c` (`Satus`/`Start`) — the camlog lines themselves. Both dumpers make **zero** stores outside their stack frames; the only non-accessor function either calls is the logger. |
| `0x637a1e26` | a 29-entry `{mask, listener}` publish loop calling vtable slot `0xc`, the same shape as Wave 33's `0x6396a2dc`. The `tst` picks a recipient. |

The string `"Last frame is not started."` occurs for ten stages (`LnkSGC`, `LnkSGC sub`, `RcvSGC`,
`imgSGC`, `nrSGC`, `OfSGC`, `TrsSGC`, `DrvSGC`, `OutSGC`, `ZpdPreSGC`). Across all ten reporters
there is **exactly one** write outside a stack frame, and nine of the ten have no branch gating
anything but diagnostics.

**And there is nothing to relax.** The entire 64 KiB SGC region `0x637a0000`..`0x637b0000` holds
only three distinct immediates in `0x100`..`0x10000`; the only line-count-scale comparison is
`cmp.w r3,#0x8000`, a range bound. None of 3734, 3826, 3300, 3376, 3468 or 455 appears in it. The
positive control is in the tool: the same scanner, run over the notification region, finds Wave
33's two pinned loop bounds at their exact known addresses.

So Path B is not blocked by test18 — it is empty. **Path A (VTOTAL regeneration at Movie-mode
init) is the only software mechanism this project has identified for the freeze**, and it is
blocked on camera by test18's code restoration. Of the four candidates this document once
ranked, all four are now withdrawn or blocked:

| Candidate | State |
|---|---|
| format aspect → sensor mode | withdrawn, Wave 35 (no consumer reads `asp`) |
| `0x2044` event route | withdrawn, Wave 33 (a notification pump) |
| Path B receiver tolerance | withdrawn, Wave 37 (a reporting path) |
| Path A VTOTAL generator | identified and understood; blocked on camera by test18 |

The honest next question is therefore not "which other predicate can we patch" but **"can any
executable change be made to persist on this camera at all"** — the one wall every remaining
route shares. Until that is answered, the 4-byte sensor-window reposition remains the only
shippable result.

---

## Wave 39 — a camera test for the Wave 38 bias (stage 1 shipped, read-only)

Runner: `linux/vtotal_bias_test.sh`. Verifier: `research/deep_analysis/scripts/wave39.py`
(`selftest`, 23 gates, `PASS`). Full record in
[`research/deep_analysis/FINDINGS.md`](../research/deep_analysis/FINDINGS.md) §Wave 39.

```
bash linux/vtotal_bias_test.sh                 # what it does, and does not do
bash linux/vtotal_bias_test.sh --dry-run       # sends nothing; shows the packets
sudo bash linux/vtotal_bias_test.sh --go --firmware-shown 4.04     # read-only
bash linux/vtotal_bias_test.sh --decode <result.txt>               # read the numbers
```

**Stage 1 writes nothing to the camera.** It adds one read-only `DUMP` range,
`vt_bias_obj` at `0x643450f8`, and reports the live halfwords at `+0xb0`/`+0xb2`/`+0xb4`/`+0xb6`
alongside `rt_t18`/`rt_t40` (the receiver VTOTAL, 3734 stock), which the dump already carried.

The experiment is two-staged for a specific reason: `0x63b74e18` **replaces** VTOTAL's first
addend rather than adding to it, and that addend's normal value is a stack slot no RAM dump can
see. So the effect of a write is not predictable from the firmware image, and writing blind could
set VTOTAL to anything. Stage 2 — set `h[+0xb0] = N`, re-dump, and read
`VTOTAL_after - VTOTAL_before = N - h[sp+0x114]_normal` — is specified in FINDINGS and gets built
once stage 1 returns numbers.

Build provenance: `libJit_m3og_dump.so` rebuilt with the kit's pinned `ziglang` 0.13.0 and its
exact flags; new SHA-256 `8bcb061b…`, 37456 bytes, inside the single-packet limit, `m3og.py`
updated. The control is that rebuilding the **unmodified** source reproduces the committed library
bit for bit. `m3og.py --selftest` reports `0 failed`.

One caveat that came out of that control and matters for citing past results: of the 29 committed
kit libraries only 8 reproduce from the committed source (`dump`, `putback`, `test19`..`test24`).
**`libJit_m3og_test18.so` is not reproducible from this repo at this zig version.** It does not
change what the test18 run measured, but the binary cannot be rebuilt from what is committed here.
