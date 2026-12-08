# `rt_t14` w27 consumer trace and helper levels

**[Inferred] PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking, codex does the doing. Disassembly, decompilation, helper C, builds and hash pinning are Codex's work; experiment design, evidence judgement and verification stay with Claude.

## Part 1 — what consumes w27?

### Static result

- **[Proven-from-firmware]** The inspected image is `av-cam.bin`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, mapped at `0x635c6000`. The selector trace's selftest passed 33/33. The image contains the `rt_t14` base only in the pointer holder at `0x64758200`; `rt_t14` itself is zero-filled BSS at `0x64200000`. Evidence: `trace_rt_t14_selector.py selftest`; REA `ev_972a7bc2174ae477abbbaf720dc39db8f04c70f29cd41d1c1513fa3011411af6`.
- **[Proven-from-firmware]** The boot installer at `0x637b2dc0` reaches the holder through the paired PIC sequence: it forms anchor `0x647538b4`, loads offset `0x494c` into the same register later used by the register-offset load, then reads the pointer at `0x64758200`. The pointer becomes the `rt_t14` table argument to the row-building constructor. This is the initialization/write path; it does not identify a later field consumer. Evidence: REA `ev_ccb1ebceb389a199406d189e4352b2f172b8338cc18f11ab329b7ddd76ff9276`, `ev_37724059dbf5e574632dbc3c3b215b16a283a83eddd083e700c053742f1e5317`, and `ev_972a7bc2174ae477abbbaf720dc39db8f04c70f29cd41d1c1513fa3011411af6`.
- **[Proven-from-firmware]** The builder copies timing record `0x63e20f58 + n*0x18` `+0x04` to `rt_t14` w3 (`+0x0c`), `+0x0c` to w26 (`+0x68`), and the **u32** at `+0x10` to w27 (`+0x6c`) for 46 rows; row 27 is the H1/V1 sentinel. Geometry record `0x63e21840 + n*0x4c` supplies w20 (`+0x50`) from geometry `+0x3c`. For e19, w27 is at `0x64200954`, sourced from `0x63e21130`. These firmware mappings are gated by `trace_rt_t14_selector.py selftest` (33/33).
- **[Inferred]** The supplied verified-facts bundle states that the same source records and live row values were also cross-checked against camera dumps; this report does not re-derive those camera results.
- **[Proven-from-firmware]** A decompiled generic row accessor at `0x637b4920` checks a row index and returns `index * 0x78 + *(descriptor + 0x14)`; it does not load w27, w20, or w3. No direct caller was resolved, so the accessor has not been tied to a runtime `rt_t14` read. Evidence: REA `ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`, `ev_c373193284528f6064c07ce53653172fce7e3c15b7a428b482cfa6ea6e889de8`.
- **[Inferred]** No downstream function consuming w27 was resolved. Static evidence does not classify its value as sensor-register programming, DMA/buffer sizing, a receiver window, or arithmetic into another field. Exact-address xrefs for e19 w27, w20, w3, and the w27 source are empty; because the table is BSS and is reached through a pointer and indexed row accessor, those empty xref lists do not prove there are no indirect readers. Evidence: REA `ev_bf8696aee41ee10fbdd0537a8bb1643096c839cf4a06f109d98cb0cbff726959`, `ev_3a170e6f75f32a8422be134933434f5f9fa0addd4f3fa2a434c74c61ab43628f`, `ev_6d0de050893bb397770b3b563aaf5013b40de897c8199a26c4f0b6e562404b2c`, `ev_92240e0d649fc75903a5892af813a827dd7e4649b1a219b0425bd4f70099963c`.
- **[Proven-from-firmware]** The resolved downstream bulk copy writes a 0x144-byte staging block into `sgc1_param`; its source is another staging block at `param_1[2] + 0x160`. The producer that fills that staging block and its connection to a selected `rt_t14` row remain unresolved. Evidence: `STAGING_TRACE.md` §1, REA `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`, `ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0`.

