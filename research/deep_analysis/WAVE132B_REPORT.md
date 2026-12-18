# Wave 132b — `WallB1SpicaIsrTrace.mod`

**Date:** 2026-12-17  
**Result:** Build, static checks, Unicorn matrix, repack, protected-hash checks,
HANDOFF §6 gates, decoder selftest, and final whitespace check passed. Work was
offline and RAM-only; no camera, USB, service-mode, sudo, flash, or git commit
operation was performed.

## Firmware and hook

| Input | Bytes | SHA-256 |
|---|---:|---|
| `av-cam.bin` | 18,449,784 | `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` |

The stock word at VA `0x63a45340` is LE `0xbd384628` (`28 46 38 bd`),
disassembled by Capstone as `mov r0, r5; pop {r3, r4, r5, pc}`. The aligned
Thumb-2 `B.W` patch is LE word `0x966ef050` (`50 f0 6e 96`) and reaches
`0x64696020` with displacement `+0x00c50cdc`.

The trampoline saves and restores its working registers, returns `r0 = r5`,
then executes the original `pop {r3, r4, r5, pc}` from the caller stack. It
also restores APSR `NZCVQ`, which the original MOV/POP epilogue leaves alone.
After checking `r4` alignment and that its complete field range is in DRAM,
the trace reads only `r5` and `[r4, #0x2c]`, `#0x48`, `#0x47`, `#0x46`,
`#0x24`, `#0x4c`, and `#0x50`. The value at `[r4, #0x2c]` is recorded as a
pointer; it is never dereferenced. The tracer does not read any `0xf381xxxx`
or `0xf391xxxx` MMIO register or the global state/selector values described
in the handoff.

## Module and scratch layout

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `WallB1SpicaIsrTrace.mod` | 5,400 | `a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac` |

SMOD v2 has 5,332 code bytes, flags `0`, BSS `0`, hooks `0`, and FNV-1a
`0xb18ac8ee`. The linked ELF has no relocation entries. The module maps hook
page PA `0x03a45000` as one `0x1000`-byte `/dev/mem` `O_RDWR|O_SYNC` mapping.
Scratch is mapped separately to cover its unaligned physical start.

Scratch VA `0x64695f00..0x6469617f` is exactly `0x280` bytes:

- Header: eight LE words, with magic `0x54495357` (`WSIT`).
- Four write-once tuples at offsets `0x20..0x9f`.
- Four rolling tuples at offsets `0xa0..0x11f`.
- Trampoline at VA `0x64696020`, offset `0x120`, exactly `0x140` bytes.
- Trailing zero slack: `0x20` bytes.

Tuple word 4 is a valid-`r4` marker. Words 5 and 6 stay zero; no global state,
selector, or MMIO value is read to populate them. Word 7 contains the packed
`[r4,#0x4c]` / `[r4,#0x50]` subindices.

ON checks all `0x280` scratch bytes and the exact stock hook word before any
write. It copies and reads back the trampoline and zero slack, initializes
the header, then performs one aligned 32-bit hook store followed by `dmb sy`.
OFF reads the live hook before restore, accepts only the owned branch or the
stock word, restores stock with one aligned 32-bit store plus `dmb sy`, and
polls for three equal `total_calls` reads using 50 ms `nanosleep` intervals
with a 30-poll / 1500 ms limit. It records `drain_polls`, `drain_first`, and
`drain_final`. Failed drain logs
`zero_window=SKIPPED_DRAIN_FAIL` and retains scratch. Successful drain checks
the full trampoline, slack, header, and tuples before zeroing and verifying
the full window. Reloaded stock plus zero scratch reports
`status=PASS already_stock`.

## Unicorn verification

`verify_wall_b1_spica_isr_trace.py --selftest` verified the firmware digest,
Capstone stock and patched disassembly, SMOD header, trampoline, and lifecycle.
The Unicorn model leaves the Spica MMIO pages unmapped, so an accidental
MMIO read would fault.

