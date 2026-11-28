# 02 — 10-bit 4:2:2

## Verdict (current)
Most likely a **processor-generation wall**, not a soft gate. Not 100% proven, but the prior is strong and
the evidence all leans that way. The encoder *config path* genuinely carries 10-bit values — the doubt is
whether the BIONZ X sensor/ISP readout can ever feed real 10-bit.

## The profile tables [verified]
`FUN_639f1e78` selects a row by matching the requested mode (width/height/fps/flag), computes
`row = base + stride*idx`, stores the row pointer in `state[+0x7e0]`; `FUN_639f12bc` copies the row's
`Profile/ChromaFormat/BitDepth` into the `enc_open` packet. [decomp]

- **AVC table @ `0x63e34054`, 148 rows, stride 100.** Row fields: `+0x00` fmt, `+0x04` width (u16),
  `+0x06` height (u16), `+0x25` Profile, `+0x26` Level, `+0x27` ChromaFormat, `+0x28` BitDepth.
- **HEVC table @ `0x63e33e74`, 4 rows, stride 96** (all 4K, Main/5.2/4:2:0/8-bit).

What the AVC table holds (read from 4.04):

| Rows | fmt | Resolution | Profile | Chroma | Depth |
|---|---|---|---|---|---|
| 0–5 | 0x04 | 3840×2160 | 100 (High) | 1 (4:2:0) | 0 (8-bit) |
| 6–30 | 0x04 | 1920×1080 | 100 | 1 | 0 |
| 37–42 | 0x05 | 3840×2160 | 100 | 1 | 0 |
| **43–65** | **0x05** | **1920×1080 / 540 / 720** | **122 (High 4:2:2)** | **2 (4:2:2)** | **1 (10-bit)** |
| 66–79 | 0x01 | 1080/720 | 100 | 1 | 0 |
| 80–147 | 0x00/0x11/0x14 | ≤1080 | 77 (Main) | 1 | 0 |

## What this means
- **The config copy path is NOT hardwired to 8-bit** — Sony's own table carries `122/2/1` for fmt-0x05 rows,
  and the path propagates it faithfully. Good news for "is it parameterized."
- **There is no 4K 10-bit row.** Every 3840×2160 row is `100/1/0`. The only 10-bit/4:2:2 rows are fmt-0x05
  ≤1080p, at non-standard high rates (160/128/80/64) — looks like a pro/internal path, not a user mode here.
- **The body emits zero 10-bit anywhere** (not even over HDMI), yet those `122/2/1` rows exist → either they
  are never selected on this body, or the table byte is overridden/clamped below the table. That's the fork.

## The one test that would settle it
Patch a **selected** row's `+0x25/+0x27/+0x28` and `ffprobe` the result (reversible, battery-pull reverts):
- patching a 4K row to `122/2/1` *fabricates* a request not in the table — expect a codec reject (4K High-4:2:2
  10-bit exceeds H.264 level 5.1; `+0x26`=0x33=51, likely needs a level bump too) or an ISP-feed mismatch;
- cleaner: patch an fmt-0x04 row that standard recording uses and see if the byte even reaches the output.
Likely negative, but definitive.

## Tooling caveat (don't trust it)
Antigravity's `open_gate_tenbit.command` / `libJit_m3og_tenbit.so` is **mislabeled**. Its SHA matches its pin
(so the kit runs it and reports DONE), but its patch block table is **byte-identical to test14.so** — the
open-gate front-end blocks. It contains **no** AVC-profile-table block and none of the `122/2/1` values.
Running it reproduces the open-gate freeze, not a 10-bit test. If a real one is wanted, it has to be built
from scratch (extend the block table to the 4K rows, rebuild, re-pin SHA).

## Supporting facts [verified]
- Encoder handler runs on the **main CPU**: `ENCHANDLER` 182× in `av-cam.bin`, 0× in `vcd_firmware.bin`.
- Codec chip *can* do 10-bit HEVC (`vcd_firmware.bin`: `VdoBitDepth_10bit`, `range_extension_flag`).
- The host→codec struct is `avsc_open_param` (self-dumped at `0x63ebfce4…`); selectors `targetVideoFormat`
  (`0x63ebffb8`) + `pictureQuality` (`0x63ec0256`); depth/chroma are **format-implied**, no explicit field.
- The `[ENCHANDLER]/[CMNHANDLER]` debug strings are **not CPU-xref-able** (base+offset / offset-decode idiom)
  — don't anchor the hunt on strings; the profile table is the reachable lever.