| Function/site | Route to `rt_t14` and use of the value |
|---|---|
| **[Proven-from-firmware] Installer `0x637b2dc0` / constructor `FUN_637b4a2c`** | PIC anchor `0x647538b4` → offset `0x494c` → holder `0x64758200` → `rt_t14` base `0x64200000`; constructs the table, including w27. This is a writer, not a downstream field consumer. Evidence: REA `ev_ccb1ebceb389a199406d189e4352b2f172b8338cc18f11ab329b7ddd76ff9276`, `ev_37724059dbf5e574632dbc3c3b215b16a283a83eddd083e700c053742f1e5317`.
| **[Proven-from-firmware] Generic row accessor at `0x637b4920`** | Reads the row-array pointer from descriptor `+0x14`, applies the supplied `index * 0x78`, and returns a row address. It does not load a table field, and no resolved caller ties it to `rt_t14`. Evidence: REA `ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97`, `ev_c373193284528f6064c07ce53653172fce7e3c15b7a428b482cfa6ea6e889de8`.
| **[Proven-from-firmware] `FUN_638e4814`** | Copies 0x144 bytes from its staging-buffer argument into `sgc1_param`; the resolved caller supplies `param_1[2] + 0x160`. No resolved link shows that staging buffer came from a w27 load. Evidence: `STAGING_TRACE.md` §1, REA `ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41`, `ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba`.

- **[Inferred]** These paths leave the requested downstream function inventory empty: no resolved function reads w27 and uses it for sensor programming, DMA/buffer sizing, receiver-window setup, or derived-field arithmetic. The unresolved staging producer is the break in the statically recovered path.

### Comparison with w20 and w3

| Field | Static construction and read evidence |
|---|---|
| **[Proven-from-firmware] w27 (`+0x6c`)** | Built from timing source `+0x10`; no field consumer resolved. Its runtime use is unknown. |
| **[Proven-from-firmware] w20 (`+0x50`)** | Built from geometry source `+0x3c`; no field consumer resolved. |
| **[Proven-from-firmware] w3 (`+0x0c`)** | Built from timing source `+0x04`; no downstream field load resolved by this static trace. |

- **[Inferred]** Wave 56's camera/dump result says e19 w3 moves `sgc1_param +0x3c` one-for-one after the mode cycle. That establishes the tested runtime relationship for w3, but does not identify the static function or establish an equivalent relationship for w20 or w27. Evidence: `wave56.py selftest` (35/35), particularly the e19 undo pair; the supplied verified facts state that w20 was not isolated and w27 has not yet been tested.
- **[Inferred]** The front-end sensor-window records that may need to agree with a taller readout, and any readers of w26, remain unlocated in this trace. The evidence does not show whether those records derive from `rt_t14` or require matching edits.

### Direct answers

- **[Inferred] Is w27 on the sensor readout path?** Static evidence cannot decide. The w27 values resemble a stored line count, and the independent bionz-x reading interprets the same source field as a readout line count; this project classifies that meaning as suggestive. No downstream consumer was resolved. Evidence: `SELECTOR_TRACE.md`, Addendum 2; the source mapping above; the unresolved row-consumer evidence above.
- **[Inferred] Is a taller readout expressible without w27?** Static evidence cannot decide. The isolated level 74 tests whether changing w27 alone affects the observed path. Level 75 tests the specified w3/w20/w27 combination. Neither build proves a recorded taller image.

## Part 2 — built levels

**[Inferred]** The helper writes and exact guards below are confirmed by the built libraries, hash pins, and `m3og.py --selftest`; they are not camera results. e19 base is `0x642008e8`: w3 is `+0x0c` at `0x642008f4`, w20 is `+0x50` at `0x64200938`, and w27 is `+0x6c` at `0x64200954`.

| Level / flag | Address and before → after |
|---|---|
| **[Inferred] 74 `--ve19w27`** | `0x64200954` e19 w27: 1154 (`0x482`) → 1362 (`0x552`). This is the only word changed. |
| **[Inferred] 76 `--ve19w27-off`** | `0x64200954` e19 w27: 1362 (`0x552`) → 1154 (`0x482`). |
| **[Inferred] 75 `--ve19tall`** | `0x642008f4` e19 w3: 3300 (`0xCE4`) → 3911 (`0xF47`); `0x64200938` e19 w20: 1124 (`0x464`) → 1332 (`0x534`); `0x64200954` e19 w27: 1154 (`0x482`) → 1362 (`0x552`). |
| **[Inferred] 77 `--ve19tall-off`** | `0x64200938` e19 w20: 1332 (`0x534`) → 1124 (`0x464`); `0x64200954` e19 w27: 1362 (`0x552`) → 1154 (`0x482`); `0x642008f4` e19 w3: 3911 (`0xF47`) → 3300 (`0xCE4`). |

