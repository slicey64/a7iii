# Stage I — IMX410 sensor-reglist trace

**PIPELINE (binding): Claude does the thinking; Codex does the doing.** This
trace records static firmware work by Codex. Experiment design, evidence
judgement, and verification remain with Claude. Carry this boundary into any
follow-up handoff.

## Scope and identity

[Proven-from-firmware] The inspected `av-cam.bin` is SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, loaded at
VA `0x635c6000`. Evidence: the file hash and VA calculation in
`sensor_reglist_trace.py selftest` gates 1–2.

[Proven-from-camera] The Stage I brief reports the live dump's `reglist` at
`0x646f0320` and the four reposition halfwords as `0x9975`, `0x0201`, `0x87aa`,
and `0x0506`. Evidence: `briefs/i_sensor_reglist_fullgate.md`, “Verified facts”.
The camera dump itself is not present in this worktree, so this trace did not
independently compare those live bytes.

[Inferred] No camera, service-mode, USB, sudo, flash, or `--go` operation was
used; the added gate reads the firmware file and all requested suites were
invoked as local selftests. Evidence: the commands and outputs summarized in
“Gate results” below.

## 1. Reglist layout and the reposition cells

[Proven-from-firmware] The helper range at `0x646f0320` is 5,496 bytes, or 229
complete 24-byte rows within the captured range. The applier at `0x637b280c`
walks rows in `0x18`-byte steps. Each row starts with a 32-bit destination
pointer followed by 20 byte-valued mode entries. The applier loads one mode
byte at `row + selected_offset + 4` and stores that byte through the row's
pointer. Evidence: Ghidra pseudocode and Thumb instructions at
`0x637b280c–0x637b2828`; direct reference to the range at `0x637b2828`; and
`sensor_reglist_trace.py` gates 3–6.

[Proven-from-firmware] None of the 229 pointers in the helper's captured range
is zero. The applier stops when it encounters a zero pointer, so the dump
annotation does not establish that its terminator is included or that the
runtime table ends at byte 5,496. Evidence: gate 5 of
`sensor_reglist_trace.py` and the loop condition in the pseudocode at
`0x637b280c`.

[Proven-from-firmware] The `poff[]` and `npatch[]` arrays in
`m3og_design.h:707` are not a register-column map: `m3og.c:169–171` defines
them as offsets/counts into the helper's patch packet. The mode-column
selection instead comes from `drvp_ids_cols` at `0x63e20220` and the applier's
indexed load. Evidence: those source lines, the row-19 word at
`0x63e202b8`, and the instructions at `0x637b2814` and `0x637b2824`.

[Proven-from-firmware] The four supplied offsets land at row bytes `+0x12`
(decimal 18) of rows 177–180. Each halfword therefore spans payload bytes 14
and 15. Their values match the pinned image at those offsets. The applier
copies one selected byte, not the halfword as a unit. Evidence: gates 9–11 of
`sensor_reglist_trace.py`; the byte load/store at `0x637b2824–0x637b2826`.

[Proven-from-camera] The Stage I brief attributes a 4K-frame window
reposition to these four cells. Evidence: `briefs/i_sensor_reglist_fullgate.md`,
“Verified facts”. [Inferred] Firmware establishes which table bytes they are,
but the trace has not recovered the sensor register IDs behind their
destination pointers; therefore it cannot label any one cell as a sensor
start, end, width, or height register. Evidence: the table contains pointers
and values rather than register IDs, and the identified applier only performs
byte copies; no semantic destination mapping was found in the anchored path.
[Inferred] The brief calls this a “4-byte” reposition while listing four
halfword locations, which span eight table bytes. I preserve the four supplied
locations and values without interpreting that phrase as an exact write length.
Evidence: the offsets and halfword values in the brief and the byte positions
computed by `sensor_reglist_trace.py` gates 9–11.

### R15 control

[Proven-from-firmware] The positive control succeeds for table traversal:
`ID_LIST[19]` is 7, the row-19 mode-to-column word is `0x11`, and the applier
uses byte offset `0x11 + 4 = 0x15` from the row start (payload column 17), then
writes that byte through the row pointer. Evidence: `FUN_637b418c` pseudocode,
`ID_LIST` at `0x63e20978`, `drvp_ids_cols[19]` at `0x63e202b8`, the loop at
`0x637b2820–0x637b2828`, and gates 6–8 of `sensor_reglist_trace.py`.

