# Wave 123c — `0x63a873ec` reachability gate blocks Option A (2026-12-15)

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This report records Codex's firmware disassembly and static sweeps. Experiment design, evidence judgement, and verification stay with Claude.

## Outcome

- **[Inferred]** Track 1 returns **`OPTION_A: BLOCKED`** and Track 2 returns **`PRECEDING: CLEAR`**. The required STOP criterion applies because the callback writes into both GOT-backed symbols, while the dispatch chain does not prove the callback unreachable in Movie/Menu operation or init-only. Evidence: Tracks 1–2 below and the Wave 123c brief's STOP wording.
- **[Inferred]** No build followed the blocked gate: this pass did not modify `RouteFYuvProbe`, `decode_yuv_probe.py`, or `fetch_mod_log.py`, produce `WallB1GateTrace.mod`, refresh `MLV2.TAR`, or run the new module in Unicorn. Evidence: command record and worktree review for this pass.
- **[Proven-from-firmware]** The analyzed `av-cam.bin` matches the pinned image identity: base `0x635c6000`, size `18,449,784` bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Evidence: image hash check during Track 2.

## Track 1 — `0x63a873ec` callback and Movie/Menu reachability

- **[Proven-from-firmware]** `functions.json` gives `0x63a873ec` an 844-byte CFG span and no direct callers. `gotxref.py slot` resolves slot `0x6475cd2c`, loaded at `0x63a87426`, to `0x646963a0`; slot `0x6475410c`, loaded at `0x63a87436`, resolves to `0x646961a0`. Evidence: `functions.json`, `gotxref.py slot 0x6475cd2c`, and `gotxref.py slot 0x6475410c`.
- **[Proven-from-firmware]** The function calls the byte-fill routine `0x63ad313c` with destination `0x646963a0`, fill byte `0xde`, and length `0x200` at `0x63a8742c`; it fills `0x646961a0` with zero for `0x200` bytes at `0x63a8743e`. Its later direct stores through the `0x646963a0` base remain within offsets `0x00..0x1ff`. Evidence: Thumb disassembly of `0x63a873ec` and `recscan.py copies 0x200 --range 0x63a873ec 0x63a87735`.
- **[Proven-from-firmware]** The callback also passes each buffer through `0x63c0cddc` with selector `r1=0x12`, `r2=0`. That helper dispatches to `0x635e3c6c`, which calls an indirect method from a global object's vtable slot `+0x30c`, passing the buffer pointer in `r0`. The selected method's memory behavior and maximum offset are unresolved, so the `0x200` fills are confirmed extents, not proven maximum extents. Evidence: CFG disassembly of `0x63a873ec`, `0x63c0cddc`, and `0x635e3c6c`.
- **[Proven-from-firmware]** Function pointer `0x63a873ed` is stored at `0x6472087c`, beside string pointers for `" test"` and `"Test"` at `0x64720874/0x64720878`. Wrapper `0x63a87744` passes the pair to registry routine `0x6364894c`; `0x63d80906` calls that wrapper and then `0x63a871e0`. A generic service path has an indirect `blx r6` at `0x63a872e4`, but the runtime mapping from the registered entry to that indirect target is unresolved. Evidence: aligned image words, `functions.json`, and CFG disassembly at the listed addresses.
- **[Inferred]** The adjacent `pbl_timer_*` records and `"Test"` entry suggest a test/service-command subsystem. The static dispatch chain contains no Movie/Menu exclusion guard and does not prove the registration/callback is init-only. This does **not** prove the command is exercised during Movie/Menu operation; reachability remains unresolved. Evidence: callback-table neighbors and the bounded CFG/caller trace above.
- **[Inferred]** The prior clean Movie 4K `RouteFYuvProbe` writes at `0x646963a0` are consistent with this callback not being invoked during those observed runs, but they do not establish that the callback cannot run in Movie/Menu operation. Evidence: the brief's Wave 111+ probe precedent and the unresolved dispatch chain.
- **[Inferred]** **`OPTION_A: BLOCKED`** under the refined STOP criterion. Both symbols are write-referenced by a registered callback; its exclusion from Movie/Menu or init-only status is unproved. Evidence: the direct fills and dispatch chain above.

## Track 2 — preceding GOT/PIC symbols and candidate bytes

