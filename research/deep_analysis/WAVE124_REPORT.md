# Wave 124 — Wall B1 gate trace build and Route F YUV probe fix

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking, Codex does the doing. Disassembly, decompilation, helper C, builds and hash pinning are Codex's work. Experiment design, evidence judgement and verification stay with Claude. This rule applies to this report and handoff.

## Scope and confirm gates

- **[Proven-from-firmware]** The image used was FW 4.04 at base 0x635c6000, size 18,449,784 bytes, SHA-256 e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7. Evidence: build identity gates in both module builders and the configured image path.
- **[Proven-from-firmware]** Track 1a passed for the exact 0x64695f00..0x6469617f window: the full GOT census reported 29,540 loader rows and 9,907 distinct slots, with no slot value in the window; PIC-map reported 111,335 PC-relative resolutions and 36,034 targets, none in the window; all 640 image bytes are zero. The observed slot value 0x646961a0 is above the end. Evidence: read-only gotxref.py, picmap.py, picxref.py scans and static image-byte check.
- **[Proven-from-firmware]** Track 1b passed: recscan copy/fill traces and the reviewed writers 0x636bb510, 0x63bfe8dc and 0x63a873ec show no destination range entering the window. The 0x636bb510 copy at 0x64695c10..0x64695c27 ends below it; 0x63bfe8dc's copy to 0x64694fd5 has length 0x1e8; the two 0x63a873ec fills start at 0x646961a0 and 0x646963a0, both above the window. Evidence: recscan.py copies/fill census and disassembly/dataflow review of the listed functions.
- **[Inferred]** Both requested confirm-gates returned PASS, so the build step proceeded under the brief's stop rule. Evidence: Track 1a and Track 1b command outputs recorded for this wave.

## RouteFYuvProbe.mod and decoder

- **[Inferred]** The probe source now opens one /dev/mem descriptor per lifecycle, maps each distinct physical page once in a 64-entry page cache, and reuses cached mappings for dump reads. Evidence: route_f_yuv_probe_mod/route_f_yuv_probe.c and its builder source-contract checks.
- **[Inferred]** MIDREC_SOURCE_ADDRESSES[0..28] remains unchanged, and the logger emits all 29 words in 10+10+9-word lines. The decoder selftest checks the three-line form. Evidence: route_f_yuv_probe_mod/build_route_f_yuv_probe.py source gate and scripts/decode_yuv_probe.py --selftest.
- **[Inferred]** Required dump sites for manager_row_14, manager_row_15, manager_row_1a, cached_mode_row_profile1 and apl_dma_ports are present and produce map status fields. Their real /dev/mem mapping success remains unverified because the device was not accessed. Evidence: builder source-contract checks; no runtime camera log was collected.
- **[Inferred]** Final offline build passed firmware identity, source/scratch, trampoline-size, relocation, stack, SMOD header, branch and entry gates. Maximum checked frame was 64 bytes and checked total stack was 520 bytes. Evidence: build_route_f_yuv_probe.py final output.
- **[Inferred]** An earlier probe build also failed the builder's source-contract check during the refactor. The builder now explicitly checks for one /dev/mem open, page-cache reuse, complete 10-word-line emission, required dump sites and map-status fields; these checks assert the requested behavior and were not removed or weakened. Evidence: initial/final build outputs and source checks in build_route_f_yuv_probe.py.
- **[Inferred]** An initial unchanged stack check rejected the first implementation at 2,536 total frame bytes; the scratch buffers were moved to static writable image data, and the original stack gate then passed at 64/520 bytes. The gate was not weakened. Evidence: initial and final build output plus the final builder stack check.
- **[Inferred]** The decoder selftest passed. Evidence: python3 -I -B research/deep_analysis/scripts/decode_yuv_probe.py --selftest.

## WallB1GateTrace.mod

- **[Proven-from-firmware]** The stock LE u32 at 0x63777824 is 0xb0044628 and the hook continuation is 0x63777828. Evidence: static image identity and instruction checks in wall_b1_gate_trace_mod/build_wall_b1_gate_trace.py.
- **[Inferred]** The builder prechecks the stock instruction and requires all 0x280 candidate bytes to be zero. The module source implements the requested layout: 0x20-byte header at 0x64695f00, ten 0x20-byte tuples from 0x64695f20, a 0x120-byte trampoline at 0x64696060, and an untouched 0x20-byte guard at 0x64696180. It records first-three nonzero-r5 and stalled-code-0 tuples plus a four-entry ring. Evidence: wall_b1_gate_trace_mod source and builder checks.
- **[Inferred]** The emitted trampoline is 260 bytes, fits the 288-byte allowance, and is placed on the pre-cleared 0x64696000 page. Its hook branch encodes as 0x941cf31e; its tail branch decodes to 0x63777828. Evidence: final builder layout, branch-range and instruction-disassembly gates.
- **[Inferred]** The source uses a single aligned 32-bit hook store followed by dmb sy; OFF logs the live hook word, restores 0xb0044628 with an aligned store and dmb sy, drains twice at 50 ms intervals, compares the full trampoline, scans slack, dumps records, then zeroes the 0x280 bytes. No self-check is present in the trampoline. Evidence: wall_b1_gate_trace_mod/wall_b1_gate_trace.c and builder source gates.
- **[Inferred]** The overlap gate marks WallB1GateTrace mutually exclusive with RouteFStage3B1b, VcdPatch2304 and RouteFStage3B2, and disjoint from RouteFYuvProbe. Evidence: interval checks in wall_b1_gate_trace_mod/build_wall_b1_gate_trace.py.
- **[Inferred]** Final offline build passed firmware identity, hook/window, overlap, source-contract, C/ASM/ELF relocation, empty bss/data, stack, trampoline, direct-branch and SMOD gates. The checked maximum lifecycle frame was 176 bytes; the trampoline contained 108 Thumb instructions; the resulting module was 4,404 bytes. Evidence: build_wall_b1_gate_trace.py final output.
- **[Inferred]** The module's arm/off lifecycle and trampoline passed the requested Unicorn verification: r5 values 0, 2, 4 and 99; bucket/latch/ring behavior; stock epilogue register and SP effects; return to 0x63777828; 12 consecutive LDREX/STREX calls with monotonic indices, latch saturation and ring wrap; byte-exact stock restore; two drain reads; full trampoline readback; slack scan; and zeroing. This is emulation, not camera evidence. Evidence: wall_b1_gate_trace_mod/verify_wall_b1_gate_trace.py --selftest output.

