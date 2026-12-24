# Pro 422 Bitrate — full spec

MODS-tab toggle for the **A7 III (ILCE-7M3), firmware 4.04, NTSC modes only**. When ON, the camera's six XAVC S high-bitrate movie modes record **H.264 High 4:2:2, 10-bit coded (`yuv422p10le`)** at a higher bitrate cap. When OFF, the stock bytes are restored exactly.

Source: [`src/pro_422_bitrate/pro_422_bitrate.c`](../src/pro_422_bitrate/pro_422_bitrate.c) · built mod `components/Pro422Bitrate.mod` (2,044 B, sha256 `f9dc418a…`) · in pack `MLV2.TAR` `ba116dfa…`.

## Recording modes

Pick the stock mode in MENU → File Format **XAVC S 4K** / **XAVC S HD** → Record Setting. Resolution, frame rate, GOP, container (MP4) and audio stay stock; only the encoder row changes.

| Stock mode (menu) | Resolution | Frame rate | Stock format | **Stock bitrate** | With Pro 422 ON | H.264 level | **Pro 422 cap** | Measured with Pro 422 (2026-12-08) |
|---|---|---|---|---|---|---|---|---|
| XAVC S 4K 24p 100M | 3840×2160 | 23.98p | High 4:2:0 8-bit | 100 Mb/s (table cap 97) | **High 4:2:2 10-bit** | 5.1 | **150 Mb/s** | 150.9 Mb/s |
| XAVC S 4K 30p 100M | 3840×2160 | 29.97p | High 4:2:0 8-bit | 100 Mb/s (table cap 97) | **High 4:2:2 10-bit** | 5.1 | **150 Mb/s** | 151.6 Mb/s |
| XAVC S HD 24p 50M | 1920×1080 | 23.98p | High 4:2:0 8-bit | 50 Mb/s | **High 4:2:2 10-bit** | 4.1 | **194 Mb/s** | 112.7 Mb/s |
| XAVC S HD 30p 50M | 1920×1080 | 29.97p | High 4:2:0 8-bit | 50 Mb/s | **High 4:2:2 10-bit** | 4.1 | **194 Mb/s** | 100.4 Mb/s |
| XAVC S HD 60p 50M | 1920×1080 | 59.94p | High 4:2:0 8-bit | 50 Mb/s | **High 4:2:2 10-bit** | 4.2 | **194 Mb/s** | 161.7 / 155 Mb/s |
| XAVC S HD 120p 100M | 1920×1080 | 119.88p | High 4:2:0 8-bit | 100 Mb/s (table cap 97) | **High 4:2:2 10-bit** | 5.1 | **200 Mb/s** | 198.8 Mb/s |

- Stock bitrate = the number in Sony's menu name. In the firmware table the 100M rows are capped at 97 Mb/s, the 50M rows at 50 Mb/s (units of 64 b/s). The stock control clip (4K 30p, mod OFF) measured 103.6 Mb/s in ffprobe.
- All clips checked with ffprobe: profile `High 4:2:2`, `yuv422p10le`. A clip with the mod OFF was stock `High`, `yuv420p`, 103.6 Mb/s.
- The 4K and 120p modes record at their cap. HD 24p/30p/60p are variable bitrate: 100–162 Mb/s depending on the scene, under the 194 Mb/s cap.
- Not covered: PAL (25p/50p/100p) modes, the other bitrate options (e.g. 4K 60M, HD 25M/16M, HD 120p 60M), AVCHD. Those record stock.

## What the 10-bit means

- The encoder writes real 10-bit codes: 730–959 of 1024 Y levels used in 3-frame samples, ~75 % of samples not multiples of 4.
- **The image reaching the encoder is still 8-bit** (the camera's ISP has no 10-bit output path; see the public research repo). You gain 4:2:2 chroma, higher bitrate and 10-bit coding precision (smoother grading of the encoded result), not extra sensor tonal range.

## What it patches

30 blocks, 108 bytes, all in the firmware's read-only XAVC S encoder tables (`.rodata`). No code patches, no hooks. Per mode, 5 blocks:

| Block | Stock → target | Meaning |
|---|---|---|
| Profile row (6 B) | `64 LL 01 00 05 07` → `7a LL 02 01 04 06` | profile_idc 100 (High) → 122 (High 4:2:2); level LL kept; chroma_format 1 (4:2:0) → 2 (4:2:2); bit-depth flag 0 → 1 and two encoder format codes (meanings inferred from the stock 10-bit rows) |
| Bitrate (4 B, LE) | 4K/120p `0x172068`, HD `0x0bebc1` → 4K `0x23c346`, HD `0x2e40d1`, 120p `0x2faf08` | Bitrate cap (units of 64 b/s: 97 / 50 → 150 / 194 / 200 Mb/s) |
| CPB codes (1 B + 1 B) | `07`/`06` and `05`/`04` → `08` and `06` | Coded-picture-buffer size codes for the higher rate |
| Mode descriptor (6 B) | `00 01 01 03 05 07` → `01 02 01 03 04 06` | Second table: same profile / chroma / format switch (120p row: `…02 01 07` → `…02 00 06`) |

Table addresses per mode are in the source (`BLK[]`).

## Safety

- Checks the firmware's `LIRO` header (PA `0x035c6000`) and the guard byte `G+0x3c` (`0x6433ccac`, must be `0x00`, never written) before anything.
- Every block must hold the exact 4.04 stock (or target) bytes, otherwise nothing is written. Every write is read back; any failure rolls back all written blocks.
- Never touches the addresses that broke 24p in earlier research (`0x635d6106`, `0x63957d66`, `0x63957fe2`).
- RAM only. A battery pull (~10–15 s) returns the camera to stock.

## Behaviour to know

- **ON/OFF takes effect live**, no power cycle needed.
- **The patch survives the power switch** (OFF → ON with the battery in): clips after it are still High 4:2:2 10-bit, even before you run the launcher again. Only a battery pull clears it. Turn the mod OFF (or pull the battery) to get stock recording back.
- The log `/tmp_bt/mods/pro_422_bitrate.log` (`--fetch-logs`) shows `p422_pre_on/off <mask>` (state before the toggle: `3fffffff` = all 30 patched, `00000000` = stock) and `p422_on/off 0000001e` (all blocks written).
- **Playback:** the camera's own playback can't decode 4:2:2 10-bit and shows glitches. The files are fine: VLC, DaVinci Resolve, Premiere, Final Cut and ffmpeg play them clean.
- Safe together with Recipe Lab and Film Sims 3D (tested: toggling Pro 422 with both colour mods locked, no crash).
- **Card:** use a fast UHS-II V60/V90 card in slot 1 for 150–200 Mb/s (recommended; slower cards not tested).

## Tests

- Unicorn (`src/pro_422_bitrate/test_pro_422_bitrate_unicorn.py`, needs your own `av-cam.bin` 4.04): **11/11** — stock match, exact 108-byte write with no other writes, idempotent ON/OFF, byte-identical OFF restore, refusals (guard ≠ 0, bad LIRO, unexpected bytes, `/dev/mem` error), partial-write rollback, half-patched state mask.
- QEMU: MODS tab ON/OFF, guest RAM verified.
- Camera: 2026-12-08 (all 6 modes + stock control), 2026-12-09 (power-switch persistence; stability pack).

## Not tested yet

- Long takes (overheating, card stalls at 200 Mb/s), audio sync over long takes.
- One open case: clip C0009 (2026-12-08) recorded stock 8-bit although the log shows only `p422_on`. Cause unknown; check `ffprobe` on the first clip of a shoot.
