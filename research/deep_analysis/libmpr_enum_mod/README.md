# LibmprEnum.mod — read-only libmpr process census

This standalone SMOD v2 lifecycle mod scans `/proc/1` through `/proc/32768` on either toggle.
It records readable process names, maps-open counts, qualifying `libmpr.so` executable mappings,
three live words read through `/proc/<pid>/mem`, and sibling library flags. It writes one line at
a time to `/tmp_bt/mods/libmpr_enum.log`.

The module is read-only: it does not open `/dev/mem` and contains no `pwrite64`, `mprotect`,
`ptrace`, or `cacheflush` syscall path. ON and OFF run the same snapshot and return `0`.

## Build

```sh
open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_enum_mod/build_libmpr_enum.py \
  --python research/deep_analysis/open_gate_mod/.venv/bin/python
```

The builder uses `ziglang`, `pyelftools`, `tools/native_camera/mlv2/mod_v2.ld`, and
`tools/research/pack_mod_v2.py`. It checks the object for forbidden relocations, confirms the ELF
has no nonempty `.bss` or `.data`, asks the packer for `--bss 0`, and requires zero hooks.
Outputs are `build/libmpr_enum.o`, `build/libmpr_enum.elf`, and `build/LibmprEnum.mod`.

## Stack budget

The lifecycle uses reusable `chunk[256]`, `line[256]`, `path[32]`, and `out[192]` buffers
(736 bytes total), plus scalar scan state and formatter scratch. The compiler did not emit a
`.su` file, so the builder reads the ARM object prologue: **880 bytes peak** (`844` bytes local
frame and `36` bytes of saved registers). All helpers are inlined into the lifecycle entry; the
object has one function symbol, so there are no additional nested C frames. This is below the
1 KiB limit.

## Selftest

```sh
open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_enum_mod/test_libmpr_enum_unicorn.py
```

The Unicorn harness uses fake procfs files and reads the three stock expected words from the
local `libmpr.so` before running. It checks single and multiple mappings, patched and stock words,
nonzero file offsets, memory-read errors, empty and overlong maps files, yama presence/absence,
process inventory, sibling-library flags, and the read-only syscall invariant on every run.
