# Stage G — downstream height clamp

**PIPELINE (binding; HANDOFF.md §7a): Claude does the thinking, Codex does the doing.**
Disassembly, decompilation, helper code, builds, and hash pinning are Codex work.
Experiment design, evidence judgement, and verification stay with Claude. This is
Codex's static evidence handoff; Claude owns the final evidence review.

## Scope and method

- **[Proven-from-firmware]** The read-only image was `av-cam.bin`, mapped at
  `0x635c6000`, SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  Analysis used Ghidra raw-binary views plus the repository's anchored CFG,
  `picxref`, and `gotxref` scripts; no firmware bytes were written.
- **[Inferred]** No camera, service mode, USB, sudo, or `--go` step was used;
  nothing was flashed and no commit was made.
- **[Proven-from-firmware]** The required table facts are taken as given here:
  `avc_row4` is at `0x63e341e4` with its u16 height at `+6`; `create_ch` begins
  at `0x63e389d8`, has `0x28`-byte rows, and row 4 is at `0x63e38a78` with its
  u16 height at `+0x1a`. Both heights are 2160.
- **[Inferred]** Static reachability establishes instructions and dataflow
  visible in the image; this work cannot show which branches execute on a
  camera or whether any proposed patch produces a taller encoded file.

## Positive control first: the 4K24 open path

- **[Proven-from-firmware]** The anchored CFG for
  `action_open_command` (`0x639f45c4`, size `0x32a`) directly calls the AVC row
  matcher `FUN_639f1e78` at `0x639f4622`, and calls the channel-record builder
  `FUN_639f44ec` at `0x639f4744` and `0x639f47ac`. These are direct-call
  controls for the two table consumers and the output-record writer.
- **[Proven-from-firmware]** `picxref.py base 0x63e34054 --cap 0x10000` found
  five base-forming PIC instances and ten table accesses. The anchored CFG for
  `FUN_639f1e78` (size `0x938`) shows the row step is `0x64` and the height
  load is `ldrh r1,[r5,#-0x12]` at `0x639f1ec0`. At that point the effective
  address is row `+6`; the next instructions load `open_param` height from
  `+0x6ee` (`0x639f1ec4`) and compare it (`0x639f1ec8`). **This is a row-match
  key, not a store of the table height into the output record.**
- **[Proven-from-firmware]** For `create_ch`,
  `picxref.py base 0x63e389d8 --cap 0x10000` found six base-forming PIC
  instances and thirteen accesses in `action_open_command`. Its three
  anchored u16 height reads are `0x639f46b8` (`[r6,#0x1a]`), `0x639f479c`
  (`[r3,#0x1a]`), and `0x639f47fc` (`[r7,#0x1a]`). Each is compared with
  `open_param+0x0a` at `0x639f46bc`, `0x639f47a0`, and `0x639f4800` respectively.
  The row-4 address is `0x63e389d8 + 4*0x28 = 0x63e38a78`; its `+0x1a` word
  therefore participates in selecting the matching row.
- **[Proven-from-firmware]** The same matcher compares the row's first word
  against `open_param+0x14` (`0x639f4690`–`0x639f4694`) and row `+8` against
  `open_param+0x20` (`0x639f4698`–`0x639f469c`). Row 4 contains 4 and 5 in
  those positions, so a match supplies the helper's two selector values.
- **[Proven-from-firmware]** `FUN_639f44ec` has a table-copy arm when
  `open_param+0x14` is 5–7 (`0x639f4526`–`0x639f452c`); row 4's value 4 skips
  that arm. Its next branch writes 1920x1080 when `open_param+0x20` is 6–9
  (`0x639f4550`–`0x639f4556`); row 4's value 5 skips that arm too. The
  resulting 4K arm supplies the channel-record height from code:
  `mov.w r3,#0x870` at `0x639f456a`, then `strh r3,[r4,#2]` at `0x639f456e`.
  `0x870` is 2160. The separate 1080 arm uses `mov.w r3,#0x438` at
  `0x639f455e` and reaches the same halfword store.
- **[Inferred]** This proves the static branch conditions for a matched row 4;
  it does not prove runtime execution of that branch on the camera. The helper
  also has a table-copy arm for other selector values, so this result does not
  generalize to every stream type.

## Are the two ROM heights shadowed in RAM?

- **[Proven-from-firmware]** No RAM shadow of either named row was found.
  `picxref` reports reads from the two directly formed ROM bases; the anchored
  consumer accesses shown above are reads, not stores. The `gotxref.py
  resolves` and `gotxref.py slot` passes each returned zero pointer words and
  zero GOT loads for `0x63e34054` and `0x63e389d8`.
- **[Proven-from-firmware]** The bases are formed by PC-relative literal plus
  `ADD ...,PC` sequences, rather than loaded through a writable RAM pointer.
  The separate full word-aligned pointer scan also found no references to the
  two row bases and the row addresses
  listed in the task brief.
