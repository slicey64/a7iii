# Stage H — 4K24 channel height source

**PIPELINE (binding; `HANDOFF.md` §7a): Claude does the thinking, codex does the doing.** Disassembly, decompilation, helper C, builds, and hash pinning are Codex work. Experiment design, evidence judgement, and verification stay with Claude. This report is Codex's static evidence for Claude's review.

## Scope and evidence pin

- **[Proven-from-firmware]** The read-only target is `av-cam.bin`, VA base `0x635c6000`, size `0x1198578`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. The Stage H trace gate checks the pin before checking instructions or records.
- **[Inferred]** This was static analysis only. No camera, service mode, USB, sudo, or `--go` step was used; no firmware was modified or flashed, no wave script or FINDINGS section was added, and no commit was made.
- **[Inferred]** Static code and existing camera dumps cannot establish which final encoder instruction consumes a value after indirect event dispatch. That boundary matters below: the channel-open assignment is traced, but the final low-level encoder read was not located.

## R15 positive control, then the 4K24 branch

- **[Proven-from-firmware]** Positive control: `create_ch` row 4 at `0x63e38a78` contains `(row+0=4, row+8=5, row+0xc=0, row+0x18=3840, row+0x1a=2160)`. In the anchored `action_open_command` span (`0x639f45c4`, size `0x32a`), the matcher compares those row fields against `open_param+0x14`, `+0x20`, `+0x1c`, `+8`, and `+0xa` at `0x639f4690`–`0x639f46bc`. The matched-row call at `0x639f46fe` passes the open-parameter pointer, row index, and stack output-record pointer to `FUN_639f44ec`.
- **[Proven-from-firmware]** In `FUN_639f44ec`, `r6` is copied from argument `r1`; at this call `r1` is `open_param`. Thus for row 4, `r6` points to `open_param`, and its selector values are `+0x14=4`, `+0x1c=0`, and `+0x20=5` by the matched row tuple above.
- **[Proven-from-firmware]** The indexed entry at `0x63d5e1a4` is a tail-call thunk: it loads `[r0]` into `r0` and branches to `action_open_command` at `0x639f45c4`; it leaves `r1` unchanged. This carries the incoming `open_param` pointer to the action but does not write `open_param+0x1c` or `+0x20`.
- **[Inferred]** The matched-row comparisons establish that those two fields are 0 and 5 when the call matches `create_ch` row 4. The upstream code that originally populated the caller-owned `open_param` fields is not resolved in this trace; the tail-call thunk is not their setter.
- **[Proven-from-firmware]** The first selector is tested before the other branches: `ldr r3,[r6,#0x14]` at `0x639f4526`, `subs #5`, `cmp #2`, then `bhi 0x639f4550`. Row 4 supplies 4, which underflows after subtracting 5 and skips PATH 1 / PATH 1b. The `+0x1c` flag A is zero in the matched parameter, but that flag is only read inside the skipped PATH 1 block.
- **[Proven-from-firmware]** The second selector is `ldr r3,[r6,#0x20]` at `0x639f4550`, followed by subtract 6, compare 3, and `bhi 0x639f4564`. Row 4 supplies 5, so it skips PATH 2 (the 1920×1080 arm) and enters PATH 3. PATH 3 writes width `0xf00` at `0x639f4564`/`0x639f4568`, then loads height immediate `0x870` at **`0x639f456a`** and stores it at `[r4,#2]` at `0x639f456e`. The pinned instruction bytes at `0x639f456a` are `4ff40763`; `PA=0x39f456a`.
- **[Proven-from-firmware]** The alternative data path is not a runtime height table: at `0x639f4530`, `r2` is loaded with row stride `0x28`; `mla r3,r2,r5,r3` forms `create_ch + row_index*0x28`; then `r2 = r3+0x18`. Consequently `[r2+2]` is `create_ch[row_index]+0x1a`, a halfword in the ROM row. For row 4 that address is `0x63e38a92`, which contains 2160. A nonzero flag A would double that table halfword; it would still originate in the ROM row. **4K24 does not take this data path.**
- **[Inferred]** The branch choice above is statically determined for the row-4 open parameters. It does not prove this branch executed on a camera; existing Wave 63 camera evidence independently shows the recording stayed 3840×2160 while the `rt_t14` e19 height reached `sgc1_param`.

## Where the geometry record goes