[Inferred] This control shows that the column walker can succeed; it does not
show whether a row is readout size or readout offset. There is no successful
semantic control in this trace that starts from a known IMX410 sensor register
ID and reaches one of these row pointers. Evidence: the table/apply structure
above and the missing register-ID metadata at the pointer destination.

## 2. Taller readout and drive-mode selection

[Proven-from-firmware] The local sensor-mode setter at `0x637b418c` maps the
requested mode ID through `ID_LIST`, stores the resulting row index, and
dispatches through outer vtable slot `+0xf4` to the reglist applier at
`0x637b280c`. Evidence: Ghidra pseudocode at `0x637b418c`, the vtable word at
`0x646bb158`, and the slot target at `0x646bb22c`.

[Proven-from-firmware] For the supplied e19/ID-7 path, row 19 selects payload
column 17. The four reposition halfwords occupy columns 14–15. This is a real
unresolved mismatch: the existing camera result establishes repositioning,
but this static path does not show those cells being selected for e19. Evidence:
the row-19 selector mapping above and the byte positions at `+0x10aa`,
`+0x10c2`, `+0x10da`, and `+0x10f2`.

[Inferred] The active e19 readout's width/height, whether it is below the full
IMX410 gate, and whether a limiting value is among these RAM cells remain
unknown. No exact enlargement value or safe set of cells follows from the
current register-ID evidence. Evidence: the bounded 5,496-byte reglist range
and its applier expose no register names or size/offset labels; the semantic
R15 control above is unavailable.

[Unverified-external] The clone's `anchor_movie_dk_dispatch` at build
`dd8f8d0c`, VA `0x63905c9c`, and `selector_24p_ntsc` at VA `0x63909dac` describe
a frame-rate-to-drive-key selection path. They were not used as local facts.
No code-shape translation for either high-level selector was established in
this trace. The local `FUN_637b418c` is a related mode-ID-to-row setter, not a
verified equivalent of the movie drive-key dispatcher. Evidence: the clone's
`og-sensor-mode-state-map.jsonl` lead and local pseudocode at `0x637b418c`.

[Unverified-external] The clone's `selector_25p_pal` at build `dd8f8d0c`, VA
`0x63909e80`, also remains untranslated. The clone's IMX284 `reglist_apply`
address `0x6379d618` is not reused; the local IMX410 row walker was located
independently at `0x637b280c`. Evidence: the clone map and local code shape.

[Unverified-external] The clone labels 24p keys `0x201f`/`0x2007` and 25p
keys `0x2089`/`0x2005` as its 4K/HD selections. These values and labels remain
leads only. [Proven-from-firmware] The local setter at `0x637b418c` accepts a
mode ID below `0xcb`, then maps that ID through `ID_LIST`; it does not consume
those larger keys directly. [Inferred] The movie-rate-to-local-mode-ID step
and whether that earlier selection is RAM-reachable remain unresolved.
Evidence: clone map labels and local `FUN_637b418c` pseudocode/data.

[Unverified-external] `og-mpr-dim-source-map.jsonl` and
`og-venc-dim-chain-map.jsonl` identify `libmpr.so`, a Linux-side binary, so
their anchors are not in `av-cam.bin`; `og-campig-vstep-map.jsonl` supplied no
records. Evidence: those clone data files. No addresses from them are treated
as A7 III firmware facts.

[Inferred] The local runtime setter is not evidence that a different movie
drive mode can be selected by editing RAM: it receives an already chosen mode
ID and reads the mode-ID and mode-to-column maps from image data. No local
frame-rate dispatch site or RAM-reachable movie selector was established.
Evidence: `FUN_637b418c`, `ID_LIST` at `0x63e20978`, and `drvp_ids_cols` at
`0x63e20220`; the search limitation below bounds this conclusion to that path.

## 3. Front-end geometry

[Proven-from-firmware] The firmware has a separate FE record selector at
`0x637872c4`. Its mode-ID-7, variant-0 branch returns
`DAT_637877c4 + 0x6378745c`, resolving to ROM address `0x63e0e218`. The helper
also labels ROM ranges `fe_rec_0a` at `0x63e0d798` and `fe_rec_19` at
`0x63e12b98`, each 1,344 bytes. Evidence: Ghidra pseudocode/literal at
`0x637872c4` and `m3og_design.h:708–709`; gate 12 of
`sensor_reglist_trace.py` checks the addresses are in the image.

