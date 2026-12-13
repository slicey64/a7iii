# LibmprTrace.mod

**PIPELINE (binding): Claude does the thinking; Codex does the doing.** Experiment design,
evidence judgement, and verification stay with Claude. Codex handles firmware disassembly and
decompilation, helper C, builds, and hash pinning.

**[Proven-from-firmware]** The Run 1 build keeps four 8-byte Thumb entry hooks at offsets
`0x85d574`, `0x35a48c`, `0x35ea08`, and `0x35e5ec`. The checked original words are in
`libmpr_trace.c` and are asserted against the stock `libmpr.so` by the Unicorn selftest.
**[Proven-from-firmware]** The h3/h4 prologues at `0x35ea08` and `0x35e5ec` are byte-identical;
their displaced 8-byte windows end before the PC-relative load at each resume address. Evidence:
the stock RX segment checks in `test_libmpr_trace_unicorn.py` and the prologue/resume bytes in
`libmpr.so`.

**[Inferred]** The module records `lr`, `r0..r3`, and `tid` at all four sites. At h3 it also reads
the two `u16` fields at `r0+0x38` and `r0+0x3a` after the specified address guard; a rejected
pointer is recorded with `valid=0` and zero fields. The four-slot arena, 64-entry sticky list,
128-entry ring, and ON/OFF lifecycle remain unchanged. **[Inferred]** The Unicorn selftest checks
the detours, their unhooked stock-window controls, the h3 guard cases, log contents, and restoration.
Evidence: `libmpr_trace.c` and the passing selftest output.

**[Inferred]** Entry logs show arguments before the builder-body patches. They cannot establish that
`FileFormat=6` reached the RTOS; the operator reads that from `step3a_dump.log`'s
`s3a_timing ... ff=00000006` line. Evidence: the site and patch offsets in
`RUN1_OPERATOR_RUNBOOK.md` §§0 and 6.

## Build

**[Inferred]** Run `build_libmpr_trace.py` with Python containing `ziglang` and `pyelftools`:

    python3 research/deep_analysis/libmpr_trace_mod/build_libmpr_trace.py \
      --python /home/brennan/.venv-a7iii/bin/python3

**[Inferred]** The build writes `build/libmpr_trace.o`, `build/libmpr_trace.elf`, and
`build/LibmprTrace.mod`. The compiler disables loop and SLP vectorization so the freestanding
logger's byte-array code runs in the stock-window Unicorn harness. The current module is 18,144
bytes with SHA-256 `a1ca0aff65383f561fcc4558230480e5beb5dc0ae5270f0948f42c76d2f575d5`. Evidence:
`build_libmpr_trace.py`, its build output, the passing selftest, and `sha256sum`/`stat`.

## Offline selftest

    /home/brennan/.venv-a7iii/bin/python3 -B \
      research/deep_analysis/libmpr_trace_mod/test_libmpr_trace_unicorn.py

**[Inferred]** This harness runs offline against the stock RX segment from
`/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so`; it does not produce a camera result. Evidence:
the selftest's RX-segment load and Unicorn pass output.
