# OpenGateProbe.mod — Run 1 (12 Stage-A + 4 libmpr words)

> **PIPELINE (binding, carried forward):** Claude does the thinking; Codex does the doing. Experiment design, evidence judgement, and verification stay with Claude. Disassembly, decompilation, helper C, builds, and hash pinning are Codex's work. The operator runs the camera.

## Run-1 patch set

[Proven-from-firmware] `av-cam.bin` contains the 12 stock alignment words below, and `libmpr.so` (12,516,292 bytes) contains the four stock words below; `test_open_gate_probe_unicorn.py` checks each against the extracted files. Evidence: the named binaries and that test's stock-match gate.

[Proven-from-firmware] Run 1 leaves the six `create_ch` row 37–42 words at stock `0x08700f00` (`3840x2160`) and expects the Stage-A readback `patched=12/18 stock=6`. Evidence: `RUN1_OPERATOR_RUNBOOK.md` §6 and the `create_ch` table in `FINDINGS.md` Wave 77.

[Inferred] Stage A writes only the 12 `config_start_param_avc` alignment words; the target values are the Run-1 choices and are not stock firmware values. Evidence: `open_gate_probe.c` `BLK[]`, the Run-1 brief, and Unicorn cases 2–3.

| VA | Stock bytes (LE) | Target bytes (LE) | Run-1 role |
|---|---|---|---|
| `0x63e34ee8` | `50 46 00 08` | `1e 00 00 08` | row 37 `+0x20` |
| `0x63e34f4c` | `50 46 00 08` | `1e 00 00 08` | row 38 `+0x20` |
| `0x63e34fb0` | `40 38 00 08` | `18 00 00 08` | row 39 `+0x20` |
| `0x63e35014` | `40 38 00 08` | `18 00 00 08` | row 40 `+0x20` |
| `0x63e35078` | `40 38 00 08` | `18 00 00 08` | row 41 `+0x20` |
| `0x63e350dc` | `40 38 00 08` | `18 00 00 08` | row 42 `+0x20` |
| `0x63e34f28` | `08 00 00 00` | `00 00 00 00` | row 37 `+0x60` |
| `0x63e34f8c` | `08 00 00 00` | `00 00 00 00` | row 38 `+0x60` |
| `0x63e34ff0` | `08 00 00 00` | `00 00 00 00` | row 39 `+0x60` |
| `0x63e35054` | `08 00 00 00` | `00 00 00 00` | row 40 `+0x60` |
| `0x63e350b8` | `08 00 00 00` | `00 00 00 00` | row 41 `+0x60` |
| `0x63e3511c` | `08 00 00 00` | `00 00 00 00` | row 42 `+0x60` |

[Proven-from-firmware] The stock bytes at the four `libmpr.so` file offsets match the extracted library. Evidence: `RUN1_OPERATOR_RUNBOOK.md` §0 and the stock-match gate in `test_open_gate_probe_unicorn.py`.

[Inferred] Stage B changes those four words to the Run-1 target bytes. The three `MovieEncoderIf` builder sites are identified in `FINDINGS.md` Wave 77; the fourth site is specified in the Run-1 brief. Evidence: those source records and `open_gate_probe.c` `LIBMPR[]`.

| File offset | Stock word | Stock bytes (LE) | Target word | Target bytes (LE) |
|---|---:|---|---:|---|
| `0x35ea60` | `0xf107465b` | `5b 46 07 f1` | `0xf1072306` | `06 23 07 f1` |
| `0x35e64c` | `0x465b9304` | `04 93 5b 46` | `0x23069304` | `04 93 06 23` |
| `0x35e328` | `0x465b9304` | `04 93 5b 46` | `0x23069304` | `04 93 06 23` |
| `0x85d630` | `0x3b1b600b` | `0b 60 1b 3b` | `0x3b1a600b` | `0b 60 1a 3b` |

## Behavior and guards

- [Inferred] Stage A verifies the LIRO header at `0x035c6000`, reads `G+0x3c` (`0x6433ccac`), refuses ON unless it is zero, checks all 12 words before writing, reads back each write, and rolls back on write/readback or post-write guard failure. Evidence: `open_gate_probe.c` and Unicorn cases 2, 6–10, 17–18.
- [Inferred] Stage A never writes `G+0x3c` or `0x635d6106`, `0x63957d66`, or `0x63957fe2`; the Unicorn syscall harness rejects writes to those physical addresses. Evidence: `open_gate_probe.c` and `FORBIDDEN_PA` in `test_open_gate_probe_unicorn.py`.
- [Inferred] The maps parser resolves every site with `vaddr = start + (off - pgoff)` from an `r-x` `libmpr.so` mapping and checks that the four bytes fit inside that mapping. An absent library returns `1` after Stage A without a Stage-B write; a malformed/incomplete mapping returns `-9`. Evidence: `find_libmpr_self()` and Unicorn cases 11–12, including split mappings with nonzero `pgoff`.
- [Inferred] Stage B prechecks all four words before the first `mprotect`; an unexpected word logs `libmpr_unexpected <vaddr>` and refuses with `-9`. Each changed word gets an RWX page, a four-byte write, `__ARM_NR_cacheflush`, RX restoration, and readback; a later failure attempts to restore changed words with the same cache-coherency sequence. Evidence: `libmpr_apply()` / `libmpr_restore()` and Unicorn cases 13–16.
- [Inferred] `og_pre_on` uses `00000fff` when all 12 Stage-A words are already targeted; `og_avcam_on` / `og_avcam_off` report the number written, and `og_libmpr_on` / `og_libmpr_off` report the Stage-B changed-site mask. Evidence: `log_line()` calls in `open_gate_probe.c` and Unicorn cases 2–5.
- [Inferred] The four Stage-B `[off, off+4)` ranges do not overlap `LibmprTrace.mod`'s four 8-byte detours. Evidence: `assert_nonoverlap()` in `test_open_gate_probe_unicorn.py` and the detour table from the Run-1 brief.

## Build and verification

- [Inferred] `build/OpenGateProbe.mod` is **3,620 bytes**, has **0 hooks**, uses **0 BSS**, and has SHA-256 `48400c4489215252fd432e155bbe516de057d5251bba9996d7141b0b64f14cb3`. The object and linked ELF have zero forbidden relocations and empty `.bss`/`.data`. Evidence: `build_open_gate_probe.py` checks and the successful build output.
- [Inferred] `test_open_gate_probe_unicorn.py` passes **19/19** cases against the extracted 4.04 binaries, including ON/OFF, idempotency, create_ch preservation, refusals, Stage-A and Stage-B rollback, split maps, and detour non-overlap. Evidence: the test output from the current build.

## Limits

- [Inferred] Unicorn uses a synthetic `/proc/self/maps` file and stubs syscalls; it cannot establish the camera process's live libmpr mapping, live `mprotect`/cacheflush behavior, or the resulting recording. Evidence: `run_life()` in `test_open_gate_probe_unicorn.py`.
- [Inferred] No camera run has verified the Run-1 output; the final readout and media result remain open for the operator. Evidence: the test suite is offline and this build has no camera result.
