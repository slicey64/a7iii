# Wave 128b — Wall B1 wrapper trace fixes, Unicorn verification, and offline repack

**PIPELINE (binding, HANDOFF.md §7a):** [Inferred] Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are Codex work; experiment design, evidence judgement, and verification stay with Claude. This report records the requested mechanical work for Claude's review.

## Fix and build

- **[Proven-from-firmware]** The builder matched `av-cam.bin` at 18,449,784 bytes with SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; the hook at `0x638e62c0` is stock `2d e9 f8 43` (`push.w {r3,r4,r5,r6,r7,r8,sb,lr}`), and `0x64695f00..0x6469617f` is zero-filled. Evidence: `wall_b1_wrapper_trace_mod/build_wall_b1_wrapper_trace.py` firmware identity, hook, and scratch-window gates.
- **[Inferred]** The tuple admission now uses `r8 < 4` and `r10 < 4` independently, so equal nonzero indices can reach both active and burst slot stores. The packed field is `((r0 & 0x1fff) << 16) | ((r1 & 0xff) << 8) | (r2 & 0xff)`. Evidence: `wall_b1_wrapper_trace_trampoline.S` and the equal-index and 40-case Unicorn checks below.
- **[Inferred]** Header words are `[0] magic`, `[1] total_calls`, `[2] cnt_r1_9_active_t01`, `[3] cnt_r1_9_active_t2`, `[4] cnt_r1_1d`, `[5] reserved`, `[6] active9_latched`, and `[7] burst_latched`. The active counters share one increment path with a 4-byte offset adjustment for `r0 == 2`; the old all-active counter is removed. Evidence: `wall_b1_wrapper_trace.c`, `wall_b1_wrapper_trace_trampoline.S`, and the header assertions in `verify_wall_b1_wrapper_trace.py`.
- **[Inferred]** The final trampoline is 336 bytes (`0x150`), 16 bytes above the 320-byte target and at the allowed hard maximum, with exactly 16 verified zero slack bytes in the scratch window. It contains 125 Thumb instructions, six literals, no calls, and branches to the C4 tail at `0x638e62c4`. The resulting SMOD is 5,128 bytes (5,060 code bytes), FNV-1a `0x783372a4`, SHA-256 `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9`. Evidence: final builder output and module gate.
- **[Inferred]** The final implementation does not use the proposed temporary-stack `ldmia` copy. It builds one tuple in `r0-r7` and conditionally stores that same register tuple to the active and burst banks; the emitted image stays within the 336-byte cap and the verifier checks both destinations and caller state. This is an implementation deviation from the requested `ldmia` shape. Evidence: final `wall_b1_wrapper_trace_trampoline.S`, builder disassembly/size gates, and `verify_wall_b1_wrapper_trace.py`.
- **[Inferred]** Builder source, firmware, overlap, relocation, data, branch-bound, trampoline, and SMOD gates passed. Stack-usage reporting was skipped because this Zig clang build emitted no `.su` file. Evidence: final `build_wall_b1_wrapper_trace.py` output.

## Unicorn verification

- **[Inferred]** Unicorn verified simultaneous latch indices `(1,1)`, `(2,2)`, and `(3,3)`: both latch counters advanced and both corresponding tuples were written. Evidence: `verify_wall_b1_wrapper_trace.py --selftest`.
- **[Inferred]** The 40-case packing matrix covered `r0 ∈ {0,1,2,0x1001,0x1005}`, `r1 ∈ {7,9,0x18,0x1d}`, and `r2 ∈ {0,0xa5}`; each packed word matched the specified mask-and-shift formula, and the header counters matched the new word layout. Evidence: `check_active_count_matrix()` and final selftest output.
- **[Inferred]** Inactive `row[+5]`, `r0=0x1001`, non-`0x0101` state, and `p0<3` rejection cases left both latch sets and all eight slots zero. Four burst calls captured four records; the fifth saturated the latch and only advanced `total_calls`. Evidence: `check_inactive_and_burst_rejections()`, `check_burst_saturation()`, and final selftest output.
- **[Inferred]** Helper-frame checks covered LR endpoints `0x63d44026..0x63d440ea` with `sp14=0x63d44113` and `sp24` capture, the table-1 tail with `sp24=0`, LR `0x638e6353` reading `[sp+0x1c]`, and a non-helper LR with both helper fields zero. Every trampoline case preserved `r0-r12/lr`, caller stack bytes, the replayed push, and `sp_exit = sp_entry - 0x20`. Evidence: `check_helper_frames()`, `trampoline_call()`, and final selftest output.
- **[Inferred]** ON, clean OFF, and timeout OFF lifecycle cases passed. Clean OFF restored the stock hook, observed two stable 50 ms polls, and zeroed the window; timeout OFF restored the hook after 30 polls/1500 ms and preserved scratch. These are modeled syscall and sleep paths. Evidence: `check_lifecycle()` and final selftest output.

