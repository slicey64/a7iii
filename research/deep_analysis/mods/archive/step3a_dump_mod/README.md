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

## Route-F Stage 3B-0 ranges and stack gate

Pipeline (binding): Claude does the thinking, Codex does the doing. Disassembly,
decompilation, helper C, builds, and hash pinning are Codex's work. Experiment
design, evidence judgement, and verification stay with Claude. The operator runs
the camera.

- [Inferred] The corrected `RAWBLK` table adds four rows: `st3b0`
  (`PA 0x04696000`, `VA 0x64696000`, `0x180` bytes), `dmm4a`
  (`PA 0x03de8ed8`, `VA 0x63de8ed8`, `0x20` bytes), `dmm4b`
  (`PA 0x03de8f80`, `VA 0x63de8f80`, `0x20` bytes), and `dmm4c`
  (`PA 0x03de9028`, `VA 0x63de9028`, `0x20` bytes). The complete table emits
  65 16-byte lines. Evidence: `step3a_dump.c` and the exact line comparison in
  `test_step3a_dump_unicorn.py`.
- [Proven-from-firmware] The three state-table ranges are each `0x60` bytes:
  `table[8] @ 0x64717aac`, `table[9] @ 0x64717b0c`, and
  `table[4] @ 0x6471792c`. Evidence: the measured firmware table indices and
  their spans in the pinned image.
- [Inferred] The semantic tags `st3tbl`, `st3cch`, and `st3vsy` are labels
  rather than proven meanings of those table entries. Evidence: source
  annotations; the firmware establishes the spans, not these semantic names.
- [Inferred] `event[5]` and `event[9]` are semantic labels. Evidence: source
  annotations, not table-index facts from the firmware.
- [Inferred] `READY` and `ACTIVE` are semantic labels. Evidence: source
  annotations, not table-index facts from the firmware.
- [Inferred] The `0x180` `st3b0` snapshot includes the four disjoint 3B-0
  blocks and the `0x40`-byte `P+0x7c` copy area. Evidence: the route module's
  four `0x50`-byte slot blocks, its `0x3c`-byte copy plus four-byte latch flag,
  and the Unicorn snapshot checks.
- [Inferred] The builder's stack gate now measures both `dump_rawblk` exit
  paths (`emit_rawblk_line` and `emit_rawblk_error`) in addition to the timing,
  BSS, Stage-A, and vtable paths. Evidence: `build_step3a_dump.py`'s path table
  and build output.