[Proven-from-firmware] The ID-7 candidate at `0x63e0e218` contains the
halfwords consumed by the variant-0 copy: `+0x28=0x07e0`, `+0x2a=0x0470`,
`+0x2c=0`, `+0x2e=0`, `+0x30=0x07dc`, `+0x32=0x0470`, `+0x40=0`, `+0x42=0`,
`+0x44=0x07e0`, and `+0x46=0x0470`. These are raw values; this trace does not
assign them X/Y, start/end, size, or offset names. Evidence: little-endian
halfwords in `av-cam.bin` at `0x63e0e218` and the reads in
`FUN_6377979c`/`FUN_63cc98b2`/`FUN_63cc989c`.

[Proven-from-firmware] In `FUN_6377979c`, the variant-0 path copies a
coordinate-like record beginning at the selected FE source's `+0x28` into a
caller-provided output structure. The copy helpers read halfwords from source
offsets `+0x28`, `+0x2c..+0x32`, and `+0x40..+0x46`. A separate multi-variant
path derives an adjustment from halfwords at `+0x44`, `+0xec`, and `+0x30`
before `FUN_63cc9824` combines two records. Evidence: Ghidra pseudocode at
`0x6377979c`, `0x63cc98b2`, `0x63cc989c`, and `0x63cc9824`.

[Inferred] These FE records are candidate geometry inputs, not a proven set
of vertical crop fields for active 4K24. The ID-7 variant-0 ROM source and
caller-provided output are identifiable, but no caller trace ties this FE
output to the e19 sensor-reglist application or resolves the output object's
address. The `+0x44/+0xec/+0x30` adjustment belongs to the separate
multi-variant path; the ID-7 selector does not offer variants 10 or 25.
Evidence: selector branches at `0x637872c4` and the two paths in
`FUN_6377979c`.

[Inferred] The candidate FE source is ROM data; the output is written to
caller-supplied runtime memory. The evidence does not establish a RAM address
that can be patched with the reglist, nor the exact vertical fields that must
move together. Evidence: the ROM pointer returned by `FUN_637872c4` and the
output-pointer arguments to `FUN_6377979c`.

## 4. Reglist, FE, timing, and emitted height

[Proven-from-firmware] The sensor reglist setter and the timing-row lookup are
separate table operations. The sensor path selects a byte column from
`drvp_ids_cols`; the timing path uses `ID_LIST` to identify row 19 for mode ID
7 and reads the separate `rt_t14` row. No direct copy from reglist values into
`rt_t14` was found in the identified setter. Evidence: `FUN_637b418c`,
`FUN_637b280c`, the row-19 source tables, and the established
`rt_t14`/`sgc1_param` map in `HANDOFF.md`.

[Proven-from-firmware] `FUN_639f44ec` loads immediate `0x870` at `0x639f456a`
and stores it with `strh r3,[r4,#2]` at `0x639f456e`; this is downstream of
sensor register selection. Evidence: Ghidra pseudocode for `0x639f44ec` and
instruction decodes at `0x639f456a`/`0x639f456e`. [Inferred] If a sensor mode
produces taller active lines, the timing height and output-height assertion
must also permit them; this sensor-side route does not by itself prove a taller
encoded frame. Evidence: the separate table paths above and the downstream
height clamp.

## Search bounds and limitations

[Proven-from-firmware] The structural negative is bounded to the 5,496-byte
helper range (229 complete rows) and the local apply path anchored by the
reglist reference at `0x637b2828`, the selected-column load at `0x637b2814`,
and the byte store at `0x637b2826`. The applier's pointers are indirect, so
this bound does not recover every hardware register ID or every possible
consumer. Evidence: Ghidra xrefs and the added selftest.

[Inferred] No whole-image absence claim is made for a `0x0001` equivalent or
for another movie drive-key selector. This run did not complete a full anchored
CFG census over `functions.json`, a `0x10000`-capped object-offset search, or a
GOT-xref census for those questions; the `functions.json` inventory is missing
from this worktree. Evidence: `trace_rt_t14_selector.py selftest` reports
9 gates blocked on that missing file. Thus `0x41/0x40` was not used as a search
pattern whose absence would imply anything.

