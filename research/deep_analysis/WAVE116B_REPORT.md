# Wave 116b — build, stage, and gates

## Result

- [Inferred] `RouteFYuvProbe.mod` is 8,040 bytes, SHA-256
  `ea2561b16473a1de4179b534666dcdab473498328dab696a7284f1d49d8b5c19`.
  Evidence: final standalone builder output and SHA-256.
- [Inferred] `WallB1TextImm.mod` is 2,452 bytes, SHA-256
  `5458340be7598dcdd065d376d4c044d4b0bb5ca2c0781900239948ea2e1347a1`.
  Evidence: final standalone builder output and SHA-256.
- [Inferred] The already-staged `WallB1Shrink2048MinusH1.mod` is 2,460 bytes,
  SHA-256 `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`.
  Evidence: standalone SHA-256 and preservation check against the prior bundle.
- [Inferred] The staged archive is 409,600 bytes, SHA-256
  `6c7b0fd9c996137939537b06a8dbff7825909844dd2c058cc8d54a5925f4542b`;
  `libJit.so` is 17,116 bytes, SHA-256
  `066726784f47bebdcae22a9f848251a7b543308a817c9bf85d1601b3a0d957bf`.
  Evidence: `build_custom_pack.py` output and successful `verify_bundle()`.
- [Inferred] The bundle's `RouteFYuvProbe.mod` and `WallB1TextImm.mod` members
  byte-match the standalone modules, and all 22 pre-existing `.mod` members
  other than the replaced probe were preserved byte-for-byte. Evidence:
  archive member comparison and module preservation gate after staging.
- [Inferred] The private bundle at
  `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`
  has refreshed `MLV2.TAR`, `libJit.so`, `manifest.json`, launcher digest, and
  runner pins. Evidence: `build_custom_pack.py` output and `verify_bundle()`.

## Probe layout and capture list

- [Inferred] `WINDOW_SIZE=0x200`, `SCRATCH_OFF=0x300`,
  `TRAMP_OFFSET=0xe8`, and `TRAMP_CAPACITY=0x118`. The built trampoline is
  `0xa0` bytes, leaving `0x78` bytes (120 bytes) of headroom. `TRAMP_VA` is
  `0x646963e8`; the ON hook value is `0x646963e9`. Evidence: C and builder
  constants, passing layout gate, and final trampoline disassembly.
- [Proven-from-firmware] The full window `0x64696300..0x646964ff` is within
  zero-fill range `0x64045400..0x64696c00`. Evidence: pinned firmware range
  recorded in the Wave 116b brief and the build's zero-fill bound check.
- [Inferred] The expanded window is disjoint from the three registered
  overlays. Exact scratch-gate output:

  ```text
  Scratch gate PASS: 0x64696300..0x646964ff is disjoint from RouteFStage3B1b, VcdPatch2304, RouteFStage3B2 and inside firmware zero-fill 0x64045400..0x64696bff
  ```

  Evidence: the builder's `OVERLAY_RANGES` gate.
- [Inferred] ON checks all `0x200` bytes for zero and reports the first dirty
  byte; `zero_window()` and `window_is_zero()` both size from `WINDOW_SIZE`.
  Evidence: C loops and the passing source gate.
- [Inferred] OFF dumps each complete `0xac`-byte cached row at `0x641f06cc`
  and `0x641f0778`. The first 16 mid-REC addresses retain their original
  indices; indices 16 and 17 append `0x641f0738` and `0x641f07e4`. Evidence:
  source address array, OFF dump calls, and decoder selftest.

[Inferred] Mid-REC source addresses by index. Evidence: `MIDREC_SOURCE_ADDRESSES`
in the probe C source and matching builder/decoder order gates.

| Index | VA | Index | VA |
|---:|---:|---:|---:|
| 0 | `0x64653a20` | 9 | `0x641ef784` |
| 1 | `0x64653a78` | 10 | `0x641ef7b4` |
| 2 | `0x64653b18` | 11 | `0x641ef7bc` |
| 3 | `0x641f082c` | 12 | `0x64653a24` |
| 4 | `0x641f0830` | 13 | `0x641ef4f4` |
| 5 | `0x641f0844` | 14 | `0x641ef50c` |
| 6 | `0x641f0850` | 15 | `0x641f099c` |
| 7 | `0x641f0884` | 16 | `0x641f0738` |
| 8 | `0x641ef77c` | 17 | `0x641f07e4` |

## Text-immediate module

