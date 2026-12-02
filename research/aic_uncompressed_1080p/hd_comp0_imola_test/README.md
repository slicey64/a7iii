# hd_comp0_imola_test — hd_comp0 + the two MISSING IMOLA input patches

The corrected uncompressed kit. It is the existing **hd_comp0** (24 blocks: YC comp=0/pool 0x2d9,
VFX 4:2:2, encoder High 4:2:2 10-bit rows, AIC-enable, SAIC) **plus the two IMOLA encoder-input
patches the A7III port was missing**, ported from the upstream A6400 `hd_comp0` mod
(ivica00/bionz-x-research), where they produce clean uncompressed 4:2:2:

| block | VA | stock -> target | effect |
|---|---|---|---|
| imola_input_chroma | `0x63689922` | `00 23` -> `01 23` | input_image_chroma = 1 (interleaved UYVY) |
| imola_ibufwidth_x2 | `0x639f1360` | 26-byte window | InputBufferWidth *= 2 when input_image_compress == 0 |

The InputBufferWidth x2 is the likely fix for the 64-px artifact: uncompressed UYVY 4:2:2 is
2 bytes/pixel, so the 1920-px row is 3840 bytes wide; without the doubling the encoder reads at a
1920-wide stride and every row wraps into a period-64 column pattern (stride-driven, so identical
in 8-bit and 10-bit). chroma=1 fixes the green/U~=V cast.

Both A7III sites were verified against av-cam.bin: the chroma byte is `00 23`, and the 26-byte
InputBufferWidth window is **byte-identical to the A6400 stock**, so the A6400 patch ports verbatim
(same registers r3=width/r5=base/r7=compress, same offsets). See BIONZX_COMPARISON_2026-12-01.md.

This kit is a strict superset of the hd_comp0 you already tested (which gave 64-px garbage), so a
clean result **isolates these two patches as the fix**.

## Files
- `m3hd_comp0_imola.c` (24 blocks; reuses the hd_comp0 harness, buffers widened to 32 B for the
  26-byte block, rollback hardened: each block marked before its write).
- `libJit_hd_comp0_imola_apply.so`  SHA `c1357442fc33841d75d5d05645539605b0bcc374610e95fc1bce642a6a06f934`
- `libJit_hd_comp0_imola_putback.so` SHA `660599f273491c0b1c4a8a924f36b098c0750cc1cde08861f4d0ca769b81e260`
- `build.sh` (ziglang 0.13.0, reproducible), `run_hd_comp0_imola.py`, `run_hd_comp0_imola.sh`.

## Offline verification done
- All code-region block stock bytes match av-cam.bin (the 6 YC rows are runtime-populated, so the
  live helper reads them in RAM as the original hd_comp0 does).
- Reproducible build (byte-identical rebuild); dry-run sends only the pinned helper.

## Run (do NOT stack on other kits; put any applied kit back first)
```
cd ~/Downloads/hd_comp0_imola_test && ./run_hd_comp0_imola.sh apply --firmware-shown 4.04
```
Unplug USB, Movie, record 1080p 24/30p 50M, then:
```
cd ~/Downloads/hd_comp0_imola_test && ./run_hd_comp0_imola.sh putback --firmware-shown 4.04
```
Drop the clip on the Desktop. Success = a real scene, and clip_artifact_metrics.py showing **U-V
negative** (not +0.98) with the 64-px structure gone. If it is clean but chroma is slightly off,
the next lever is the A6400 APL0-bypass analog (`0x03906f0c`), the one remaining un-ported site.
