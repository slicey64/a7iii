# LibmprTrace.mod

`LibmprTrace.mod` is a freestanding SMOD v2 toggle module for the four verified
`libmpr.so` Thumb entry points in the Step 3B trace plan. It finds the current
process's RX mapping through `/proc/self/maps`, validates every original
8-byte prologue before installing any detour, and routes captured calls into a
32 KiB anonymous arena. It does not access `/dev/mem` and has no static SMOD
hook entries or ELF `.data`/`.bss` state.

The arena keeps a 128-entry chronological ring and a separate non-evicting
64-entry sticky list for the selected codec, IPC, and encoder-open events. OFF
restores all four original prologues, leaves the arena mapped for any in-flight
trampoline, then writes `lt_counts`, `lt_sticky`, and `lt_ring` records to
`/tmp_bt/mods/libmpr_trace.log`.

Hook 1 runs the displaced `cmp.w` after `trace_dispatch`, so the original
conditional branch sees its flags. Hook 4 relocates its PC-relative literal
load through a trampoline literal and dereference. Hook 3 is the McIf sender at
`0x3567bc`.

## Build

Run `build_libmpr_trace.py` with the `open_gate_mod/.venv` Python, which needs
`ziglang` and `pyelftools`:

    research/deep_analysis/open_gate_mod/.venv/bin/python research/deep_analysis/libmpr_trace_mod/build_libmpr_trace.py

The build produces `build/libmpr_trace.o`, `build/libmpr_trace.elf`, and
`build/LibmprTrace.mod`. It checks the forbidden relocation set, empty ELF
`.data`/`.bss`, `--bss 0` (persistent state in RWX `.text.zdata` and the
32 KiB `mmap2` arena, via `int libmpr_trace_life(int on)`), zero static hooks,
and stack frames below the lifecycle and runtime limits.

## Offline selftest

Run the Unicorn harness with the same Python:

    research/deep_analysis/open_gate_mod/.venv/bin/python research/deep_analysis/libmpr_trace_mod/test_libmpr_trace_unicorn.py

The harness verifies the stock RX segment from
`/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so`, ON/OFF system-call behavior,
real Thumb execution through all four detours, APSR preservation at Hook 1,
Hook 4 literal relocation, external LR handling, mismatch refusal, and sticky
retention after the ring wraps. It runs entirely offline in Unicorn.