- [Proven-from-firmware] The builder verified pinned firmware SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` and
  decoded all three stock `mov.w` instructions. The stock-to-patched four-byte
  values are `0x63779132: 4ff40772 -> 4ff40072`,
  `0x6377916a: 4ff48762 -> 4ff48062`, and
  `0x637779a8: 4ff48762 -> 4ff48062`. Evidence: pinned-image byte checks and
  Capstone disassembly in `build_wall_b1_text_imm.py`.
- [Inferred] ON logs all four bytes at every site, completes all three exact
  stock checks before writing, changes only byte `VA+2`, reads back all four
  bytes, and rolls back after a failed readback. OFF accepts only full stock or
  patched instructions, restores the byte, and verifies exact stock bytes.
  Evidence: `wall_b1_text_imm.c` and its source contract gate.
- [Inferred] The module performs no cache maintenance and logs to
  `/tmp_bt/wall_b1_text_imm.log`. Evidence: source gate and build output.

## Single-clip operator sequence

[Inferred] This is the requested sequence for one cold boot; it is an operator
handoff, not a camera run performed here. Evidence: task scope and module
lifecycle log strings.

1. Start from a clean cold boot with the prior Wall B, Wall A, VCD, and Route F
   modules OFF. Select Movie, Full Frame 4K24p XAVC-S.
2. Turn ON **Wall B1 Shrink 2048 Minus H1**. Expect
   `apl_templates=patched targets=28`, `precheck=PASS all_stock`, and
   `armed=PASS`. Evidence: `wall_b1_shrink2048_minus_h1.c`.
3. Turn ON **Wall B1 Text Imm**. Expect these full-byte lines, then aggregate
   precheck and armed lines:

   ```text
   wall_b1_text_imm on_precheck site=00000000 va=63779132 bytes=4ff40772
   wall_b1_text_imm on_precheck site=00000001 va=6377916a bytes=4ff48762
   wall_b1_text_imm on_precheck site=00000002 va=637779a8 bytes=4ff48762
   wall_b1_text_imm precheck=PASS all_stock
   wall_b1_text_imm armed=PASS edits=3 cache_maintenance=none
   ```

   Evidence: `wall_b1_text_imm.c` site logger and precheck path.
4. Turn ON **Route F YUV Trace** last. Expect
   `route_f_yuv_probe_on precheck_window_bytes=0x00000200`,
   `route_f_yuv_probe_on precheck=PASS hook_stock scratch_zero`,
   `route_f_yuv_probe_on armed_hook=0x646963e9`, and
   `route_f_yuv_probe_on armed=PASS geometry_writes=0`. Evidence: probe C log
   strings and successful layout/trampoline gates. The old operator value
   `0x646963e1` is superseded by `0x646963e9`.
5. Record one short clip on the first REC of the boot, then stop recording.
6. Turn OFF in reverse order: **Route F YUV Trace**, **Wall B1 Text Imm**,
   then **Wall B1 Shrink 2048 Minus H1**. Expect probe
   `hook_after=0x63d5f031` and scratch-zero status; text
   `precheck=PASS stock_or_patched` and `status=PASS stock_restored`; shrink
   `precheck=PASS stock_or_patched` and `status=PASS stock_restored`. The
   probe may report `status=INCOMPLETE ... scratch_zero` if no packet latches;
   it still performs the OFF dumps. Evidence: each module's OFF lifecycle.
7. Fetch the logs after all three modules are OFF. Claude evaluates the
   captured evidence; the module build does not assign packet semantics or
   camera outcomes.

## Gates

- [Inferred] Probe builder: source and scratch gates PASS; firmware pin and
  stock dispatch trace PASS; relocation gates PASS; stack gate PASS at 224 B
  maximum frame; trampoline PASS at 160 B with balanced stack; ABI/latch/source
  gates PASS; 14 internal branches and one stock call with no out-of-bounds
  target; SMOD header and 223-branch gate PASS. Evidence: final builder output.
- [Inferred] Text-immediate builder: all three pinned stock instructions PASS;
  source contract PASS; object and ELF relocation gates PASS; `.bss=0`,
  `.data=0`; stack gate PASS at 176 B; 61 direct transfers in bounds; SMOD
  gate PASS. Evidence: final builder output.
- [Inferred] `decode_yuv_probe.py --selftest` PASS. Evidence: selftest output.
- [Inferred] Handoff §6 and requested additional suites: `wave40` PASS 47/47;
  `wave45` PASS 26/26; `wave47` PASS 16/16; `wave48` PASS 34/34;
  `wave49` PASS 37/37; `wave50` PASS 33/33; `wave51` PASS 22/22;
  `wave52` PASS 29/29; `wave53` PASS 15/15; `wave54` PASS 35/35;
  `wave55` PASS 21/21; `wave56` PASS 35/35; `trace_rt_t14_selector.py`
  PASS 66/66. Evidence: each selftest output.
- [Inferred] Linux `rt_table.py --selftest` PASS 37/37,
  `diff_dump.py --selftest` PASS, `extract_result.py --selftest` PASS 6/6,
  and `m3og.py --selftest` PASS with 0 failures. Evidence: each suite output.
- [Inferred] The first gate invocation omitted `FW`, causing Waves 40 and 45
  to exit with “set FW to av-cam.bin”; Wave 48 also skipped static gates. After
  setting the pinned firmware path, Waves 40 and 45 passed. The parallel Wave
  48 run still reported a static skip, so Wave 48 was run directly with `FW`
  and passed all 34 checks. These were invocation issues, not gate edits or
  gate failures. Evidence: command outputs; no gate definition was changed.

## Limits and pipeline

- [Inferred] This is build and staging evidence only. It cannot show that the
  edits execute on the camera, whether stale RTOS I-cache lines make the text
  changes a silent no-op, what the canary values will be, or whether a clip's
  encoded geometry changes. Evidence: no module was armed and no camera script
  or recording was run.
- [Inferred] Pipeline (binding): Claude owns experiment design, evidence
  judgement, and verification; Codex owns disassembly, decompilation, helper C,
  builds, and hash pinning. The operator runs the camera. This work ends at
  built, pinned, gated code and this written report.
