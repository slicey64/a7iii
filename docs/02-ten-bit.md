# 02 — 10-bit 4:2:2

## Verdict (current)
Most likely a **processor-generation wall**, not a soft gate. Not 100% proven, but the prior is strong and
the evidence all leans that way. The encoder *config path* genuinely carries 10-bit values — the doubt is
whether the BIONZ X sensor/ISP readout can ever feed real 10-bit.

> **Deep-analysis addendum (2026-12-03).** [11](11-deep-analysis-findings.md) decodes the
> `fileformat` -> `stream_type` mapper in full (`ff=5 -> st=4` is the active path; `ff=6 -> st=5` is
> the 10-bit 4:2:2 one) and confirms the 29 `st=5` rows in the `0x63e34054` table below, 23 of them
> with `BitDepth=1`. Its verdict on reachability is deliberately two-sided: **`st=5` is not excluded
> by any static gate in this image, and it is not demonstrated either** — no producer that sets
> `ff=6` was found. Read [11 §4](11-deep-analysis-findings.md) and
> [§5](11-deep-analysis-findings.md) before treating those rows as a capability.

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

---

## UPDATE 2026-11-28 — sibling repos reframe this as a DATA-patch problem (viable)

Surveyed ArcaneLantern's other repos. Key findings:

- **a7iv-open-gate-test** (BIONZ XR): open gate is a working tool — 4K 3840x2560 and 5.7K 5760x3840.
  No 10-bit noted there.
- **a7siii-open-gate-test** (BIONZ XR): open gate AND **10-bit 4:2:2 working** — HEVC 3840x2560 23.98p,
  4:2:2 10-bit, full sensor area in the file. All via **RAM DATA patches** (encoder tables + sensor mode +
  size words), same kit framework (stock-check / write / readback / undo).
- **a7s / a7s-i** ("30x20mm open gate on the a7s i", per the author): repo not found at the obvious names
  (404) — may be private or unreleased.

### The a7siii 10-bit mechanism (the template to port) — from its PORT_NOTES.md
- **Sensor link bit depth = a "receiver type" field** in the mode's stored record, mapped 0/1/2/3 ->
  16/14/12/10 bits-per-pixel (map + builder fn live in a non-av-cam module on the a7siii, ~`0x336b30`).
- Stock a7siii: 4K 24p = type (5,3) = **10-bit link**; full-height & S35 movie = (0,2) = **12-bit link**;
  slow stills = (0,1) = **14-bit link**.
- Their patch switched 4K's receiver-type cells to the 12-bit link (step v3) + rewrote encoder/clip-format
  rows (e.g. clip-format table `0x38BBDC`, rewrite a row to 3840x2560) + patched encoder sites
  (`av-cam.bin +0xA02C`, 100/101 sites; `libmpr.so +0x1150`). Result: 10-bit 4:2:2 file.
- Honest gap even in their notes: they do NOT show how sensor-link depth maps to the file's bit depth; the
  link is 12-bit but the file is 10-bit.

### Why this reopens A7 III 10-bit (correcting the earlier verdict)
The earlier "processor wall" lean was too pessimistic for the wrong reason. The real picture:
- The A7 III **encoder profile table** (`0x63e34054` AVC / `0x63e33e74` HEVC) is a **DATA** table in the
  same `0x63e3xxxx` region the open-gate kit already patches successfully -> **a 10-bit/4:2:2 patch there
  PERSISTS** (unlike the receiver-VTOTAL code patch, which reverted). My earlier deprioritization of the
  "tenbit" profile-row patch conflated it with the code-persistence problem; the profile patch is valid data.
