# Route F Stage 3B-1

## Pipeline (binding)

Claude does the thinking, Codex does the doing. Disassembly, decompilation,
helper C, builds, and hash pinning are Codex's work. Experiment design,
evidence judgement, and verification stay with Claude. The operator runs the
camera.

## Scope

`RouteFStage3B1.mod` is a single experiment for Full-Frame 4K24p XAVC-S. The
target is `ImolaCreateCh` geometry `3456x2304` (`0x09000d80`) while Path-A
`ValidSize` is temporarily `3456x2160` (`0x08700d80`). `CanvasSize` at
`P + 0x94` stays stock `0x08700f00`. The `libmpr.so` patch changes only
`map_base + 0x85d7d4`, from `0x800b6370` to `0x800b6358`; the stock word at
`+0x85d7d8` (`0x6307f44f`) is preserved.

[Proven-from-firmware] The module publishes exactly four `.data` pointers:
`vt_sfmc_timing[2]` at `0x646a8650`, `vt_sfmc_timing[5]` at `0x646a865c`,
`vt_sfmc_timing[14]` at `0x646a8680`, and `st3cch[6]` at `0x64717b58`.
It changes the 12 pinned `config_start_param_avc` / `create_ch` `.rodata`
words and makes no DMM or Slot-1 edit. The `st3cch[6]` trampoline rewrites
only `elem + 0x10` after queue, index, element, mode, and geometry guards;
the observed stock `elem + 0x08` (`Adr`) and `elem + 0x0c` (`Size`) are left
untouched.

The log sink accepts only a writable `vfat`, `exfat`, or `msdos` mount whose
source begins `/dev/mmcblk` or `/dev/sd` and whose mountpoint is not one of
`/`, `/tmp`, `/tmp_bt`, `/setting`, `/var`, `/etc`, or `/dev`. If no mount
qualifies, it emits `rfs3b1_sink=NON-DURABLE reason=no_removable_sd_mount` and
lists non-virtual writable entries from `/proc/mounts`; the operator must
abort. No Stage 3B-0 log file is opened or altered.

ON verifies all pinned pre-images and the full zeroed window
`0x64695d00..0x6469607f`, arms the code, then publishes pointers and patches
`libmpr.so`. OFF restores pointers and `libmpr.so`, writes four-u32 `rawblk`
lines for both scratch spans and fsyncs before clearing code or restoring the
12 `.rodata` words.

## Build and offline checks

Run these from the repository root with the pinned interpreter:

```sh
/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python -I research/deep_analysis/route_f_stage3b1_mod/build_route_f_stage3b1.py --keep-intermediates
/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python -I -B research/deep_analysis/route_f_stage3b1_mod/test_route_f_stage3b1_unicorn.py
```

The builder checks firmware and `libmpr.so` pins, all 13 pre-image words,
ELF relocations, empty `.bss` / `.data`, and every named call-path stack total.
The Unicorn script checks blob disassembly and execution, logging selection,
ON/OFF order, idempotence, refusal, and rollback using the pinned offline
images. These checks do not exercise a camera or establish camera behavior.
