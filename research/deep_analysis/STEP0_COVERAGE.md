# Step 0 — read-only dump coverage

## Pipeline and scope

**[Inferred] Binding pipeline:** Claude owns experiment design, evidence judgement, and verification. Codex owns disassembly/decompilation, helper C, builds, hash pins, and simulator branches; this note records the implementation. The operator runs the camera. This follows `HANDOFF.md` §7a.

**[Proven-from-firmware]** The camera image’s stated upper boundary is `0x6475e578`; the proposed LIRO tail starts at `0x6481b300`, above that image. The current dump ceiling is `0x64745e40`, so this tail has not been captured. Evidence: the verified address facts in the Step 0 brief; the firmware image mapping checked by `trace_rt_t14_selector.py selftest`; the existing dump ranges in `helper/m3og.c`.

**[Proven-from-firmware]** `rt_t14` is at `0x64200000`, has 47 rows of `0x78`, and row 19 matches `sgc1_param + 0x30` across the 21 dumps checked by Wave 57. `FUN_637b4920` returns `[r0+0x14] + 0x78*r1` and checks the index against `[r0+4]`; words at `0x646bb260` and `0x646bb3b0` hold `0x637b4921`. The object holding that base pointer has not been located. Evidence: the verified Step 0 facts; `wave57.py selftest`; `trace_rt_t14_selector.py selftest`.

**[Inferred]** A sweep hit for `0x64200000` identifies a candidate pointer location. A hit alone does not verify that it is at the object’s `+0x14`, that the candidate’s `+0x4` bound is 47, or that a particular call reaches either vtable slot. Read the surrounding candidate object and confirm those fields before calling the hook point confirmed. A zero-hit result only covers the windows actually swept; the 4 MiB cap means a broader census takes multiple runs. Evidence: the sweep prints hit addresses only (`helper/m3og.c`, `sweep_word`); the object layout comes from the selector trace.

## A. Added LIRO tail ranges

**[Inferred]** These four level-specific reads cover the requested inclusive range `0x6481b300` through `0x648c5ffc` exactly. The table uses half-open intervals for arithmetic; physical addresses use the verified `PA = VA - 0x60000000` relation. Evidence: level definitions in `helper/m3og.c`, `dump_coverage_range`; `PHYS_DELTA` in the same helper.

| Step / level | VA interval | Size | PA start | Extracted range name |
|---|---:|---:|---:|---|
| `tail_pre` / 78 `[Inferred]` | `[0x6481b300, 0x64860000)`; last `0x6485ffff` | `0x44d00` (281,856 bytes) | `0x0481b300` | `liro_tail_pre` |
| `liro_shm` / 79 `[Inferred]` | `[0x64860000, 0x64864000)`; last `0x64863fff` | `0x4000` (16,384 bytes) | `0x04860000` | `liro_shm` |
| `liro_code` / 80 `[Inferred]` | `[0x64864000, 0x64868000)`; last `0x64867fff` | `0x4000` (16,384 bytes) | `0x04864000` | `liro_code` |
| `tail_post` / 81 `[Inferred]` | `[0x64868000, 0x648c5ffd)`; last `0x648c5ffc` | `0x5dffd` (385,021 bytes) | `0x04868000` | `liro_tail_post` |

**[Inferred]** The four lengths total `0xaacfd` (699,645 bytes), exactly the requested interval. SHM and code have separate named steps; each call emits one standard `== mem <name> va ... phys ... len ...` block, 32 bytes per hex row, and `== end`. The existing `m3og.py` parser and `linux/extract_result.py` name the extracted file `mem_<name>_0x<VA>.bin`; `diff_dump.py` reads those `mem_*.bin` files. Evidence: `helper/m3og.c`, `dump_range` and `dump_coverage_range`; `m3og.py`, `parse_result`; `linux/extract_result.py`, `ranges`/`extract`; `linux/diff_dump.py`, `load_ranges`.

**[Inferred]** Splitting at the SHM/code boundaries keeps every read a separate salvageable range and every helper upload below the 65,520-byte one-packet limit. The built helpers are 7,916–7,956 bytes. Canned simulation result lengths are 670,573 (`tail_pre`), 40,072 (`liro_shm`), 40,074 (`liro_code`), and 915,593 (`tail_post`) bytes; the largest is below the 1 MiB `/tmp_network` tmpfs limit. These are simulated text sizes, not camera measurements. Evidence: built library sizes below; `m3og.py`, `canned_result`; direct byte counts of those simulator outputs; `/tmp_network` limit in `helper/m3og.c`.