- The **author confirms**: "10-bit accepted by the encoder" on this body already. So the encoder side is done.
- The frontier is the **sensor link bit depth** (the a7siii's lever): does the A7 III have a receiver-type
  field, and can its video readout be switched to a >8-bit link the way the a7siii switches 4K to 12-bit?
  The A7 III's stills are 14-bit, and the open-gate tests already switch the sensor to the full-height
  stills readout — so a higher-bit link may already be in reach.

### NOT yet found (next RE targets)
- The A7 III analog of the receiver-type -> bit-depth map / sensor-link builder. (Searched av-cam.bin for
  the `16,14,12,10` map; the hits were TBB switch jump-tables, false positives. The a7siii's is in a
  different module; the A7 III analog is unlocated.)
- Whether the A7 III video ISP carries >8-bit to the encoder, or downconverts (the author's "hardware may
  force 8-bit, output an 8-in-10 file" caveat). Only a camera test settles it.

### Concrete next experiment (all DATA patches -> persist)
1. Build a CORRECT profile-row 10-bit patch (the Antigravity `tenbit.so` was fake): patch `0x63e34054`
   4K rows to Profile 122 / Chroma 2 / BitDepth 1 (and the matching level/bitrate). DATA -> persists.
2. Find + switch the sensor-link receiver-type to a >8-bit link (port the a7siii step).
3. Record + `ffprobe`/`mediainfo`: real 10-bit vs 8-bits-padded-in-10. The author expects padding; the test
   is the only way to know. BIONZ X (A7 III) vs BIONZ XR (a7siii/a7iv) means their success is not a guarantee.

### 2026-11-28 (later) — bit-depth control points located in A7 III firmware
Searched av-cam.bin for the pipeline's bit-depth controls. The chain is sensor -> CSI-2/GCS2 Rx link ->
DFE receiver -> ISP -> encoder -> file, and each stage has a named control:
- **Sensor RAW depth:** `SetRawBitNum` (string `0x63ed84cd`) — sets the sensor readout bit count. Prime
  candidate for the a7siii "receiver type" analog.
- **Physical link:** `CSI-2 Rx Link LaneEnable` / `GCS2RxLink.*` (`0x63efeeca`+), `ReceiverEnable:
  SUBLCNTL_DFE1` (`0x63f0070b`) — the sensor->DFE link.
- **DFE receiver tables:** `dfe_rcv0 0x63e1b2cc` / `dfe_rcv1 0x63e1c500` (register addr/value pairs,
  `0xfc0a12xx` regs) — the kit already patches these for open gate; a bit-depth field may live here.
- **Encoder input:** `[CODEC V ]input_image_bit_depth` (`0x63eb98ea`), `inputBitLength`/`outputBitLength`
  (`0x63eb26e7`/`0x63eb2733`), `input_bit_length invalid [%d]` (`0x63eb22d9`), `unsupported bit depth`
  (`0x63f55bb1`), `[OPEN_PARAM] NG bit_depth` (`0x63f563be`). This is the encoder side the author already
  got to accept 10-bit.

**Frontier:** the encoder input accepts 10-bit (author-confirmed). The open question is the SENSOR/DFE side —
whether `SetRawBitNum` / the DFE receiver link can be switched to feed >8-bit into the video ISP, and whether
the BIONZ X ISP passes it through or downconverts. Not yet traced to a single switchable mode field; the
string idiom isn't xref-able, so this needs the dump-diff / data-table route. Real risk of a hard 8-bit video
floor on BIONZ X — the a7siii/a7iv successes are BIONZ XR and are not a guarantee here.

### 2026-11-28 (stock dfelog+dump captured) — front end is 14-bit; bottleneck is downstream
Stock 4K 24p full-frame capture (dfelog on). Findings:
- DFE receiver table (`dfe_rcv0 0x63e1b2cc`) writes regs `0xfc0a12xx` with clamp/limit values `0x3ffe`
  (14-bit) — e.g. `0xfc0a1230..123c = 0x3ffe3ffe`. The capture SGC log (`DrvSgc0Start mode45 H455 V3300`,
  the movie mode) shows `0x3fff` throughout.
- Interpretation: the sensor -> DFE front end operates in the **14-bit** range (matches the A7 III's native
  14-bit RAW). So the 8-bit video output is a **downstream reduction**, not a sensor/link limit. This is
  different from the a7siii framing (where the lever was the sensor LINK depth) — on the A7 III the raw link
  is already high-bit.
- The dfelog camlog did NOT print an explicit bit-depth/receiver-type string (unlike the a7siii log), so the
  value must be pinned in code.

**Refined frontier:** find where the video path reduces 14-bit -> 8-bit before the encoder. Encoder input is
author-confirmed to accept 10-bit, front end is 14-bit, so the clamp is the **ISP/image-stage output bit
depth** (the `img` stage: `imgSGC`, `dfe_img0/1 0x63e16a38/0x63e17ab4`) feeding the encoder
(`[CODEC V ]input_image_bit_depth 0x63eb98ea`, `inputBitLength 0x63eb26e7`, `outputBitLength 0x63eb2733`).

**Ghidra targets for tomorrow (refined):**
1. `input_image_bit_depth` / `inputBitLength` / `outputBitLength` — the image-stage -> encoder handoff;
   find the field/register that sets video output bit depth and whether 10 is accepted.
2. `getBitLength` (`0x63efddd3`), `videoBitLen` (`0x63eb4c65`, `0x63eb6e46`) — the video bit-length state.
3. The `img` SGC / ISP output config (near `imgSGC`, `dfe_img0/1`) — where 14-bit is truncated for video.
4. De-prioritize `SetRawBitNum` / sensor link: the front end already delivers 14-bit; the cut is downstream.