## Gate suite

**[Inferred]** The final complete run used the configured FW image. The first invocations of wave40/wave45 had setup errors because FW was unset, and wave48 skipped its firmware-dependent portion; those were rerun with FW set. No assertion gate remained red. Evidence: initial and corrected selftest outputs.

| Gate | Final result |
|---|---|
| wave40 | [Inferred] PASS, 47/47. Evidence: wave40.py selftest with FW set. |
| wave45 | [Inferred] PASS, 26/26. Evidence: wave45.py selftest with FW set. |
| wave47 | [Inferred] PASS, 16/16. Evidence: wave47.py selftest. |
| wave48 | [Inferred] PASS, 34/34. Evidence: corrected wave48.py selftest with FW set. |
| wave49 | [Inferred] PASS, 37/37. Evidence: wave49.py selftest. |
| wave50 | [Inferred] PASS, 33/33. Evidence: wave50.py selftest. |
| wave51 | [Inferred] PASS, 22/22. Evidence: wave51.py selftest. |
| wave52 | [Inferred] PASS, 29/29. Evidence: wave52.py selftest. |
| wave53 | [Inferred] PASS, 15/15. Evidence: wave53.py selftest. |
| wave54 | [Inferred] PASS, 35/35. Evidence: wave54.py selftest. |
| wave55 | [Inferred] PASS, 21/21. Evidence: wave55.py selftest. |
| wave56 | [Inferred] PASS, 35/35. Evidence: wave56.py selftest. |
| linux/rt_table.py | [Inferred] PASS, 37/37. Evidence: --selftest output. |
| linux/diff_dump.py | [Inferred] PASS; output also reported 37/37 rt_table structural checks. Evidence: --selftest output. |
| linux/extract_result.py | [Inferred] PASS, 6/6. Evidence: --selftest output. |
| m3og.py | [Inferred] PASS, zero failed. Evidence: --selftest output from the configured venv. |
| scripts/trace_rt_t14_selector.py | [Inferred] PASS, 66/66. Evidence: selftest with FW set. |
| scripts/decode_yuv_probe.py | [Inferred] PASS. Evidence: --selftest output. |
| scripts/picmap.py | [Inferred] PASS. Evidence: selftest output. |
| scripts/picxref.py | [Inferred] PASS. Evidence: selftest output. |
| scripts/gotxref.py | [Inferred] PASS. Evidence: selftest output. |
| scripts/recscan.py | [Inferred] PASS, 15/15. Evidence: selftest output. |

## Pins and package

- **[Inferred]** RouteFYuvProbe.mod is 9,388 bytes, SHA-256 2eeb59c4124dd279eafa1827f7221ca98b69172f91f6a9109950ee9dace026d6. Evidence: sha256sum and stat on research/deep_analysis/RouteFYuvProbe.mod.
- **[Inferred]** WallB1GateTrace.mod is 4,404 bytes, SHA-256 dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1. Evidence: sha256sum and stat on research/deep_analysis/WallB1GateTrace.mod.
- **[Inferred]** Refreshed MLV2.TAR is 409,600 bytes, SHA-256 b84b34cdbbff1a41c19b46bdf51ec02938e59c3706885c45f8d7ef5b5f4d8323. The RouteFYuvProbe.mod and WallB1GateTrace.mod archive members each byte-match the corresponding standalone module and hashes above. Evidence: tar member extraction/comparison and SHA-256 checks in the offline private bundle.
- **[Inferred]** scripts/fetch_mod_log.py includes /tmp_bt/wall_b1_gate_trace.log. Evidence: DEFAULT_PATHS in that script.

## Operator sequence and limits

- **[Inferred]** Pending operator sequence from the supplied brief: Clip 1 is stock plus hook plus probe; ON order is hook while 0x641ef4f4 equals 2, then probe; OFF order is probe, then hook. Clip 2 uses the same boot and order hook → 28-target shrink → probe; OFF order is probe → shrink → hook. This sequence was not run.
- **[Inferred]** Nothing was armed, no camera was touched, no service mode/USB/sudo action occurred, no firmware was flashed, and no live .text was written. Evidence: offline build/test commands and task scope.
- **[Inferred]** This work cannot show the live map success of the YUV dumps, actual hook call rate or r5 distribution, whether r7 is stale on a live call, what tuples a camera run would record, or the shrink's runtime effect. Those require operator-collected camera evidence and Claude's evidence review. Evidence: no camera run was performed; results here are static checks, builds, and Unicorn emulation.
- **[Inferred]** No waveNN.py, FINDINGS.md section, or commit was added. Evidence: requested scope and final worktree review.
