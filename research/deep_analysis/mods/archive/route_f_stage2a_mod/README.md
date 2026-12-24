# Route F Stage 2A

## Pipeline (binding)

Claude does the thinking, Codex does the doing. Disassembly, decompilation,
helper C, builds, and hash pinning are Codex's work. Experiment design,
evidence judgement, and verification stay with Claude. The operator runs the
camera.

## Target and binary pins

- [Proven-from-firmware] The supplied 4.04 `av-cam.bin` is 18,449,784 bytes
  with SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  Evidence: `test_route_f_stage2a_unicorn.py` checks the file size, digest,
  LIRO header, twelve retained words, VT slot, and zero window.
- [Proven-from-firmware] The supplied `libmpr.so` is 12,516,292 bytes with
  SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`.
  Its stock word at file offset `0x85d7d4` is `0x800b6370`.
  Evidence: the same pinned-binary test.
- [Proven-from-firmware] The twelve retained `.rodata` words at VAs
  `0x63e34058`–`0x63e3424c` and `0x63e389f0`–`0x63e38ab8` hold
  `0x08700f00` in that image. Evidence: the per-address checks in
  `test_route_f_stage2a_unicorn.py`.
- [Inferred] The target `0x08700cc0` represents the requested width-only
  `3264x2160` probe. Offline evidence does not show that the camera selects
  these `st=4` rows or that the encoded raster uses that width. Evidence: the
  requested target values and offline emulation only.

## Retained and omitted targets

| Target | Operation | Evidence |
|---|---|---|
| Twelve `.rodata` words listed above | `0x08700f00 -> 0x08700cc0` | [Proven-from-firmware] Stock value; [Inferred] target meaning. The harness checks both. |
| VT slot PA `0x046a8650` | `0x636b12e5 -> 0x64695d01` | [Proven-from-firmware] Stock value and zero window; [Inferred] runtime hook behavior. The harness checks both. |
| `libmpr.so` offset `0x85d7d4` | `0x800b6370 -> 0x800b634c` | [Proven-from-firmware] Stock word; [Inferred] target behavior. The harness checks both. |
| DMM PAs `0x03de8ed8`, `0x03de8ee0`, `0x03de8f80`, `0x03de8f88`, `0x03de9028`, `0x03de9030` | Omitted | [Proven-from-firmware] Stock words are `0x00000f00`; [Inferred] omitting them avoids changing the live 3840-wide DMM producer. Evidence: stock binary checks and the supplied k9 design rationale. |
| Slot 1 PAs `0x0433a378`, `0x0433a380` | Omitted | [Proven-from-firmware] Image words are zero; [Inferred] omitting them avoids changing the shared Standby 4K EE descriptor. Evidence: stock binary checks and the supplied k9 design rationale. |

- [Proven-from-firmware] `STAGE2_STUB[20]` is byte-identical to the array in
  `route_f_stage2_mod/route_f_stage2.c`. Evidence: the Stage 2A harness parses
  both C sources and compares all 20 words; it then checks disassembly and
  four Thumb emulation cases.
- [Inferred] The stub retains the k8 behavior: it records eight scratch words,
  changes a matching 3840x2160 width halfword to 3264, leaves 1920x1080 alone,
  handles null pointers, preserves `r0`–`r4`, `sp`, and `lr`, then chains to
  `0x636b12e4`. Evidence: `test_route_f_stage2a_unicorn.py` disassembly and
  Thumb-mode emulation.

## Lifecycle

- [Inferred] `route_f_stage2a_life(int on)` is the shared ON/OFF SMOD v2 entry;
  the module has `bss=0` and `hooks=0`. Evidence: source, builder checks, and
  packed header checks.
- [Inferred] ON checks the one-byte `G+0x3c` guard, all twelve retained words,
  the VT slot, the `0x140` zero window when the VT slot is stock, and mapped
  `libmpr.so` before writing. It then writes rows, the stub, and VT in that
  order; an unmapped `libmpr.so` returns `1`. Evidence: C lifecycle code and
  refusal/order cases in the Unicorn harness.
- [Inferred] OFF restores VT first, logs all eight scratch words without
  changing scratch, clears the 80-byte stub, restores the twelve rows, and
  restores `libmpr.so` when mapped. Evidence: C lifecycle code and the byte
  comparison/order case in the harness.
- [Inferred] The harness checks `O_RDWR|O_SYNC`, ARM EABI `pread64`/`pwrite64`
  register use and short I/O, rollback, refusal paths, idempotence, long maps
  lines, and that ON/OFF do not access any of the eight omitted PAs. Evidence:
  the syscall interceptors and lifecycle cases in `test_route_f_stage2a_unicorn.py`.
- [Inferred] Three separate emulated standby states pass ON and OFF: stock
  values; Slot 1 live as `0x08700f00`/`0x0f000001`; and Slot 1 zero with DMM
  words already `0x00000cc0`. Evidence: the standby sensitivity cases in the
  harness.

## Build and verification

Run from `research/deep_analysis`:

```sh
open_gate_mod/.venv/bin/python -I route_f_stage2a_mod/build_route_f_stage2a.py
open_gate_mod/.venv/bin/python -I route_f_stage2a_mod/test_route_f_stage2a_unicorn.py
```

- [Inferred] Build output for `build/RouteFStage2A.mod`: size and SHA-256 to be
  pinned after the requested build. Evidence: `build_route_f_stage2a.py` output.
- [Inferred] Offline emulation cannot establish that the camera selects the
  `st=4` rows, that 3264 survives to the encoded raster, or that recording is
  stable. Evidence: no camera result is part of this module's tests.
- [Inferred] No firmware is modified or flashed by this helper. Its writes are
  modeled `/dev/mem` operations in Unicorn; the operator runs any camera test.
  Evidence: the Unicorn syscall harness and the task constraints.
