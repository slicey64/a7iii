# Wave 126b — Wall B1 Teardown Trace build, Unicorn, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking, Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This report records the requested build, emulation, offline repack, and gate outputs for Claude's review.

**Scope:** [Inferred] Offline build and requested selftests only. No camera, service mode, USB, `sudo`, `--go`, firmware write, flash, or commit occurred. Evidence: this pass's command history and worktree review.

## Firmware and hook

- **[Proven-from-firmware]** The target image is 18,449,784 B with SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. At `0x6393018c` (file offset `0x36a18c`) the stock word is `0x41f0e92d` / bytes `2d e9 f0 41`, decoding as `push.w {r4,r5,r6,r7,r8,lr}`; the continuation is `0x63930190`. Evidence: `build_wall_b1_teardown_trace.py` firmware identity, raw-word, and Capstone instruction gates.
- **[Proven-from-firmware]** The builder confirmed all `0x280` bytes in `0x64695f00..0x6469617f` are zero in the target image. The hook is word-aligned, and a Thumb `B.W` from the hook to `0x64696020` decodes correctly. Evidence: the same builder's window and branch-encoding gates.
- **[Proven-from-firmware]** The pre-build audit recorded no branch or stored-word targets inside `0x6393018c..0x6393018f`; it also recorded that `r6` carries the outer selector at the three `FUN_63930bc4` callers and that the recursive `0x14`/`0x15` path follows an `other` selector entry. Evidence: the Wave 126a direct firmware check supplied with the cleared Wave 126b specification. This pass rechecked the hook word and prologue but did not repeat that full incoming-target census.

## Built module

- **[Inferred]** `WallB1TeardownTrace.mod` is 4,624 B (code 4,556 B), SMOD v2, `bss=0`, `flags=0`, `hooks=0`, `on=off=wall_b1_teardown_trace_life`. SHA-256: `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`. The log path is `/tmp_bt/wall_b1_teardown_trace.log` and is included in `fetch_mod_log.py`. Evidence: builder's SMOD/source gates and final artifact hashes.
- **[Inferred]** The hook branch word is `0x9748f165` (little-endian bytes `65 f1 48 97`) from `0x6393018c` to `0x64696020`, with displacement `+0x00d65e90` from `site+4`. The trampoline is 320 B; its tail is at `0x6469614c`, word `0x9020f69a` (bytes `9a f6 20 90`), and reaches `0x63930190`. Exactly `0x20` B of the specified scratch window remains zero after the trampoline. Evidence: builder branch encode/decode and trampoline-image gates.
- **[Inferred]** The trampoline saves/restores `r0-r12` and `lr`, replays `push.w {r4,r5,r6,r7,r8,lr}`, and uses `LDREX`/`STREX` for shared counters, packed header updates, latch claims, and ring sequence. `0x14`/`0x15` take the tuple path; other selectors increment `cnt_other`, update `last_other_sel`/`last_other_lr`, and leave tuple storage untouched. The `.Lcounter_other` branch sets `r2=8`, outside the tuple discriminator range. Evidence: `wall_b1_teardown_trace_trampoline.S`, builder disassembly, and the expanded per-call assertions in `verify_wall_b1_teardown_trace.py --selftest`.
- **[Inferred]** Each `0x14`/`0x15` tuple records the pre-increment `total_calls` ordinal, entry `r0/r1/r2/r6/lr`, last-other selector, and requested state/pointer words. The four write-once latches saturated at four; the four-entry ring wrapped. Evidence: tuple comparisons and header assertions in the Unicorn selftest.
- **[Inferred]** The ON/OFF module lifecycle passed in Unicorn: stock-hook/zero-window precheck, scratch readback, hook install, hook restore, two 50 ms drains with equal totals, trampoline readback, zero-slack check, telemetry dump, magic/drain checks, and final zeroing. The log ended with `status=PASS stock_restored`. This is emulation, not a camera run. Evidence: lifecycle assertions and simulated log checks in `verify_wall_b1_teardown_trace.py --selftest`.
- **[Inferred]** The emulator exercised 26 calls (`cnt_sel14=11`, `cnt_sel15=9`, `cnt_other=6`, ring sequence 20), including `r0=0x03` / LR `0x6393096b` followed by recursive `0x14` calls at LRs `0x639305d9` and `0x63930e81`, `r0=0x06`, and each of `0x16`–`0x19` followed by a `0x14`/`0x15` capture. The verifier checks the `cnt_other` value after each call, confirms tuple storage stays unchanged on each fast-path call, checks both last-other header fields, and compares each following tuple immediately, including `caller_ctx` low 16 bits. It also checks register/LR preservation, caller stack words, `sp_exit=sp_entry-0x18`, pushed words, and the `0x63930190` continuation. Evidence: expanded `selector_specs` and per-call assertions in `verify_wall_b1_teardown_trace.py --selftest`.

## Offline repack and pins

