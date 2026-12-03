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

## External corroboration (2026-12-02) — abetllacer/a7iii-1080p-10bit-comp0

An independent researcher published a RAM-only A7III 4.04 research repo
(`github.com/abetllacer/a7iii-1080p-10bit-comp0`, GPLv3, built on `ArcaneLantern/a7iii-open-gate-test`
+ `sony-pmca-re`) that reaches the **same verdict by independent evidence**, and the author confirmed
in DM there is no true 10-bit. Their working mods (`hd_comp0` 1080p uncompressed 4:2:2 24/25/30/60p
50M; `T3` 6K-oversampled 1080p, +202% Laplacian sharpness) are container-10-bit / 8-bit source, same
as ours. Independent facts they add:
- Encoder `InputFormat` is decoded from `(compress, chroma, depth)` at `create_imola_enc_start_param`
  (`0x639f12bc`); 8-bit `comp=0` lands on **InputFormat 6**. 10-bit formats (1/2/5) exist and the codec
  can fetch 10-bit, but forcing InputFormat 2 on stock 8-bit frames records clean yet produces garbage
  (green stripes) — a 10-bit *encoder* mode with no 10-bit *producer* is useless.
- `sfmc_enc_codec_video` (`0x636898d0`) hard-wires **chroma = 0 at `0x63689922`**; depth comes from
  **`McAvcYcData+0x36`** (`McAvcYcData` @ `0x64356e58`, stride `0x3c`/pin), which nothing in `av-cam`
  writes → depth stays 0. (Matches our `McAvcYcData+0x36` corroboration above.)
- Producer search (VFX/Spica/RCV/SyncYCOut) found **every stage sizes only 1 B/px (comp=1) or
  2 B/px (comp=0 8-bit 4:2:2)** — no 10-bit YC producer path in 4.04.
- Hazard: the mode-table comp copy reaches a producer set-up (`0x63938454`) that tests `comp == 1`
  **exactly**; setting comp to 2/3 risks a DMA overrun. Do not patch that byte.

## The one open software lead (what "deeper changes" would have to target)

Their research point 4 is the wall: *no software computes a 10-bit byte layout — the hardware sets
precision from the codec depth bit and the producer port mode.* Software can route/resize buffers but
cannot manufacture tonal bits the ISP never produced. The **only unexplored lead** is:

- **Port modes 5 and 7.** The port-register writer `0x639d92c8` encodes `[2:0]`=mode, `[6:4]`=fmt,
  `[7]`=flag, `[15:8]`=burst. Known: mode 4 = AIC compressed, mode 6 = uncompressed 8-bit 4:2:2.
  Modes 5 and 7 appear live but are unidentified. If the buffer-size code at a mode-5 or mode-7 site
  computes **~2.5 or ~4 B/px → first real 10-bit producer lead**; **~2.0 B/px → 10-bit is
  hardware-walled** on this body, definitively. Second lead: enumerate every writer of
  `McAvcYcData+0x36` by tracing into `sfmc_enc_codec_video` from `0x63c4724c` upward.

These two questions are queued as **Job C** in the deep-analysis wave-2 Codex kickoff
(`research/deep_analysis/handoffs/codex-kickoff-wave2.txt`). Resolving them either finds the first
10-bit thread on the A7III or closes the question for good. The addresses above are external leads —
verify against the bytes before treating as fact.

### Job C result (2026-12-02, byte-verified) — both leads checked, neither opens a door

Full evidence: `research/deep_analysis/FINDINGS.md` (driver: `scripts/wave2.py`).

**C1 — port modes 5/7: the flagged field is not bytes-per-pixel.** The writer `0x639d92c8`'s
`[15:8]` field is a **FIFO burst size** = `(size + 31) >> 5` in 32-byte units, not a pixel-depth
field. Mode-5 sites (`0x639d9f7c`, `0x639d9ffc`) set `+8 = 0xa0 → 5` burst units with a fixed count
of 4 and **no width×height or bpp math adjacent** — it shows neither 2.5/4 B/px nor rules out 2.0.
Mode 7 is **never set through this writer** (the live "mode 7" was fmt=7 in `[6:4]`, a different
field). So the port-mode lead is a dead end *as framed*: bit depth isn't carried in this register;
it lives in the buffer-pool sizing, already known to be 2 B/px for `comp=0`.

**C2 — `McAvcYcData+0x36` (depth) is read-only at its fixed base.** All four PC-relative formations
of the table base `0x64356e58` live in one function (`0x639563c0`) and are **reads** (row-stride
`base + i*0x3c`; a 60-byte table-read copy via `0x63d8cd96`). A full scan of 59,388 functions for
`strb [reg,#0x36]` found 105 sites, **none bound to this table**; the 6 plausible candidates are
each unreachable from the codec callers. The `0x63938454` `comp==1` hazard store at `+0x36` targets
a *different* table (`0x64355548`), cleanly separated. The codec (`0x636898d0`) normalizes any
nonzero depth to 1 and reads it from a **runtime object** (`A+0x78`-relative, i.e. `A+0xb2`), whose
alias to the fixed table is unresolved in the bytes.

**Verdict:** no 10-bit producer path by any route anyone has pointed at — now verified at the
instruction level, not just inferred. The single remaining escape hatch was the unresolved
pointer-flow: does the codec's runtime `A+0x7c` record ever alias `0x64356e58`, and can anything
write its depth byte?

### Wave 2.5 close-out (2026-12-02) — static analysis exhausted; CALLED WALLED

The dataflow pass (`scripts/wave2_5.py`, committed `99785c0`; detail in `FINDINGS.md`) traced the
chain exactly but could not close the alias **statically**, because the depth byte is read from a
**runtime object `P = *(this+0x10)`** loaded in a **vtable method** (`sfmc_enc_timing_setup`
`0x636b12e4`, vtable `0x646a8648`) reached by **virtual dispatch** — so `P`'s producer is not in the
direct-call graph and `functions.json` carries no indirect edges to follow it. Results:
- **T1:** register chain confirmed; runtime producer of `P` unresolved (virtual dispatch).
- **T2:** alias vs distinct — undecidable from the bytes; `P+0x7c` cannot be resolved to
  `0x64356e58 + n*0x3c`.
- **T3:** scanned the **203-function direct-call closure** of all 17 vtable methods for `STR*` at
  `+0x36/+0x3a/+0xb2` → **no writer found**. Strong negative, but not a closed negative (indirect
  calls, unmapped targets, and the successful copy preserving any nonzero `P+0xb2` are uncovered).

**Decision (2026-12-02): CALLED WALLED.** The preponderance of evidence is conclusive — no producer
sizes >2 B/px, the fixed depth table is read-only and zero-initialized, no writer exists in the codec
closure, and live descriptor dumps (`test23/24`) already read depth 0. A *mathematical* static proof
is structurally impossible here (virtual-dispatch origin), and the only thing that could overturn it
is a **read-only live RAM trace** capturing `P=*(this+0x10)`, `P+0x7c` vs `0x64356e58+n*0x3c`, and
`P+0xb2` / codec `r1+0x36` at `0x636b12e4`/`0x63c641da` during recording (probe points in
`FINDINGS.md`). Not pursuing that unless new evidence appears. **10-bit is hardware-walled on the
A7III 4.04;** effort moves to reachable wins (4:2:2 handling, bitrate, T3-style 6K-oversampled
sharpness) and the broader deep-analysis decomp.