## Offline private-kit repack

- **[Inferred]** The rebuilt module was copied to `components/WallB1WrapperTrace.mod`. The private kit now has `MLV2.TAR` 430,080 bytes / SHA-256 `da7d3043816ab1633b476c1f6de381c61c19dee64293317dfb1cd3c3cf20cdd5` and `libJit.so` 17,116 bytes / SHA-256 `f30b83cd725e5678809910b7b54dcadb1196106f3c232ae67f8bca1478fc217d`; the repacker reports a 61-byte digest-only change in `libJit.so`. Evidence: `build_custom_pack.py` output.
- **[Inferred]** `manifest.json` SHA-256 is `222a295b87420e7e369f77b14695d345d8f37fc6b8a378d1932bbc5bc3471726`; `run_a7m3_ram_test.py` SHA-256 is `7fb176e304cfd11e1e87cd18c3c731e84deb4f933580179fa696a309c769d732`. The manifest and runner `PINNED_FILES` entries match the archive and library sizes and hashes. Evidence: offline pin/manifest audit.
- **[Inferred]** All 29 `.mod` archive members byte-match `components/`, including the new wrapper module (5,128 bytes, SHA-256 `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9`). The six protected modules retain their specified SHA-256 values: `RouteFYuvProbe.mod` `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6`; `WallB1GateTrace.mod` `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1`; `WallB1FunnelTrace.mod` `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c`; `WallB1Shrink2048MinusH1.mod` `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`; `WallB1TeardownTrace.mod` `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48`; `WallB1MaskTrace.mod` `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7`. Evidence: archive/component/manifest audit and SHA-256 comparisons.
- **[Inferred]** `fetch_mod_log.py` contains `/tmp_bt/wall_b1_wrapper_trace.log`. Evidence: source-path check at line 45; no camera log fetch was run.

## Gate results

**[Inferred] HANDOFF §6's 15 literal commands all passed**, with `FW` set to the specified `av-cam.bin`:

- **[Inferred]** `wave40.py selftest` — 47/47.
- **[Inferred]** `wave45.py selftest` — 26/26.
- **[Inferred]** `wave47.py selftest` — 16/16.
- **[Inferred]** `wave48.py selftest` — 34/34.
- **[Inferred]** `wave51.py selftest` — 22/22.
- **[Inferred]** `wave52.py selftest` — 29/29.
- **[Inferred]** `wave53.py selftest` — 15/15.
- **[Inferred]** `wave55.py selftest` — 21/21.
- **[Inferred]** `wave49.py selftest` — 37/37.
- **[Inferred]** `wave50.py selftest` — 33/33.
- **[Inferred]** `wave54.py selftest` — 35/35.
- **[Inferred]** `linux/rt_table.py --selftest` — 37/37.
- **[Inferred]** `linux/diff_dump.py --selftest` — PASS; its `rt_table.py` structural checks passed 37/37.
- **[Inferred]** `linux/extract_result.py --selftest` — 6/6.
- **[Inferred]** `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` — PASS, zero failures.

**[Inferred] All four additional requested gates passed:**

- **[Inferred]** `wave56.py selftest` — 35/35.
- **[Inferred]** `trace_rt_t14_selector.py selftest` — 66/66.
- **[Inferred]** `decode_yuv_probe.py --selftest` — PASS.
- **[Inferred]** `verify_wall_b1_wrapper_trace.py --selftest` — PASS, including the cases listed above.
- **[Inferred]** `git diff --check` and the whitespace/conflict scan of the report, handoff, builder, C source, assembly, and verifier passed after the updates. Evidence: final check command output.

## Limits and scope

- **[Inferred]** This offline build and Unicorn model cannot show live hook reachability, actual camera register/stack traffic, runtime cache behavior, real drain timing or quiescence, logger output on camera, or recording behavior. A camera-confirmed run would be required for those results.
- **[Inferred]** No camera, service mode, USB, `sudo`, `--go`, firmware write, or flash was used, and no commit was made. No `waveNN.py` or `FINDINGS.md` section was added. Evidence: command record and focused worktree review.