## B. Parameterized word sweep

**[Inferred]** Level 82 (`sweep`) accepts `--start`, `--size`, and `--needle` on each invocation. A sample window around the candidate runtime object is `[0x64000000, 0x64400000)`, with needle `0x64200000`; the window includes the known context address `0x641fec38` and `rt_t14` base. This is an example window, not a claim that it covers all runtime RAM. Evidence: `trace_rt_t14_selector.py selftest` for those firmware addresses; `m3og.py`, CLI argument validation.

**[Inferred]** Each sweep reads 4-byte-aligned little-endian words in chunks, with a nonzero size capped at `0x00400000` (4 MiB). It prints the VA start, PA start, exclusive end, size, and needle, then one `hit 0x........` line per hit and `SWEEP COMPLETE: N hit(s)`. It stores at most 32,768 hit addresses; if there are more, it prints the count and asks the operator to split the range, with no partial hit list. A read failure prints `SWEEP INCOMPLETE` and emits no hit list. Evidence: `helper/m3og.c`, level 82 `sweep_word`; `m3og.py`, `validate_sweep_args` and `parse_result`.

**[Inferred]** Example operator command for the candidate window (not run here):

```sh
/home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py sweep \
  --start 0x64000000 --size 0x00400000 --needle 0x64200000 \
  --firmware-shown 4.04 --go
```

**[Inferred]** A hit list can confirm candidate addresses, but this first pass does not dump neighboring object words. The operator should use a follow-up read around each plausible `hit - 0x14` to check the bound at `+0x4` and the object’s other fields. To search a larger RAM area, repeat with adjacent aligned windows; a clean result is meaningful only if every relevant window completes.

## Read-only behavior and output handling

**[Inferred]** Levels 78–82 compile with `READ_ONLY_RANGE_LEVEL=1`; `WRITES` must be zero or compilation stops. `mem_wr` is compiled only under `#if WRITES`, and `/dev/mem` opens with `O_RDONLY`. If the LIRO header location is not confirmed, the new levels refuse the read. The host runner also refuses `--write`/`--writes` before device access. I checked that refusal for `tail_pre` and `sweep`; both commands exited 1 with the read-only refusal message. Evidence: `helper/m3og.c`, read-only macros, `mem_wr`, and `m3og_main`; `m3og.py`, `reject_write_request`; dry-run CLI checks.

**[Inferred]** The sweep template is pinned before its parameters are patched. The runner patches only the start, size, and needle fields, and normalizes them back to the canonical template to verify the pin. The 4 MiB sample above produces a 8,972-byte upload with SHA-256 `a3e4154c5b3c19d10a1f055346efc234ab82478f3f750432b4162c1b036549d2`; that per-run hash changes when the caller’s parameters change. Evidence: `m3og.py`, `library`, `normalized_sweep_library`, `library_is_pinned`; `sweep --dry-run`.

### Built library pins

**[Inferred]** The five built ELF files are pinned in `m3og.py`’s `STEPS`; the sweep hash is for the zero-parameter canonical template.

| Step | File size | SHA-256 pin |
|---|---:|---|
| `tail_pre` `[Inferred]` | 7,924 bytes | `c87983307e5357cfdb22ab838cac71ca681fd1490c09c791e4758372b8d28337` |
| `liro_shm` `[Inferred]` | 7,916 bytes | `bcec4540fb312a686ee92f09b0e296fe02c4b6eb5c9a897a7c1f5c4aab7249ff` |
| `liro_code` `[Inferred]` | 7,916 bytes | `9fd4f9cdde959763599d14515eb99ed0691cba5ff06984156801d90e13858330` |
| `tail_post` `[Inferred]` | 7,956 bytes | `09977e1c9c76fcea5bc9aaf9843ea638932a8dd13f20d1445afc24cceb81fc62` |
| `sweep` template `[Inferred]` | 8,972 bytes | `279cbfec63cc188dd82641abe62aaf6070836f499737a03e872a2ef6bcc854d9` |