- **[Inferred]** A `/dev/mem` write to a RAM copy cannot change these two reads
  because no copy or RAM base pointer was found in the bounded consumer trace.
  Redirecting either table requires changing code/data used to form the base,
  or intercepting execution at a code site; this scan did not find a RAM
  pointer slot that can be retargeted.
- **[Proven-from-firmware]** There are separate runtime BSS height candidates
  already covered by the project's downstream dump ranges. `enc_state_yc`
  begins at `0x64134f20` (128 bytes); its three u16 height fields are
  `0x64134f3a`, `0x64134f42`, and `0x64134f4a`. `yc_mode_table` begins at
  `0x6433a2ec` (size `0x35c`); its two u16 height fields are `0x6433a37a`
  and `0x6433a384`. The image bytes at both BSS objects are zero; the existing
  dump census recorded 3840x2160 pairs there.
- **[Proven-from-firmware]** `FUN_63911bd4` obtains the `enc_state_yc`
  dimensions through a `0x2c` service request and copies response words into
  the state object. The service handler behind the indirect call is unresolved.
  Runtime consumers copy selected `yc_mode_table` records into movie state,
  but the table initializer is unresolved. The current traces do not link
  either BSS family to `avc_row4` or `create_ch`.
- **[Inferred]** These BSS addresses are writable RAM candidates and are in
  already-dumped ranges, but their presence is **not evidence that they are
  shadows of the two named ROM rows** or that rewriting them moves the output
  clamp. The link from these fields to the 4K24 output-height assignment is
  unresolved.
- **[Inferred]** Wave 63's camera result is consistent with that separation:
  the changed `rt_t14` e19 height/V reached `sgc1_param` at `+0x80/+0x3c`,
  while the recorded field of view stayed unchanged. This is camera evidence
  recorded in `FINDINGS.md` Wave 63, not static proof of the remaining encoder
  path.

## Known 2160/1080 height sites

**[Inferred]** The count below is by individual field or instruction, so table
records, runtime candidates, and a code immediate are not conflated.

| Site | What the code/value does | RAM status and path |
|---|---|---|
| `avc_row4` height `0x63e341ea` | **[Proven-from-firmware]** `FUN_639f1e78` reads it at `0x639f1ec0` as a u16 and compares it with `open_param+0x6ee`; it selects a matching AVC configuration row. | **[Proven-from-firmware]** Independent baked ROM row; no RAM shadow found in the bounded trace. |
| `create_ch` row-4 height `0x63e38a92` | **[Proven-from-firmware]** `action_open_command` reads row `+0x1a` at three search sites and compares it with `open_param+0x0a`. For this 4K24 path, the written channel height is the code immediate below, not a copy of this match value. | **[Proven-from-firmware]** Independent baked ROM row; no RAM shadow found in the bounded trace. |
| 4K channel-record assignment `0x639f456a` | **[Proven-from-firmware]** `mov.w r3,#0x870` supplies 2160 to the halfword store at `0x639f456e`. | **[Proven-from-firmware]** Immediate is in firmware code, not a RAM data slot. |
| HD channel-record assignment `0x639f455e` | **[Proven-from-firmware]** `mov.w r3,#0x438` supplies 1080 to the same halfword store. | **[Proven-from-firmware]** Immediate is in firmware code, not a RAM data slot. |
| `enc_state_yc` heights at `0x64134f3a`, `0x64134f42`, `0x64134f4a` | **[Proven-from-firmware]** Three runtime u16 height fields; their current source is an unresolved service response. | **[Inferred]** RAM and already dumped, but whether each asserts the 4K24 output height is unresolved. |
| `yc_mode_table` heights at `0x6433a37a`, `0x6433a384` | **[Proven-from-firmware]** Two runtime u16 fields copied as part of selected records into movie state; initializer/source is unresolved. | **[Inferred]** RAM and already dumped, but whether either asserts the 4K24 output height is unresolved. |

- **[Proven-from-firmware]** This catalog contains two ROM table height words
  used in row matching, one proven 4K code-height assignment, one separate
  1080 code-height assignment, and five runtime BSS height words whose
  4K24-clamp role is unresolved.
- **[Inferred]** The evidence does not justify calling the two table match
  words the only output-height assertions: the BSS consumers and initializer
  are not fully traced. The direct 4K record write is proven, but completeness
  of every downstream encoder/recording assertion is not.

## Minimal known lever and limits

- **[Proven-from-firmware]** The minimal known patch point for the proven
  4K channel-record height is the Thumb instruction at VA `0x639f456a`
  (PA `0x39f456a`): `mov.w r3,#0x870`. Its result is stored at
  `0x639f456e`. The 1080 counterpart is `0x639f455e`. The row-match reads are
  at `0x639f1ec0` and `0x639f46b8`/`0x639f479c`/`0x639f47fc`.
- **[Inferred]** There is no table pointer/GOT slot that a RAM helper can
  retarget in the evidence searched. Changing the proven immediate requires a
  code patch or an execution hook installed at a code site. Changing a ROM
  table match value requires a ROM edit or changing the matching code. The
  immediate patch alone is not shown sufficient to produce a taller file,
  because the unresolved BSS candidates and later consumers remain.