- **[Proven-from-firmware]** `r4` is the output-record pointer, supplied as `sp+0x18` by `action_open_command`. `FUN_639f44ec` writes the width and height fields there. Later in the same action span, the 16-byte record is copied to a runtime channel object at `action_this+0xe974`; `FUN_63d5895c` copies to destination `+0x10`, placing the height halfword at `action_this+0xe986`.
- **[Proven-from-firmware]** The action then passes that dynamic object pointer to `FUN_639db6d4` at `0x639f4860`. Its decompilation forwards parameters through state/event helpers, including `FUN_63d55788`, `FUN_63d557c2`, and `FUN_63d5555a`. The resolved direct-call graph does not expose a fixed final encoder-height load after this handoff; callbacks and computed dispatch remain unresolved.
- **[Inferred]** The height written into the channel-open record is immediate-derived and is copied into RAM. A RAM copy exists at a dynamic object offset, but the evidence does not show that an encoder later reads `action_this+0xe986` as its final emitted-height input, nor that a helper write there would survive until that read. The final low-level encoder read therefore remains unlocated; this report does not promise an open gate.
- **[Proven-from-camera]** Wave 63's `ve19ht` run changed e19 `rt_t14` height and V and showed both values in `sgc1_param`, while the controlled recording remained 3840×2160 with no measured vertical scene change. Evidence: `research/deep_analysis/FINDINGS.md`, Wave 63, especially the tables and conclusion around lines 7155–7200.

## `yc_mode_table` candidates

- **[Proven-from-firmware]** The table base is `0x6433a2ec`, reached through GOT slot `0x64755058`; that slot contains `0x6433a2ec`. The candidate halfwords are `0x6433a37a` (table `+0x8e`) and `0x6433a384` (table `+0x98`). Both locations are zero in the immutable file image, consistent with runtime-filled BSS.
- **[Proven-from-firmware]** `FUN_639345d8` has a TBB-selected arm that loads the GOT slot, adds `0x8c`, and calls `FUN_63d41680`. That copier reads a 32-bit word from `table+0x8c` and stores it at a state object's `+0x168`; `0x6433a37a` is the upper halfword of that copied word. The same copier adds `0xa` to the source and copies four bytes from `table+0x96` to state `+0x14e`; `0x6433a384` is the upper halfword of that copied pair.
- **[Proven-from-firmware]** `FUN_6394c0d0` has another selector arm that copies four bytes from `table+0x96` to `param_2+0x58`, which also includes `0x6433a384`. In the indexed direct-caller list, `FUN_6394c0d0` has caller `0x639526ac`; `FUN_639345d8` has no resolved direct caller. `action_open_command`'s resolved callees include the geometry builder, record copier, and `FUN_639db6d4`, but not either of these two table-copy functions.
- **[Proven-from-camera]** Wave 64's stock and `ve19ht` after-record dump cross-checks show both `0x6433a37a` and `0x6433a384` at 2160 in both sessions; neither followed the changed `rt_t14` height. Evidence: `research/deep_analysis/FINDINGS.md`, Wave 64, lines 7233–7249.
- **[Inferred]** These are proven record-copy inputs, but no resolved direct path shows either as the final 4K24 encoder-height read. The copies are consistent with parallel mode-state data. Because the final consumer and any intervening writes are unresolved, this trace cannot prove either field is absent from every indirect 4K24 path or that either remains unchanged between a hypothetical helper patch and a later read.

## Search bounds and negative-result limits

- **[Proven-from-firmware]** The new gate pins and inspects the anchored `action_open_command` span `0x639f45c4+0x32a` and geometry helper `0x639f44ec+0xc6`; both are below the `0x10000` function-span cap. The indexed `FUN_639345d8` and `FUN_6394c0d0` spans are `0xea4` and `0x4ea` bytes. The action's resolved direct-call list and the two table functions' resolved caller lists are checked by the gate.
- **[Proven-from-firmware]** `picxref.py base 0x6433a2ec --cap 0x10000` reports zero PIC base-forming instances and zero object-offset accesses. This is a bounded negative for that PIC object-offset model, not evidence that the table is unused: the table base is obtained through the GOT instead.
- **[Proven-from-firmware]** `gotxref.py slot 0x64755058` reports 67 loader sites for the table slot. Its linear scan misses the TBB-selected load in `FUN_639345d8`; the anchored CFG at `0x63934b28`–`0x63934b30` was checked separately and shows the selected arm resolving the literal `0x17a4` from GOT anchor `0x647538b4` to slot `0x64755058`, then passing `table+0x8c` to the copier.
- **[Inferred]** The negative is bounded to the named function spans, `functions.json` resolved direct-call inventory, the `picxref` model with its `0x10000` cap, and the 67 `gotxref` loader sites plus the hand-checked TBB case. It cannot rule out computed state dispatch, runtime-registered callbacks, or other indirect encoder consumers. Static reachability is not runtime execution.