- **[Inferred]** Level 74 refuses unless e19 is H455/V3300/W2000/w20=1124/w27=1154. Level 75 refuses unless its w3/w20/w27 values are all stock. The levels also retain the existing side guards for e22/e25, `rt_t18`/`rt_t40` row 25, and the zero VTOTAL-bias bytes. Each write is read back; a failed write/readback triggers restoration of the touched words. The off levels require the matching applied state and restore the exact stock values.
- **[Inferred]** `--ve19w27-dry`, `--ve19tall-dry`, and both off flags follow the existing wrapper conventions; the level 77 write order restores w20 and w27 before lowering w3. The helper prints that the rate is about 40.4 Hz (`455*3911/72 MHz`), or 2×20.2, rather than 2×23.976. A downstream rate check may refuse it; that refusal is expected information. This rate calculation is arithmetic over the supplied verified clock and field values.
- **[Inferred]** The four pinned libraries fit the 65,520-byte upload limit: level 74 33,600 bytes, level 75 33,900 bytes, level 76 33,560 bytes, and level 77 33,796 bytes. Their SHA-256 values are, respectively, `ef1652fedfeb2a0ead91d6a9500910fd264977ea60e63d289c8c1ac74a1ba705`, `934179c0044fe84c7ca8cc14661aea1ef40918acbb935fd0c0432ba635f58a40`, `c8d4a623d1bfcb15334f970b6e9ad3a58ceab56ccd3cdbee8fe04c6592da5968`, and `85293b5874f5d6ad00e00b38c5c9e810a03cd58c68e378d144969d298deb3c42`. Evidence: `m3og.py --selftest`, `sha256sum`, and `stat` on the four built libraries.

### What these levels cannot show

- **[Inferred]** Level 74 isolates w27 but cannot establish a taller output. Level 75 changes three fields together, so any observed effect cannot identify which one caused it.
- **[Inferred]** Neither level establishes that the front end, encoder, buffers, or receiver accept the taller geometry, or that a 40.4 Hz sensor timing is accepted downstream. Existing baked geometry assertions remain outside these writes, including `avc_row4` at `0x63e341ea` and `create_ch_23976` at `0x63e38a92`.
- **[Inferred]** No camera was accessed and no live result is claimed here. The operator runs the camera. No firmware was modified or flashed, and no commit was made.

## Gate results

**[Inferred]** Full HANDOFF.md §6 suite plus the requested Wave 56 and selector gates passed on the final helper and runner state. `FW` was set for the suite; `m3og.py` used `/home/brennan/.venv-a7iii/bin/python3`.

- **[Inferred]** The first wave40/wave45 invocations returned `set FW to av-cam.bin`; both were rerun with the HANDOFF firmware path and passed. The first `m3og.py --selftest` run exposed one failure: the canned camera did not preserve simulated `rt_t14` changes between sessions, so its ladder could not model the helper's stock-state refusal. I updated only the canned state model, kept the ladder assertion unchanged, and reran the selftest successfully. No gate expectation was weakened or changed.

| Gate | Result |
|---|---|
| **[Inferred] wave40** | PASS — 47 passed, 0 failed |
| **[Inferred] wave45** | PASS — 25 passed, 0 failed |
| **[Inferred] wave47** | PASS — 16 passed, 0 failed |
| **[Inferred] wave48** | PASS — 23 passed, 0 failed |
| **[Inferred] wave51** | PASS — 22 passed, 0 failed |
| **[Inferred] wave52** | PASS — 29 passed, 0 failed |
| **[Inferred] wave53** | PASS — 15 passed, 0 failed |
| **[Inferred] wave55** | PASS — 21 passed, 0 failed |
| **[Inferred] wave49** | PASS — 34 passed, 0 failed |
| **[Inferred] wave50** | PASS — 32 passed, 0 failed |
| **[Inferred] wave54** | PASS — 35 passed, 0 failed |
| **[Inferred] `linux/rt_table.py --selftest`** | PASS — 37/37 gates |
| **[Inferred] `linux/diff_dump.py --selftest`** | PASS |
| **[Inferred] `linux/extract_result.py --selftest`** | PASS — 6/6 gates |
| **[Inferred] `m3og.py --selftest`** | PASS — 0 failed, including the w27/tall guard and undo ladder |
| **[Inferred] wave56** | PASS — 35 passed, 0 failed |
| **[Inferred] `trace_rt_t14_selector.py selftest`** | PASS — 33 passed, 0 failed |

