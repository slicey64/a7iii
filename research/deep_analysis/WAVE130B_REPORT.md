# Wave 130b — Wall B1 Spica return trace build, Unicorn verification, and offline repack

**Scope:** Build `WallB1SpicaRetTrace.mod` for the `0x63a45850` return hook, verify it in Unicorn, repack the offline private kit, run the 19 requested offline gates, and update the operator runbook. No camera, service mode, USB, `sudo`, flash, or commit was used.

## Hook and self-contained trampoline

- **[Proven-from-firmware]** The builder matched `av-cam.bin`: 18,449,784 bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. At `0x63a45850` the stock word is `0x4c0eb57f` (`7f b5 0e 4c`), decoding to `push {r0-r6, lr}; ldr r4, [pc, #0x38]`. The literal at `0x63a4588c` is `0x00c45672`; `0x63a45854` is `add r4, pc`. The entire `0x64695f00..0x6469617f` window is zero in the pinned image. Evidence: `wall_b1_spica_ret_trace_mod/build_wall_b1_spica_ret_trace.py` firmware, hook, literal, and window gates.
- **[Inferred]** The site branch is `0x93e6f050`, reaching `0x64696020`. The final trampoline is 312 bytes (`0x138`), within the 320-byte cap, with 40 bytes (`0x28`) of trailing zero slack. Its return branch at `0x64696134` is `0x938ef7af` and targets `0x63a45854`. The disassembly has 94 instructions, eight local constants, and no external calls, syscalls, or memory references through `r3`.
- **[Inferred]** Every call saves all entry registers. One atomic increment updates `total_calls`. When entry `r2 == 0`, execution branches directly to register restore and the stock replay; no tuple or manager/state globals are read. When `r2 != 0`, the trampoline classifies the entry `r1`, records the first four tuples once, updates the last-four rolling ring, and increments `ring_seq`. It copies entry `r3` as a raw handle; it never dereferences it. Spica flags come from the fixed manager `.bss` address `0x64391090` and its specified byte/word offsets.
- **[Inferred]** The replay pushes the original `{r0-r6, lr}`, loads `r4 = 0x00c45672`, then branches to the untouched stock `add r4, pc`. At `0x63a45854`, Unicorn observed `sp_exit == sp_entry - 0x20`, the eight pushed words matching entry values, and the expected `r4`. Executing the stock tail through `0x63a4588a` produced the same instruction trace and final state as the unhooked firmware path; the add result was `0x6468aeca`.

## Build and module

- **[Inferred]** Builder source, firmware identity, overlap, relocation, no-data/BSS, branch bounds, trampoline-size, disassembly, and SMOD checks passed. Stack-usage reporting was skipped because this Zig clang build emitted no `.su` file.
- **[Inferred]** `WallB1SpicaRetTrace.mod` is 5,248 bytes, with 5,180 bytes of code, FNV-1a `0xca92cd1a`, SHA-256 `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca`, `bss=0`, `hooks=0`, and `on=off=0x1`. The standalone module is at `research/deep_analysis/WallB1SpicaRetTrace.mod`; the builder and verifier are in `research/deep_analysis/wall_b1_spica_ret_trace_mod/`.
- **[Inferred]** Unicorn covered `r2 == 0` with an unchanged sentinel tuple bank and one call-count increment; all 16 combinations of `r2 ∈ {3,4,5,6}` and the three named `r1` tags plus an unknown tag; raw `r3=0`; exact tuple fields and flag packing; latch saturation; rolling-ring wrap; the stock replay; and clean and timed-out OFF drains. Clean OFF restored the stock hook, observed three equal reads, checked the trampoline/slack and diagnostics, then zeroed the window. Timeout OFF restored the hook after 30 × 50 ms, logged `zero_window=SKIPPED_DRAIN_FAIL`, and retained scratch diagnostics.

## Offline private-kit repack

- **[Inferred]** The new component was added to `components/` and `build_custom_pack.py` rebuilt the kit. `MLV2.TAR` is 450,560 bytes, SHA-256 `60552024f8bb87509d3976dba7a8bb37181b39ae02edd4c4cd87315e4cd8499f`; `libJit.so` is 17,116 bytes, SHA-256 `626b4584cf6612c791f30556aaaa625c408a562b681e8f31a79835a59342690a`. The packer reports a 59-byte digest-only change in `libJit.so`.
- **[Inferred]** All 31 `.mod` TAR members match their `components/` files. The manifest and runner pins match the rebuilt archive and library. The eight protected module hashes were checked before and after repacking and stayed unchanged:

| Protected module | SHA-256 |
|---|---|
| `RouteFYuvProbe.mod` | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1GateTrace.mod` | `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1` |
| `WallB1FunnelTrace.mod` | `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c` |
| `WallB1Shrink2048MinusH1.mod` | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |
| `WallB1TeardownTrace.mod` | `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48` |
| `WallB1MaskTrace.mod` | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` |
| `WallB1WrapperTrace.mod` | `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9` |
| `WallB1ErrTrace.mod` | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` |

- **[Inferred]** `/tmp_bt/wall_b1_spica_ret_trace.log` was added to `scripts/fetch_mod_log.py` `DEFAULT_PATHS`. The manifest includes the new 5,248-byte module and updated pack hashes; `run_a7m3_ram_test.py` has the matching archive and library pins.

## Offline gate results

**All 19 gates passed** with `FW` set to the pinned `av-cam.bin`. Full output and exit codes are recorded at `/tmp/wave130b-gate-results.txt`.

| # | Gate | Result |
|---:|---|---|
| 1 | `wave40.py selftest` | 47/47 |
| 2 | `wave45.py selftest` | 26/26 |
| 3 | `wave47.py selftest` | 16/16 |
| 4 | `wave48.py selftest` | 34/34 |
| 5 | `wave51.py selftest` | 22/22 |
| 6 | `wave52.py selftest` | 29/29 |
| 7 | `wave53.py selftest` | 15/15 |
| 8 | `wave55.py selftest` | 21/21 |
| 9 | `wave49.py selftest` | 37/37 |
| 10 | `wave50.py selftest` | 33/33 |
| 11 | `wave54.py selftest` | 35/35 |
| 12 | `linux/rt_table.py --selftest` | 37/37 |
| 13 | `linux/diff_dump.py --selftest` | PASS |
| 14 | `linux/extract_result.py --selftest` | 6/6 |
| 15 | `m3og.py --selftest` | PASS, 0 failed |
| 16 | `wave56.py selftest` | 35/35 |
| 17 | `trace_rt_t14_selector.py selftest` | 66/66 |
| 18 | `decode_yuv_probe.py --selftest` | PASS |
| 19 | `verify_wall_b1_spica_ret_trace.py --selftest` | PASS |

`git diff --check` exited 0 after the report and runbook updates; a trailing-whitespace scan of the seven new or edited text deliverables also passed. The operator two-clip procedure is in `WALL_B_OPERATOR_RUNBOOK.md`; offline verification does not establish live hook reachability, on-camera cache behavior, actual drain timing, or recording behavior.