## Gate results

**[Inferred]** The full `HANDOFF.md` §6 suite and the requested newer gates were run with the pinned firmware path in `FW`. No existing gate was edited. `wave61.py`–`wave64.py` are absent; the available scripts end at `wave60.py`.

| Gate | Result |
|---|---|
| `wave40.py selftest` | **[Inferred] PASS**, 47 passed, 0 failed. |
| `wave45.py selftest` | **[Inferred] PASS**, 26 passed, 0 failed. |
| `wave47.py selftest` | **[Inferred] PASS**, 16 passed, 0 failed. |
| `wave48.py selftest` | **[Inferred] PASS**, 34 passed, 0 failed. |
| `wave49.py selftest` | **[Inferred] FAIL/aborted**, six gates printed before `TypeError`: `M3K2_20261208T225544Z_dump` has `rt_t18` but lacks `rt_t40`, so `cells()` receives `None`. No assertion was changed. |
| `wave50.py selftest` | **[Inferred] FAIL**, 31 passed, 1 failed. The “exactly two kinds” gate sees a seventh e25 disagreement: `M3K2_20261208T225544Z_dump` has table `(455,3300)` and live drive `(455,3911)`, outside the two hard-coded 3620 cases. No assertion was changed. |
| `wave51.py selftest` | **[Inferred] PASS**, 22 passed, 0 failed. |
| `wave52.py selftest` | **[Inferred] PASS**, 29 passed, 0 failed. |
| `wave53.py selftest` | **[Inferred] PASS**, 15 passed, 0 failed. |
| `wave54.py selftest` | **[Inferred] PASS**, 35 passed, 0 failed. |
| `wave55.py selftest` | **[Inferred] PASS**, 21 passed, 0 failed. |
| `wave56.py selftest` | **[Inferred] PASS**, 35 passed, 0 failed. |
| `wave57.py selftest` | **[Inferred] FAIL**, 16 passed, 1 failed: the “every other session carries stock 3300” assertion encounters the `3911` e19 V in `M3K2_20261208T225544Z_dump`. No assertion was changed. |
| `wave58.py selftest` | **[Inferred] PASS**, 18 passed, 0 failed. |
| `wave59.py selftest` | **[Inferred] PASS**, 42 passed, 0 failed. |
| `wave60.py selftest` | **[Inferred] PASS**, 34 passed, 0 failed. |
| `linux/rt_table.py --selftest` | **[Inferred] PASS**, 37 of 37 gates. |
| `linux/diff_dump.py --selftest` | **[Inferred] PASS**; its `rt_table.py` structural subgate is 37 of 37. |
| `linux/extract_result.py --selftest` | **[Inferred] PASS**, 6 of 6 gates. |
| `m3og.py --selftest` | **[Inferred] PASS**, 0 failed. |
| `trace_rt_t14_selector.py selftest` | **[Inferred] PASS**, 66 passed, 0 failed. |
| `hook_harness.py selftest` | **[Inferred] PASS**, 18 passed, 0 failed. |
| `trace_height_source.py selftest` | **[Inferred] PASS**, 24 passed, 0 failed. |
| `wave61.py`–`wave64.py` | **[Inferred] N/A**: no such scripts are present; no wave files were created. |

- **[Inferred]** During authoring, the first version of `trace_height_source.py` had six failed gate definitions from incorrect branch/literal expectations. REA assembly and the pinned bytes corrected those expectations. A later run after adding caller-index gates had one failed definition because it compared integer addresses with the string addresses stored in `functions.json`; the assertion now normalizes address text. The final new trace gate is 24/24. These were trace-gate implementation errors, not firmware contradictions; no existing gate was weakened or adjusted to fit a result.

## Verdict on the 4K24 height source

**[Inferred] ROM-IMMEDIATE — 0x639f456a**