[Inferred] The Stage I result cannot show a full-gate IMX410 register, cannot
prove that the active 4K24 readout is shorter than the sensor gate, cannot
provide a verified FE patch set, and cannot predict captured-frame geometry.
Evidence: the unresolved register IDs, selector/patch-column mismatch, and
unlinked FE output described above.

## Gate results

[Inferred] The commands below were run with `FW` set to the pinned
`av-cam.bin`; gates were not edited. Red results come from missing ignored
camera-dump fixtures or the generated `functions.json` index in this worktree,
and several older scripts then raised exceptions while using absent data.
Evidence: command exit codes and selftest output from this run.

| Gate | Result |
|---|---|
| `wave40.py selftest` | [Inferred] **FAIL** — 42 passed, 2 failed; baseline dump and stage-1 dump file absent. |
| `wave45.py selftest` | [Inferred] **PASS** — 26 passed, 0 failed. |
| `wave47.py selftest` | [Inferred] **FAIL** — 7 passed, 9 failed; expected boot/resume logs and camera fingerprints are absent. |
| `wave48.py selftest` | [Inferred] **FAIL** — 11 passed, 1 failed; reconfiguration session dump absent. |
| `wave51.py selftest` | [Inferred] **FAIL** — before/after drive observations absent; then raised `TypeError` on missing dump data. |
| `wave52.py selftest` | [Inferred] **FAIL** — stock `rt_t14` dump absent; then raised `TypeError`. |
| `wave53.py selftest` | [Inferred] **FAIL** — all 23 comparison ranges are not present in both reference sessions; then raised `TypeError`. |
| `wave55.py selftest` | [Inferred] **FAIL** — raised `TypeError` while comparing absent session ranges; no final count. |
| `wave49.py selftest` | [Inferred] **FAIL** — 31 passed, 3 failed; no matching stock/written camera sessions (0/0). |
| `wave50.py selftest` | [Inferred] **FAIL** — four session assertions failed; then raised `IndexError` because the session list is empty. |
| `wave54.py selftest` | [Inferred] **FAIL** — `StopIteration`; stock `rt_t14` dump absent. |
| `linux/rt_table.py --selftest` | [Inferred] **FAIL** — exit 2; both reference stock dumps absent. |
| `linux/diff_dump.py --selftest` | [Inferred] **FAIL** — exit 2; both reference stock dumps absent. |
| `linux/extract_result.py --selftest` | [Inferred] **FAIL** — exit 2; reference completed dump absent. |
| `m3og.py --selftest` | [Inferred] **PASS** — exit 0. |
| `wave56.py selftest` | [Inferred] **FAIL** — missing `rt_t14` dump; then raised `TypeError`. |
| `wave57.py selftest` | [Inferred] **FAIL** — 0 sessions; two population assertions failed, then `IndexError`. |
| `wave58.py selftest` | [Inferred] **FAIL** — Wave 58 context dump absent. |
| `wave59.py selftest` | [Inferred] **FAIL** — named LIRO shared-memory dump absent. |
| `wave60.py selftest` | [Inferred] **FAIL** — 0 camera sessions; six session/source assertions failed, then `TypeError`. |
| `trace_rt_t14_selector.py selftest` | [Inferred] **FAIL** — 57 passed, 9 failed; all nine failures require missing `research/deep_analysis/functions.json`. |
| `hook_harness.py selftest` (project venv) | [Inferred] **FAIL** — 0 passed, 1 failed; named selector-context dump absent. |
| `sensor_reglist_trace.py selftest` | [Inferred] **PASS** — 13 passed, 0 failed. |

[Inferred] `wave61.py`–`wave64.py` are not present in this checkout. The
requested `trace_rt_t14_selector.py` run above includes gates 63–66, but its
full selftest is red because the generated `functions.json` is missing.
Evidence: script inventory and the command results above.

## Verdict on the sensor-reglist open-gate lever

UNRESOLVED — the row structure is mapped, but the destination sensor-register
identities and the active FE linkage are not; the e19/column-17 versus
reposition/columns-14–15 mismatch blocks an exact enlargement edit. [Inferred]
