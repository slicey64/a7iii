# Comparison with ivica00/bionz-x-research — the A7III hd_comp0 port is INCOMPLETE

**Date:** 2026-12-01. **Source:** https://github.com/ivica00/bionz-x-research (shallow clone,
read-only). This was requested as a fallback cross-check; it turned up the likely actual fix.

## Headline

The upstream `mods/hd_comp0/hd_comp0.c` is written for the **ILCE-6400 FW 2.00** (a sister BIONZ X
body), and it produces clean uncompressed 4:2:2 there. The A7III kit we've been debugging is a
**port** of it — and the port is missing **two IMOLA encoder-input patches** that the A6400
original has:

1. **`input_image_chroma = 0 → 1`** (interleaved UYVY). A6400 site `0x03682d2e` `00 23`→`01 23`.
2. **`InputBufferWidth ×2` when `input_image_compress == 0`** (stride fix). A6400 site
   `0x039d6d3c`, a 26-byte code patch.

These map exactly onto the two symptoms nobody could explain:
- the **64-px column artifact** → a **stride** mismatch. Uncompressed UYVY 4:2:2 is 2 bytes/pixel,
  so a 1920-px row is 3840 bytes wide. Without the ×2, the encoder reads at a 1920-wide stride,
  every row half-reads and wraps → a period-64 column pattern. Stride-driven, so **depth-independent**
  — which is why the 8-bit d422 clip (C0161) showed the identical structure.
- the **green / U≈V chroma** → `input_image_chroma` left at 0 (not interleaved UYVY).

This supersedes the DeepSeek "transfer-cfg mode 4" and "Spica" theories and my own encoder-only
framing *for the true-uncompressed goal*: the uncompressed route was never going to be clean
without these two encoder-input patches, regardless of the AIC mode flags.

## A7III analog sites — verified against av-cam.bin (SHA e1b0f84e…)

| patch | A6400 site | A7III site | stock → target | status |
|---|---|---|---|---|
| input_image_chroma = 1 | `0x03682d2e` | **`0x63689922`** | `00 23` → `01 23` (`movs r3,#0`→`#1`; then `str r3,[r4,#0x1c]`) | verified: A7III byte = `00 23`, context matches |
| InputBufferWidth ×2 (compress==0) | `0x039d6d3c` | **`0x639f1360`** | 26-byte window (below) | **verified: A7III stock 26 bytes are BYTE-IDENTICAL to the A6400 stock** |

InputBufferWidth 26-byte window (identical registers/offsets, so the A6400 patch ports verbatim):
- stock:   `84 f8 20 60 84 f8 21 60 e3 61 02 23 84 f8 22 60 84 f8 23 30 d5 f8 b0 77 00 2f`
- patched: `26 62 d5 f8 b0 77 00 2f 08 bf 5b 00 e3 61 02 23 84 f8 23 30 00 2f 00 bf 00 bf`

Disassembled at the A7III VA, the patched window is:
```
0x639f1360  str r6,[r4,#0x20]
0x639f1362  ldr.w r7,[r5,#0x7b0]   ; input_image_compress (moved up)
0x639f1366  cmp r7,#0
0x639f1368  it eq
0x639f136a  lsleq r3,r3,#1          ; compress==0 -> InputBufferWidth *= 2   <-- the fix
0x639f136c  str r3,[r4,#0x1c]       ; store (doubled) width
0x639f136e  movs r3,#2
0x639f1370  strb.w r3,[r4,#0x23]
0x639f1374  cmp r7,#0 ; nop ; nop
```
(The patch drops the stock `strb.w r6,[r4,#0x21]`/`[r4,#0x22]` zero-stores to make room — exactly
as the proven A6400 mod does; validated on that body.)

Note `0x639f1360` sits inside `0x639f12bc`, the IMOLA encoder-start-param function the earlier
analysts already identified as the InputFormat selector — consistent.

## What the A7III kit has vs. the A6400 original

| A6400 hd_comp0 (19 sites) | in A7III kit? |
|---|---|
| YC mode table comp=0, pool 0x2d9 (6) | yes |
| VFX src/dst uncompressed 4:2:2 (2) | yes (`vfx_src/dst_fmt`) |
| AVC encoder High 4:2:2 10-bit rows | yes (6 of 8; A7III omits the 60p pair) |
| Sequence_Movie APL0 bypass `0x03906f0c` (1) | **replaced** by A7III AIC-enable + SAIC blocks (different approach) |
| **IMOLA input_image_chroma = 1** `0x03682d2e` (1) | **MISSING** |
| **IMOLA InputBufferWidth ×2** `0x039d6d3c` (1) | **MISSING** |

## Recommended fix / next test

Add the two verified patches on top of the **existing hd_comp0 base** (a strict superset of the
kit that already produced garbage, so a clean result isolates the fix):
- `0x63689922: 00 23 → 01 23`
- `0x639f1360: <26-byte window above>`

Built as `hd_comp0_imola_test` (see that kit's README). If it is still not perfectly clean, the
next thing to port is the A6400 **APL0 bypass** (`0x03906f0c`) analog — the A7III used AIC-enable/
SAIC edits instead, and that substitution is the remaining un-ported difference.

*Firmware-derived; keep local. This doc cites only short instruction windows, consistent with the
other RE docs here.*

## CONFIRMED (2026-12-01): the full port works
Adding chroma=1 + InputBufferWidth x2 (C0168, partial) then the APL0 bypass analog at 0x63934e00
(C0169) produced a CLEAN uncompressed 4:2:2 10-bit 1080p recording (U-V -0.330, all metrics match
the clean control). The A7III hd_comp0 port was missing exactly these three patches. Working kit:
research/aic_uncompressed_1080p/hd_comp0_imola_apl0_test/.
