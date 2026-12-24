# Route F Stage 2

## Pipeline (binding)

Claude does the thinking, codex does the doing. Disassembly, decompilation,
helper C, builds and hash pinning are Codex's work. Experiment design, evidence
judgement and verification stay with Claude. The operator runs the camera.

## Binary pins and targets

- [Proven-from-firmware] The tested A7 III 4.04 `av-cam.bin` is 18,449,784 bytes
  with SHA-256
  `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`.
  `test_route_f_stage2_unicorn.py` verifies its LIRO header, all 18 stock words,
  stock VT slot, zeroed `0x140`-byte stub window, and zero `G+0x3c` byte.
- [Proven-from-firmware] The tested `libmpr.so` is 12,516,292 bytes with
  SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`.
  The test verifies stock word `0x800b6370` at file offset `0x85d7d4`.
- [Proven-from-firmware] The 18 firmware words below contain the stated stock
  values in the pinned image. Evidence: the stock-binary checks in
  `test_route_f_stage2_unicorn.py`.
- [Inferred] The target values are the requested width-only `3264x2160` probe
  for stock `st=4`; this offline work does not show that the camera selects
  these rows or records a 3264-pixel-wide image. Evidence: the supplied k8
  brief, the patch table below, and Unicorn emulation only.

| Firmware VAs | Stock word | Target word | Role |
|---|---:|---:|---|
| `0x63e34058`–`0x63e3424c`, six `config_start_param_avc` words | `0x08700f00` [Proven-from-firmware] | `0x08700cc0` [Inferred] | rows 0–5, `+0x04` [Inferred] |
| `0x63e389f0`–`0x63e38ab8`, six `create_ch` words | `0x08700f00` [Proven-from-firmware] | `0x08700cc0` [Inferred] | rows 0–5, `+0x18` [Inferred] |
| `0x63de8ed8`, `0x63de8ee0`, `0x63de8f80`, `0x63de8f88`, `0x63de9028`, `0x63de9030` | `0x00000f00` [Proven-from-firmware] | `0x00000cc0` [Inferred] | DMM idx-4, `+0x00`/`+0x08` [Inferred] |

- [Proven-from-firmware] The `libmpr.so` stock word is `70 63 0b 80` at offset
  `0x85d7d4`. Evidence: the pinned library and the stock-binary check.
- [Inferred] The requested in-process target word at that offset is
  `0x800b634c` (bytes `4c 63 0b 80`). Evidence: the supplied k8 brief and the
  lifecycle tests.
- [Inferred] Slot 1 word `0x6433a378` is guarded as
  `0x08700f00 -> 0x08700cc0`; word `0x6433a380` changes only its upper halfword
  from `0x0f00` to `0x0cc0` and preserves its runtime low 16 bits. Evidence:
  `route_f_stage2.c` and lifecycle cases in the Unicorn harness.
- [Proven-from-firmware] The pinned image has `0x636b12e5` at
  `vt_sfmc_timing[2]` (`VA 0x646a8650`) and a zero-filled `PA 0x04695d00` through
  `0x04695e3f` window. Evidence: the pinned image checks in
  `test_route_f_stage2_unicorn.py`.

## Lifecycle behavior

- [Inferred] `route_f_stage2_life(int on)` uses the one-argument SMOD v2 ABI,
  with ON and OFF sharing the entry, zero BSS and zero hooks. Evidence: the C
  entry declaration, build command, packed header, and build checks.
- [Inferred] ON reads the `G+0x3c` guard as one byte and refuses unless it is
  zero. It prechecks every firmware target and the mapped `libmpr.so` word
  before its first write; a missing `libmpr.so` mapping is logged and returns
  `1` after the firmware targets are applied. Evidence: `route_on()` and
  lifecycle/refusal cases in the Unicorn harness.
- [Inferred] ON writes and verifies the 18 `.rodata` words and two Slot-1
  words, writes and verifies the 80-byte Thumb stub, re-reads all targets, and
  publishes the VT slot last. Any firmware write/readback, post-write guard, or
  `libmpr.so` patch failure attempts rollback. Evidence: `route_on()`,
  `rollback_on()`, and rollback/order cases in the Unicorn harness.
- [Inferred] OFF restores the VT slot first, logs all eight scratch words,
  clears only the 80-byte stub, restores Slot 1 and the 18 `.rodata` words, and
  restores `libmpr.so` when it is mapped. The scratch record remains unchanged;
  Slot 1 word `0x6433a380` keeps its current low 16 bits. Evidence:
  `route_off()` and the byte-comparison/off-order Unicorn case.
- [Inferred] After a live stub call, a new ON in the same runtime will fail the
  full `0x140`-byte zero-window check because OFF intentionally preserves the
  nonzero scratch record. Evidence: `route_off()`, `route_on()`, and the
  scratch-preservation/dirty-window Unicorn cases.
- [Inferred] `/dev/mem` `pread64` and `pwrite64` use `sc6` with `r3=0`,
  `(r4,r5)=(PA,0)`, full partial-transfer loops, and `O_RDWR|O_SYNC`. Evidence:
  the syscall helpers in `route_f_stage2.c` and the Unicorn syscall harness,
  which forces short transfers and checks the argument registers.
- [Inferred] The `/proc/self/maps` parser streams long lines, resolves an
  executable `libmpr.so` mapping only when the requested file offset and four
  bytes fit the mapping, and uses RWX/cacheflush/RX around the in-process word
  patch. Evidence: `find_libmpr_self()`, `libmpr_patch()`, and the long-line,
  offset-guard, and lifecycle Unicorn cases.

## Build and verification

Build from `research/deep_analysis` with:

```sh
open_gate_mod/.venv/bin/python -I route_f_stage2_mod/build_route_f_stage2.py
open_gate_mod/.venv/bin/python -I route_f_stage2_mod/test_route_f_stage2_unicorn.py
```

- [Inferred] `build/RouteFStage2.mod` is 27,048 bytes with SHA-256
  `01f74286c225046f26ee70c664cd36de6d5575a6a77320bdbe9925b3d9771dab`.
  The object and ELF have zero forbidden relocations, empty/absent `.bss` and
  `.data`, maximum reported stack frame 928 bytes, and the packed module has
  `hooks=0`, `bss=0`. Evidence: `build_route_f_stage2.py` checks and its build
  output.
- [Inferred] The new Unicorn test passes 13/13 check groups. It covers the
  pinned stock binaries, required stub disassembly and Thumb emulation, ON/OFF,
  short I/O, ARM EABI offsets, guards, idempotence, rollback, mapped and
  unmapped `libmpr.so`, and long maps lines. Evidence: the selftest output.
- [Inferred] Regression passes: RouteFCanary 10 checks, Step3ADump 10 checks,
  LibmprTrace 13 checks, and OpenGateProbe 19 checks. Evidence: each module's
  Unicorn selftest output from this run.
- [Inferred] HANDOFF §6 and the two required newer gates were run with `FW`
  set to the pinned `av-cam.bin`. Passing results were Wave 40 (47), 45 (26),
  47 (16), 48 (34), 51 (22), 52 (29), 53 (15), 54 (35), 55 (21), 56 (35),
  `trace_rt_t14_selector.py selftest` (66), `linux/rt_table.py` (37),
  `linux/diff_dump.py` (including the 37 `rt_table` gates),
  `linux/extract_result.py` (6), and `m3og.py --selftest` (0 failed).
  Evidence: the individual gate outputs from this run.
- [Inferred] Two gates were red in this run and were left unchanged: Wave 49
  exited during its selftest with `TypeError: ... bytes-like object ...
  NoneType` while reading `rt_t40`; Wave 50 reported one failed classification
  gate (`every e25 disagreement is one of exactly two kinds`, 2 table-ahead
  and 4 drive-ahead among 7). Evidence: the Wave 49 traceback and Wave 50
  selftest output. No gate was edited or weakened.

## Limits

- [Inferred] The firmware checks establish stock bytes and locations in the
  supplied image; they do not establish runtime writability, live process
  mappings, hook reachability, or the camera's selected `st=4` path. Evidence:
  the offline-only test harness and the absence of a camera result.
- [Inferred] Unicorn verifies the modeled instructions, syscall ordering,
  refusal paths and rollback only; it cannot establish live `mprotect`, cache
  coherency, recording stability, or output geometry. Evidence: the synthetic
  memory/maps/syscall fixtures in `test_route_f_stage2_unicorn.py`.
- [Inferred] No camera, service mode, USB, `sudo`, firmware write, or
  `linux/vtotal_bias_stage2.sh --go` action was used, and no commit was made.
  Evidence: this task's command transcript and the unchanged HEAD.
