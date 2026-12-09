# Step3ADump.mod

Read-only SMOD v2 snapshot for the Step 3A timing bisect and Option-2 prep. ON
and OFF use the same lifecycle entry and produce the same snapshot, apart from
the `s3a_begin on=` value. The module opens `/dev/mem` with `O_RDONLY`, checks
the 16-byte LIRO header, and appends one complete line at a time to
`/tmp_bt/mods/step3a_dump.log`.

The dump reports:

- `SFMC_SINGLETON` candidates and 512-byte scans for `sfmc_enc_timing` vptrs,
  including the Wave-28 signature result.
- The 18 Stage-A `.rodata` words as patched, stock, other, or unreadable.
- The `vt_sfmc_timing` and `vt_imager_prod` words, plus contiguous zero runs in
  `bss_cold_tail`.

There are no memory-write syscalls, `.data` or `.bss`, hooks, or pointer tables.
The build checks forbidden relocations and section sizes. It also checks the
compiled stack paths using the object prologues when the compiler does not emit
a `.su` file; the current worst path is 988 bytes.

## Build

```sh
research/deep_analysis/open_gate_mod/.venv/bin/python -I \
  research/deep_analysis/step3a_dump_mod/build_step3a_dump.py \
  --python research/deep_analysis/open_gate_mod/.venv/bin/python
```

The builder uses `/home/brennan/bionz-x-research/tools/native_camera/mlv2/mod_v2.ld`
and `tools/research/pack_mod_v2.py`. It writes:

- `build/Step3ADump.mod`
- `build/step3a_dump.o`
- `build/step3a_dump.elf`

The pack arguments specify `--name "Step 3A Dump"`, the same
`step3a_dump_life` entry for ON and OFF, and `--bss 0`.

## Offline selftest

```sh
research/deep_analysis/open_gate_mod/.venv/bin/python -I \
  research/deep_analysis/step3a_dump_mod/test_step3a_dump_unicorn.py
```

The test loads the local 4.04 `av-cam.bin` and checks its LIRO header, Stage-A
stock words, both vtable ranges, and BSS zero runs. The firmware image is shorter
than the modeled physical window ending at `0x04800000`; the test zero-fills only
that uncovered tail. It uses a sparse-behavior 16 MiB scan fixture for timing
records and intercepts every syscall. Each lifecycle run checks that `/dev/mem`
is opened with flags `0`, log writes are line-by-line, and no `pwrite64`,
`mprotect`, `ptrace`, or `cacheflush` syscall is issued.

The requested regression tests are:

```sh
research/deep_analysis/open_gate_mod/.venv/bin/python -I \
  research/deep_analysis/open_gate_mod/test_open_gate_probe_unicorn.py
research/deep_analysis/open_gate_mod/.venv/bin/python -I \
  research/deep_analysis/libmpr_enum_mod/test_libmpr_enum_unicorn.py
```