- **[Inferred]** The standalone module and private-kit `components/WallB1TeardownTrace.mod` both hash to `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48` (4,624 B). Evidence: final file hash and size comparison after the k40 correction.
- **[Inferred]** Repack completed offline with the corrected module. `MLV2.TAR` is 419,840 B, SHA-256 `fb3d7c020a0c705a116b8324b1d587a64179003a9d2cb02824eac144686975ec`; `libJit.so` is 17,116 B, SHA-256 `19491ab44dee14848cadff67b6d2ac8488f85da4d5835e775207c42485b0ec6a`. Evidence: final `build_custom_pack.py` output and SHA-256 checks.
- **[Inferred]** All 27 `.mod` TAR members byte-match the 27 component files. The generated manifest lists `WallB1TeardownTrace.mod` with its size and hash, and `run_a7m3_ram_test.py` pins the refreshed `MLV2.TAR` and `libJit.so` hashes. Evidence: independent archive extraction/member comparison, `manifest.json`, and parsed `PINNED_FILES` comparison.
- **[Inferred]** The protected modules stayed byte-identical to their pre-repack hashes: `RouteFYuvProbe.mod` 9,388 B / `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`; `WallB1GateTrace.mod` 4,404 B / `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`; `WallB1FunnelTrace.mod` 4,524 B / `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`; `WallB1Shrink2048MinusH1.mod` 2,460 B / `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`. Evidence: hashes captured before and after repack.

## Gate results

**[Inferred]** The literal command list in `HANDOFF.md` §6 contains 15 selftests; all 15 passed. With the separately requested Wave 56 and selector trace, all 17 core gate commands passed. The requested decoder, teardown Unicorn test, builder checks, and whitespace check also passed. Evidence: fresh command outputs from this pass, using the specified firmware path where applicable.

| Gate | Result |
|---|---|
| `wave40.py selftest` | [Inferred] PASS, 47/47 |
| `wave45.py selftest` | [Inferred] PASS, 26/26 |
| `wave47.py selftest` | [Inferred] PASS, 16/16 |
| `wave48.py selftest` | [Inferred] PASS, 34/34 |
| `wave49.py selftest` | [Inferred] PASS, 37/37 |
| `wave50.py selftest` | [Inferred] PASS, 33/33 |
| `wave51.py selftest` | [Inferred] PASS, 22/22 |
| `wave52.py selftest` | [Inferred] PASS, 29/29 |
| `wave53.py selftest` | [Inferred] PASS, 15/15 |
| `wave54.py selftest` | [Inferred] PASS, 35/35 |
| `wave55.py selftest` | [Inferred] PASS, 21/21 |
| `linux/rt_table.py --selftest` | [Inferred] PASS, 37/37 |
| `linux/diff_dump.py --selftest` | [Inferred] PASS; includes 37/37 `rt_table.py` structural checks |
| `linux/extract_result.py --selftest` | [Inferred] PASS, 6/6 |
| `m3og.py --selftest` | [Inferred] PASS, 0 failures |
| `wave56.py selftest` | [Inferred] PASS, 35/35 |
| `trace_rt_t14_selector.py selftest` | [Inferred] PASS, 66/66 |
| `decode_yuv_probe.py --selftest` | [Inferred] PASS |
| `verify_wall_b1_teardown_trace.py --selftest` | [Inferred] PASS; 26-call matrix, boundary selectors, and ON/OFF lifecycle |
| `build_wall_b1_teardown_trace.py` | [Inferred] PASS: firmware/source/layout, relocation, data, 320 B trampoline, `0x20` B slack, disassembly, branch bounds, and SMOD gates |
| `git diff --check` | [Inferred] PASS after report edits; a supplemental scan found no trailing whitespace in the untracked Wave 126b source/report files |

**Builder note:** [Inferred] All active builder gates passed. Zig clang emitted no `.su` stack-usage file, so the optional stack-usage check was SKIPPED. `ld.lld` warned that `_start` was absent and did not set a start address; the custom module packer and SMOD gates then completed successfully. Evidence: final builder output and module gate.

**Correction:** [Inferred] `.Lcounter_other` sets `r2=8`, outside the tuple discriminator range. Expanded Unicorn assertions prove `0x16`–`0x19` remain on the fast path, increment `cnt_other`, update both last-other fields, and leave tuple storage untouched; each following `0x14`/`0x15` tuple captures the predecessor in `caller_ctx`. The trampoline remains within the unchanged 320 B cap with `0x20` B slack, and no gate threshold changed. Evidence: current assembly, builder output, and final Unicorn output.

## Limits

- **[Inferred]** This work cannot establish live call frequency, real-time concurrency behavior, whether these reads/writes are safe in the camera's runtime context, log retrieval on-device, or any camera recording outcome. Those require operator-run camera evidence and Claude's evidence review. Evidence: all execution here was firmware-byte checking or Unicorn emulation; no camera was operated.
- **[Inferred]** Nothing was flashed or armed on a camera, no USB/service-mode/`sudo`/`--go` action occurred, and no commit was made. No `waveNN.py` or `FINDINGS.md` section was added. Evidence: this pass's command record and worktree review.