Evidence: `helper/build_m3og.sh` build/hash loop; `m3og.py`, `STEPS`; `sha256sum` and `wc -c` on the five built files.

### Operator commands for the named ranges

**[Inferred]** These four commands are separate operator runs; none was run here:

```sh
/home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py tail_pre --firmware-shown 4.04 --go
/home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py liro_shm --firmware-shown 4.04 --go
/home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py liro_code --firmware-shown 4.04 --go
/home/brennan/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py tail_post --firmware-shown 4.04 --go
```

## Stall cost and limits

**[Inferred]** If a named dump transfer stalls inside a range block, `extract_result.py` drops that whole incomplete range. A stall in `tail_post` can therefore lose its 385,021-byte memory range; earlier completed runs remain separate files. Evidence: `linux/extract_result.py`, `ranges`/`extract`, which writes a file only when its bytes equal the declared length.

**[Inferred]** A stalled sweep can lose the tail of its hit report. Treat any transcript without `SWEEP COMPLETE` as incomplete and rerun it; a partial hit list cannot establish that later addresses had no hits. On a `/dev/mem` read failure, the helper explicitly emits no list. Evidence: `helper/m3og.c`, `sweep_word` output order; `m3og.py`, sweep completion parsing.

**[Inferred]** No camera result exists from this work. The `m3og.py --selftest` simulator reported “canned (no firmware in this kit)”; its zero-filled examples and the dry runs do not show what RAM contains, whether the region is free, whether a pointer hit exists, or whether either vtable is a confirmed hook point. No camera/service/USB access or `--go` run was made here. Evidence: final gate output and command log.

## Full gate suite

**[Inferred]** All 18 requested commands were run against the configured firmware path. Every command exited 0; no gate was red. `m3og.py` is a canned simulation, not ARM firmware emulation in this environment.

**[Inferred]** During implementation, `m3og.py --selftest` went red once when its sample sweep used the exact tail byte length, `0xaacfd`, which is not divisible by four. I kept the word-alignment guard and changed only the simulator’s sample window to an aligned 4 MiB candidate range. The final suite passes; no gate condition or threshold was changed. Evidence: `m3og.py`, `validate_sweep_args` and `SWEEP_SELFTEST_ARGS`; final selftest output.

| Command | Result |
|---|---|
| `wave40.py selftest` | `[Inferred]` PASS — 47 passed, 0 failed |
| `wave45.py selftest` | `[Inferred]` PASS — 25 passed, 0 failed |
| `wave47.py selftest` | `[Inferred]` PASS — 16 passed, 0 failed |
| `wave48.py selftest` | `[Inferred]` PASS — 34 passed, 0 failed |
| `wave51.py selftest` | `[Inferred]` PASS — 22 passed, 0 failed |
| `wave52.py selftest` | `[Inferred]` PASS — 29 passed, 0 failed |
| `wave53.py selftest` | `[Inferred]` PASS — 15 passed, 0 failed |
| `wave55.py selftest` | `[Inferred]` PASS — 21 passed, 0 failed |
| `wave49.py selftest` | `[Inferred]` PASS — 34 passed, 0 failed |
| `wave50.py selftest` | `[Inferred]` PASS — 32 passed, 0 failed |
| `wave54.py selftest` | `[Inferred]` PASS — 35 passed, 0 failed |
| `wave56.py selftest` | `[Inferred]` PASS — 35 passed, 0 failed |
| `wave57.py selftest` | `[Inferred]` PASS — 17 passed, 0 failed |
| `linux/rt_table.py --selftest` | `[Inferred]` PASS — 37/37 gates |
| `linux/diff_dump.py --selftest` | `[Inferred]` PASS — exit 0 |
| `linux/extract_result.py --selftest` | `[Inferred]` PASS — 6/6 gates |
| `m3og.py --selftest` | `[Inferred]` PASS — 0 failed; canned helper results |
| `trace_rt_t14_selector.py selftest` | `[Inferred]` PASS — 42 passed, 0 failed |

**[Inferred]** No WaveNN file, FINDINGS section, or separate gate was added. The five new steps use `m3og.py`’s existing generic per-step selftest path. `git diff --check` also passed.