- **[Proven-from-firmware]** The nearest GOT-loaded value below `0x64695f00` is `0x64695d9c`, loaded from slot `0x64754c24` at `0x63a7a242` in function `0x63a7a1bc`. The next instruction reads four bytes at offset zero, ending at `0x64695d9f`, before the candidate window. Evidence: Track 2 `gotxref` scan and instruction review.
- **[Proven-from-firmware]** The nearest PIC bases are `0x64695310` and `0x64695311`. `picxref.py base 0x64695310` reports one byte read and one byte write at offset zero; `picxref.py base 0x64695311` reports accesses through offset `+2`, with highest touched address `0x64695313`. The combined observed envelope ends before `0x64695f00`. Evidence: the two `picxref.py base` results.
- **[Proven-from-firmware]** The half-open candidate interval `[0x64695f00, 0x64696300)` is 1,024 zero bytes in the image, including gaps `0x64696080..0x646960ff` and `0x64696180..0x646961ff`, and lies inside `0x64045400..0x64696c00`. Evidence: Track 2 byte-range check against the pinned image.
- **[Inferred]** **`PRECEDING: CLEAR`** — the observed nearest GOT/PIC access extents end before the candidate interval. Evidence: extents and static-zero check above.

## Required gate suite

**[Inferred]** All 22 offline selftest commands completed with PASS; the run output is in `/tmp/wave123c_gate_suite/`.

| Gate | Result |
|---|---|
| `wave40.py selftest` | **[Inferred]** PASS — 47/47 |
| `wave45.py selftest` | **[Inferred]** PASS — 26/26 |
| `wave47.py selftest` | **[Inferred]** PASS — 16/16 |
| `wave48.py selftest` | **[Inferred]** PASS — 34/34 |
| `wave51.py selftest` | **[Inferred]** PASS — 22/22 |
| `wave52.py selftest` | **[Inferred]** PASS — 29/29 |
| `wave53.py selftest` | **[Inferred]** PASS — 15/15 |
| `wave55.py selftest` | **[Inferred]** PASS — 21/21 |
| `wave49.py selftest` | **[Inferred]** PASS — 37/37 |
| `wave50.py selftest` | **[Inferred]** PASS — 33/33 |
| `wave54.py selftest` | **[Inferred]** PASS — 35/35 |
| `linux/rt_table.py --selftest` | **[Inferred]** PASS — 37/37 |
| `linux/diff_dump.py --selftest` | **[Inferred]** PASS |
| `linux/extract_result.py --selftest` | **[Inferred]** PASS — 6/6 |
| `m3og.py --selftest` | **[Inferred]** PASS — 0 failed |
| `wave56.py selftest` | **[Inferred]** PASS — 35/35 |
| `scripts/trace_rt_t14_selector.py selftest` | **[Inferred]** PASS — 66/66 |
| `scripts/decode_yuv_probe.py --selftest` | **[Inferred]** PASS |
| `scripts/picmap.py selftest` | **[Inferred]** PASS — prints PASS; no enumerated gate count |
| `scripts/picxref.py selftest` | **[Inferred]** PASS |
| `scripts/gotxref.py selftest` | **[Inferred]** PASS |
| `scripts/recscan.py selftest` | **[Inferred]** PASS |

## Stop point, fallback, and limits

- **[Inferred]** The prescribed follow-up is Option B: a constrained scan of `0x64695000..0x64695eff` with the preceding-symbol extent audit. Do not select individual offsets inside the rejected band. Evidence: the brief's fallback instruction and `OPTION_A: BLOCKED`.
- **[Inferred]** The two-clip plan remains pending a later safe build: Clip 1 stock plus hook; Clip 2 shrink plus hook. Requested ON order is hook while `0x641ef4f4 == 2`, shrink, probe; requested OFF order is probe, shrink, hook. This pass did not build or authorize those modules for use. Evidence: the brief's operator sequence and the STOP result.
- **[Inferred]** Static analysis cannot show whether the registered callback runs during Movie 4K standby/REC/STOP or MLV2 menu navigation, how its indirect method accesses either buffer, or whether the candidate window is zero at a future arm time. Nothing was armed; no camera, service mode, USB, or `sudo` was used; no firmware or live `.text` was changed; and no commit was made. Evidence: static-only scope and this pass's command record.
