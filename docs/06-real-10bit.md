# Is there any REAL 10-bit output on the A7III? — No. (2026-12-01)

Settled question, so nobody re-chases "gate 4". The A7III can be made to record a 10-bit
H.264 **stream** (High 10 / High 4:2:2 profiles), but the **source is 8-bit**. The extra two
bits are manufactured by the 10-bit H.264 encoder, not captured from the scene.

> **Still settled after the deep-analysis waves (2026-12-03).**
> [11](11-deep-analysis-findings.md) adds a mechanism on the YC side rather than a counter-argument:
> the codec's YC record carries a bit-depth byte at `+0x36`, named by the external symbol
> `SetData_YcBitDepth`, and **that setter was never linked into `av-cam.bin`**. The waves also show
> the encoder's *configuration space* is not the blocker — the format mapper accepts the 10-bit
> format and 29 table rows for it exist. Neither finding touches the sizer proof below or the
> 8-bit source, so this verdict stands. See [11 §5](11-deep-analysis-findings.md) for the explicit
> scope note.

## Proof (firmware, authoritative)

The shared YC-plane buffer sizer `FUN_63d42b14` computes, for the uncompressed (`comp==0`) case,
a buffer of exactly **`w*h*2` = 2 bytes/pixel = 8-bit 4:2:2**:

```
FUN_63d42b14:
  cbz r2, uncompressed            ; r2 = comp
  ; compressed:  aic(w,64) * h
uncompressed:
  lsls r3, r0, #1                 ; r3 = w * 2      <-- 2 bytes/pixel
  mul  r0, r1, r3                 ; r0 = h * (w*2)  = w*h*2  (8-bit UYVY 4:2:2)
```

A real 10-bit 4:2:2 buffer would be larger than `w*h*2` (16-bit samples). It is exactly
`w*h*2`, so these YC buffers are 8-bit. The compressed path is AIC-coded 8-bit. There is **no
10-bit buffer format anywhere in the video path to the encoder.**

`FUN_63d42b14` is a **generic/shared** YC-plane sizer: it has **12 direct callers** (verified by
BL scan), not just the movie path — face detection (`FUN_6394b4b0`, `SRC(FACE)`) and live-view
display (`FUN_6393d864`, `Sync_CopyPrevDispImage_Copy`) are among them. So it is not *exclusively*
the encoder-input sizer. But the **movie per-frame producer `FUN_63941720` is one of the 12 — it
calls the sizer 4x** (`0x639418c2/f2`, `0x63941c34/5a`) while building its transfer configs, so
the movie YC buffers are sized 8-bit by this helper. The verdict does not rest on this one
function regardless; the independent facts below each confirm 8-bit on their own.

Corroborating:
- The encoder input depth field (`McAvcYcData + 0x36`) is never written in `av-cam` -> depth 0
  (8-bit) at the encoder input (2nd analyst; consistent with the `test23/24` live descriptor
  reading depth 0, compression 1, chroma 0).
- The `test19` image-stage patch (clamp `0xff -> 0x3ff`, depth `8 -> 10`) forces the image
  stage to emit 10-bit, but the audit confirmed the encoder input stayed depth 0 — the 8-bit
  YC/producer buffer between them truncates it. The one 10-bit lever that exists is
  disconnected from the encoder by the 8-bit buffer.

## Why the decoded clip can't prove it either way

Measuring the low 2 bits of a decoded 10-bit clip is **inconclusive**: an 8-bit source pushed
through a 10-bit H.264 encoder produces a ~uniform low-2-bit distribution and step-size-1
differences (the DCT/quantization roundtrip spreads values across all 10 bits). Our cleanest
clips (C0169 1080p, C0136 4K) show exactly that — which is consistent with 8-bit source, not
proof of 10-bit. Bit depth is a firmware fact, not a clip statistic.

## Why it is architectural, not a missing flag

The sensor is 14-bit, but the A7III **video** pipeline truncates to 8-bit early (DFE/ISP -> YC)
and every YC/producer buffer format is 8-bit (`w*h*2` uncompressed, `aic(w,64)*h` compressed).
There is no 10-bit carrier to the encoder. Real 10-bit video would require building a 10-bit
producer path (buffer format + sizing + the whole YC chain + encoder input depth) that does not
exist — re-architecting the pipeline, not patching it. 10-bit internal video arrived with the
A7S III / A7 IV, a later hardware/firmware generation.

## The realistic ceiling (what IS achievable, confirmed working)

- **1080p uncompressed 4:2:2** (hd_comp0 + chroma=1 + InputBufferWidth x2 + APL0 bypass; C0169).
- **4K 4:2:2 10-bit, compressed** (tenbit_avc422 encoder rows; C0136).

Both give real 4:2:2 chroma (a genuine gain over stock 4:2:0) in a 10-bit container, with 8-bit
tonality. The 4:2:2 is real; the 10 bits are container-only.
