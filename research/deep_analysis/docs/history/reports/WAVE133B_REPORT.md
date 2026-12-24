# Wave 133b — `WallB1RcvIsrTrace.mod`

**Date:** 2026-12-17
**Result:** Build, static inspection, Unicorn matrix, 16-slot repack, TAR member
comparison, all 17 HANDOFF §6 gates, decoder selftest, and final whitespace
checks passed. This work was offline and RAM-only; no camera, USB, sudo,
service mode, flash, or git commit operation was used.

## Firmware and hook

| Input | Bytes | SHA-256 |
|---|---:|---|
| `av-cam.bin` | 18,449,784 | `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` |

Firmware path:
`/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`
(`VA base=0x635c6000`, `PA=VA-0x60000000`).

At `VA 0x63a374d8` / `PA 0x03a374d8`, stock LE word `0x815df000`
(`00 f0 5d 81`) disassembles to `beq.w #0x63a37796`. The aligned patched
word is `0x95a2f05e` (`5e f0 a2 95`), a `B.W` to `0x64696020` with
displacement `+0x00c5eb44` from the hook's PC. Capstone checked stock and
patched disassembly against the pinned firmware.

The trampoline saves `r0-r12,lr` and APSR, collects data, restores the saved
state, then replays the condition as `cmp r0,#0; beq 0x63a37796; b.w
0x63a374dc` on the two respective paths. Thus the resumed caller sees the
original `r0-r12`, `lr`, and `sp`; the final `cmp` recreates the condition
flags the replaced `beq.w` consumed. The hook does not read or write any
`0xf381xxxx` or `0xf391xxxx` MMIO register. It reads guarded fields from `r4`
and `r5`, plus the specified fixed-RAM state and p0/p1 words.

## Allocation bounds and pointer guards

Static disassembly identifies `r4` as the RCV channel object and `r5` as the
selected descriptor pointer. The descriptor is loaded through the object's
descriptor array near the hook. The object setup calls allocator wrapper
`0x63d74ed8` and stores returned pointers in the object, but that path uses
indirect allocator/callback behavior; the firmware image does not prove a
maximum allocation address at or below `0x64800000`. Therefore the guard
covers the full observed RAM span and Unicorn explicitly exercises valid
`r4` and `r5` values above `0x64800000` and near `0x68000000`.

Before dereferencing, the trampoline requires non-null, word-aligned pointers
with start address in `0x63000000..0x67ffffff`. It checks the complete field
extent (`r4 + 0x120`, `r5 + 0x178`) remains below `0x68000000`; the exact
one-past upper boundary is conservatively rejected. Invalid `r4` fields are
zeroed in the tuple. Invalid `r5` keeps the raw entry pointer in `r5_ptr` but
sets descriptor information to zero. Null and unaligned pointers are covered
by Unicorn.

## Module and scratch layout

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `WallB1RcvIsrTrace.mod` | 5,280 | `0fb83b362485b907a0a2df9a1df2622881e9a61114056defe540578a7d675266` |

SMOD v2 contains 5,212 code bytes, flags `0`, BSS `0`, hooks `0`, and FNV-1a
`0xf4c15412`. The linked image has no relocation entries, no non-empty data,
BSS, or GOT payload, and no firmware/zero-fill or module overlap. The hook
page is a single aligned `0x1000` `/dev/mem` mapping at PA `0x03a37000`;
scratch maps the two required pages from PA `0x04695000`, with
`O_RDWR|O_SYNC`.

Scratch `0x64695f00..0x6469617f` is exactly `0x280` bytes:

- Eight-word `WBRT` header (`0x54524257`): total calls, r0-zero/r0-nonzero,
  r5-zero, error/not-one counters, latch count, and ring sequence.
- Four write-once 32-byte tuples at offsets `0x20..0x9f`; they advance only
  when `(p0 & 0xffff) >= 3`, so p0=2 leaves the latch unconsumed.
- Four rolling tuples at offsets `0xa0..0x11f`, updated on every call.
- Trampoline at `0x64696020`, offset `0x120`, size `0x140`; trailing slack is
  `0x20` bytes. The two stock replay `B.W` words are patched into the linked
  source before the lifecycle copies the trampoline into scratch.

ON checks the exact stock hook word and all-zero `0x280` scratch before any
write, initializes and reads back the header, trampoline, and slack, then
installs the hook with one aligned 32-bit store and `dmb sy`. OFF reads the
live hook before restoring stock with one aligned word store and `dmb sy`.
It polls `total_calls` at 50 ms intervals for three equal reads, bounded to
30 polls / 1500 ms, and logs `drain_polls`, `drain_first`, and `drain_final`.
On drain failure it logs `zero_window=SKIPPED_DRAIN_FAIL`, keeps diagnostics,
and does not clear scratch. On success it reads back the full trampoline and
slack, logs the header/latch/ring, then verifies the zeroed window.