- **[Inferred]** Negative-search boundary: `picxref` used its object-offset
  model with `--cap 0x10000`; it found 5 instances/10 accesses for
  `0x63e34054` and 6 instances/13 accesses for `0x63e389d8`. The anchored CFG
  spans came from the `functions.json` anchors `0x639f1e78`, `0x639f45c4`, and
  `0x639f44ec`; `vdispatch._span_disassembly` used its `0x10000` per-function
  cap. `gotxref` found zero aligned words and zero GOT loads for either base.
  These channels do not resolve computed branches, data-driven dispatch,
  runtime-registered callbacks, or unanchored code, and do not prove that no
  other consumer exists.

## Gate results

**[Inferred]** The rows below report command outcomes; the two failing data
gates were left unchanged.

| Gate | Result |
|---|---|
| `wave40.py selftest` | **[Inferred] PASS**, 47/47; rerun with `FW` set after an initial environment-only `set FW to av-cam.bin`. |
| `wave45.py selftest` | **[Inferred] PASS**, 34/34; rerun with `FW` set after an initial environment-only prompt. |
| `wave47.py selftest` | **[Inferred] PASS**, 16/16. |
| `wave48.py selftest` | **[Inferred] PASS**, 34/34 with `FW` set; the first run skipped its static gates because `FW` was unset. |
| `wave49.py selftest` | **[Inferred] FAIL/aborted**: the newest session `M3K2_20261208T225544Z_dump` has `rt_t18` but no `rt_t40` dump; the test passes `None` to `cells()` and raises `TypeError`. No assertion was changed. |
| `wave50.py selftest` | **[Inferred] FAIL**, 31 passed/1 failed: `M3K2_20261208T225544Z_dump` adds a third unlatched case, e25 `(455,3300)` while `sgc1_param` is `(455,3911)`, beyond the gate's two hard-coded 3620 classes. No assertion was changed. |
| `wave51.py selftest` | **[Inferred] PASS**, 22/22. |
| `wave52.py selftest` | **[Inferred] PASS**, 29/29. |
| `wave53.py selftest` | **[Inferred] PASS**, 15/15. |
| `wave54.py selftest` | **[Inferred] PASS**, 35/35. |
| `wave55.py selftest` | **[Inferred] PASS**, 21/21. |
| `wave56.py selftest` | **[Inferred] PASS**, 35/35. |
| `wave57.py selftest` | **[Inferred] FAIL**, 16 passed/1 failed: its “every other session is 3300” gate now encounters `M3K2_20261208T211557Z_dump` and `M3K2_20261208T224629Z_dump` at 3620, plus Wave 63 session `M3K2_20261208T225544Z_dump` at 3911. No gate was altered to fit the new sessions. |
| `wave58.py selftest` | **[Inferred] PASS**, 18/18. |
| `wave59.py selftest` | **[Inferred] PASS**, 42/42. |
| `wave60.py selftest` | **[Inferred] PASS**, 34/34 with `FW` set after an initial environment-only prompt. |
| `wave61.py`, `wave62.py`, `wave63.py` | **[Inferred] N/A**: these files are absent; no wave scripts were created. Wave 63's camera result is in `FINDINGS.md`. |
| `linux/rt_table.py --selftest` | **[Inferred] PASS**, 37/37. |
| `linux/diff_dump.py --selftest` | **[Inferred] PASS**; its structural subgate reports 37/37. |
| `linux/extract_result.py --selftest` | **[Inferred] PASS**, 6/6. |
| `m3og.py --selftest` | **[Inferred] PASS**, 0 failed. |
| `hook_harness.py selftest` | **[Inferred] PASS**, 18/18 with `$HOME/.venv-a7iii/bin/python3`; system Python lacks `unicorn`. |
| `trace_rt_t14_selector.py selftest` | **[Proven-from-firmware] PASS**, 66/66, including the four new Stage G gates. |
| `vdispatch.py selftest` | **[Proven-from-firmware] PASS**, 8/8. |
| `gotxref.py selftest` | **[Proven-from-firmware] PASS**, 6/6. |
| `picxref.py selftest` | **[Proven-from-firmware] PASS**, all self-test assertions passed. |

## Verdict on the output-height clamp

UNRESOLVED — **[Inferred]** the named ROM rows have no RAM shadow in the searched consumers, and the proven 4K channel-record height is assigned by ROM code at `0x639f456a` (PA `0x39f456a`); separate RAM BSS height fields at `0x64134f3a`/`0x64134f42`/`0x64134f4a` and `0x6433a37a`/`0x6433a384` remain untraced to the 4K24 clamp. Searches were the anchored CFG spans, `picxref` object-offset model with `0x10000` cap, and `gotxref` aligned-word/GOT-load scans; computed dispatch and runtime callbacks remain outside the negative.