- Matrix: channels `0` and `1`, each with `r5=0x00000001` and
  `r5=0xffffffff`; a separate `r4=0` invalid-struct call completed without a
  fault or struct read.
- Every call returned exact `r0 == entry r5`; `r3/r4/r5/pc` came from the
  expected pop frame, SP advanced by 16 bytes, caller stack remained intact,
  other registers were restored, and APSR `NZCVQ` was unchanged.
- Thirteen calls ended with header
  `(WSIT, 13, 3, 3, 3, 3, 4, 13)`: all four channel/status counters were
  exercised, the first-four latch saturated at four without later changes,
  and the ring held call indices 9–12 after wrap.
- Clean OFF restored stock, observed two 50 ms sleeps for three equal reads,
  read back trampoline/slack, and zeroed the full window.
- Timeout OFF restored stock after 30 polls / 1500 ms and retained the
  trampoline and scratch with `zero_window=SKIPPED_DRAIN_FAIL`.
- Already-stock OFF returned `status=PASS already_stock`.

## Repacked bundle

Private bundle directory:
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 337,920 | `639a3d1fef0c165f0bb0730ff93fa770e60a4f95ecfb245701db9eeb758abe32` |
| `libJit.so` | 17,116 | `511aa607369b8900faa4fefa0bbdee04594e8f54df353f16d510eee207e4976f` |
| `WallB1SpicaIsrTrace.mod` | 5,400 | `a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac` |

`components/core.bin` tests the module index against `0xf`, so only slots
0–15 are loadable. `components/` now contains exactly the requested 16
modules. The 17 excluded modules are in the sibling
`components_archive/`, which is outside the packer's input directory.
Archived files: `LibmprEnum.mod`, `LibmprTrace.mod`, `OpenGateProbe.mod`,
`RouteFCanary.mod`, `RouteFStage3A.mod`, `RouteFStage3B0.mod`,
`RouteFStage3B1.mod`, `RouteFStage3B1b2048.mod`, `Step3ADump.mod`,
`WallB1Apl2048.mod`, `WallB1FunnelTrace.mod`, `WallB1GateTrace.mod`,
`WallB1Shrink2048.mod`, `WallB1TeardownTrace.mod`, `WallB1TextImm.mod`,
`WallB1WrapperTrace.mod`, and `WallB1YcOnly2048.mod`.

`MLV2.TAR` contains 19 members: 3 core members and 16 `.mod` members. Every
member's bytes and length match the corresponding file in `components/`,
including `RouteFYuvProbe.mod`; the TAR header checksums parsed successfully.
The manifest records the new module and pack digests, and
`run_a7m3_ram_test.py` has the new `MLV2.TAR` and `libJit.so` pins. The live
runner was not invoked.

All nine previously protected module hashes remain byte-identical; four of
those diagnostic modules are now archived. All 16 kept modules also match the
hashes captured immediately before archival:

| Protected module | Bytes | SHA-256 |
|---|---:|---|
| `RouteFYuvProbe.mod` | 9,388 | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1GateTrace.mod` | 4,404 | `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1` |
| `WallB1FunnelTrace.mod` | 4,524 | `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |
| `WallB1TeardownTrace.mod` | 4,624 | `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48` |
| `WallB1MaskTrace.mod` | 4,764 | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` |
| `WallB1WrapperTrace.mod` | 5,128 | `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9` |
| `WallB1ErrTrace.mod` | 4,920 | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` |
| `WallB1SpicaRetTrace.mod` | 5,248 | `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca` |

The full 16-module retained set verified against its pre-prune hashes:

| Kept module | Bytes | SHA-256 |
|---|---:|---|
| `ModsTabLook.mod` | 1,996 | `d3c6cf786da79235f7ff113e7a4f98d049547d695ecfd6fdbd119a7605c90da7` |
| `MenuTouchFull.mod` | 5,104 | `34489baf829e19133c0cab4b6080c284b85946d0039f6d22be59eaaf6d05a455` |
| `ArriCurves.mod` | 1,140 | `24e9c3d38b42989a313b55ef023e4a7a45727e8574c36246d3604439c3b76440` |
| `FilmSims3D.mod` | 158,596 | `3546ad9aeae0d5f9f10f9ae139701bf6cf6926fc920917b7cf85cf301abf6c4e` |
| `Pro422Bitrate.mod` | 2,044 | `f9dc418ae29bb4a75714622f45c6dcdcf68e31b0769dd1dcf87322dd9f7925bd` |
| `RecipeLab.mod` | 9,248 | `9a7f611c7c53163edcadd5a28553374092e8bcb794a63249f503029eae43fe9c` |
| `VcdPatch2304.mod` | 7,328 | `fd89e7dbfbb4bdd120c1c48e8e8ae87ab5a01654a146b3ae42e54643119cbdc7` |
| `RouteFStage3B1b.mod` | 7,460 | `d26ae24c633f8e5eb26aab2d747419aad034da9648eb35b52290e958d5d43d3e` |
| `RouteFStage3B2.mod` | 2,568 | `3166ed5ca9ec2643a01f68863f01c8ed87a7cffb64e66326f8cfe7804ca94cb9` |
| `RouteFYuvProbe.mod` | 9,388 | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |
| `WallB1Spica2048Fix.mod` | 2,600 | `4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5` |
| `WallB1SpicaIsrTrace.mod` | 5,400 | `a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac` |
| `WallB1ErrTrace.mod` | 4,920 | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` |
| `WallB1SpicaRetTrace.mod` | 5,248 | `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca` |
| `WallB1MaskTrace.mod` | 4,764 | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` |

## Runbook, log fetch, and offline gates

Added `/tmp_bt/wall_b1_spica_isr_trace.log` to
`scripts/fetch_mod_log.py`'s `DEFAULT_PATHS`. Appended the two-clip settled
Movie 4K 24p 100M plan to `WALL_B_OPERATOR_RUNBOOK.md`: Clip 1 co-arms ISR
trace → Spica 2048 Fix → YUV probe; Clip 2 adds Shrink between the fix and
YUV probe. Both clips disarm in strict reverse order. The runbook calls out
the shared scratch exclusion and cold-boot requirement after a failed drain.

The 17 HANDOFF §6 gates and the two Wave 132b module selftests below passed
during the initial Wave 132b validation. The module-cap change only moved
excluded modules; all 16 retained module hashes were rechecked after the
prune.

| Gate | Result |
|---|---|
| `wave40.py selftest` | PASS, 47/47 |
| `wave45.py selftest` | PASS, 26/26 |
| `wave47.py selftest` | PASS, 16/16 |
| `wave48.py selftest` | PASS, 34/34 |
| `wave51.py selftest` | PASS, 22/22 |
| `wave52.py selftest` | PASS, 29/29 |
| `wave53.py selftest` | PASS, 15/15 |
| `wave55.py selftest` | PASS, 21/21 |
| `wave49.py selftest` | PASS, 37/37 |
| `wave50.py selftest` | PASS, 33/33 |
| `wave54.py selftest` | PASS, 35/35 |
| `linux/rt_table.py --selftest` | PASS, 37/37 |
| `linux/diff_dump.py --selftest` | PASS |
| `linux/extract_result.py --selftest` | PASS, 6/6 |
| `m3og.py --selftest` | PASS, 0 failures |
| `wave56.py selftest` | PASS, 35/35 |
| `trace_rt_t14_selector.py selftest` | PASS, 66/66 |

Additional checks: `decode_yuv_probe.py --selftest` PASS;
`verify_wall_b1_spica_2048_fix.py --selftest` PASS;
`verify_wall_b1_spica_isr_trace.py --selftest` PASS. After the 16-slot repack,
`python3 test_run_a7m3_ram_test.py -v` passed all 5 tests using its fake
camera fixture; the fixture and calls were updated to match the current CT1
runner API, and no USB stack or device was used. `git diff --check` passed
after the report and runbook updates. The earlier gate transcript is at
`/tmp/wave132b-gate-results.txt`.