## Unicorn and static verification

`verify_wall_b1_rcv_isr_trace.py --selftest` passed. It checked the firmware
digest, exact stock word, Capstone disassembly, SMOD header, branch targets,
trampoline capacity/slack, zero BSS, and relocation/overlap conditions.
Unicorn leaves MMIO unmapped and checks:

- r0 zero and nonzero paths, r5 zero and valid descriptor paths, null and
  unaligned r4/r5 guards, and valid r4/r5 pointers above `0x64800000`.
- Exact preservation of `r0-r12`, `lr`, `sp`, and APSR across telemetry;
  both replay branches reach the correct stock continuation.
- p0=2 advances the ring but does not consume latch slots. p0=3 captures
  exactly the first four tuples, saturates the latch, and wraps the ring.
  Final header: `(0x54524257, 12, 4, 8, 2, 2, 4, 12)`.
- Clean OFF drain completed after two 50 ms polls with three equal reads;
  timeout drained for 30 polls / 1500 ms and retained the window with
  `zero_window=SKIPPED_DRAIN_FAIL`; already-stock OFF passed. Dirty-window ON
  aborted before changing the hook.

## Repacked bundle and 16-module inventory

Private bundle directory:
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 337,920 | `f0a478c0faf06558c2e1b2a105b97d5e6bf95aecc1f39a5e2d1f42dcf3195307` |
| `libJit.so` | 17,116 | `30e2d36f3831a916cb6b9a37a75d8b8ec258972972bf50095dd82ad4efce85ad` |
| `components/core.bin` | 10,684 | `3795031f320e1ac1e6e52dcfb5fe68f42925108f3a6582763557be8708ed6e43` |
| `components/mlv2.req` | 1,124 | `dfcf8e6b66feffd1f5f3a7eb061bebcb249143a5fa839ba58af29cdf9b30b563` |

The `core.bin` loader caps module indices at 0..15 (`cmp r3,#0xf`). There are
exactly 16 `.mod` files in `components/`; all 16 are TAR members. The TAR has
19 files total, and every TAR member matches its same-named `components/`
input byte-for-byte. The superseded `WallB1SpicaIsrTrace.mod` was moved to
the sibling `components_archive/` unchanged (5,400 B,
`a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac`) and
is not packed.

| Active module | Bytes | SHA-256 |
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
| `WallB1ErrTrace.mod` | 4,920 | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` |
| `WallB1SpicaRetTrace.mod` | 5,248 | `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca` |
| `WallB1MaskTrace.mod` | 4,764 | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` |
| `WallB1RcvIsrTrace.mod` | 5,280 | `0fb83b362485b907a0a2df9a1df2622881e9a61114056defe540578a7d675266` |

All nine previously protected module hashes were rechecked byte-for-byte:

| Protected module | SHA-256 | Result |
|---|---|---|
| `RouteFYuvProbe.mod` | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` | PASS |
| `WallB1GateTrace.mod` | `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1` | PASS, archived |
| `WallB1FunnelTrace.mod` | `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c` | PASS, archived |
| `WallB1Shrink2048MinusH1.mod` | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` | PASS |
| `WallB1TeardownTrace.mod` | `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48` | PASS, archived |
| `WallB1MaskTrace.mod` | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` | PASS |
| `WallB1WrapperTrace.mod` | `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9` | PASS, archived |
| `WallB1ErrTrace.mod` | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` | PASS |
| `WallB1SpicaRetTrace.mod` | `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca` | PASS |

## Runbook, log fetch, and gates

Added `/tmp_bt/wall_b1_rcv_isr_trace.log` to
`scripts/fetch_mod_log.py`'s `DEFAULT_PATHS`. The runbook marks the old Wave
132b Spica trace procedure as archived and adds the current Wave 133b two-clip
Movie 4K 24p 100M procedure. Clip 1 arms RCV trace → Spica 2048 Fix → YUV
probe; Clip 2 inserts Shrink between the fix and YUV probe. Both disarm in
strict reverse order; the runbook requires a cold boot if drain failure leaves
the scratch window populated.

All 17 HANDOFF §6 gates passed:

The gate batch used:
`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`.
`m3og.py` ran in the local environment with its `Cryptodome` dependency; the
complete stdout/stderr transcripts are in `/tmp/wave133b_gate_outputs_fw/`.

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

Additional requested checks: `decode_yuv_probe.py --selftest` PASS;
`verify_wall_b1_rcv_isr_trace.py --selftest` PASS; `git diff --check` PASS.
