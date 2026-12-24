# Wall B1 Text Imm

## Build result

- [Proven-from-firmware] The builder verified the three stock instructions
  against pinned `av-cam.bin` SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` and
  disassembled each as the expected `mov.w r2, #imm`. Evidence:
  `build_wall_b1_text_imm.py` stock-byte and Capstone gates.
- [Proven-from-firmware] The three source sites are `0x63779132`
  (`4f f4 07 72` → `4f f4 00 72`), `0x6377916a`
  (`4f f4 87 62` → `4f f4 80 62`), and `0x637779a8`
  (`4f f4 87 62` → `4f f4 80 62`). Each patch changes only byte `VA+2`.
  Evidence: pinned-image bytes and `TEXT_IMM_SITES` source gate.
- [Inferred] `WallB1TextImm.mod` is 2,452 bytes with SHA-256
  `5458340be7598dcdd065d376d4c044d4b0bb5ca2c0781900239948ea2e1347a1`.
  The build passed relocation, empty `.bss`/`.data`, stack, branch, and SMOD
  header gates. Evidence: build output and standalone module hash.

## Runtime guard and limits

- [Inferred] ON reads and logs all four bytes at all three sites, then refuses
  every write unless all three exact four-byte values match stock. It writes
  only the immediate byte, checks each full four-byte instruction, and rolls
  back to the prior byte values after a readback failure. OFF accepts only the
  exact stock or patched four-byte forms, restores the immediate byte, and
  verifies all three exact stock instructions. Evidence:
  `wall_b1_text_imm.c` lifecycle and source contract gate.
- [Inferred] The log path is `/tmp_bt/wall_b1_text_imm.log`. Expected ON
  markers are `precheck=PASS all_stock` and
  `armed=PASS edits=3 cache_maintenance=none`; expected OFF markers are
  `precheck=PASS stock_or_patched` and `status=PASS stock_restored`. Each site
  line logs the full four-byte value on precheck and readback. Evidence: C log
  strings and four-byte logger.
- [Inferred] The module performs no cache maintenance. A stale RTOS L1
  instruction-cache line may therefore make a write appear to have no effect;
  the companion `RouteFYuvProbe` captures both cached rows for comparison.
  Evidence: absence of cache-maintenance operations in the source and the
  Wave 116 canary brief. No cache result has been observed on camera.
- [Inferred] This is a static build only. It cannot establish whether the
  edited instructions execute on the target path, whether the RTOS instruction
  cache uses the new bytes, or whether any downstream recording geometry
  changes. Evidence: no runtime log or camera capture is part of this build.

## Pipeline

[Inferred] Pipeline (binding): Claude owns experiment design, evidence
judgement, and verification; Codex owns disassembly, decompilation, helper C,
builds, and hash pinning. This split applies to any handoff that uses this
module.
