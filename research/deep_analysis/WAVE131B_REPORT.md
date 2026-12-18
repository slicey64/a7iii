# Wave 131b — Spica 2048 fallback fix, Unicorn verification, and offline repack

**Scope:** Build `WallB1Spica2048Fix.mod` using Path 1A, verify the firmware
patch with Capstone and Unicorn, refresh the private `MLV2.TAR`, add the
operator sequence, and run the requested offline gates. No camera, service
mode, `sudo`, flash, or commit was used. The only attempted bundle command
that reached device setup was `run_a7m3_ram_test.py --check`; after printing
`Bundle OK`, it stopped at `libusb_devices()` because `usb.core` is not
installed. It failed before device discovery or any USB I/O. Manifest and
runner pins were checked offline directly.

## Firmware and Path 1A

The builder verified the supplied firmware at 18,449,784 bytes with SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, base VA
`0x635c6000`, and `PA = VA - 0x60000000`. All five stock words match at their
expected firmware offsets. The module maps exactly one 0x1000-byte page from
`/dev/mem` using `O_RDWR | O_SYNC`: PA `0x03a45000`, VA `0x63a45000`. It uses
five aligned 32-bit stores and does not reference the shared trace scratch or
any other firmware `.text`/`.rodata` location.

| Target | VA / PA | Stock LE u32 | Patched LE u32 | Decoded change |
|---:|---|---:|---:|---|
| 1 | `0x63a45494` / `0x03a45494` | `0x6f04f5b3` | `0x6ff8f5b3` | `cmp.w r3, #0x840` → `#0x7c0` |
| 2 | `0x63a4549c` / `0x03a4549c` | `0x6f07f5b2` | `0x6f00f5b2` | `cmp.w r2, #0x870` → `#0x800` |
| 3 | `0x63a454a4` / `0x03a454a4` | `0x5170f44f` | `0x5100f44f` | `mov.w r1, #0x3c00` → `#0x2000` |
| 4 | `0x63a454a8` / `0x03a454a8` | `0x1029f240` | `0x10f0f240` | `movw r0, #0x129` → `#0x1f0` |
| 5 | `0x63a45478` / `0x03a45478` | `0xd1226f07` | `0xd10b6f07` | `bne 0x63a454c2` → `bne 0x63a45494` |

The ON path reads all five values before writing. Any mismatch logs
`precheck=FAIL` and returns before any store. It writes targets 1–4 with an
aligned word store and `dmb sy` after each, then writes target 5 and issues the
barrier last. It verifies all five patched words before logging `armed=PASS`.
OFF accepts only stock or patched values, logs the hook raw word and every
pre-restore value, restores target 5 first with `dmb sy`, waits 50 ms using
`nanosleep`, then restores targets 1–4 with barriers and verifies all five
stock words. A reloaded all-stock image logs `status=PASS already_stock`.

## Module and static verification

The standalone module is 2,600 bytes with 2,532 code bytes, SHA-256
`4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5`, and
code FNV-1a `0x002fac91`. The SMOD v2 header has flags `0`, BSS `0`, hooks `0`,
no relocation trailer, and `on=off=0x1`. The builder's compiler, linker,
readelf, stack, branch bounds, and packer gates passed; `.bss`/`.data` are zero,
and both object and linked ELF have no relocations.

Capstone disassembled `0x63a4546c..0x63a454ee` from the pinned stock image and
the five-word overlay. It confirms the four immediate changes, the redirect
from `0x63a4547a` to `0x63a45494`, and the merge at `0x63a454e6`. A Capstone
Thumb linear sweep decoded 8,299,067 instructions and found zero external
direct-branch targets in `0x63a45470..0x63a454ee`.

`verify_wall_b1_spica_2048_fix.py --selftest` passed these Unicorn cases. The
MMIO block began with sentinels `0xd5a3beef` (`+0x14`) and `0x96f2a55a`
(`+0x18`); all bits outside the specified BFI fields remained unchanged.

| Input width × height | Expected `[+0x14].low14`, `[+0x14].bits29:16`, `[+0x18].bits29:16` | Result |
|---|---|---|
| `0x7c0 × 0x870` (1984×2160 stock) | `0x3c00`, `0x117`, `0x3c00` | Stock and patched images produce identical MMIO values. |
| `0x7c0 × 0x800` (1984×2048) | `0x2000`, `0x1f0`, `0x2000` | Pass; `8192 × 496 = 1984 × 2048`. |
| `0x3c0 × 0x438` (generic 960×1080) | `0xf00`, `0x10e`, `0xf00` | Passes through fallback. |
| `0x840 × 0x870` (generic 2112×2160) | `0x2100`, `0x21c`, `0x2100` | Passes through fallback. |

## Offline pack and protected modules

`WallB1Spica2048Fix.mod` was copied to the private pack's `components/` and
the packer rebuilt the archive and `libJit.so`. It reports a 59-byte
digest-only difference in `libJit.so`.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `WallB1Spica2048Fix.mod` | 2,600 | `4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5` |
| `MLV2.TAR` | 450,560 | `e9c9488d08c7cda920c1616f556aa9c56f8a6b28799e95348df1777a242fef14` |
| `libJit.so` | 17,116 | `8102152edcc6ecf398e808f48f308adf4891f58dca9bf0ca0136271c3dec77b9` |

The archive has 35 unique members: the three core entries and 32 `.mod`
members. Every archive member byte-matches its corresponding `components/`
file; the new TAR member also byte-matches the standalone module. `manifest.json`
contains the new module size/hash, and `run_a7m3_ram_test.py`'s `PINNED_FILES`
matches the rebuilt TAR and `libJit.so` byte/hash pins.

All nine protected modules were byte-identical before and after repacking and
their TAR members match `components/`:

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

The Mask Trace hash in the request has 63 hex characters (`...2724f684...`).
The existing 64-character digest is `...2724f6f84...`; that component and
archive member were unchanged from the pre-repack baseline.

## Offline gate results

All 17 HANDOFF §6 gates passed with `FW` set to the pinned firmware. The two
requested additional self-tests also passed. Full output is at
`/tmp/wave131b-gate-results.txt`.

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
| 12 | `linux/rt_table.py --selftest` | PASS |
| 13 | `linux/diff_dump.py --selftest` | PASS |
| 14 | `linux/extract_result.py --selftest` | PASS |
| 15 | `m3og.py --selftest` | PASS, 0 failed |
| 16 | `wave56.py selftest` | 35/35 |
| 17 | `trace_rt_t14_selector.py selftest` | 66/66 |
| 18 | `decode_yuv_probe.py --selftest` | PASS |
| 19 | `verify_wall_b1_spica_2048_fix.py --selftest` | PASS |
| 20 | `git diff --check` | PASS |

The two-clip Movie 4K 24p 100M procedure is in
`WALL_B_OPERATOR_RUNBOOK.md`. Clip 1 arms Spica Fix, Err Trace, then the YUV
probe for the stock baseline; Clip 2 adds Shrink between Err Trace and the
probe. Clip 2 disarms in the required reverse order: probe, Shrink, Err Trace,
Spica Fix. The procedure is prepared for an operator; no camera result is
claimed by this report.
