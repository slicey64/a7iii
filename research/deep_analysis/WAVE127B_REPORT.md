# Wave 127b — Wall B1 mask trace `r10` latch fix

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work. Experiment design, evidence judgement, and verification stay with Claude. This report records the mechanical results for Claude's review.

## Fix and build

- **[Proven-from-firmware]** The builder matched the specified FW 4.04 image: 18,449,784 B, base `0x635c6000`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. It read stock word `0xb92eb130` (`30 b1 2e b9`) at `0x639301c8` and found the complete `0x64695f00..0x6469617f` window zero-filled. Evidence: `build_wall_b1_mask_trace.py` firmware identity, hook, and window gates.
- **[Inferred]** The skip branch now targets `.Lskip_no_latch`, placed immediately before `movs r10, #4` at `.Llatch_full`. Skip tuples therefore reach the latch index check with index 4, while the saved-register restore returns the caller's incoming `r10`. Evidence: `wall_b1_mask_trace_trampoline.S`, final 117-instruction image, and the explicit Unicorn skip cases below.
- **[Inferred]** The rebuilt `WallB1MaskTrace.mod` is 4,764 B, SHA-256 `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`, with 4,696 B code, `bss=0`, `flags=0`, `hooks=0`, and `on=off=wall_b1_mask_trace_life`. Its trampoline is 304 B at `0x64696020`, leaving 0x30 B of zero slack under the unchanged 320 B cap. Evidence: final builder, relocation, data, branch, and SMOD gates.
- **[Inferred]** Builder gates passed for firmware identity, hook/window, overlap, source contract, all three object/ELF relocation checks, data, trampoline image, trampoline disassembly, branch bounds, and SMOD. The stack-usage report was skipped because this Zig clang invocation emitted no `.su` file. Evidence: final builder output.

## Unicorn

- **[Inferred]** The expanded selftest passed 44 total calls, with selector counters `(9, 3, 9, 3)`, `enter_latched=4`, and `ring_seq=24`. It covered all four `(r0,r6)` pairs for selectors `0x14`, `0x15`, `0x13`, and `0x16..0x19`, with exact stock branch exits, preservation of `r0-r12/lr`, SP, active caller stack, and the captured saved LR and mask words. Evidence: final `verify_wall_b1_mask_trace.py --selftest` output and its assertions.
- **[Inferred]** For both selectors `0x14` and `0x15`, the verifier seeded incoming `r10` with each of `0,1,2,3` on skip calls (`r0=1`, `r6=0`) before any enter call and again after four enter tuples had been latched. Every call preserved incoming `r10` on exit. The first four slots stayed all-zero through the pre-enter skips, then retained the first four enter tuples through the post-latch skips. Evidence: `forced_skip()` in the verifier and final Unicorn output.
- **[Inferred]** Clean OFF restored the stock hook, observed 100 ms of stable calls, checked diagnostics, and wiped the window. Timeout OFF restored the stock hook after 30 polls/1500 ms, reported `drain_ok=FAIL`, skipped the wipe, and retained the trampoline. Evidence: final Unicorn OFF lifecycle assertions.
- **[Inferred]** The first expanded selftest run failed at the old clean-OFF fixture, which expected 28 calls (`0x1c`) before the 16 new forced-skip calls were added. The final verifier checks the drain log against the modeled call count, and the unchanged final assertions passed; no behavior gate was weakened. Evidence: initial and final selftest outputs and the updated verifier.

## Offline private-kit repack

- **[Inferred]** The rebuilt module was copied to `components/WallB1MaskTrace.mod`. The repacker produced `MLV2.TAR` 430,080 B, SHA-256 `3e051ce20fb487a7fc045fb09ca737ca8969749ad0729608cebfe092327a9811`, and `libJit.so` 17,116 B, SHA-256 `ac7066d2bcc15452a2a5d5dcb707cc6b5f3da11d5aea15105008c4012daf7187`; the packer reports a 58-byte digest-only difference in `libJit.so`. Evidence: `build_custom_pack.py` output.
- **[Inferred]** `manifest.json` has SHA-256 `3f42c7b3db7a79bcb57e295c17157feeaf428c4f93eda77424971caa894ab813`; `run_a7m3_ram_test.py` has SHA-256 `da0403de6fc369d32f56bafed2c508c50ae6fa0c0cebd2b20c4c0305389b13d4`. Its `PINNED_FILES` entries match the archive and `libJit.so` byte counts and SHA-256 values, and the manifest entries match too. Evidence: offline manifest and runner-pin audit.
- **[Inferred]** All 28 `.mod` TAR members byte-match `components/`, and each manifest module size and hash matches its component. The five protected module hashes remained unchanged: `RouteFYuvProbe.mod` `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`; `WallB1GateTrace.mod` `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`; `WallB1FunnelTrace.mod` `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`; `WallB1Shrink2048MinusH1.mod` `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`; `WallB1TeardownTrace.mod` `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`. Evidence: archive/component/manifest audit and protected-module SHA-256 comparison.

## Gate results

**[Inferred] HANDOFF §6 literal 15-gate suite — all passed.** Evidence for each result below: the final output of the named command, run with `FW` set to the specified `av-cam.bin`.

- `wave40.py selftest` — 47/47.
- `wave45.py selftest` — 26/26.
- `wave47.py selftest` — 16/16.
- `wave48.py selftest` — 34/34.
- `wave51.py selftest` — 22/22.
- `wave52.py selftest` — 29/29.
- `wave53.py selftest` — 15/15.
- `wave55.py selftest` — 21/21.
- `wave49.py selftest` — 37/37.
- `wave50.py selftest` — 33/33.
- `wave54.py selftest` — 35/35.
- `linux/rt_table.py --selftest` — 37/37.
- `linux/diff_dump.py --selftest` — PASS, including its 37/37 `rt_table.py` structural checks.
- `linux/extract_result.py --selftest` — 6/6.
- `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` — PASS.

**[Inferred] Additional requested gates — all passed:** `wave56.py selftest` 35/35; `trace_rt_t14_selector.py selftest` 66/66; `decode_yuv_probe.py --selftest` PASS; `verify_wall_b1_mask_trace.py --selftest` PASS with the `r10` matrix above. Evidence: final per-command outputs with `FW` set to the specified `av-cam.bin`.

## Limits and scope

- **[Inferred]** Unicorn models the relevant calls, syscalls, and sleep behavior. This offline work cannot show that a camera reaches the hook, live selector or mask values, executable-window cache behavior, real camera drain timing or quiescence, runtime safety, or recording behavior. The 100 ms stable-call drain remains a bounded quiet-count heuristic: it cannot prove that a preempted call already counted at trampoline entry has exited. Evidence: the trampoline increment order, OFF source, and modeled verifier.
- **[Inferred]** No camera, service mode, USB, `sudo`, `--go`, firmware write, flash, or commit occurred. No `waveNN.py` or `FINDINGS.md` section was added. Evidence: the offline command record and focused worktree review.
- **[Inferred]** `git diff --check` and a whitespace scan of the untracked deliverables are recorded after the report update.
