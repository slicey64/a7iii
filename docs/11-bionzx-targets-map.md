# BIONZ X Mod Targets Map (`ILCE-7M3` / A7 III FW 4.04)

Static, read-only mapping of candidate `bionz-x-research` mod targets on Sony A7 III (`ILCE-7M3`) FW 4.04 `av-cam.bin` (`18,449,784` bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, flat load `VA = file_offset + 0x635C6000`).

> **RAM-kit persistence constraint:** On A7 III (`test18`), executable `.text` (`0x635C6000..0x63DCE15C`) code-byte patches do **not** persist under the RAM patch kit, whereas `.rodata` (`0x63DCE15C..0x64046115`) and `.data` (`0x64696C80..0x6475E578`) table/pointer patches **do** persist. Each target below therefore records an explicit **DATA-vs-CODE persistence verdict** before any mod authoring.

---

## 1. `slog3_ext` / `Arrivederci` (S-Log3 EC Curve) — **MAPPED (LUT DATA-ONLY; OUTPUT LIMIT OPEN)**

### Positive Control
Using the same `picmap.json` / `litmap.json` / GOT (`0x647538b4`) + Ghidra 12.2 headless pipeline on `av-cam.bin`:
- `0x63e34054` (`config_start_param_avc`): `5` PIC references in `0x639f1e78` (`0x639f1eb0`, `0x639f1f3a`, `0x639f1f86`, `0x639f2020`, `0x639f2086`) **[verified]**.
- `0x63e33e74` (`config_start_param_hevc`): `5` PIC references in `0x639f1e78` **[verified]**.

### Addressing Chain & S-Log3 LUT Record (`av-cam.bin`)

| Role | VA | File Offset (`VA - 0x635C6000`) | Section | Details |
|---|---|---|---|---|
| GOT slot (`GOT + 0x6e24`) | `0x6475a6d8` | `0x11946d8` | `.got` (`.data`) | Holds pointer `0x647293a0`; loaded via `litmap` offsets in `0x63bad536`, `0x63bad94e`, `0x63bae288`, `0x63bae964` **[verified]** |
| Master Gamma Pointer Table | `0x647293a0` | `0x11633a0` | `.data` | `36 × 2` (`72`) `uint32` pointers (`[gamma_no * 2 + subindex]`) for `gamma_no = 0..0x23` **[verified, decomp]** |
| PP Gamma -> `gamma_no` map | `0x63f8a8d0` (`GOT + 0x452c`) | `0x9c48d0` | `.rodata` | `PP_GammaType` index `12` (`0x0c`) maps to `(0x1f, 0x1f)` at `+0x18..+0x19` (`0x63f8a8e8`) **[verified, decomp]** |
| S-Log3 pointer slot (`[0x1f * 2 + 1]`) | `0x6472949c` | `0x116349c` | `.data` | Holds `0x63e7d90c` (`[0x1f * 2 + 0]` at `0x64729498` is `0x00000000`) **[verified]** |
| **S-Log3 EC Tone-Curve Record (`gamma 0x1f`)** | **`0x63e7d90c..0x63e7d9e5`** | **`0x8b790c..0x8b79e5`** | **`.rodata`** | `0xda` (`218`) bytes = `109 × uint16`; **unique** copy in `av-cam.bin` **[verified]** |
| S-Log3 Highlight Clip Plateau (`[87..95]`) | `0x63e7d9ba..0x63e7d9cb` | `0x8b79ba..0x8b79cb` | `.rodata` | `9 × uint16` all equal **`0xc8c0`** (`51392 = 803 * 64`); only `5+`-word `0xc8c0` plateau in `av-cam.bin` **[verified]** |
| BlackGamma modifier tables | `0x647294c0` (`GOT+0x62bc`), `0x64729364` (`GOT+0x9f3c`) | `0x11634c0`, `0x1163364` | `.data` | Pointers to `1025 × uint16` (`0x802` B) curves (`0..65535`); indices `0..6` and `0..13` verified monotonic to `0xffff` **[verified]** |
| Segment X-knot tables | `0x63e7be80` (starts), `0x63e7bc2a` (widths) | `0x8b5e80`, `0x8b5c2a` | `.rodata` | Starts `(0,32,64,128,256,512,1024,2048,4096)`, widths `(32,32,64,128,256,512,1024,2048,4096)` **[verified, decomp]** |

#### `0xda`-Byte (`109 × uint16`) EC Gamma Record Layout (`0x63e7d90c`)
- `+0x00..+0xbf` (`[0..95]`, `96 × uint16`): Output Y curve in **Q6 fixed point** (`10-bit code × 64`, range `0..65535`).
  - For `gamma 0x1f`: starts at `0x1500` (`5376 = 84 * 64`), hits `418` (`0x6880`) at `X=128` (`[32]`), `502` (`0x7d80`) at `X=256` (`[48]`), `581` (`0x9140`) at `X=512` (`[56]`), `659` (`0xa4c0`) at `X=1024` (`[64]`), `731` (`0xb6c0`) at `X=2048` (`[72]`), `775` (`0xc1c0`) at `X=3072` (`[80]`), and **plateaus at `803` (`0xc8c0 = 51392`)** across `[87..95]` (`X = 3968, 4096, 4608, 5120, 5632, 6144, 6656, 7168, 7680`). **[verified]**
- `+0xc0..+0xd1` (`[96..104]`, `9 × uint16`): Segment log2 counts `(3, 3, 4, 4, 3, 3, 3, 4, 3)` (`8+8+16+16+8+8+8+16+8 = 96` knots spanning `X = 0..7680` across `[0..8192)`). **[verified, decomp]**
- `+0xd2..+0xd9` (`[105..108]`, `4 × uint16`): Metadata `(7, 0x1f, 0, 1)` where `+0xd2` (`7`) controls `BlackGammaRange`/`BlackGammaLevel` applicability in `0x63bad704`, and `+0xd4` is `gamma_no = 0x1f`. **[verified, decomp]**

#### Consumer Verification & Clamping Check (Ghidra 12.2 Decompilation)
All 4 literal references to `0x6e24` (`GOT+0x6e24`) and downstream EC / ISP callers were decompiled (`scratch/decomp_ec_gamma.c`, `scratch/decomp_ec_consumers.c`):
- **`0x63bae268` (1066 B, curve builder):** Reads `uint16` Q6 values from `0x647293a0[gamma*2+sub]`.
  - When `BlackGamma == 0`: copies raw 16-bit Q6 (`param_1+0x646 == 1` via `0x63bae934`) or rounds Q6->10-bit via `(v >> 6) + round_bit`, clamped only at **`0x3ff` (`1023`)** (`0x63bae5ce`). **[decomp]**
  - When `BlackGamma != 0`: interpolates via `0x63dbeaae` / `0x63dbea82` through a `1025`-entry `bgamma` table (`idx = y16 >> 6`, max `1023` -> reads `idx..idx+1 <= 1024`), clamped only at **`0x3ff` (`1023`)**. **[decomp]**
- **`0x63bad560` (162 B, validator):** Checks `gamma_no == 0x1f`, sets `[globals+0x16f4] = 1`, and **returns `0` immediately** before the `< 0x3ff` `EC_CORRECTGAMMA_ERROR` check. No clipping. **[decomp]**
- **`0x63bae10c` (330 B):** Interpolates the built 96-entry curve at `[param+0x6c6]` via `0x63dbc976`; works on any monotonic curve with `curve[95] > curve[0]`. **[decomp]**
- **`0x63bae984` (1222 B, live/movie EC pipeline <- `0x63bcce84` <- `0x63bccfd4` / `0x63bcd014`):** Calls `0x63bae268` (10-bit curve -> `param_1+0x1d7c`) and `0x63bae934` (16-bit Q6 curve -> `param_7+0x1b0`), then packs 96 `(X, Y)` entries (`uVar5 << 2`, up to `0x3fffc`, 18-bit unsigned) into ISP descriptor buffers and writes tags `0x7807`/`0x7808`/`0x780a` via `0x63d25ab4` / `0x63d25b20`. **No `803` clamp.** **[decomp]**
- **`0x63bae704` (`<- 0x63bcaa9c`), `0x63baee60` / `0x63baeed8` (`<- 0x63bd5944`):** Same `0x63bae268 -> 0x63bad560 -> 0x63bae10c` chain. **No `803` clamp.** **[decomp]**
- **`0x63bc8158` (`EC_YCSetUp.cpp`):** Sets Y multiplier `uVar3 = 0x400` (`1.0x`) for `gamma == 0x1c, 0x1d, 0x1f`. **[decomp]**
- **`0x63bc8910` (`EC_YCYKnee.cpp`):** `0x63e45868[0x1f] == 0` -> defaults Knee `(0x50, 0x40)` when knee is off. **[verified, decomp]**
- **`0x63badf90` (`job_EC_CalcCaptureGamma`):** Maps `gamma_no = 0x1f` + `PP_ColorMode` to MakerNote gamma tag (`0xb`, `0xc`, or `10`), no LUT clamp. **[decomp]**
- **Binary-wide constant check (`litmap.json` + byte scan):** `0` literal loads of `0x323` (`803`) or `0xc8c0` (`51392`) anywhere in `av-cam.bin`. **[verified]**

#### Persistence & Mod Layout Verdict (EC Curve Only)
- **Verdict: the curve extension itself is a persistent DATA-only change; that does not establish that encoded MP4 luma can exceed the downstream ceiling.** **[verified, decomp]**
- **Patch surface:** Either:
  1. Modify `[65..95]` (`0x63e7d98e..0x63e7d9cb`, `.rodata` file offset `0x8b798e..0x8b79cb`) — or just the flat plateau `[87..95]` (`0x63e7d9ba..0x63e7d9cb`, 18 bytes) — in Q6 units (`desired_10bit * 64 <= 0xffc0`), **or**
  2. Redirect the 4-byte `.data` pointer at **`0x6472949c`** (`file offset 0x116349c`) to a custom `0xda`-byte EC gamma record in unused `.data`/RAM-kit space.
- **Safety caveat:** Keep the patched `[0..95]` Y values monotonic and `<= 0xffc0` (`1023 * 64`) or `0xffff` (`bgamma` table upper index `0xffff >> 6 = 1023`, reading `bgamma[1023..1024]`).

### Follow-up: DevelopController / SplitEncode and AIF route (handoff dated 2026-12-06)

This is a separate development-path trace, not an extension of the movie EC/YC closure above and
not the RCRAW AIF path in §4. Source scripts and bounded evidence reports are preserved in the
[FW 4.04 gamma/AIF handoff](../research/handoffs/A7III_FW404_Gamma_AIF_Research_Handoff_2026-12-06/START_HERE.txt).
It uses the same `av-cam.bin` SHA-256 recorded at the top of this document.

- **Gamma record:** the S-Log3 EC record remains `PA 0x03E7D90C` / `VA 0x63E7D90C` / file
  offset `0x8B790C`, with 109 `uint16` entries and Q6 curve values. That is evidence of the
  coefficients' numerical format only; it does not establish frame-buffer or encoded-video
  precision.
- **Conditional request route:** a development request passes an outer handle/type/position
  through its request record, Split configuration and extent module. The traced branch continues
  `0x1248A4 -> 0x123F2C -> 0x12265C -> 0x6B5D38 -> 0x12E538 -> 0x12E490 -> 0x1B3B1C ->
  0x705A38`. RTTI identifies `CamCore::DevelopController`; its constructor at file offset
  `0x1B5568` installs vtable VA `0x646B9168`, whose initialization virtual is file offset
  `0x705804`. These are static, conditional-path findings.
- **Controller/AIF bank join:** bounded native tests composing the shared base constructor and
  a prefix of `DevelopController` initialization pair bank 0's gamma-related base
  `0xF3000000` with AIF channel 0 base `0xF3002200`, and bank 1's `0xF3100000` with channel 6
  base `0xF3102200`. The actual registered controller and bank selected for the request are
  unresolved. A shared bank does not prove shared pixels, image direction or higher precision.
- **AIF setup:** `pbl_aif_set_func` is named by the firmware diagnostic at file offset `0x92DB3C`.
  Register setup at file offset `0x412E4C` uses 12-byte records at VA `0x63E33158` / file
  offset `0x86D158`. The tested first 28 records include the paired F300/F310 channel ranges.
  The table's full bound, runtime binding and selected interface for this request remain open.
- **JPEG destination:** a separate larger resource in the traced ready branch receives JPEG
  marker/header bytes at `base + position`. This establishes a write destination on that branch,
  not an incoming high-precision pixel buffer. The traced SplitEncode/JPEG route has not been
  shown to feed the AVC movie encoder, still-capture processing or live preview.

This handoff therefore does not establish genuine 10-bit video, pixel packing, sensor-to-encoder
precision, HDMI output, a still-photo LUT path, or a safe patch point. The next useful static link
is the controller registry key through development stack `+0x30C` -> record `+0x74` ->
`ApiSplitEncode` object `+0xE0` -> configuration `+0x2C` -> request word 0, followed by resolving
the active registry instance/bank and comparing its resources with SyncYCOut and AVC input.

---

### Follow-up: Y = 226 Ceiling & Upstream Diff (Wave 29)

This follow-up separates the persistent EC-curve edit from the later movie-Y path. It uses the
three supplied A7 III clips as ground truth (no re-test): stock record `[87..95] = 803` reached
`Y=224`; the `[65..95] = 672..887` extension reached a hard `Y=226` ceiling in both ISO 800 and
ISO 2000 clips, with only sparse `Y=227` pixels. Chroma values changed between those clips while
the luma ceiling did not. This supports a cap or shoulder after RGB-derived luma is formed and
rules against sensor-channel saturation as the sole explanation. It does not, by itself, name the
block that applies the cap.

#### Upstream cross-check: `ivica00/bionz-x-research`

Checked the local clone at `/tmp/bionz-x-research`, commit `e1c78c3` (2026-12-04), including
`mods/slog3_ext`, `mods/arri_isp/arrivederci`, `mods/arri_isp`, and their S-Log3/ARRI evidence and
READMEs. These paths target ILCE-6400/ZV-E10 firmware, not A7 III addresses.

| Upstream item | Data/code actually changed | What it establishes about final 8-bit MP4 Y |
|---|---|---|
| `mods/slog3_ext` (A6400 FW 2.00 / 8.2.5.7; EC record 31 at `0x63E3C9D8`) | Only words `[88..95]`: 10-bit codes `816, 828, 839, 849, 858, 867, 874, 882`, stored as `code × 64` Q6 words. It does not write YC setup, `EC_YCYKnee`, B8, a Y-clip table, or encoder state. | Its README estimates `201→221` using an explicitly assumed `round(v/4)` quantizer. This is a model estimate, not an MP4 measurement; the repo says real-camera output and the final encoder scale were not measured. No A6400 maximum Y is established. It does not test 940 or 1023. |
| Tested `Arrivederci` A6400 build | Replaces all 96 record-31 values with an ARRI curve whose generated final word is `0xF780` (990 × 64, Q6), and changes B8 to a fitted 3×3 Q10 matrix. The checked-in fitted matrix is `[[1698,-670,-4],[-105,1408,-279],[90,-478,1412]]`. | The sources model matrix → curve → 8-bit conversion, but do not report a measured maximum MP4 Y or a Y=226/224 limit. B8 is a color/look transform, not documented as a white-clip control. |
| `Arrivederci` supporting paths | The generated data header includes `SABIN_EMBEDDED`; `sync_sabin()` bind-mounts six movie PSF/Spica filter files. `REFADR_EMBEDDED` (RefAdr0 table plus `CC_TUNING=0xffff` bypass) and `COLOR_HAS_WB` are conditional and absent from the checked-in A6400 data header. The 5×9×9 YCbCr LUT is explicitly not included because no Movie target was located. | No YC setup, knee, explicit YC clip, encoder range, or 226-level clamp is changed by the tested tone/matrix path. The optional filter files and CC/RefAdr variants are not evidence of a Y-ceiling bypass. |
| `mods/arri_isp` staging work | Offline staging for gamma, matrix, and 3D-LUT data, gated on Movie/S-Log3/S-Gamut3.Cine/Knee-Off state. Its README says the active Movie consumer/commit path remains unverified. | It does not establish a live YC clip register or a measured luma ceiling. |

The A6400 record-31 peak in `slog3_ext` is code **882** (stored as `882 × 64`), not 887/940/1023.
The ARRI curve's generated peak of code 990 belongs to a different tone curve, not the S-Log3 extension. The A6400 B8 values and
addresses (for example PA `0x0444B1D4` on the tested 8.2.6.0 build) must not be treated as an A7
III `.rodata`/`.data` location. The corresponding VA `0x6444B1D4` lies in the A7 III image's
zero-filled `.bss` range; this pass did not map an A7 III B8 initializer or prove that the A6400
matrix lifecycle applies unchanged.

#### A7 III YC / knee path and the missing exact clamp

- **YC setup (`0x63BC8158`, caller `0x63BC85D0`):** PP-on `gamma=0x1f` selects offset `8`
  (`[EC+0x5A6]`) and computed gain byte `136` (`0x88`, `[EC+0x5A7]`). The setup uses `0x400` as
  the unity Y multiplier and derives a range correction from `0x3FC00 / 0xEF` (`1092`, about
  `255/239`). GOT slot `GOT+0xA25C` (`0x6475DB10`) resolves to the EC BSS work object at
  `0x64184340`; thus `[EC+0x5A6..0x5A9]` is `0x641848E6..0x641848E9`, and
  `[EC+0x163C..0x163D]` is `0x6418597C..0x6418597D`. A second context pointer from
  `GOT+0x374` (`0x64753C28`) resolves to `0x643455F8` and receives setup fields at `+0x16F0/+0x16F2`.
  These are BSS work values, not persistent file tables.
  Thus the stored EC code is not simply `MP4 Y = code/4`: for stock `803`, the nominal gain/offset
  path is about `Y=221–222`, rather than the naive `201`; applying that same nominal arithmetic
  to 887 gives about `Y=244–245`, well above the measured 226. It does not by itself account exactly
  for the measured `224`; the remaining roughly two codes were not isolated to a specific
  fixed-point, matrix, scaler, or knee operation. `0x63BC7FD4` also fills the local YC setup
  structure at `+0x0E..+0x18` from defaults and PP overrides; no fixed 226 clamp appears there.
- **EC knee (`0x63BC8910`, called by `0x63BC7FD4`):** the gamma-index table `0x63E45868` has a
  zero entry at index `0x1F` (`0x63E458E4`, file offset `0x87F8E4`). With PP Knee Mode Auto (`0`,
  the supplied PP8 state), the function selects Knee Point `0x50` (80) and Knee Slope `0x40` (64),
  then writes them to EC work state `[EC+0x163C..0x163D]`. This is the strongest mapped software
  candidate for the downstream highlight shoulder, but decompilation does not prove that these
  values produce a hard code-226 cap.
- **YC parameter handoff:** `0x63BB5B08` / `0x63BB7098` and related callers invoke `0x63BC7FD4`,
  `0x63B62FC4`, and `0x63BC5298` to build and pass YC parameters. The EC gamma builder at
  `0x63BAE984` sends 96 curve points through tags `0x7807`, `0x7808`, and `0x780A`; its primary
  and secondary curve loops contain no 803/887 or Y=226 clamp. The `0x780x` tags observed here
  identify gamma descriptors, not a located Y-clip register.
- **Not found:** no software compare/clamp at `Y=226`, no mapped `0xE2` clip setting, and no
  A7 III `.rodata`/`.data` YC white-clip table tied to `0xE0`, `0xE2`, `0xEB`, `0xDB`, `0x380`,
  `0x388`, `0x3FC`, or `0x3FF`. Numeric/literal scans do not prove that no hardware control
  exists; they mean the exact cap field has not been identified in the examined firmware path.
  The standard 8-bit video-range bounds alone do not explain a ceiling at 226.

**Q1 — Why stock 803 gives Y=224 rather than 201:** 803 is the EC curve's 10-bit-domain code,
not the final MP4 luma byte. The PP8 YC setup applies the mapped offset/gain/range correction,
which brings the nominal value to roughly 221–222; the remaining roughly two codes were not
isolated to a specific later operation. `803/4` does not directly predict the recorded luma.

**Q2 — What exact block clamps the extension at Y=226:** the evidence localizes the limit to the
post-RGB luma/YC output path, downstream of the extended EC curve. The configured EC Y-knee
(`0x63BC8910`, default 80/64) and the YC parameter handoff are the mapped candidates. Static
analysis did **not** identify the exact hardware register/table or prove which one imposes the
hard 226 ceiling. The specific clamp is therefore **unresolved**, rather than a verified
`EC_YCYKnee` or encoder clamp.

#### Q3 — DATA-only versus CODE persistence verdict

`test18` keeps image `.rodata`/`.data` edits but restores `.text`. Runtime EC fields below are
written into BSS during setup and rebuilt; they are not persistent table controls.

| Candidate lever | Persistence class | Verdict for exceeding Y=226 |
|---|---|---|
| S-Log3 EC words `[65..95]` at `0x63E7D98E..0x63E7D9CB` | `.rodata`; persistent under `test18` | Verified to increase programmed EC values through 887, but measured output still clips at 226. No further LUT increase alone is a verified bypass. |
| Push EC values above 887 (for example 940 or 1023) | Same persistent `.rodata` table; builder's 10-bit path clamps at 1023 | Values through the 10-bit ceiling can be represented, but the observed downstream ceiling remains. No evidence that 940/1023 lifts it. |
| Redirect S-Log3 pointer `0x6472949C` to another curve record | `.data`; persistent under `test18` | Changes which curve is consumed, not the downstream YC/knee limit. Not a verified bypass. |
| Change `0x63E45868[0x1F]` | `.rodata`; persistent under `test18` | Could change knee-mode selection. The static path does not show a value that disables the 226 ceiling, so bypass is unproven. |
| Change `EC_YCSetUp` gain/offset formula (`0x63BC8158`) | `.text` | A code change would be restored by `test18`; no DATA-only formula control was found. Runtime `[EC+0x5A6..0x5A9]` values are BSS outputs rebuilt at setup. |
| Change `EC_YCYKnee` code or runtime point/slope `[EC+0x163C..0x163D]` | `.text` code, or BSS working state | Code edits revert; direct working-state edits are overwritten. The `.rodata` selector table above is persistent but has no proven bypass value. |
| Change an RGB/B8 matrix | A6400's tested B8 is backup-backed runtime data; A7 III counterpart not mapped as file `.rodata`/`.data` | A matrix can change colors/RGB values, but does not remove a downstream luma cap by evidence here. No A7 III DATA-only matrix fix is verified. |
| Change ISP YC clip/white-clip or Imola tables | No exact A7 III table/field located | No data-only candidate or persistence claim can be made until the control is mapped. |

**Verdict:** raising the EC table is a persistent DATA-only curve change, but a DATA-only fix for
recorded luma above 226 is **not established**. The static evidence also does not prove that such
a fix is impossible: the exact downstream hardware clip control remains unmapped. A `.text`
bypass would not survive `test18`.

### Follow-up: DEV / DevYcSetter & Downstream Clamp Trace (Wave 30)

This pass accepts the supplied `C0183.MP4` result as ground truth and did not repeat the camera
test. With PP8 Knee set to Manual, Point=max, Slope=+5, the histogram still has a `Y=226` wall:
13.095% (`35,842,561` pixels) at 226 and 0.046% at 227 (about a 286-fold drop). The unchanged wall rules
out the menu Knee setting as the direct ceiling control.

#### DEV / PQD0 address map

The A7 III RTTI/vtable cluster identifies `DevYcSetter` at RTTI `0x646EDF1C` / vtable
`0x646BA068` and `DevYcpSetter` at RTTI `0x646EDF28` / vtable `0x646BA078`. Their constructor
wrappers (`0x6378197C`, `0x6378199C`) set the object vtable and call the common base constructor;
their callback wrappers (`0x63CDDBC0`, `0x63CDDBD2`) then forward to `0x63ACD120`. These are
object setup/dispatch wrappers, not direct register writes.

At `.rodata` `0x63E4656C` (file offset `0x88056C`), an 8-byte-row table maps descriptor IDs to
device register addresses. **Row layout (corrected 2026-12-04):** each row is
`{ u16 descriptor_id, u16 width_bytes, u32 device_addr }`, little-endian. The block is delimited
by an all-zero 8-byte row at each end (`0x880564` before it, `0x88096C` after it); an
`{addr, id, width}` reading instead makes the block appear to begin and end with a half-zero row,
which is how the original Wave 30 pass shifted every ID by one row and every row boundary by
4 bytes. The IDs and ranges below supersede the first revision of this subsection.

The block runs **128 contiguous rows**, `0x63E4656C..0x63E4696B` (file `0x88056C..0x88096B`),
covering `0xF3015A00..0xF3015BA4` with IDs `0x0FD9..0x1058`; there is **no separator or gap at
row 23 or row 27**, so the class split below is a count match against the A6400 donor audit
(`DevYcSetter` 23 regs, `DevYcpSetter` 4 regs) plus the assumption that the Yc block starts
exactly at `0xF3015A00`. Direct xrefs to the individual table rows and a PP8-specific call from
the Movie setup path were not recovered, so the class association remains structural, not proven.

| Setter | Table range (VA; file offset) | Descriptor IDs | Device register addresses (width) |
|---|---|---|---|
| `DevYcSetter` (23 rows) | `0x63E4656C..0x63E46623`; `0x88056C..0x880623` | `0x0FD9..0x0FEF` | `0xF3015A00`(1), `A04`(1), `A05`(1), `A06`(1), `A08`(1), `A0C`(2), `A10`(2), `A14`(1), `A16`(1), `A18`(2), `A1A`(2), `A1C`(2), `A1E`(2), `A20`(1), `A24`(1), `A28`(1), `A2A`(1), `A2C`(2), `A2E`(2), `A30`(2), `A32`(2), `A34`(2), `A38`(2) |
| `DevYcpSetter` (4 rows) | `0x63E46624..0x63E46643`; `0x880624..0x880643` | `0x0FF0..0x0FF3` | `0xF3015A40`(1), `A44`(1), `A48`(2), `A4A`(2) |

Each row's ID is the first halfword and its address the trailing word, so e.g. file offset
`0x88056C` is `id=0x0FD9, width=1, addr=0xF3015A00` and `0x880624` is
`id=0x0FF0, width=1, addr=0xF3015A40`.

The **width column is the one new lead this table offers.** Of the 23 `DevYcSetter` rows, 11 are
1-byte and 12 are 2-byte (`A0C`, `A10`, `A18`, `A1A`, `A1C`, `A1E`, `A2C`, `A2E`, `A30`, `A32`,
`A34`, `A38`); the A6400 donor audit reports `DevYcSetter` registers up to 9-bit (`0x1FF`), which
can only live in the 2-byte rows. **If that donor-reported range also applies to A7 III**, any
Y white-clip/black-clip threshold wider than 8 bits would be constrained to those 12 registers.
This is a donor-informed hypothesis, not measured A7 III register semantics, and makes those
rows the better-justified probe set than the table as a whole.

The table maps register addresses to descriptor IDs and widths; it does **not** contain the
runtime register payloads or semantic labels such as Y-white-clip, black-clip, or
full/legal-range. No specific row was identified as a 226/235 clamp. The 12-class Dev*/Head* RTTI
cluster continues after these two classes, but its existence alone does not establish a
connection to the Movie PP8 setup.

The Movie setup branches at `0x63BB5B08` and `0x63BB7098` call `0x63BC7FD4`, `0x63B62FC4`, and
`0x63BC5298` to build and hand off EC/YC state. No direct call from those paths to either
DevYcSetter wrapper was found; an indirect registration/dispatch path remains possible. The local
`[r4+0x0E..0x18]` setup fields are defaults and PP overrides passed through the YC setup chain, not
a literal 226 threshold.

#### EC fields, ISP descriptors, and downstream blocks

The remaining static references to the EC bytes resolve to accessor serialization routines:
`0x63B7D668` reads `[EC+0x5A6..0x5A7]`, `0x63B86684` reads `[EC+0x5A8]`, and `0x63B877A4`
reads `[EC+0x5A9]` and the low byte of `[EC+0x1638]`. `0x63B8775C` reads `[EC+0x163C..0x163D]`.
These getters copy values into callback output buffers; their direct bodies do not write DEV MMIO
or ISP descriptors. The Movie setup path still sets offset 8 and gain 136 for PP-on gamma `0x1F`
through `0x63BC85D0`, then passes the built YC parameters onward.

`0x63D25AB4` and `0x63D25B20` update four-byte payloads in 12-byte ISP descriptor records; they
are not the hardware writer. `0x63BAE984` uses tags `0x7807`, `0x7808`, and `0x780A` for primary
and secondary gamma curves. Other direct callers program different tag groups, including
`0x78A0..0x78DF`, `0x78B0..0x78BF`, `0x78EB..0x78EF`, `0x78F7..0x7920`, and `0x794A/0x794B`.
`0x63BCD014` calculates one of these downstream ISP blocks and applies fixed-point limits such as
`0..0x7800`, `0..0x400`, and `0x3CF..0x800`; none is a mapped 8-bit Y threshold or a named white
clip. Tag meanings beyond the EC curve descriptors remain unresolved, so this ISP consumer remains
a live target for further semantic decoding.

The checked `3DLUT` and anti-clipping anchors did not yield a static 226 threshold or a proven
Movie PP8 consumer. `0x639F12BC` builds an Imola encoder-start packet from stream configuration;
`0x639E09B0` handles that start command. Those functions configure an encoder session and do not
show a per-pixel luma clamp. The A6400 donor audit describes APL0/DCE/DCD transport as 8-bit, but
that hardware mapping is not proof of A7 III range-clamp semantics. The firmware pass therefore
does not locate the hard ceiling in DEV, APL0, 3DLUT, or IMOLA.

#### Falsification target and persistence verdict

The exact `Y=226` clamp remains **unresolved**. The next concrete static target is to resolve the
consumer and payload semantics for `0xF3015A00..0xF3015A4A` together with the non-curve ISP tags
`0x78EB..0x7920`, then falsify whether any PP8 setup value encodes a Y limit near 226. The table
at `0x63E46570` is `.rodata` (file offset `0x880570`) and persists under `test18`, but it only
maps register addresses to IDs; editing it is not a supported clip change. No exact clip address,
payload, or safe patch target was identified, so no firmware patch is justified from this pass. The corrected row
layout does not change this verdict: an ID/width/address map is address metadata either way.

The per-gamma gate `0x63E45868[0x1F]` at `0x63E458E4` (file offset `0x87F8E4`) and S-Log3 curve
record `0x63E7D90C` are both persistent `.rodata`. Changing the gate could still alter the EC
knee-selection branch, and raising curve entries above 887 can still alter the upstream curve up
to the builder's 10-bit limit. Neither has a demonstrated route past the downstream 226 wall;
the supplied Manual-Max result lowers the case for treating a knee-mode edit as the fix. Changes
to `.text` setup code revert under `test18`, while runtime EC/YC values in BSS are rebuilt.

### Follow-up: DevYcSetter Table Consumer & 226 Falsification (Wave 31)

This is read-only A7 III FW 4.04 `av-cam.bin` analysis (18,449,784 bytes, SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`). No camera test, firmware
patch, `.so` patch, or push was performed. The startup and final `bionzx_presearch.py selftest`
passed. The image base `0x635C6000` is file offset `0x0` (CODE/restored). For every other
code address below, the file offset is `VA - 0x635C6000` and test18 treats it as CODE
(restored). File-backed `.rodata` and `.data` addresses are DATA (persistent).

#### Table-first xrefs and consumer

The corrected reproducible xref pass decoded all 112,059 entries in `functions.json` with
`picxref.analyse(..., want=None, getters=getters)`, passing the getter set used by `picxref.py`.
It checked both each formed `r['target']` and each fixed `r['target'] + a['offset']` against the
delimiter-inclusive audit span `0x63E46564..0x63E46970` (file
`0x880564..0x880970`; `.rodata`, DATA/persistent). Exactly one PC-relative formation landed
there: function `0x63BB2E74` (file `0x5ECE74`; CODE/restored) forms `0x63E4656C` (file
`0x88056C`; DATA/persistent) at `0x63BB33E2` (file `0x5ED3E2`; CODE/restored). No getter target,
argument-thunk target, fixed access, or resolved effective address from a formed PIC base landed
in the span. Of 3,241 raw argument-thunk shapes, 312 were retained as real thunks; neither their
formed targets nor known fixed accesses landed there.

The nearby-base register-indexed check found 54 load accesses through bases in
`0x63E45000..0x63E47000` (file `0x87F000..0x881000`; `.rodata`, DATA/persistent). Fifty-three bases are below the audited table span and their index
ranges are unresolved by `picxref`; they are not counted as proven non-overlapping. The one
base above the table, `0x63E46A94` (file `0x880A94`; DATA/persistent), is accessed with `r2 <= 10`,
so its maximum effective address is `0x63E46ABC` (file `0x880ABC`; DATA/persistent), still above
the span. Thus no known target/effective address resolves into the DEV block, while the 53
unbounded register-indexed accesses remain an explicit coverage limit. The earlier Wave 31
statement that there were zero nearby register-indexed accesses was incorrect.
`litmap`'s literal-value index has zero targets inside the span, and
`litmap.py who-loads 0x63E4656C` (file `0x88056C`; DATA/persistent) returns no literal or
pool-slot loads. The `gotxref.py resolves 0x63E4656C` query (same table VA, file
`0x88056C`; DATA/persistent) found zero matching pointer words; a separate
2-byte-aligned whole-image word scan found zero pointer-like values to any address inside the
span. A full-function MOVW/MOVT constant-propagation pass, including register copies and
immediate add/sub, formed zero addresses in the span. The `picxref.py`, `litmap.py`, and
`gotxref.py` selftests passed. These are full-function/image scans, not a disassembly window
around the table.

The separate MMIO-address check found a `litmap.json` u32 literal `0xF3015000` loaded at
`0x63A57230` (file `0x491230`; CODE/restored), from pool word `0x63A57250` (file `0x491250`;
Thumb `.text`, CODE/restored; u32 little-endian). The complete owner `0x63A57230` (file `0x491230`; CODE/restored) is exactly `0x1E` bytes and ends with `bx lr` at `0x63A5724C` (file `0x49124C`; CODE/restored). The function stores through `[r3]` at
`0x63A57234` (file `0x491234`; CODE/restored). No `litmap` u32 or complete MOVW/MOVT address
formation was found for `0xF3015900` (MMIO; file offset N/A; test18 N/A) through `0xF3015C00` (MMIO; file offset N/A; test18 N/A); the scan found no MOVT with immediate `0xF301`
and only ten unmatched MOVW low halves in that numeric interval. The mapped MMIO rows `0xF3015A00` (MMIO; file offset N/A; test18 N/A) through `0xF3015BA4` (MMIO; file offset N/A; test18 N/A) are `+0xA00..+0xBA4` from that base, within a
Thumb-2 `[rB, #imm12]` offset, but the complete owning stub at `0x63A57230` (file `0x491230`;
CODE/restored) uses the formed `0xF3015000` base only at offset `+0`. This falsifies that immediate
offset path at the only measured formation. Wave 32 separately searched concrete non-pool bases,
including direct call arguments and statically readable globals; see the Track A2 result below.
MMIO values have no firmware file offset and test18 persistence is N/A.

`0x63BB2E74` (file `0x5ECE74`; CODE/restored) selects a callback by mode. Its mode-1 caller
`0x63BB41F4` (file `0x5EE1F4`; CODE/restored) passes the table base to
`0x63BB4158` (file `0x5EE158`; CODE/restored). That routine walks records sequentially in
8-byte increments, stops when the first width byte at row+2 is zero, and has a maximum walk of
`0x2000` bytes. It reads the descriptor ID from row+0/+1, the width from row+2/+3, and the
device address from row+4. It formats the row into an output buffer through
`0x63AD48CC` (file `0x50E8CC`; CODE/restored); the companion byte serializer
`0x63DBEF70` (file `0x7F8F70`; CODE/restored) copies exactly `width_bytes` bytes from the
address field in reverse byte order. Width therefore controls formatting and serialized byte
count. It does not select a 1-, 2-, or 4-byte MMIO store. There is no descriptor-ID search, no
binary search, no `id - 0x0FD9` index, and no payload mask or saturation in this consumer.

**Wave 31b corrects the callback attribution.** `0x63ACD120` (file `0x507120`; CODE/restored)
tests `r0` and, when nonzero, tail-calls `0x635E3778` (file `0x1D778`; CODE/restored). That
helper loads the global allocator path through `GOT+0x6964 = 0x6475A218` (file `0x1194218`;
`.got`, DATA/persistent), dereferences the global object's `+0x14` field, then calls that
object's vtable slot `+0x1B0` with the original pointer still in `r0`. This is the
`operator delete`/free wrapper; its dispatch is not through `param_1`'s vptr.

The earlier `DevYcSetter` association came from adding `+0x1B0` to its vtable address point:
`0x646BA068` (file `0x10F4068`; DATA/persistent) + `0x1B0` = `0x646BA218` (file `0x10F4218`; `.rodata`, DATA/persistent). That word is
the third function slot in the unrelated `FunctionCam` vtable whose prefix is
`0x646BA208..0x646BA20C` (file `0x10F4208..0x10F420C`; `.rodata`, DATA/persistent), RTTI is
`0x646EE468` (file `0x1128468`; DATA/persistent), and class name is
`N6Camera2FC11FunctionCamE` at `0x63EF5F29` (file `0x92FF29`; `.rodata`, DATA/persistent).
The slot holds Thumb pointer `0x63CE0541`, i.e. function `0x63CE0540` (file `0x71A540`;
CODE/restored), whose body returns zero. It is not a `DevYcSetter` method.

The following words are little-endian `u32`s. Each vtable prefix is `{u32 offset_to_top,
u32 RTTI_pointer}` followed by Thumb function pointers; each RTTI record is
`{u32 typeinfo_vptr, u32 name_pointer}`. Raw words at the listed file ranges establish the
slot counts and targets:

| Class | Vtable prefix / address point | RTTI record / class-name string | Function slots at the address point |
|---|---|---|---|
| `DevYcSetter` | `0x646BA060` (file `0x10F4060`; DATA/persistent) / `0x646BA068` (file `0x10F4068`; DATA/persistent) | `0x646EDF1C` (file `0x1127F1C`; DATA/persistent) / `N6Camera7CamCore11DevYcSetterE` at `0x63EF5BED` (file `0x92FBED`; DATA/persistent) | complete destructor `0x6378197C` (file `0x1BB97C`; CODE/restored); deleting destructor `0x63CDDBC0` (file `0x717BC0`; CODE/restored) |
| `DevYcpSetter` | `0x646BA070` (file `0x10F4070`; DATA/persistent) / `0x646BA078` (file `0x10F4078`; DATA/persistent) | `0x646EDF28` (file `0x1127F28`; DATA/persistent) / `N6Camera7CamCore12DevYcpSetterE` at `0x63EF5C0C` (file `0x92FC0C`; DATA/persistent) | complete destructor `0x6378199C` (file `0x1BB99C`; CODE/restored); deleting destructor `0x63CDDBD2` (file `0x717BD2`; CODE/restored) |
| `FunctionCam` | `0x646BA208` (file `0x10F4208`; DATA/persistent) / `0x646BA210` (file `0x10F4210`; DATA/persistent) | `0x646EE468` (file `0x1128468`; DATA/persistent) / `N6Camera2FC11FunctionCamE` at `0x63EF5F29` (file `0x92FF29`; DATA/persistent) | raw slots at `0x646BA210/214/218` (files `0x10F4210/214/218`; DATA/persistent) are `0x63787F39`, `0x63CE04BB`, `0x63CE0541`; Thumb targets are `0x63787F38` (file `0x1C1F38`; CODE/restored), `0x63CE04BA` (file `0x71A4BA`; CODE/restored), and `0x63CE0540` (file `0x71A540`; CODE/restored) |

Thus the two setter vtables each have only their two destructor slots. Wave 30/31's former
labels of `0x6378197C` and `0x6378199C` as constructor wrappers were also wrong: these are the
complete destructors. The actual constructors are `0x637820C0` (file `0x1BC0C0`; CODE/restored)
and `0x637820E0` (file `0x1BC0E0`; CODE/restored). `gotxref.py slot 0x6475C0E4` (file
`0x11960E4`; `.got`, DATA/persistent) finds two loads of `0x646BA060`, at
`0x63781986` (file `0x1BB986`; CODE/restored) and `0x637820D0` (file `0x1BC0D0`;
CODE/restored); `gotxref.py slot 0x64759A10` (file `0x1193A10`; `.got`, DATA/persistent)
finds two loads of `0x646BA070`, at `0x637819A6` (file `0x1BB9A6`; CODE/restored) and
`0x637820F0` (file `0x1BC0F0`; CODE/restored). Each constructor calls base constructor
`0x63781BDC` (file `0x1BBBDC`; CODE/restored), then installs its own vptr by adding eight to
the corresponding GOT-loaded vtable prefix.

The base path calls `0x6377F508` (file `0x1B9508`; CODE/restored), which installs vtable
address point `0x646B9A68` (file `0x10F3A68`; DATA/persistent). Its prefix at
`0x646B9A60..0x646B9A64` (file `0x10F3A60..0x10F3A64`; DATA/persistent) likewise has only
two destructor entries: `0x63781108` (file `0x1BB108`; CODE/restored) and `0x63CD86FC` (file `0x7136FC`; CODE/restored). The base constructor passes zero to
`0x63CCCE0C` (file `0x706E0C`; CODE/restored), which stores a zero `u32` at `this+4`, and
stores a zero byte at `this+8`; the vptr is at `this+0`. Caller `0x63CDDD56` (file
`0x717D56`; CODE/restored) constructs these 12-byte descriptor handles at offsets `+0`,
`+0x0C`, `+0x18`, and onward. This is the measured `{vptr, +4=0, +8=0}` handle setup; it
does not associate the separate DEV table with runtime register payloads.

#### Row layout and descriptor-shaped constant callers

The A7 III file-backed table spans `0x63E4656C..0x63E4696B` (file
`0x88056C..0x88096B`; `.rodata`, DATA/persistent), with 128 contiguous 8-byte rows. Its
layout is **`{ u16 descriptor_id, u16 width_bytes, u32 device_addr }`, little-endian**. The
proof is twofold: all-zero 8-byte delimiter rows at `0x63E46564` (file `0x880564`;
.rodata, DATA/persistent) and `0x63E4696C` (file `0x88096C`; .rodata, DATA/persistent),
and the consumer above independently reads fields at
offsets +0, +2, and +4. This corrects the earlier Wave 30 field-order error. The IDs run
`0x0FD9..0x1058` and device addresses run `0xF3015A00..0xF3015BA4`. Device addresses are
MMIO values, not firmware VAs, so their file offset is N/A.

The first 23 rows / next 4 rows at `0x63E4656C..0x63E46623` (file
`0x88056C..0x880623`; .rodata, DATA/persistent) and `0x63E46624..0x63E46643` (file
`0x880624..0x880643`; .rodata, DATA/persistent) match the A6400 donor audit's DevYcSetter /
DevYcpSetter counts; that class split is **a donor-derived hypothesis**, not a boundary or class
assignment measured in A7 III. The A7 III rows are contiguous with no delimiter at row 23 or 27.
The A6400 donor audit also reports values through `0x1FF`; that motivates checking the 12 A7 III
width-2 rows listed in Wave 30, but it does not establish their A7 III meaning.

A full-function Capstone scan found 37 raw immediate instructions whose decoded value fell in
`0x0FD9..0x0FF3`. Most are `0xFE0` address arithmetic, bit masks, or logger arguments. After
checking operand roles, these are the descriptor-shaped ID/value cases:

| ID | Resolved A7 III row | Code site and test18 class | Value and source |
|---|---|---|---|
| `0x0FDC` | MMIO `0xF3015A06`, width 1 | `0x635CD30A (file 0x730A; CODE/restored)`, in `0x635CD1B0 (file 0x71B0; CODE/restored)` | Runtime `u16` copied from the selected input record at `param_2 + index*0x24 + 0x20`; the ID and value are stored next to each other in an internal record. No constant payload. |
| `0x0FF0` | MMIO `0xF3015A40`, width 1 | `0x638B9B32 (file 0x2F3B32; CODE/restored)` and `0x638B9B62 (file 0x2F3B62; CODE/restored)` | These are getter returns: they output the ID and return a runtime global/config value. They do not call the table consumer or write MMIO. |
| `0x0FF2` | MMIO `0xF3015A48`, width 2 | Calls at `0x63A89310 (file 0x4C3310; CODE/restored)` and `0x63A8960E (file 0x4C360E; CODE/restored)` to helper `0x63A88FB8 (file 0x4C2FB8; CODE/restored)` | The helper records the ID in per-device state. The adjacent payload is built from runtime input-structure fields and computed parameters; no literal near the candidate codes is passed with the ID. |

The Movie-closure immediate `0x0FE8` at `0x63DBB8AC (file 0x7F58AC; CODE/restored)`
is returned by a mode selector at `0x63DBB83A (file 0x7F583A; CODE/restored)`; it is not
passed to a DEV writer. Other raw matches include `0x0FE3`/`0x0FF3` logger codes,
`0x0FE7`/`0x0FEB` bit masks, and `0x0FF0` bit-mask/address-offset arithmetic. No
constant-ID caller was found that pairs one of these IDs with a value near 226, 235, 904, or
`0x1FF` at the DEV table consumer.

#### Counted `Y = 226` candidate search

For `Y = 8 + floor((C >> 2) * 136 / 128)`, `C=820..823` maps to `Y=225` and
`C=824..827` maps to `Y=226`. With `+64` rounding before division, `C=820..823` maps to
`226` and `C=824..827` maps to `227`. Therefore `820..827` is scanned to cover both floor
and rounded Q7 variants. The alternate form `8 + floor(C * 136 / 512)` has floor preimage
`821..824`. These are search models; the mapped YC setup stores offset 8 and gain 136 but does
not prove the final pixel equation.

The corrected CFG-aware Thumb scan used all 112,059 entries from `picxref.funcs_index()` and
`structural_map.trace_cfg_lite` code spans, deduplicating visited instruction addresses per
function. It decoded 2,891,039 instructions, including code after inline literal pools and jump
tables; the old raw-extent scan decoded 2,868,087. It counted 32-bit `MOVW`, `MOV`/`MOVS`
imm8 (2-byte), `CMP` imm8 (2-byte), `CMP.W` (4-byte), `MOV.W`/`MOVS.W` (4-byte), `MVN`
operand plus complemented low 8/9/10 bits, and `litmap.json` 32-bit little-endian literal-pool
values. This removes inline-data false hits (E2 `CMP` imm8 is 3, not 5) and restores omitted
`CMP.W` candidates.

| Candidate | MOVW | MOV/MOVS imm8 (2 B) | CMP imm8 (2 B) | CMP.W (4 B) | MOV.W/MOVS.W (4 B) | MVN operand | MVN result low 8/9/10 | litmap u32 LE |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| `0xE2` | 0 | 27 | 3 | 0 | 0 | 0 | 15 / 0 / 0 | 0 |
| `0xE3` | 0 | 32 | 4 | 0 | 0 | 0 | 8 / 0 / 0 | 0 |
| `0xEB` | 0 | 26 | 4 | 0 | 0 | 0 | 35 / 0 / 0 | 0 |
| `0xF0` | 0 | 233 | 84 | 2 | 6 | 0 | 16 / 0 / 0 | 3 |
| `0x386` | 12 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 1 | 0 |
| `0x387` | 8 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x388` | 0 | 0 | 0 | 1 | 4 | 0 | 0 / 0 / 2 | 1 |
| `0x389` | 6 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x38A` | 10 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 2 | 0 |
| `0x38B` | 12 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x38C` | 0 | 0 | 0 | 1 | 7 | 0 | 0 / 0 / 0 | 1 |
| `0x377` | 3 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x1C2` | 0 | 0 | 0 | 0 | 15 | 0 | 0 / 0 / 0 | 0 |
| `0x1FF` | 81 | 0 | 0 | 0 | 0 | 0 | 0 / 268 / 1 | 0 |
| `0x334` | 0 | 0 | 0 | 1 | 8 | 0 | 0 / 0 / 0 | 2 |
| `0x335` | 8 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x336` | 4 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x337` | 7 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x338` | 0 | 0 | 0 | 1 | 12 | 0 | 0 / 0 / 4 | 1 |
| `0x339` | 12 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x33A` | 6 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |
| `0x33B` | 5 | 0 | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 |

The `CMP.W` hits were disassembled at their CFG addresses. Function `0x639284F8` (file
`0x3624F8`; CODE/restored) compares loaded command IDs at `0x639286BC` (file `0x3626BC`;
`cmp.w r3,#0x334`) and `0x639286CE` (file `0x3626CE`; `cmp.w r3,#0x338`), both
CODE/restored. Function `0x63BB531C` (file `0x5EF31C`; CODE/restored) compares descriptor
`0x38C` at `0x63BB53C0` (file `0x5EF3C0`; `cmp.w r3,#0x38c`; CODE/restored), then sets an
object flag byte at +0x23. Function `0x63DC0CA8` (file `0x7FACA8`; CODE/restored) compares
identifier `0x388` at `0x63DC0CFA` (file `0x7FACFA`; `cmp.w r1,#0x388`; CODE/restored) in
a category classifier. Function `0x637E4FBC` (file `0x21EFBC`; CODE/restored) compares
`0xF0` at `0x637E5166` (file `0x21F166`; switch on object value +0xD8; CODE/restored).
Function `0x63AF4BB0` (file `0x52EBB0`; CODE/restored) compares `0xF0` at `0x63AF4C26`
(file `0x52EC26`; after masking a packet/type nibble; CODE/restored). These are command,
descriptor, category, or packet dispatches, not luma clamps.

CFG traversal recovered more candidates after inline data. Function `0x639E09B0` (file
`0x41A9B0`; CODE/restored) places schema IDs `0xE2`/`0xE3`/`0xEB`/`0xF0` at sites
`0x639E1BFE/0x639E1C26/0x639E1D66/0x639E1E34` (files
`0x41BBFE/0x41BC26/0x41BD66/0x41BE34`; CODE/restored) in stack argument slots while values
come from runtime record fields. Function `0x63BB6554` (file `0x5F0554`; CODE/restored) emits
status selector IDs `0x38A`/`0x38B`/`0x38C`/`0x386`/`0x387` at sites
`0x63BB6D26/0x63BB6D4A/0x63BB6D5C/0x63BB6D64/0x63BB6D6E` (files
`0x5F0D26/`0x5F0D4A/`0x5F0D5C/`0x5F0D64/`0x5F0D6E`; CODE/restored), selected from status
bytes and routed to shared return/dispatch code. Neither function contains a pixel clamp use.

The `litmap.json` u32 little-endian pool hits were checked against the load sites and raw
`av-cam.bin` words. Each site and pool is in Thumb text, CODE/restored:

| Value | Load site VA (file offset; test18) | Pool word VA (file offset; test18) | Disassembled use |
|---|---|---|---|
| `0xF0` | `0x635F9B36` (file `0x33B36`) | `0x635F9B6C` (file `0x33B6C`) | `[r5,r3]`/PIC pointer-table displacement |
| `0xF0` | `0x635F9CD0` (file `0x33CD0`) | `0x635F9D64` (file `0x33D64`) | `[r5,r3]`/PIC pointer-table displacement |
| `0xF0` | `0x635F9E52` (file `0x33E52`) | `0x635F9EC0` (file `0x33EC0`) | `[r5,r3]`/PIC pointer-table displacement |
| `0x388` | `0x638EC168` (file `0x326168`) | `0x638EC178` (file `0x326178`) | GOT displacement while installing a vptr |
| `0x38C` | `0x63A88FEC` (file `0x4C2FEC`) | `0x63A89004` (file `0x4C3004`) | pointer lookup then settings-field write |
| `0x334` | `0x63A8B16A` (file `0x4C516A`) | `0x63A8B3AC` (file `0x4C53AC`) | pointer-table displacement/helper argument |
| `0x334` | `0x63A8B4E2` (file `0x4C54E2`) | `0x63A8B69C` (file `0x4C569C`) | pointer-table displacement/helper argument |
| `0x338` | `0x637E2066` (file `0x21C066`) | `0x637E246C` (file `0x21C46C`) | pointer displacement/dereference; reads byte and stores state +0xE |

No listed literal-pool use compares or clamps pixel luma.

Data counts use raw bytes and little-endian halfwords aligned to even file offsets. The gate at
`0x63E45868..0x63E458E7` (file `0x87F868..0x87F8E7`; `.rodata`, DATA/persistent; 32
`u32` entries), and the direct halfwords/bytes in the S-Log3 record at
`0x63E7D90C..0x63E7D9E5` (file `0x8B790C..0x8B79E5`; `.rodata`, DATA/persistent; 109
`u16` entries) each had zero direct candidate hits. The DEV map at
`0x63E4656C..0x63E4696B` (file `0x88056C..0x88096B`; `.rodata`, DATA/persistent) and the
mapped EC parameter tables had the following counts. EC-parameter totals include the explicitly mapped tables and 14 BlackGamma curves, but exclude the 36 pointer-dereferenced master gamma curves reported separately below; byte counts are not applicable for values above
`0xFF`. Whole-image counts are the denominator over all 18,449,784 file bytes.

| Candidate | DEV byte/u16 | EC parameter byte/u16 | Whole image byte/u16 | S-Log3 Q6 halfwords in record / whole image |
|---|---:|---:|---:|---:|
| `0xE2` | 1 / 0 | 91 / 0 | 13,071 / 810 | 0 / 77 |
| `0xE3` | 1 / 0 | 82 / 1 | 20,723 / 565 | 0 / 44 |
| `0xEB` | 1 / 0 | 92 / 0 | 32,751 / 1,003 | 0 / 30 |
| `0xF0` | 2 / 0 | 93 / 0 | 146,833 / 708 | 0 / 83 |
| `0x386` | — / 0 | — / 0 | — / 50 | 0 / 40 |
| `0x387` | — / 0 | — / 0 | — / 44 | 0 / 28 |
| `0x388` | — / 0 | — / 1 | — / 88 | 0 / 86 |
| `0x389` | — / 0 | — / 0 | — / 52 | 0 / 35 |
| `0x38A` | — / 0 | — / 0 | — / 59 | 0 / 69 |
| `0x38B` | — / 0 | — / 0 | — / 29 | 0 / 24 |
| `0x38C` | — / 0 | — / 1 | — / 95 | 0 / 24 |
| `0x377` | — / 0 | — / 0 | — / 21 | 0 / 13 |
| `0x1C2` | — / 0 | — / 0 | — / 195 | 0 / 357 |
| `0x1FF` | — / 0 | — / 0 | — / 129 | 0 / 663 |
| `0x334` | — / 0 | — / 1 | — / 86 | 0 / 54 |
| `0x335` | — / 0 | — / 0 | — / 40 | 0 / 14 |
| `0x336` | — / 0 | — / 0 | — / 59 | 0 / 16 |
| `0x337` | — / 0 | — / 0 | — / 123 | 0 / 24 |
| `0x338` | — / 0 | — / 0 | — / 201 | 0 / 46 |
| `0x339` | — / 0 | — / 0 | — / 28 | 0 / 13 |
| `0x33A` | — / 0 | — / 0 | — / 34 | 0 / 12 |
| `0x33B` | — / 0 | — / 0 | — / 32 | 0 / 13 |

The EC-parameter count covers these measured file-backed tables. Each row layout is stated so
the count can be repeated: the master gamma vector at `0x647293A0..0x647294BF` (file
`0x11633A0..0x11634BF`; `.data`, DATA/persistent) is 72 little-endian `u32` pointers; the
BlackGamma vectors at `0x64729364..0x6472939B` (file `0x1163364..0x116339B`; `.data`,
DATA/persistent) and `0x647294C0..0x647294DB` (file `0x11634C0..0x11634DB`; `.data`,
DATA/persistent) are respectively 14 and 7 little-endian `u32` pointers. Their 14 unique
targets are 1025-entry little-endian `u16` curves (0x802 bytes each, `.rodata`,
DATA/persistent):

| Curve VA range | File-offset range | Layout / persistence |
|---|---|---|
| `0x63E7BF52..0x63E7C753` | `0x8B5F52..0x8B6753` | 1025 `u16` LE; DATA/persistent |
| `0x63E7C82E..0x63E7D02F` | `0x8B682E..0x8B702F` | 1025 `u16` LE; DATA/persistent |
| `0x63E7D10A..0x63E7D90B` | `0x8B710A..0x8B790B` | 1025 `u16` LE; DATA/persistent |
| `0x63E7D9E6..0x63E7E1E7` | `0x8B79E6..0x8B81E7` | 1025 `u16` LE; DATA/persistent |
| `0x63E7E39C..0x63E7EB9D` | `0x8B839C..0x8B8B9D` | 1025 `u16` LE; DATA/persistent |
| `0x63E7ED52..0x63E7F553` | `0x8B8D52..0x8B9553` | 1025 `u16` LE; DATA/persistent |
| `0x63E7FA70..0x63E80271` | `0x8B9A70..0x8BA271` | 1025 `u16` LE; DATA/persistent |
| `0x63E80426..0x63E80C27` | `0x8BA426..0x8BAC27` | 1025 `u16` LE; DATA/persistent |
| `0x63E80E9C..0x63E8169D` | `0x8BAE9C..0x8BB69D` | 1025 `u16` LE; DATA/persistent |
| `0x63E81A06..0x63E82207` | `0x8BBA06..0x8BC207` | 1025 `u16` LE; DATA/persistent |
| `0x63E82C40..0x63E83441` | `0x8BCC40..0x8BD441` | 1025 `u16` LE; DATA/persistent |
| `0x63E83442..0x63E83C43` | `0x8BD442..0x8BDC43` | 1025 `u16` LE; DATA/persistent |
| `0x63E83DF8..0x63E845F9` | `0x8BDDF8..0x8BE5F9` | 1025 `u16` LE; DATA/persistent |
| `0x63E845FA..0x63E84DFB` | `0x8BE5FA..0x8BEDFB` | 1025 `u16` LE; DATA/persistent |

The 72-pointer master vector at `0x647293A0..0x647294BF` (file
`0x11633A0..0x11634BF`; `.data`, DATA/persistent; little-endian `u32` entries in
`gamma_no*2+subindex` order) has 36 null entries and these 36 unique non-null targets. Each
target is `.rodata`, DATA/persistent, and contains 109 little-endian `u16` entries (`0xDA`
bytes); the VA and file ranges align entry-for-entry. The vector is loaded from GOT slot
`0x6475A6D8` (file `0x11946D8`; `.got`, DATA/persistent). Builder `0x63BAE268` (file
`0x5E8268`; CODE/restored) consumes these as Q6 curve data.

| gamma_no.subindex | Curve VA range | File-offset range |
|---|---|---|
| `g00.s0` | `0x63E7F708..0x63E7F7E1` | `0x8B9708..0x8B97E1` |
| `g00.s1` | `0x63E84DFC..0x63E84ED5` | `0x8BEDFC..0x8BEED5` |
| `g01.s0` | `0x63E827FE..0x63E828D7` | `0x8BC7FE..0x8BC8D7` |
| `g01.s1` | `0x63E829B2..0x63E82A8B` | `0x8BC9B2..0x8BCA8B` |
| `g03.s0` | `0x63E8034C..0x63E80425` | `0x8BA34C..0x8BA425` |
| `g03.s1` | `0x63E83D1E..0x63E83DF7` | `0x8BDD1E..0x8BDDF7` |
| `g04.s0` | `0x63E81852..0x63E8192B` | `0x8BB852..0x8BB92B` |
| `g04.s1` | `0x63E83C44..0x63E83D1D` | `0x8BDC44..0x8BDD1D` |
| `g05.s0` | `0x63E82A8C..0x63E82B65` | `0x8BCA8C..0x8BCB65` |
| `g05.s1` | `0x63E7EC78..0x63E7ED51` | `0x8B8C78..0x8B8D51` |
| `g06.s0` | `0x63E7F996..0x63E7FA6F` | `0x8B9996..0x8B9A6F` |
| `g06.s1` | `0x63E7F554..0x63E7F62D` | `0x8B9554..0x8B962D` |
| `g07.s0` | `0x63E828D8..0x63E829B1` | `0x8BC8D8..0x8BC9B1` |
| `g07.s1` | `0x63E82B66..0x63E82C3F` | `0x8BCB66..0x8BCC3F` |
| `g08.s0` | `0x63E7C754..0x63E7C82D` | `0x8B6754..0x8B682D` |
| `g08.s1` | `0x63E81778..0x63E81851` | `0x8BB778..0x8BB851` |
| `g0A.s1` | `0x63E8192C..0x63E81A05` | `0x8BB92C..0x8BBA05` |
| `g0B.s1` | `0x63E7F8BC..0x63E7F995` | `0x8B98BC..0x8B9995` |
| `g0D.s1` | `0x63E7D030..0x63E7D109` | `0x8B7030..0x8B7109` |
| `g0E.s1` | `0x63E7F62E..0x63E7F707` | `0x8B962E..0x8B9707` |
| `g0F.s1` | `0x63E80DC2..0x63E80E9B` | `0x8BADC2..0x8BAE9B` |
| `g10.s1` | `0x63E80272..0x63E8034B` | `0x8BA272..0x8BA34B` |
| `g11.s1` | `0x63E823BC..0x63E82495` | `0x8BC3BC..0x8BC495` |
| `g12.s1` | `0x63E82724..0x63E827FD` | `0x8BC724..0x8BC7FD` |
| `g16.s1` | `0x63E82496..0x63E8256F` | `0x8BC496..0x8BC56F` |
| `g18.s1` | `0x63E7E2C2..0x63E7E39B` | `0x8B82C2..0x8B839B` |
| `g19.s1` | `0x63E82208..0x63E822E1` | `0x8BC208..0x8BC2E1` |
| `g1A.s1` | `0x63E7EB9E..0x63E7EC77` | `0x8B8B9E..0x8B8C77` |
| `g1B.s1` | `0x63E8264A..0x63E82723` | `0x8BC64A..0x8BC723` |
| `g1C.s1` | `0x63E7F7E2..0x63E7F8BB` | `0x8B97E2..0x8B98BB` |
| `g1D.s1` | `0x63E822E2..0x63E823BB` | `0x8BC2E2..0x8BC3BB` |
| `g1F.s1` | `0x63E7D90C..0x63E7D9E5` | `0x8B790C..0x8B79E5` |
| `g20.s1` | `0x63E80CE8..0x63E80DC1` | `0x8BACE8..0x8BADC1` |
| `g21.s1` | `0x63E7E1E8..0x63E7E2C1` | `0x8B81E8..0x8B82C1` |
| `g22.s1` | `0x63E8169E..0x63E81777` | `0x8BB69E..0x8BB777` |
| `g23.s1` | `0x63E82570..0x63E82649` | `0x8BC570..0x8BC649` |

Hit counts scanned each curve as raw bytes, even-offset little-endian `u16` entries, and Q6
matches where `u16 == candidate*64`. Count order is `byte/u16/Q6`. The separate BlackGamma
side is the 14 unique `1025 x u16-LE` curves above; values over `0xFF` have no byte count.
These master-curve counts are additional and are not included in the earlier EC aggregate.
S-Log3 target `g1F.s1` is included among all 36 and has zero direct-byte, direct-u16, and Q6
hits for every candidate.

| Candidate | 36 master curves: byte/u16/Q6 | 14 BlackGamma curves: byte/u16/Q6 |
|---|---:|---:|
| `0xE2` | 18 / 0 / 2 | 87 / 0 / 2 |
| `0xE3` | 15 / 0 / 1 | 81 / 1 / 2 |
| `0xEB` | 28 / 0 / 2 | 91 / 0 / 2 |
| `0xF0` | 15 / 0 / 1 | 93 / 0 / 3 |
| `0x386` | — / 0 / 2 | — / 0 / 2 |
| `0x387` | — / 0 / 0 | — / 0 / 2 |
| `0x388` | — / 0 / 0 | — / 1 / 3 |
| `0x389` | — / 0 / 1 | — / 0 / 3 |
| `0x38A` | — / 0 / 1 | — / 0 / 2 |
| `0x38B` | — / 0 / 0 | — / 0 / 3 |
| `0x38C` | — / 0 / 3 | — / 1 / 4 |
| `0x377` | — / 0 / 0 | — / 0 / 2 |
| `0x1C2` | — / 0 / 1 | — / 0 / 2 |
| `0x1FF` | — / 0 / 1 | — / 0 / 2 |
| `0x334` | — / 1 / 0 | — / 1 / 2 |
| `0x335` | — / 1 / 0 | — / 0 / 2 |
| `0x336` | — / 0 / 0 | — / 0 / 2 |
| `0x337` | — / 0 / 1 | — / 0 / 2 |
| `0x338` | — / 0 / 2 | — / 0 / 3 |
| `0x339` | — / 0 / 2 | — / 0 / 2 |
| `0x33A` | — / 0 / 1 | — / 0 / 2 |
| `0x33B` | — / 0 / 1 | — / 0 / 2 |

The other EC parameter clusters included in the count are the `PP_GammaType` map at
`0x63F8A8D0..0x63F8A917` (file `0x9C48D0..0x9C4917`; `.rodata`, DATA/persistent; 36
two-byte rows, each two `u8` selectors), and nine-entry little-endian `u16` segment-start and
segment-width arrays at `0x63E7BE80..0x63E7BE91` (file `0x8B5E80..0x8B5E91`) and
`0x63E7BC2A..0x63E7BC3B` (file `0x8B5C2A..0x8B5C3B`), both `.rodata` DATA/persistent.

The nonzero aligned halfword hits inside the EC parameter tables are not an ID/register/value
pair: 227 at `0x63E7FA76` (file `0x8B9A76`; DATA/persistent; curve
`0x63E7FA70`, file `0x8B9A70`, DATA/persistent, entry 3), 904 at `0x63E846A6` (file
`0x8BE6A6`; DATA/persistent; curve `0x63E845FA`, file `0x8BE5FA`, DATA/persistent,
entry 86), 908 at `0x63E7E3D6` (file `0x8B83D6`; DATA/persistent; curve
`0x63E7E39C`, file `0x8B839C`, DATA/persistent, entry 29), and 820 at
`0x63E7FA86` (file `0x8B9A86`; DATA/persistent; curve `0x63E7FA70`, file
`0x8B9A70`, DATA/persistent, entry 11). These are values in the mapped BlackGamma
curves; the scan did not find them in the S-Log3 Q6 record, whose `candidate * 64` counts are
zero for every candidate. The byte matches E2/E3/EB/F0 in the DEV map include low bytes of
descriptor IDs (for example, FE2/FE3/FEB/FF0), not YC payloads.

**Falsification result:** the exhaustive immediate and mapped-data search found no identified
DEV payload or named luma limit at 226/235/904/511. It did find unrelated immediate uses and
four exact BlackGamma-curve halfword values, listed above. The S-Log3 Q6 record and gate have
zero direct hits; the DEV rows have zero candidate halfwords. Because the search contains
positive numerical coincidences, and dynamic arithmetic or indirect hardware dispatch can
apply a clamp without a literal threshold, this is not a software-wide exclusion. The 226
control remains unresolved.

#### ISP tags 0x78EB..0x7920 and PP8 path

The Movie direct-call closure was formed from roots `0x63BB5B08` (file `0x5EFB08`;
CODE/restored) and `0x63BB7098` (file `0x5F1098`; CODE/restored), using direct
`functions.json` callee edges; it contains 828 functions. It reaches neither
`0x63BCD014` (file `0x607014`; CODE/restored), `0x63BCCE84` (file `0x606E84`;
CODE/restored), nor the tag writers listed below. Therefore no tag group is proven written on
the Movie PP8 gamma-1F path by this graph. Indirect callbacks and runtime registrations remain
outside this direct-call result.

| Tag group | A7 III code evidence (file offset; test18) | Payload class from the code | PP8 gamma 1F Movie path |
|---|---|---|---|
| `0x7807/0x7808/0x780A` | `0x63BAE984` (file `0x5E8984`; CODE/restored), reached through `0x63BCCE84` | 96-point primary/secondary gamma curve payload | Not proven in the direct Movie closure |
| `0x78A0..0x78A1` and `0x78C0..0x78DF` | `0x639AC1A8` (file `0x3E61A8`; CODE/restored) and `0x639AC374` (file `0x3E6374`; CODE/restored) | 34-value runtime parameter/coefficient block; its source does not prove a matrix or curve | Not proven |
| `0x78B0..0x78BF` | `0x639AAC08` (file `0x3E4C08`; CODE/restored) and `0x639AACE8` (file `0x3E4CE8`; CODE/restored) | 16 runtime values; matrix-like coefficients are possible, but the semantic type is unresolved | Not proven |
| `0x78EB..0x78EF` | `0x63BCD014` (file `0x607014`; CODE/restored) | Enable/mode fields plus a gain percentage: 78EC is `(uVar10 * 100) >> 8`; 78EE selects 0/10/30/50/70/90 and 78EF selects a mode | Not proven |
| `0x78F7..0x7920` | `0x63BCD014` (file `0x607014`; CODE/restored) | Mixed parameter and limit block. Tags 7909 and 790C receive values bounded to 0..0x400; nearby generated fields are bounded to 0..0x400 and 0x3CF..0x800. Tag 7920 receives an interpolation from runtime values at object offsets +0x38..+0x44 using input +0x92. This is the clearest mapped limit evidence, but it is not named as a Y clip. | Not proven |
| `0x794A/0x794B` | `0x639AB930` (file `0x3E5930`; CODE/restored) and `0x639AB8C8` (file `0x3E58C8`; CODE/restored) | 794A is a runtime range/mode flag; 794B is a runtime-derived parameter. Neither is shown as a curve or matrix. | Not proven |

The direct callers of `0x63BCD014` are `0x6391D99C` (file `0x35799C`; CODE/restored)
and `0x63D3D15A` (file `0x77715A`; CODE/restored). Its curve helper `0x63BCCE84` is
also called by `0x63BCCFD4` (file `0x606FD4`; CODE/restored). This establishes a useful
parameter-limit path, not a PP8 connection. DATA-only persistence does not apply to these code
calculations; test18 restores their CODE bytes. No named Y-white-clip tag or exact 226 limit was
identified.

#### Wave 32 — Close the Register-Index and Literal-Scan Limits (2026-12-04)

Read-only remeasurement of the A7 III FW 4.04 `av-cam.bin` (18,449,784 bytes; SHA-256
`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`; image base
`0x635C6000`, file offset `0x0`). Thumb code is little-endian and test18 restores it
(CODE/restored); file-backed tables and globals persist (DATA/persistent). An MMIO effective
address is not part of the firmware file and has no test18 persistence verdict (MMIO; file offset
N/A; test18 N/A). The DEV table's binary row order is `{u16 descriptor_id, u16 width_bytes,
u32 device_addr}`, 8 bytes per row, little-endian. Every table below is an analysis report, not a
new binary record: its fields are in displayed column order, with the access byte width shown
where relevant.

##### Track A1 — Register-indexed accesses through the nearby tables

I reran `picxref.analyse` across the `structural_map.trace_cfg_lite` spans and remeasured all 54
register-indexed loads through bases in `0x63E45000` (file `0x87F000`; DATA/persistent) through
`0x63E47000` (file `0x881000`; DATA/persistent). The audited DEV span is inclusive from
`0x63E46564` (file `0x880564`; DATA/persistent) through `0x63E46970` (file `0x880970`;
DATA/persistent). Table columns are row number, base VA, access-site VA, opcode/width, owning
function VA, CFG range evidence, and classification. Every address cell includes its file offset
and test18 verdict. Evidence VAs use the same CODE/restored or DATA/persistent labels.

The complete measured list is below. Counts are **33 proven non-overlapping**, **0 proven
overlapping**, and **21 still unbounded**. This includes the formerly bounded access at
`0x63BB4252` (file `0x5EE252`; CODE/restored), reverified with a `0..10` index and a maximum
effective address of `0x63E46ABC` (file `0x880ABC`; DATA/persistent), which is above the audited
span. Of the other 53 accesses, 32 now have image-derived finite bounds that keep their full
access widths below or above the span; 21 still have no useful upper bound in their CFGs for the
specific parameter, table-derived, or size-derived reasons shown. No class-(b) consumer exists to
trace to a writer. Thus this pass narrows the coverage limit; it does not claim the 21 unbounded
accesses are safe.

| # | base VA / file / test18 | access site VA / file / test18 | op / width | owner VA / file / test18 | index range evidence; maximum effective address | class |
|---:|---|---|---:|---|---|---|
| 1 | `0x63e452bc` (file `0x87f2bc`; DATA/persistent) | `0x63b3444c` (file `0x56e44c`; CODE/restored) | `ldr.w` / 4 B | `0x63b34430` (file `0x56e430`; CODE/restored) | `r5`: no useful upper bound in the owning CFG. r5 = 3*r2 + r1; r1/r2 are parameters and the only CBNZ tests do not bound either. Evidence: `0x63b34436` (file `0x56e436`; CODE/restored), `0x63b34438` (file `0x56e438`; CODE/restored), `0x63b34444` (file `0x56e444`; CODE/restored), `0x63b34448` (file `0x56e448`; CODE/restored). | c — unbounded |
| 2 | `0x63e45328` (file `0x87f328`; DATA/persistent) | `0x63b34ad0` (file `0x56ead0`; CODE/restored) | `ldr.w` / 4 B | `0x63b34ab4` (file `0x56eab4`; CODE/restored) | `r5`: no useful upper bound in the owning CFG. r5 = 3*r2 + r1; r1/r2 are parameters and the only CBNZ tests do not bound either. Evidence: `0x63b34aba` (file `0x56eaba`; CODE/restored), `0x63b34abc` (file `0x56eabc`; CODE/restored), `0x63b34ac8` (file `0x56eac8`; CODE/restored), `0x63b34acc` (file `0x56eacc`; CODE/restored). | c — unbounded |
| 3 | `0x63e453b8` (file `0x87f3b8`; DATA/persistent) | `0x63b35aee` (file `0x56faee`; CODE/restored) | `ldr.w` / 4 B | `0x63b35ae4` (file `0x56fae4`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = 3*r2 + r1 from function parameters; no compare, mask, or loop cap precedes the access. Evidence: `0x63b35ae6` (file `0x56fae6`; CODE/restored), `0x63b35aea` (file `0x56faea`; CODE/restored). | c — unbounded |
| 4 | `0x63e453dc` (file `0x87f3dc`; DATA/persistent) | `0x63b35df2` (file `0x56fdf2`; CODE/restored) | `ldr.w` / 4 B | `0x63b35de8` (file `0x56fde8`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = 3*r2 + r1 from function parameters; no compare, mask, or loop cap precedes the access. Evidence: `0x63b35dea` (file `0x56fdea`; CODE/restored), `0x63b35dee` (file `0x56fdee`; CODE/restored). | c — unbounded |
| 5 | `0x63e45400` (file `0x87f400`; DATA/persistent) | `0x63b362d2` (file `0x5702d2`; CODE/restored) | `ldr.w` / 4 B | `0x63b362c8` (file `0x5702c8`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = 3*r2 + r1 from function parameters; no compare, mask, or loop cap precedes the access. Evidence: `0x63b362ca` (file `0x5702ca`; CODE/restored), `0x63b362ce` (file `0x5702ce`; CODE/restored). | c — unbounded |
| 6 | `0x63e45430` (file `0x87f430`; DATA/persistent) | `0x63b36530` (file `0x570530`; CODE/restored) | `ldr.w` / 4 B | `0x63b36528` (file `0x570528`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = r1 + 4*r2 from function parameters; no local range check or mask. Evidence: `0x63b3652a` (file `0x57052a`; CODE/restored). | c — unbounded |
| 7 | `0x63e45460` (file `0x87f460`; DATA/persistent) | `0x63b367d0` (file `0x5707d0`; CODE/restored) | `ldr.w` / 4 B | `0x63b367c8` (file `0x5707c8`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = r1 + 4*r2 from function parameters; no local range check or mask. Evidence: `0x63b367ca` (file `0x5707ca`; CODE/restored). | c — unbounded |
| 8 | `0x63e454a0` (file `0x87f4a0`; DATA/persistent) | `0x63b36bc8` (file `0x570bc8`; CODE/restored) | `ldr.w` / 4 B | `0x63b36bc0` (file `0x570bc0`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = r1 + 2*r2 from function parameters; no local range check or mask. Evidence: `0x63b36bc2` (file `0x570bc2`; CODE/restored). | c — unbounded |
| 9 | `0x63e454b0` (file `0x87f4b0`; DATA/persistent) | `0x63b36d44` (file `0x570d44`; CODE/restored) | `ldr.w` / 4 B | `0x63b36d3c` (file `0x570d3c`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = r1 + 4*r2 from function parameters; no local range check or mask. Evidence: `0x63b36d3e` (file `0x570d3e`; CODE/restored). | c — unbounded |
| 10 | `0x63e454f0` (file `0x87f4f0`; DATA/persistent) | `0x63b36eb8` (file `0x570eb8`; CODE/restored) | `ldr.w` / 4 B | `0x63b36eb0` (file `0x570eb0`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = r1 + 4*r2 from function parameters; no local range check or mask. Evidence: `0x63b36eb2` (file `0x570eb2`; CODE/restored). | c — unbounded |
| 11 | `0x63e45530` (file `0x87f530`; DATA/persistent) | `0x63b3842c` (file `0x57242c`; CODE/restored) | `ldr.w` / 4 B | `0x63b38418` (file `0x572418`; CODE/restored) | `r0` 0..3 (scale 4); cmp r0,#3; BHI skips the lookup, so index r0 is 0..3. Evidence: `0x63b38424` (file `0x572424`; CODE/restored), `0x63b38426` (file `0x572426`; CODE/restored). Max EA `0x63e4553c` (file `0x87f53c`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 12 | `0x63e45540` (file `0x87f540`; DATA/persistent) | `0x63b38f5a` (file `0x572f5a`; CODE/restored) | `ldr.w` / 4 B | `0x63b38f50` (file `0x572f50`; CODE/restored) | `r2`: no useful upper bound in the owning CFG. r2 = 3*r2 + r1 from function parameters; no compare, mask, or loop cap precedes the access. Evidence: `0x63b38f52` (file `0x572f52`; CODE/restored), `0x63b38f56` (file `0x572f56`; CODE/restored). | c — unbounded |
| 13 | `0x63e4564c` (file `0x87f64c`; DATA/persistent) | `0x63b426ba` (file `0x57c6ba`; CODE/restored) | `ldr.w` / 4 B | `0x63b426ac` (file `0x57c6ac`; CODE/restored) | `r3` 0..6 (scale 4); r3 is loaded as a byte; cmp r3,#6 / BHI skips the four table lookups, so 0..6. Evidence: `0x63b426ae` (file `0x57c6ae`; CODE/restored), `0x63b426b2` (file `0x57c6b2`; CODE/restored), `0x63b426b4` (file `0x57c6b4`; CODE/restored). Max EA `0x63e45664` (file `0x87f664`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 14 | `0x63e45668` (file `0x87f668`; DATA/persistent) | `0x63b426c2` (file `0x57c6c2`; CODE/restored) | `ldr.w` / 4 B | `0x63b426ac` (file `0x57c6ac`; CODE/restored) | `r3` 0..6 (scale 4); Same dominating byte load and cmp r3,#6 / BHI guard as the adjacent lookups, so 0..6. Evidence: `0x63b426ae` (file `0x57c6ae`; CODE/restored), `0x63b426b2` (file `0x57c6b2`; CODE/restored), `0x63b426b4` (file `0x57c6b4`; CODE/restored). Max EA `0x63e45680` (file `0x87f680`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 15 | `0x63e45614` (file `0x87f614`; DATA/persistent) | `0x63b426ca` (file `0x57c6ca`; CODE/restored) | `ldr.w` / 4 B | `0x63b426ac` (file `0x57c6ac`; CODE/restored) | `r3` 0..6 (scale 4); Same dominating byte load and cmp r3,#6 / BHI guard as the adjacent lookups, so 0..6. Evidence: `0x63b426ae` (file `0x57c6ae`; CODE/restored), `0x63b426b2` (file `0x57c6b2`; CODE/restored), `0x63b426b4` (file `0x57c6b4`; CODE/restored). Max EA `0x63e4562c` (file `0x87f62c`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 16 | `0x63e45630` (file `0x87f630`; DATA/persistent) | `0x63b426d2` (file `0x57c6d2`; CODE/restored) | `ldr.w` / 4 B | `0x63b426ac` (file `0x57c6ac`; CODE/restored) | `r3` 0..6 (scale 4); Same dominating byte load and cmp r3,#6 / BHI guard as the adjacent lookup, so 0..6. Evidence: `0x63b426ae` (file `0x57c6ae`; CODE/restored), `0x63b426b2` (file `0x57c6b2`; CODE/restored), `0x63b426b4` (file `0x57c6b4`; CODE/restored). Max EA `0x63e45648` (file `0x87f648`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 17 | `0x63e45694` (file `0x87f694`; DATA/persistent) | `0x63b429be` (file `0x57c9be`; CODE/restored) | `ldr.w` / 4 B | `0x63b42990` (file `0x57c990`; CODE/restored) | `r2` 0..3 (scale 4); UXTB r2 then cmp r2,#3 / BHI returns 4; lookup index is 0..3. Evidence: `0x63b429ae` (file `0x57c9ae`; CODE/restored), `0x63b429b0` (file `0x57c9b0`; CODE/restored), `0x63b429b2` (file `0x57c9b2`; CODE/restored). Max EA `0x63e456a0` (file `0x87f6a0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 18 | `0x63e456bc` (file `0x87f6bc`; DATA/persistent) | `0x63b4d7f8` (file `0x5877f8`; CODE/restored) | `ldr.w` / 4 B | `0x63b4d758` (file `0x587758`; CODE/restored) | `r3` 0..5 (scale 4); subs r3,#9; UXTB; cmp r3,#5 / BHI selects fallback; lookup index is 0..5. Evidence: `0x63b4d7dc` (file `0x5877dc`; CODE/restored), `0x63b4d7de` (file `0x5877de`; CODE/restored), `0x63b4d7e0` (file `0x5877e0`; CODE/restored), `0x63b4d7e8` (file `0x5877e8`; CODE/restored). Max EA `0x63e456d0` (file `0x87f6d0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 19 | `0x63e456a4` (file `0x87f6a4`; DATA/persistent) | `0x63b4d7fe` (file `0x5877fe`; CODE/restored) | `ldr.w` / 4 B | `0x63b4d758` (file `0x587758`; CODE/restored) | `r3` 0..5 (scale 4); Same dominating computed selector r3 and cmp r3,#5 / BHI guard; index 0..5. Evidence: `0x63b4d7dc` (file `0x5877dc`; CODE/restored), `0x63b4d7de` (file `0x5877de`; CODE/restored), `0x63b4d7e0` (file `0x5877e0`; CODE/restored), `0x63b4d7e8` (file `0x5877e8`; CODE/restored). Max EA `0x63e456b8` (file `0x87f6b8`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 20 | `0x63e456d4` (file `0x87f6d4`; DATA/persistent) | `0x63b4f05a` (file `0x58905a`; CODE/restored) | `ldr.w` / 4 B | `0x63b4f050` (file `0x589050`; CODE/restored) | `r1` 0..6 (scale 4); cmp r1,#6 / BHI goes to the fallback before the four lookups; index r1 is 0..6. Evidence: `0x63b4f050` (file `0x589050`; CODE/restored), `0x63b4f054` (file `0x589054`; CODE/restored). Max EA `0x63e456ec` (file `0x87f6ec`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 21 | `0x63e456f0` (file `0x87f6f0`; DATA/persistent) | `0x63b4f062` (file `0x589062`; CODE/restored) | `ldr.w` / 4 B | `0x63b4f050` (file `0x589050`; CODE/restored) | `r1` 0..6 (scale 4); Same dominating cmp r1,#6 / BHI guard; index r1 is 0..6. Evidence: `0x63b4f050` (file `0x589050`; CODE/restored), `0x63b4f054` (file `0x589054`; CODE/restored). Max EA `0x63e45708` (file `0x87f708`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 22 | `0x63e4570c` (file `0x87f70c`; DATA/persistent) | `0x63b4f06a` (file `0x58906a`; CODE/restored) | `ldr.w` / 4 B | `0x63b4f050` (file `0x589050`; CODE/restored) | `r1` 0..6 (scale 4); Same dominating cmp r1,#6 / BHI guard; index r1 is 0..6. Evidence: `0x63b4f050` (file `0x589050`; CODE/restored), `0x63b4f054` (file `0x589054`; CODE/restored). Max EA `0x63e45724` (file `0x87f724`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 23 | `0x63e45728` (file `0x87f728`; DATA/persistent) | `0x63b4f072` (file `0x589072`; CODE/restored) | `ldr.w` / 4 B | `0x63b4f050` (file `0x589050`; CODE/restored) | `r1` 0..6 (scale 4); Same dominating cmp r1,#6 / BHI guard; index r1 is 0..6. Evidence: `0x63b4f050` (file `0x589050`; CODE/restored), `0x63b4f054` (file `0x589054`; CODE/restored). Max EA `0x63e45740` (file `0x87f740`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 24 | `0x63e45744` (file `0x87f744`; DATA/persistent) | `0x63b50078` (file `0x58a078`; CODE/restored) | `ldr.w` / 4 B | `0x63b5000c` (file `0x58a00c`; CODE/restored) | `r0` 0..1 (scale 4); This table arm is reached only for r0=0 or 1: cmp #2 at 0x5004e, BNE to 0x50072, then BHI skips values >2; the ==2 arm calls out and returns. Evidence: `0x63b5004e` (file `0x58a04e`; CODE/restored), `0x63b50052` (file `0x58a052`; CODE/restored), `0x63b50072` (file `0x58a072`; CODE/restored). Max EA `0x63e45748` (file `0x87f748`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 25 | `0x63e45768` (file `0x87f768`; DATA/persistent) | `0x63b51da8` (file `0x58bda8`; CODE/restored) | `ldr.w` / 4 B | `0x63b51d8c` (file `0x58bd8c`; CODE/restored) | `r4`: no useful upper bound in the owning CFG. r4 copies parameter r0; cmp r0,#3 only gates a logging call and does not cap the lookup index. Evidence: `0x63b51d8c` (file `0x58bd8c`; CODE/restored), `0x63b51d8e` (file `0x58bd8e`; CODE/restored), `0x63b51da8` (file `0x58bda8`; CODE/restored). | c — unbounded |
| 26 | `0x63e45750` (file `0x87f750`; DATA/persistent) | `0x63b51dec` (file `0x58bdec`; CODE/restored) | `ldr.w` / 4 B | `0x63b51dcc` (file `0x58bdcc`; CODE/restored) | `r4`: no useful upper bound in the owning CFG. r4 copies parameter r0; cmp r0,#3 gates a logging call only; no upper bound before the stride-8 lookup. Evidence: `0x63b51dcc` (file `0x58bdcc`; CODE/restored), `0x63b51dce` (file `0x58bdce`; CODE/restored), `0x63b51dec` (file `0x58bdec`; CODE/restored). | c — unbounded |
| 27 | `0x63e45750` (file `0x87f750`; DATA/persistent) | `0x63b51e2e` (file `0x58be2e`; CODE/restored) | `ldr.w` / 4 B | `0x63b51e20` (file `0x58be20`; CODE/restored) | `r4`: no useful upper bound in the owning CFG. r4 copies parameter r0; cmp r0,#3 gates a logging call only; no upper bound before the stride-8 lookup. Evidence: `0x63b51e22` (file `0x58be22`; CODE/restored), `0x63b51e2e` (file `0x58be2e`; CODE/restored). | c — unbounded |
| 28 | `0x63e4578c` (file `0x87f78c`; DATA/persistent) | `0x63b57a98` (file `0x591a98`; CODE/restored) | `ldr.w` / 4 B | `0x63b57a90` (file `0x591a90`; CODE/restored) | `r1`: no useful upper bound in the owning CFG. r1 = r1 + 4*r0 from function parameters; no compare, mask, or loop cap precedes the lookup. Evidence: `0x63b57a92` (file `0x591a92`; CODE/restored), `0x63b57a98` (file `0x591a98`; CODE/restored). | c — unbounded |
| 29 | `0x63e457fc` (file `0x87f7fc`; DATA/persistent) | `0x63b6239e` (file `0x59c39e`; CODE/restored) | `ldr.w` / 4 B | `0x63b6236c` (file `0x59c36c`; CODE/restored) | `r1` 0..1 (scale 4); r1 is loaded from [r8+0x1d0c], then decremented by 9; cmp r1,#1 / BHI bypasses this lookup, so index 0..1. Evidence: `0x63b6238c` (file `0x59c38c`; CODE/restored), `0x63b62390` (file `0x59c390`; CODE/restored), `0x63b62392` (file `0x59c392`; CODE/restored), `0x63b62396` (file `0x59c396`; CODE/restored). Max EA `0x63e45800` (file `0x87f800`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 30 | `0x63e457f0` (file `0x87f7f0`; DATA/persistent) | `0x63b627d2` (file `0x59c7d2`; CODE/restored) | `ldr.w` / 4 B | `0x63b6236c` (file `0x59c36c`; CODE/restored) | `r6`: no useful upper bound in the owning CFG. r6 has a full-word table-load path and an LDRH [object+0x1cc] path; later CMPs test only equality to 1/2 and permit other values to fall through to these table lookups. No upper bound. Evidence: `0x63b6239e` (file `0x59c39e`; CODE/restored), `0x63b623b2` (file `0x59c3b2`; CODE/restored), `0x63b623de` (file `0x59c3de`; CODE/restored), `0x63b62422` (file `0x59c422`; CODE/restored), `0x63b627d2` (file `0x59c7d2`; CODE/restored). | c — unbounded |
| 31 | `0x63e457e4` (file `0x87f7e4`; DATA/persistent) | `0x63b627dc` (file `0x59c7dc`; CODE/restored) | `ldr.w` / 4 B | `0x63b6236c` (file `0x59c36c`; CODE/restored) | `r6`: no useful upper bound in the owning CFG. Same r6 value as adjacent lookups: full-word table-load or LDRH source; equality tests 1/2 do not bound it before this lookup. Evidence: `0x63b6239e` (file `0x59c39e`; CODE/restored), `0x63b623b2` (file `0x59c3b2`; CODE/restored), `0x63b623de` (file `0x59c3de`; CODE/restored), `0x63b62422` (file `0x59c422`; CODE/restored), `0x63b627dc` (file `0x59c7dc`; CODE/restored). | c — unbounded |
| 32 | `0x63e457d8` (file `0x87f7d8`; DATA/persistent) | `0x63b627e6` (file `0x59c7e6`; CODE/restored) | `ldr.w` / 4 B | `0x63b6236c` (file `0x59c36c`; CODE/restored) | `r6`: no useful upper bound in the owning CFG. Same r6 value as adjacent lookups: full-word table-load or LDRH source; equality tests 1/2 do not bound it before this lookup. Evidence: `0x63b6239e` (file `0x59c39e`; CODE/restored), `0x63b623b2` (file `0x59c3b2`; CODE/restored), `0x63b623de` (file `0x59c3de`; CODE/restored), `0x63b62422` (file `0x59c422`; CODE/restored), `0x63b627e6` (file `0x59c7e6`; CODE/restored). | c — unbounded |
| 33 | `0x63e457cc` (file `0x87f7cc`; DATA/persistent) | `0x63b627f0` (file `0x59c7f0`; CODE/restored) | `ldr.w` / 4 B | `0x63b6236c` (file `0x59c36c`; CODE/restored) | `r6`: no useful upper bound in the owning CFG. Same r6 value as adjacent lookups: full-word table-load or LDRH source; equality tests 1/2 do not bound it before this lookup. Evidence: `0x63b6239e` (file `0x59c39e`; CODE/restored), `0x63b623b2` (file `0x59c3b2`; CODE/restored), `0x63b623de` (file `0x59c3de`; CODE/restored), `0x63b62422` (file `0x59c422`; CODE/restored), `0x63b627f0` (file `0x59c7f0`; CODE/restored). | c — unbounded |
| 34 | `0x63e45828` (file `0x87f828`; DATA/persistent) | `0x63b6324c` (file `0x59d24c`; CODE/restored) | `ldrh.w` / 2 B | `0x63b62fc4` (file `0x59cfc4`; CODE/restored) | `r2` 0..12 (scale 2); r2 is loaded from [r5+0x3f8], decremented, then cmp r2,#0xc / BHI selects zero fallback; index 0..12. Evidence: `0x63b6323c` (file `0x59d23c`; CODE/restored), `0x63b63240` (file `0x59d240`; CODE/restored), `0x63b63242` (file `0x59d242`; CODE/restored), `0x63b63244` (file `0x59d244`; CODE/restored). Max EA `0x63e45840` (file `0x87f840`; DATA/persistent) (last byte `+0x1`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 35 | `0x63e45b40` (file `0x87fb40`; DATA/persistent) | `0x63b63b82` (file `0x59db82`; CODE/restored) | `ldr.w` / 4 B | `0x63b63b30` (file `0x59db30`; CODE/restored) | `r4` 0..1 (scale 4); cmp r4,#1 / BHI skips the lookup, so index r4 is 0..1. Evidence: `0x63b63b7a` (file `0x59db7a`; CODE/restored), `0x63b63b7c` (file `0x59db7c`; CODE/restored). Max EA `0x63e45b44` (file `0x87fb44`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 36 | `0x63e458f8` (file `0x87f8f8`; DATA/persistent) | `0x63b63cee` (file `0x59dcee`; CODE/restored) | `ldr.w` / 4 B | `0x63b63c9c` (file `0x59dc9c`; CODE/restored) | `r0`: no useful upper bound in the owning CFG. Path requires parameter r0 > 0x1000, but has no upper bound before (3*r0 - 0x2f7f) ASR 8; result can range across the DEV span. Evidence: `0x63b63c9c` (file `0x59dc9c`; CODE/restored), `0x63b63caa` (file `0x59dcaa`; CODE/restored), `0x63b63ce2` (file `0x59dce2`; CODE/restored), `0x63b63ce8` (file `0x59dce8`; CODE/restored), `0x63b63cec` (file `0x59dcec`; CODE/restored). | c — unbounded |
| 37 | `0x63e459c4` (file `0x87f9c4`; DATA/persistent) | `0x63b63d34` (file `0x59dd34`; CODE/restored) | `ldrh.w` / 2 B | `0x63b63d1c` (file `0x59dd1c`; CODE/restored) | `r0`: no useful upper bound in the owning CFG. r0 < 0xb00 maps to 0, but the other arm has no upper input bound before ((r0-0xac0) ASR 7)+1; table index unbounded above. Evidence: `0x63b63d1c` (file `0x59dd1c`; CODE/restored), `0x63b63d22` (file `0x59dd22`; CODE/restored), `0x63b63d24` (file `0x59dd24`; CODE/restored), `0x63b63d28` (file `0x59dd28`; CODE/restored), `0x63b63d2a` (file `0x59dd2a`; CODE/restored). | c — unbounded |
| 38 | `0x63e45b34` (file `0x87fb34`; DATA/persistent) | `0x63b641e2` (file `0x59e1e2`; CODE/restored) | `ldr.w` / 4 B | `0x63b641d8` (file `0x59e1d8`; CODE/restored) | `r0` 0..2 (scale 4); subs r0,#1; cmp r0,#2 / BHI returns zero; lookup index 0..2. Evidence: `0x63b641d8` (file `0x59e1d8`; CODE/restored), `0x63b641da` (file `0x59e1da`; CODE/restored), `0x63b641dc` (file `0x59e1dc`; CODE/restored). Max EA `0x63e45b3c` (file `0x87fb3c`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 39 | `0x63e45b60` (file `0x87fb60`; DATA/persistent) | `0x63b6664e` (file `0x5a064e`; CODE/restored) | `ldr.w` / 4 B | `0x63b66644` (file `0x5a0644`; CODE/restored) | `r3` 0..42 (scale 8); loop starts r3=0, adds one per pass, and exits when r3==0x2b; load indices are 0..42. Evidence: `0x63b66644` (file `0x5a0644`; CODE/restored), `0x63b6665c` (file `0x5a065c`; CODE/restored), `0x63b6665e` (file `0x5a065e`; CODE/restored), `0x63b66660` (file `0x5a0660`; CODE/restored). Max EA `0x63e45cb0` (file `0x87fcb0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 40 | `0x63e45b48` (file `0x87fb48`; DATA/persistent) | `0x63b67b88` (file `0x5a1b88`; CODE/restored) | `ldr.w` / 4 B | `0x63b67aac` (file `0x5a1aac`; CODE/restored) | `r2` 0..1 (scale 4); on the load arm, r2 is decremented then cmp r2,#1 / BHI skips; index 0..1. Evidence: `0x63b67b7c` (file `0x5a1b7c`; CODE/restored), `0x63b67b7e` (file `0x5a1b7e`; CODE/restored), `0x63b67b80` (file `0x5a1b80`; CODE/restored). Max EA `0x63e45b4c` (file `0x87fb4c`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 41 | `0x63e45b50` (file `0x87fb50`; DATA/persistent) | `0x63b697dc` (file `0x5a37dc`; CODE/restored) | `ldr.w` / 4 B | `0x63b67aac` (file `0x5a1aac`; CODE/restored) | `r0` 0..3 (scale 4); r0 = (r2 ASR 3) AND 3 before this lookup; index 0..3. Evidence: `0x63b697cc` (file `0x5a37cc`; CODE/restored), `0x63b697ce` (file `0x5a37ce`; CODE/restored), `0x63b697dc` (file `0x5a37dc`; CODE/restored). Max EA `0x63e45b5c` (file `0x87fb5c`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 42 | `0x63e45b60` (file `0x87fb60`; DATA/persistent) | `0x63b6b37a` (file `0x5a537a`; CODE/restored) | `ldr.w` / 4 B | `0x63b69920` (file `0x5a3920`; CODE/restored) | `r2` 0..42 (scale 8); UXTB r2; cmp r2,#0x2a / BHI skips this lookup, so index 0..42. Evidence: `0x63b6b362` (file `0x5a5362`; CODE/restored), `0x63b6b366` (file `0x5a5366`; CODE/restored), `0x63b6b368` (file `0x5a5368`; CODE/restored). Max EA `0x63e45cb0` (file `0x87fcb0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 43 | `0x63e45cb8` (file `0x87fcb8`; DATA/persistent) | `0x63b6e3f0` (file `0x5a83f0`; CODE/restored) | `ldr.w` / 4 B | `0x63b6c238` (file `0x5a6238`; CODE/restored) | `r0` 0..3 (scale 4); r0 = (r2 ASR 3) AND 3 before this lookup; index 0..3. Evidence: `0x63b6e3de` (file `0x5a83de`; CODE/restored), `0x63b6e3e0` (file `0x5a83e0`; CODE/restored), `0x63b6e3f0` (file `0x5a83f0`; CODE/restored). Max EA `0x63e45cc4` (file `0x87fcc4`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 44 | `0x63e460a8` (file `0x8800a8`; DATA/persistent) | `0x63ba1b50` (file `0x5dbb50`; CODE/restored) | `ldr.w` / 4 B | `0x63ba1b48` (file `0x5dbb48`; CODE/restored) | `r0` 0..2 (scale 4); cmp r0,#2 / BHI falls to the no-table arm; index 0..2. Evidence: `0x63ba1b48` (file `0x5dbb48`; CODE/restored), `0x63ba1b4a` (file `0x5dbb4a`; CODE/restored). Max EA `0x63e460b0` (file `0x8800b0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 45 | `0x63e45d84` (file `0x87fd84`; DATA/persistent) | `0x63ba1b8e` (file `0x5dbb8e`; CODE/restored) | `ldr.w` / 4 B | `0x63ba1b6c` (file `0x5dbb6c`; CODE/restored) | `r2` 0..47 (scale 4); BIC against sign, SXTB, cmp r2,#0x2f and MOVGE clamp give maximum positive index 47; negatives move below the base. Evidence: `0x63ba1b82` (file `0x5dbb82`; CODE/restored), `0x63ba1b86` (file `0x5dbb86`; CODE/restored), `0x63ba1b88` (file `0x5dbb88`; CODE/restored), `0x63ba1b8c` (file `0x5dbb8c`; CODE/restored). Max EA `0x63e45e40` (file `0x87fe40`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 46 | `0x63e460b4` (file `0x8800b4`; DATA/persistent) | `0x63ba514c` (file `0x5df14c`; CODE/restored) | `ldr.w` / 4 B | `0x63ba3880` (file `0x5dd880`; CODE/restored) | `r2` 0..3 (scale 4); on this arm cmp r2,#3 / BHI skips; index r2 is 0..3. Evidence: `0x63ba5142` (file `0x5df142`; CODE/restored), `0x63ba5144` (file `0x5df144`; CODE/restored). Max EA `0x63e460c0` (file `0x8800c0`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 47 | `0x63e45e44` (file `0x87fe44`; DATA/persistent) | `0x63ba8a46` (file `0x5e2a46`; CODE/restored) | `ldr.w` / 4 B | `0x63ba65fc` (file `0x5e05fc`; CODE/restored) | `r0` 0..255 (scale 4); r0 comes from helper 0x63db9bfe, which returns UXTB(r0); max 255. Evidence: `0x63ba8a36` (file `0x5e2a36`; CODE/restored), `0x63ba8a3a` (file `0x5e2a3a`; CODE/restored), `0x63db9c02` (file `0x7f3c02`; CODE/restored), `0x63db9c0c` (file `0x7f3c0c`; CODE/restored). Max EA `0x63e46240` (file `0x880240`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 48 | `0x63e46a94` (file `0x880a94`; DATA/persistent) | `0x63bb4252` (file `0x5ee252`; CODE/restored) | `ldr.w` / 4 B | `0x63bb41f4` (file `0x5ee1f4`; CODE/restored) | `r2` 0..10 (scale 4); ldrb r2,[r4,#0x1b]; cmp r2,#10 / BHI fallback; index 0..10. Evidence: `0x63bb4248` (file `0x5ee248`; CODE/restored), `0x63bb424a` (file `0x5ee24a`; CODE/restored), `0x63bb424c` (file `0x5ee24c`; CODE/restored). Max EA `0x63e46abc` (file `0x880abc`; DATA/persistent) (last byte `+0x3`), above DEV end `0x63e46970` (file `0x880970`; DATA/persistent). | a — proven non-overlap |
| 49 | `0x63e45804` (file `0x87f804`; DATA/persistent) | `0x63bbcb7a` (file `0x5f6b7a`; CODE/restored) | `ldrb` / 1 B | `0x63bbcaf8` (file `0x5f6af8`; CODE/restored) | `r3` 0..18 (scale 1); this access arm is entered with r3==0x12 (cmp at 0xcb60 then BNE to other arm); r2 field <=6 guards table selection. Evidence: `0x63bbcb60` (file `0x5f6b60`; CODE/restored), `0x63bbcb62` (file `0x5f6b62`; CODE/restored), `0x63bbcb64` (file `0x5f6b64`; CODE/restored), `0x63bbcb68` (file `0x5f6b68`; CODE/restored), `0x63bbcb6a` (file `0x5f6b6a`; CODE/restored). Max EA `0x63e45816` (file `0x87f816`; DATA/persistent) (last byte `+0x0`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 50 | `0x63e45842` (file `0x87f842`; DATA/persistent) | `0x63bbe3a6` (file `0x5f83a6`; CODE/restored) | `ldrb.w` / 1 B | `0x63bbe368` (file `0x5f8368`; CODE/restored) | `r2` 0..6 (scale 1); cmp r2,#6 / BHI sets sl=0; otherwise the access uses r2=0..6. Evidence: `0x63bbe398` (file `0x5f8398`; CODE/restored), `0x63bbe39c` (file `0x5f839c`; CODE/restored), `0x63bbe39e` (file `0x5f839e`; CODE/restored). Max EA `0x63e45848` (file `0x87f848`; DATA/persistent) (last byte `+0x0`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 51 | `0x63e45849` (file `0x87f849`; DATA/persistent) | `0x63bbed94` (file `0x5f8d94`; CODE/restored) | `ldrb` / 1 B | `0x63bbed58` (file `0x5f8d58`; CODE/restored) | `r1` 0..17 (scale 1); ldrb r1,[r0,#0xac]; cmp r1,#0x11 / BHI skips this lookup; index 0..17. Evidence: `0x63bbed86` (file `0x5f8d86`; CODE/restored), `0x63bbed8a` (file `0x5f8d8a`; CODE/restored), `0x63bbed8c` (file `0x5f8d8c`; CODE/restored). Max EA `0x63e4585a` (file `0x87f85a`; DATA/persistent) (last byte `+0x0`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 52 | `0x63e4585c` (file `0x87f85c`; DATA/persistent) | `0x63bc1ea4` (file `0x5fbea4`; CODE/restored) | `ldr.w` / 4 B | `0x63bc1e58` (file `0x5fbe58`; CODE/restored) | `r2` 0..2 (scale 4); cmp r2,#2 / BHI selects fallback before table lookup; index 0..2. Evidence: `0x63bc1e96` (file `0x5fbe96`; CODE/restored), `0x63bc1e9c` (file `0x5fbe9c`; CODE/restored), `0x63bc1e9e` (file `0x5fbe9e`; CODE/restored). Max EA `0x63e45864` (file `0x87f864`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 53 | `0x63e45868` (file `0x87f868`; DATA/persistent) | `0x63bc8968` (file `0x602968`; CODE/restored) | `ldr.w` / 4 B | `0x63bc8910` (file `0x602910`; CODE/restored) | `r2` 0..35 (scale 4); ldrb r2,[r7,#0xb1c]; cmp r2,#0x23 / BHI skips lookup; index 0..35. Evidence: `0x63bc8950` (file `0x602950`; CODE/restored), `0x63bc8956` (file `0x602956`; CODE/restored), `0x63bc8962` (file `0x602962`; CODE/restored). Max EA `0x63e458f4` (file `0x87f8f4`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
| 54 | `0x63e45fdc` (file `0x87ffdc`; DATA/persistent) | `0x63bd16ac` (file `0x60b6ac`; CODE/restored) | `ldr.w` / 4 B | `0x63bd1268` (file `0x60b268`; CODE/restored) | `r0` 0..50 (scale 4); r1 is set to 0x32 before helper 0x63d93714; helper returns min(input, r1), hence r0 0..50. Evidence: `0x63bd16a2` (file `0x60b6a2`; CODE/restored), `0x63bd16a4` (file `0x60b6a4`; CODE/restored), `0x63d93714` (file `0x7cd714`; CODE/restored), `0x63d93718` (file `0x7cd718`; CODE/restored). Max EA `0x63e460a4` (file `0x8800a4`; DATA/persistent) (last byte `+0x3`), below DEV delimiter `0x63e46564` (file `0x880564`; DATA/persistent). | a — proven non-overlap |
counts 33 21 0

##### Track A2 — MMIO base-plus-offset stores

The only literal-pool load that forms `0xF3015000` (MMIO; file offset N/A; test18 N/A) is at
`0x63A57230` (file `0x491230`; CODE/restored), with pool word at `0x63A57250` (file `0x491250`;
CODE/restored). I decoded the entire owning 30-byte stub directly from the image. The listing is
keyed by file offset; each offset is a CODE/restored byte range. MMIO operands in its comments
have no firmware file offset and test18 is N/A.

```text
file 0x491230  ldr   r3, [pc, #0x1c]
file 0x491232  movs  r2, #1
file 0x491234  str   r2, [r3]                 ; 0xF3015000 + 0
file 0x491236  movw  r3, #0xffff
file 0x49123a  ldr   r2, [pc, #0x18]
file 0x49123c  str   r3, [r2]                 ; 0xF3000338 + 0
file 0x49123e  ldr   r2, [pc, #0x18]
file 0x491240  str   r3, [r2]                 ; 0xF3010304 + 0
file 0x491242  adds  r2, #0x40
file 0x491244  str   r3, [r2]                 ; 0xF3010304 + 0x40 = 0xF3010344
file 0x491246  movs  r2, #2
file 0x491248  ldr   r3, [pc, #0x10]
file 0x49124a  str   r2, [r3]                 ; 0xF500E000 + 0
file 0x49124c  bx    lr
```

The four pool fields, in PC-relative load-use order, are 4-byte unsigned words, little-endian:

| Pool slot VA (file; test18) | u32 LE value | Bytes | Use |
|---|---|---|---|
| `0x63A57250` (file `0x491250`; CODE/restored) | `0xF3015000` (MMIO; file offset N/A; test18 N/A) | `00 50 01 F3` | store at file `0x491234`, offset `+0` |
| `0x63A57254` (file `0x491254`; CODE/restored) | `0xF3000338` (MMIO; file offset N/A; test18 N/A) | `38 03 00 F3` | store at file `0x49123C`, offset `+0` |
| `0x63A57258` (file `0x491258`; CODE/restored) | `0xF3010304` (MMIO; file offset N/A; test18 N/A) | `04 03 01 F3` | stores at file `0x491240` and `0x491244`, offsets `+0`, then `+0x40` |
| `0x63A5725C` (file `0x49125C`; CODE/restored) | `0xF500E000` (MMIO; file offset N/A; test18 N/A) | `00 E0 00 F5` | store at file `0x49124A`, offset `+0` |

The pool is four sequential `u32` values at `+0`, `+4`, `+8`, and `+0xC`; each is little-endian. It
is literal-pool data, not a firmware structure. In particular, the only formed
`0xF3015000` (MMIO; file offset N/A; test18 N/A) base is accessed at offset `+0`. This **falsifies
at this site** the Thumb-2 `[rB,#imm12]` path from that base to the DEV device interval
`0xF3015A00` (MMIO; file offset N/A; test18 N/A) through `0xF3015BA4` (MMIO; file offset N/A;
test18 N/A), whose deltas would be `+0xA00..+0xBA4`. The measured stub contains no such offset.

I then followed concrete F301-range values through literal loads, MOVW/MOVT, statically readable
global/GOT words, register copies, immediate address arithmetic, and direct-call argument seeds.
This found 11 unique store instructions through traceable F301-range bases. The report table uses
field order: instruction site, opcode and access width, source base plus displacement/index, and
all effective addresses. It is not a binary record. All code sites are CODE/restored. Every
hardware address below is MMIO with file offset N/A and test18 N/A.

| Store site VA (file; test18) | Opcode / width | Traceable base and index | Effective address(es) and DEV-span result |
|---|---:|---|---|
| `0x63A57234` (file `0x491234`; CODE/restored) | `str` / 4 B | `0xF3015000` (MMIO; file offset N/A; test18 N/A) `+0` | `0xF3015000` (MMIO; file offset N/A; test18 N/A), outside DEV interval |
| `0x63A57240` (file `0x491240`; CODE/restored) | `str` / 4 B | `0xF3010304` (MMIO; file offset N/A; test18 N/A) `+0` | `0xF3010304` (MMIO; file offset N/A; test18 N/A), outside DEV interval |
| `0x63A57244` (file `0x491244`; CODE/restored) | `str` / 4 B | `0xF3010304` (MMIO; file offset N/A; test18 N/A) `+0x40` | `0xF3010344` (MMIO; file offset N/A; test18 N/A), outside DEV interval |
| `0x63B0E13A` (file `0x54813A`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+0` | `0xF3015E00` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E352` (file `0x548352`; CODE/restored) | `str` / 4 B | helper base from the eight wrapper call contexts below; `r4` loop index is 0 then 4 | `0xF3015E1C`, `0xF3015E20`, `0xF3015E24`, `0xF3015E28`, `0xF3015E2C`, `0xF3015E30`, `0xF3015E34`, `0xF3015E38` (each MMIO; file offset N/A; test18 N/A), all above DEV interval |
| `0x63B0E37A` (file `0x54837A`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+4` | `0xF3015E04` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E388` (file `0x548388`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+8` | `0xF3015E08` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E3A6` (file `0x5483A6`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+0x10` | `0xF3015E10` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E3B4` (file `0x5483B4`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+0x14` | `0xF3015E14` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E3C2` (file `0x5483C2`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+0xC` | `0xF3015E0C` (MMIO; file offset N/A; test18 N/A), above DEV interval |
| `0x63B0E3D0` (file `0x5483D0`; CODE/restored) | `str` / 4 B | `0xF3015E00` (MMIO; file offset N/A; test18 N/A) `+0x18` | `0xF3015E18` (MMIO; file offset N/A; test18 N/A), above DEV interval |

The `0x63B0E352` (file `0x548352`; CODE/restored) helper's four base arguments are loaded and
passed at these wrapper instructions (all code addresses are CODE/restored): in owner
`0x63B0E3E8` (file `0x5483E8`), loads at `0x63B0E428` (file `0x548428`),
`0x63B0E432` (file `0x548432`), `0x63B0E43A` (file `0x54843A`), and
`0x63B0E440` (file `0x548440`) pass, respectively,
`0xF3015E1C`, `0xF3015E24`, `0xF3015E2C`, and `0xF3015E34` (each MMIO; file offset N/A;
test18 N/A) to calls at `0x63B0E42A` (file `0x54842A`), `0x63B0E434` (file `0x548434`),
`0x63B0E43C` (file `0x54843C`), and `0x63B0E446` (file `0x548446`). The second wrapper
owner is `0x63B0E470` (file `0x548470`); literal loads at `0x63B0E506` (file `0x548506`),
`0x63B0E516` (file `0x548516`), `0x63B0E51E` (file `0x54851E`), and
`0x63B0E524` (file `0x548524`) pass the same four bases to calls at `0x63B0E50E`
(file `0x54850E`), `0x63B0E518` (file `0x548518`), `0x63B0E520` (file `0x548520`), and
`0x63B0E52A` (file `0x54852A`). In the helper, `r4` starts at 0, increments by 4, and exits
when it reaches 8. This establishes the eight listed effective addresses; none lands in the DEV
interval.

The wrapper and helper instructions were decoded directly from the file. This report table's
field order is literal-load site, pool slot, MMIO base argument, and helper call site; pool slots
are 4-byte u32 little-endian words. Code and pool addresses are CODE/restored; each MMIO value
has no file offset and test18 is N/A.

| Load site VA (file; test18) | Pool slot VA (file; test18) | MMIO value | Call site VA (file; test18) |
|---|---|---|---|
| `0x63B0E428` (file `0x548428`; CODE/restored) | `0x63B0E458` (file `0x548458`; CODE/restored) | `0xF3015E1C` (MMIO; file offset N/A; test18 N/A) | `0x63B0E42A` (file `0x54842A`; CODE/restored) |
| `0x63B0E432` (file `0x548432`; CODE/restored) | `0x63B0E45C` (file `0x54845C`; CODE/restored) | `0xF3015E24` (MMIO; file offset N/A; test18 N/A) | `0x63B0E434` (file `0x548434`; CODE/restored) |
| `0x63B0E43A` (file `0x54843A`; CODE/restored) | `0x63B0E460` (file `0x548460`; CODE/restored) | `0xF3015E2C` (MMIO; file offset N/A; test18 N/A) | `0x63B0E43C` (file `0x54843C`; CODE/restored) |
| `0x63B0E440` (file `0x548440`; CODE/restored) | `0x63B0E464` (file `0x548464`; CODE/restored) | `0xF3015E34` (MMIO; file offset N/A; test18 N/A) | `0x63B0E446` (file `0x548446`; CODE/restored) |
| `0x63B0E506` (file `0x548506`; CODE/restored) | `0x63B0E53C` (file `0x54853C`; CODE/restored) | `0xF3015E1C` (MMIO; file offset N/A; test18 N/A) | `0x63B0E50E` (file `0x54850E`; CODE/restored) |
| `0x63B0E516` (file `0x548516`; CODE/restored) | `0x63B0E540` (file `0x548540`; CODE/restored) | `0xF3015E24` (MMIO; file offset N/A; test18 N/A) | `0x63B0E518` (file `0x548518`; CODE/restored) |
| `0x63B0E51E` (file `0x54851E`; CODE/restored) | `0x63B0E544` (file `0x548544`; CODE/restored) | `0xF3015E2C` (MMIO; file offset N/A; test18 N/A) | `0x63B0E520` (file `0x548520`; CODE/restored) |
| `0x63B0E524` (file `0x548524`; CODE/restored) | `0x63B0E548` (file `0x548548`; CODE/restored) | `0xF3015E34` (MMIO; file offset N/A; test18 N/A) | `0x63B0E52A` (file `0x54852A`; CODE/restored) |

```text
owner 0x63B0E3E8 (file 0x5483E8; CODE/restored), wrapper call windows
file 0x548428  ldr  r0, [pc, #0x2c]           ; pool file 0x548458
file 0x54842A  bl   #file 0x548330
file 0x548432  ldr  r0, [pc, #0x28]           ; pool file 0x54845C
file 0x548434  bl   #file 0x548330
file 0x54843A  ldr  r0, [pc, #0x24]           ; pool file 0x548460
file 0x54843C  bl   #file 0x548330
file 0x548440  ldr  r0, [pc, #0x20]           ; pool file 0x548464
file 0x548446  bl   #file 0x548330

owner 0x63B0E470 (file 0x548470; CODE/restored), wrapper call windows
file 0x548506  ldr  r0, [pc, #0x34]           ; pool file 0x54853C
file 0x54850E  bl   #file 0x548330
file 0x548516  ldr  r0, [pc, #0x28]           ; pool file 0x548540
file 0x548518  bl   #file 0x548330
file 0x54851E  ldr  r0, [pc, #0x24]           ; pool file 0x548544
file 0x548520  bl   #file 0x548330
file 0x548524  ldr  r0, [pc, #0x20]           ; pool file 0x548548
file 0x54852A  bl   #file 0x548330

owner 0x63B0E330 (file 0x548330; CODE/restored), size 0x34
file 0x548330  ldr    r3, [pc, #0x30]
file 0x548332  push   {r4, r5, r6, r7, lr}
file 0x548334  add    r3, pc
file 0x548336  movs   r4, #0
file 0x548338  b      #file 0x54835C
file 0x54833A  ldr    r6, [pc, #0x2c]
file 0x54833C  ldr    r7, [r3, r6]
file 0x54833E  ldrb   r6, [r1, r2]
file 0x548340  ldrb   r7, [r7, r6]
file 0x548342  lsls   r6, r2, #3
file 0x548344  adds   r2, #1
file 0x548346  lsls.w r6, r7, r6
file 0x54834A  cmp    r2, #4
file 0x54834C  orr.w  r5, r5, r6
file 0x548350  bne    #file 0x54833A
file 0x548352  str    r5, [r0, r4]
file 0x548354  adds   r4, #4
file 0x548356  adds   r1, #4
file 0x548358  cmp    r4, #8
file 0x54835A  beq    #file 0x548362
file 0x54835C  movs   r2, #0
file 0x54835E  mov    r5, r2
file 0x548360  b      #file 0x54833A
file 0x548362  pop    {r4, r5, r6, r7, pc}
```

The search included `str`, `strb`, `strh`, `strd`, `stm`/`stmia`/`stmdb` forms and register-indexed
memory operands. No other F301-range store base was resolved. The non-pool struct-field path is
the DEV map itself. A direct little-endian `{u16 descriptor_id, u16 width_bytes, u32 device_addr}`
parse remeasured 128 rows between the zero delimiter at `0x63E46564` (file `0x880564`;
DATA/persistent) and the row sequence starting at `0x63E4656C` (file `0x88056C`;
DATA/persistent); the final row begins at `0x63E46964` (file `0x880964`; DATA/persistent) and
the next zero delimiter begins at `0x63E4696C` (file `0x88096C`; DATA/persistent). The first
record is `{id=0x0FD9, width=1, device_addr=0xF3015A00}` and the last is
`{id=0x1058, width=4, device_addr=0xF3015BA4}`; each device address is MMIO (file offset N/A;
test18 N/A). This confirms the table record schema above, without drawing on the A6400 donor.

Rerunning `picxref.py owners 0x63E4656C` found one base formation: function `0x63BB2E74`
(file `0x5ECE74`; CODE/restored) forms the table at `0x63BB33E2` (file `0x5ED3E2`;
CODE/restored), then calls its selected callback indirectly at `0x63BB33E4` (file `0x5ED3E4`;
CODE/restored). The mode-1 call from `0x63BB41F4` (file `0x5EE1F4`; CODE/restored) enters
`0x63BB2E74` at `0x63BB42BC` (file `0x5EE2BC`; CODE/restored) with `r0=1`. That branch loads
the callback literal at `0x63BB2EA0` (file `0x5ECEA0`; CODE/restored) and the following PC add
uses the 4-byte little-endian word `0x000012C1` (bytes `C1 12 00 00`) and resolves to Thumb
pointer `0x63BB4159` (file `0x5EE159`; CODE/restored), the function at
`0x63BB4158` (file `0x5EE158`; CODE/restored). The callback walks the 8-byte rows and formats
them into a separate output buffer. Its stores use the output cursor; it copies row bytes and
does not dereference `device_addr` as a store base. It checks the width at row `+2` and advances
by 8 bytes.

The callback body at `0x63BB4158` (file `0x5EE158`; CODE/restored) confirms that distinction:
it saves the entry table pointer in `fp`, forms a row pointer in `sl`, reads the width with
`ldrb.w [sl,#2]`, and copies bytes from `[fp,r6]` into output positions based on `r4`; `r6`
advances by 8. The stores at file `0x5EE194`, `0x5EE1B0`, `0x5EE1B8`, `0x5EE1C0`, `0x5EE1C8`,
and `0x5EE1DC` use output cursor registers. The table's device-address word is data being
serialized, not a destination pointer for any of these stores.

```text
owner 0x63BB4158 (file 0x5EE158; CODE/restored)
file 0x5EE15C  mov    fp, r0
file 0x5EE166  add.w  sl, fp, r6
file 0x5EE16A  ldrb.w r3, [sl, #2]            ; row width
file 0x5EE17A  mov    r0, r4
file 0x5EE18C  bl     #file 0x50E8CC           ; format/copy helper
file 0x5EE1B2  ldrb.w r3, [sl, #1]
file 0x5EE1B8  strb   r3, [r4, #2]
file 0x5EE1BA  ldrb.w r3, [fp, r6]
file 0x5EE1C0  strb   r3, [r4, #3]
file 0x5EE1C2  ldr    r3, [r5]
file 0x5EE1C8  str.w  r8, [r5]
file 0x5EE1D2  bl     #file 0x50E8CC
file 0x5EE1DC  str    r0, [r5]
file 0x5EE1E0  adds   r4, #5
file 0x5EE1E2  b      #file 0x5EE166
```

A raw GOT scan of `0x647538B4`
(file `0x118D8B4`; DATA/persistent) through `0x6475E578` (file `0x1198578`; DATA/persistent)
found no F301-range word at either 2-byte or 4-byte alignment. The tracked call-argument propagation
found no additional store bases. This is the measured static-image result; arbitrary runtime
pointers not represented by a fixed image value are not assigned an address by this scan.

##### Track A3 — The closest measured MMIO neighbours

All addresses in this subsection that start with `0xF3` are MMIO (file offset N/A; test18 N/A).
The report fields are cluster/site, literal pool source, operation shown by the disassembly, and
image-based relation to YC/luma. They are not binary structure fields. Literal-pool words are
4-byte little-endian values; memory operation widths are given in the text.

**`0xF3015E00` group.** Literal loads at `0x63B0E128` (file `0x548128`; CODE/restored),
`0x63B0E372` (file `0x548372`; CODE/restored), and `0x63B0E39E` (file `0x54839E`;
CODE/restored) resolve to `0xF3015E00` (MMIO; file offset N/A; test18 N/A). Pool words are at
`0x63B0E140` (file `0x548140`; CODE/restored), `0x63B0E38C` (file `0x54838C`;
CODE/restored), and `0x63B0E3D4` (file `0x5483D4`; CODE/restored), each containing `00 5E 01 F3`
(u32 LE). The disassembly, keyed by file offset, shows:

```text
owner 0x63B0E128 (file 0x548128; CODE/restored), size 0x16
file 0x548128  ldr   r3, [pc, #0x14]           ; literal = 0xF3015E00 (MMIO; file offset N/A; test18 N/A)
file 0x54812A  cbnz  r0, #file 0x548134
file 0x54812C  ldr   r2, [r3]
file 0x54812E  bfi   r2, r0, #0x10, #1
file 0x548132  b     #file 0x54813A
file 0x548134  ldr   r2, [r3]
file 0x548136  orr   r2, r2, #0x10000
file 0x54813A  str   r2, [r3]
file 0x54813C  bx    lr

owner 0x63B0E36C (file 0x54836C; CODE/restored), size 0x20
file 0x548372  ldr   r3, [pc, #0x18]           ; literal = 0xF3015E00 (MMIO; file offset N/A; test18 N/A)
file 0x548374  ldr   r2, [r3, #4]
file 0x548376  bfi   r2, r1, #0, #0xD
file 0x54837A  str   r2, [r3, #4]
file 0x548382  ldr   r2, [r3, #8]
file 0x548384  bfi   r2, r1, #0, #0xD
file 0x548388  str   r2, [r3, #8]
file 0x54838A  bx    lr

owner 0x63B0E398 (file 0x548398; CODE/restored), size 0x3C
file 0x54839E  ldr   r3, [pc, #0x34]           ; literal = 0xF3015E00 (MMIO; file offset N/A; test18 N/A)
file 0x5483A0  ldr   r2, [r3, #0x10]
file 0x5483A2  bfi   r2, r1, #0, #8
file 0x5483A6  str   r2, [r3, #0x10]
file 0x5483AE  ldr   r2, [r3, #0x14]
file 0x5483B0  bfi   r2, r1, #0, #5
file 0x5483B4  str   r2, [r3, #0x14]
file 0x5483BC  ldr   r2, [r3, #0xC]
file 0x5483BE  bfi   r2, r1, #0, #5
file 0x5483C2  str   r2, [r3, #0xC]
file 0x5483CA  ldr   r2, [r3, #0x18]
file 0x5483CC  bfi   r2, r1, #0, #7
file 0x5483D0  str   r2, [r3, #0x18]
file 0x5483D2  bx    lr
```

The group performs word-sized read/modify/write operations over offsets `0`, `4`, `8`, `0xC`,
`0x10`, `0x14`, and `0x18`. The two wrappers and helper at `0x63B0E330` (file `0x548330`;
CODE/restored) use four fixed bases and a two-pass loop as detailed above. This is an unlabelled
peripheral register group. The image does not connect it to the DEV map or a YC/luma setup path;
the audit classifies it as unrelated to the measured YC/luma block based on that missing code
path, an inference rather than a decoded hardware name. The peripheral's exact name remains
unknown.

**`0xF3014A00` and `0xF3014A0C` reads.** At `0x6397CD98` (file `0x3B6D98`; CODE/restored),
the literal pool at `0x6397CE14` (file `0x3B6E14`; CODE/restored) contains `0xF3014A00` (MMIO;
file offset N/A; test18 N/A); the next instruction at file `0x3B6D9A` reads `[r3]`, then the code
passes values to helper `0x6396ABC0` (file `0x3A4BC0`; CODE/restored). At
`0x6397CEA6` (file `0x3B6EA6`; CODE/restored), the pool word at `0x6397CF28`
(file `0x3B6F28`; CODE/restored) is `0xF3014A0C` (MMIO; file offset N/A; test18 N/A); the
instruction at file `0x3B6EAA` reads `[r3]` and the value is forwarded to the same helper. These
are read/serialization paths, not stores into the 4A block. The unlabelled 4A registers are not
shown as YC/luma registers in the image, so they are classified as unrelated to the measured
YC/luma block based on that code path, an inference rather than a decoded hardware name.

The literal index agrees in raw and CFG modes for these clusters. `0xF3014A00` (MMIO; file
offset N/A; test18 N/A) has two load sites: `0x6397CD98` (file `0x3B6D98`; CODE/restored) and
`0x6397CEB0` (file `0x3B6EB0`; CODE/restored). `0xF3014A0C` (MMIO; file offset N/A; test18 N/A)
also has two: `0x6397CD8E` (file `0x3B6D8E`; CODE/restored) and `0x6397CEA6` (file `0x3B6EA6`;
CODE/restored). For the 5E cluster, `0xF3015E00` has the three sites listed above, and the
wrapper table records two sites apiece for `0xF3015E1C`, `0xF3015E24`, `0xF3015E2C`, and
`0xF3015E34`; each value is MMIO (file offset N/A; test18 N/A). These are literal-load counts,
not counts of unique register operations.

##### Track B — CFG-span literal map and corrected negatives

`litmap.py` now offers `--mode cfg`, which calls `structural_map.trace_cfg_lite` and deduplicates
instruction addresses per function; `--mode raw` retains the old recorded-extent scan for
comparison. Its selftest retains all 14 positive literal controls and also checks that CFG mode
recovers all 14. The outputs below are counted from `av-cam.bin`; table columns are mode,
`total_loads`, distinct u32 literal values, and distinct pool slots (little-endian 32-bit words).
These are scan metrics, not binary table fields.

| Mode | total_loads | distinct_values | distinct_pool_slots |
|---|---:|---:|---:|
| raw recorded extents | 163,693 | 125,396 | 156,077 |
| CFG spans | 168,452 | 129,108 | 160,672 |
| CFG minus raw | +4,759 | +3,712 | +4,595 |

For the inclusive MMIO literal-value interval `0xF3000000` (MMIO; file offset N/A; test18 N/A)
through `0xF3020000` (MMIO; file offset N/A; test18 N/A), raw mode has 118 distinct values and
163 load sites; CFG mode has 146 distinct values and 203 sites. The Wave 31b seed's 118-value
count is therefore **reverified for raw mode**; the corrected CFG index has 146. In the inclusive
subrange `0xF3015900` (MMIO; file offset N/A; test18 N/A) through `0xF3015C00` (MMIO; file
offset N/A; test18 N/A), both modes have zero values and zero sites. The negative survives the
corrected scan. The newly recovered CFG-only F301 literals in `0xF3015800..0xF3015854` (each
address MMIO; file offset N/A; test18 N/A) are listed and triaged below; each is a read from an
unlabelled peripheral register, then serialized to a distinct output-buffer byte/halfword. None
is a DEV-span write.

The CFG `who-loads` query for `0x63E4656C` (file `0x88056C`; DATA/persistent) has empty
`by_value` and `by_storage` lists. The literal scan restricted to the delimiter-inclusive DEV
span from `0x63E46564` (file `0x880564`; DATA/persistent) through `0x63E46970`
(file `0x880970`; DATA/persistent) also has zero values and zero sites. Both negatives survive
under CFG spans.

Candidate values below are checked as exact u32 little-endian literal-pool words. Table columns
are candidate value, raw load-site count, CFG load-site count, and result; not binary structure
fields. A zero remains a negative. Nonzero counts are unchanged positive controls, with no new
site recovered by CFG mode.

| Candidate u32 LE | Raw sites | CFG sites | Result |
|---:|---:|---:|---|
| `0xE2` | 0 | 0 | Negative survives |
| `0xE3` | 0 | 0 | Negative survives |
| `0xEB` | 0 | 0 | Negative survives |
| `0xF0` | 3 | 3 | Existing hits unchanged |
| `0x386` | 0 | 0 | Negative survives |
| `0x387` | 0 | 0 | Negative survives |
| `0x388` | 1 | 1 | Existing hit unchanged |
| `0x389` | 0 | 0 | Negative survives |
| `0x38A` | 0 | 0 | Negative survives |
| `0x38B` | 0 | 0 | Negative survives |
| `0x38C` | 1 | 1 | Existing hit unchanged |
| `0x377` | 0 | 0 | Negative survives |
| `0x1C2` | 0 | 0 | Negative survives |
| `0x1FF` | 0 | 0 | Negative survives |
| `0x334` | 2 | 2 | Existing hits unchanged |
| `0x335` | 0 | 0 | Negative survives |
| `0x336` | 0 | 0 | Negative survives |
| `0x337` | 0 | 0 | Negative survives |
| `0x338` | 1 | 1 | Existing hit unchanged |
| `0x339` | 0 | 0 | Negative survives |
| `0x33A` | 0 | 0 | Negative survives |
| `0x33B` | 0 | 0 | Negative survives |

All 16 CFG-only literal load sites in the interval `0xF3015800..0xF3015854` (each value MMIO;
file offset N/A; test18 N/A) belong to `0x63BB2E74` (file `0x5ECE74`; CODE/restored). The
pool words are u32 little-endian; the report columns are MMIO value, load-site VA, pool-slot VA,
and subsequent MMIO read width/output-buffer offset. All code/pool addresses include file offsets
and test18 status. The MMIO values themselves have no firmware offset or test18 persistence.

| MMIO literal value | Load site VA (file; test18) | Pool slot VA (file; test18) | Read and output-buffer offset |
|---|---|---|---|
| `0xF3015800` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CB2` (file `0x5EDCB2`; CODE/restored) | `0x63BB3DCC` (file `0x5EDDCC`; CODE/restored) | `ldrb`, byte `+0` |
| `0xF3015808` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CC2` (file `0x5EDCC2`; CODE/restored) | `0x63BB3DD0` (file `0x5EDDD0`; CODE/restored) | `ldrb`, byte `+1` |
| `0xF3015810` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CC8` (file `0x5EDCC8`; CODE/restored) | `0x63BB3DD4` (file `0x5EDDD4`; CODE/restored) | `ldrb`, byte `+2` |
| `0xF3015814` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CCE` (file `0x5EDCCE`; CODE/restored) | `0x63BB3DD8` (file `0x5EDDD8`; CODE/restored) | `ldrb`, byte `+3` |
| `0xF3015818` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CD4` (file `0x5EDCD4`; CODE/restored) | `0x63BB3DDC` (file `0x5EDDDC`; CODE/restored) | `ldrb`, byte `+4` |
| `0xF301581C` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CDA` (file `0x5EDCDA`; CODE/restored) | `0x63BB3DE0` (file `0x5EDDE0`; CODE/restored) | `ldrb`, byte `+5` |
| `0xF3015820` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CE0` (file `0x5EDCE0`; CODE/restored) | `0x63BB3DE4` (file `0x5EDDE4`; CODE/restored) | `ldrh`, halfword `+6..+7` |
| `0xF3015824` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CE6` (file `0x5EDCE6`; CODE/restored) | `0x63BB3DE8` (file `0x5EDDE8`; CODE/restored) | `ldrb`, byte `+8` |
| `0xF3015828` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CEC` (file `0x5EDCEC`; CODE/restored) | `0x63BB3DEC` (file `0x5EDDEC`; CODE/restored) | `ldrb`, byte `+9` |
| `0xF3015830` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CF2` (file `0x5EDCF2`; CODE/restored) | `0x63BB3DF0` (file `0x5EDDF0`; CODE/restored) | `ldrb`, byte `+0xA` |
| `0xF3015838` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CF8` (file `0x5EDCF8`; CODE/restored) | `0x63BB3DF4` (file `0x5EDDF4`; CODE/restored) | `ldrb`, byte `+0xB` |
| `0xF301583C` (MMIO; file offset N/A; test18 N/A) | `0x63BB3CFE` (file `0x5EDCFE`; CODE/restored) | `0x63BB3DF8` (file `0x5EDDF8`; CODE/restored) | `ldrb`, byte `+0xC` |
| `0xF3015848` (MMIO; file offset N/A; test18 N/A) | `0x63BB3D04` (file `0x5EDD04`; CODE/restored) | `0x63BB3DFC` (file `0x5EDDFC`; CODE/restored) | `ldrh`, halfword `+0xE..+0xF` |
| `0xF301584C` (MMIO; file offset N/A; test18 N/A) | `0x63BB3D0A` (file `0x5EDD0A`; CODE/restored) | `0x63BB3E00` (file `0x5EDE00`; CODE/restored) | `ldrh`, halfword `+0x10..+0x11` |
| `0xF3015850` (MMIO; file offset N/A; test18 N/A) | `0x63BB3D10` (file `0x5EDD10`; CODE/restored) | `0x63BB3E04` (file `0x5EDE04`; CODE/restored) | `ldrh`, halfword `+0x12..+0x13` |
| `0xF3015854` (MMIO; file offset N/A; test18 N/A) | `0x63BB3D16` (file `0x5EDD16`; CODE/restored) | `0x63BB3E08` (file `0x5EDE08`; CODE/restored) | `ldrh`, halfword `+0x14..+0x15` |

Direct disassembly at file `0x5EDCB2..0x5EDD1A` (owner `0x63BB2E74`, file `0x5ECE74`,
CODE/restored) shows each loaded peripheral address feeding `ldrb` or `ldrh`; the sampled value
is then stored through a separate PC-relative output pointer at the listed byte/halfword offset.
Those stores have output-buffer bases, not MMIO bases. The addresses are below the DEV interval
and the observed use is read/serialization. No image evidence links these CFG-only values to YC
or luma processing.

##### Track C — Preserved and reverified

I recomputed the direct `functions.json` callee closure from Movie roots `0x63BB5B08`
(file `0x5EFB08`; CODE/restored) and `0x63BB7098` (file `0x5F1098`; CODE/restored): it remains
828 functions. It does not reach `0x63BCD014` (file `0x607014`; CODE/restored) or the mapped
writer helpers. The measured limits in `0x63BCD014` (file `0x607014`; CODE/restored), including
`0..0x400` and `0x3CF..0x800`, remain as documented in Wave 31; no PP8 route or named Y-clip
meaning is established. Track C is unchanged.

## 2. `movie_bitrate` / HD 50→100M — **MAPPED (STATIC, DATA TABLE)**

### `st=4` XAVCS_MP4 rows

The AVC table begins at **`0x63e34054`** (`.rodata`, file offset `0x7e054`) with `0x64`-byte
records. In the `st=4` dump, the HD nominal-60M entries store a 57.0 Mbps target; the seven
nominal-50M entries store 50.0 Mbps. File offsets below are `VA - 0x635C6000`.

| Mode class | Row | Row VA | File offset | Target (`+0x38`) | Peak/max (`+0x40`) | CPB (`+0x48`) |
|---|---:|---:|---:|---:|---:|---:|
| HD nominal 60M (57.0 target) | 8 | `0x63e34374` | `0x7e374` | `0x000d9700` | `0x00003937` (120M) | `249999` |
| HD nominal 60M (57.0 target) | 9 | `0x63e343d8` | `0x7e3d8` | `0x000d9700` | `0x00003937` (120M) | `249999` |
| HD 50M | 10 | `0x63e3443c` | `0x7e43c` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 11 | `0x63e344a0` | `0x7e4a0` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 12 | `0x63e34504` | `0x7e504` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 13 | `0x63e34568` | `0x7e568` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 14 | `0x63e345cc` | `0x7e5cc` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 22 | `0x63e348ec` | `0x7e8ec` | `0x000bebc1` | `0x00003937` (120M) | `249999` |
| HD 50M | 23 | `0x63e34950` | `0x7e950` | `0x000bebc1` | `0x00003937` (120M) | `249999` |

The target scale is at `+0x3c` (6 for these rows); peak scale is at `+0x44` (4). The target
conversion is `raw / 15625`, and peak conversion is `raw * 8192 / 1e6`. For comparison, the three
`st=4` 4K nominal-100M rows are `row[0] 0x63e34054 (0x7e054)`, `row[1] 0x63e340b8 (0x7e0b8)`,
and `row[4] 0x63e341e4 (0x7e1e4)`: each has target `0x00172068` (97.0M), peak `0x00002fae`
(100M), and CPB `203124`. HD rows 6–7 are a separate high-frame-rate 97/100M class; they are not
the 50/60M rows above.

### Encoder path and caps

- **`0x639f1e78`** selects the `config_start_param_avc` row using stream type, dimensions, and
  timing/quality keys, then stores its pointer at `param_1+0x7e0` for the AVC start path.
- **`0x639f12bc`** copies the selected row's target, peak/max, and CPB fields into the Imola start
  packet (`param_2+0xac`, `+0xb0`, `+0xb4`), preserving each value with its adjacent scale byte.
  `0x639e09b0` is the `ImolaEncStart` handler; its `TargetBitRate` diagnostic is not a separate
  fixed HD ceiling.
- **`create_ch` (`0x63e389d8`, 168 × `0x28` bytes)** is selected separately by `0x639f45c4` and
  consumed by `0x639f44ec` for channel geometry/settings. Its row layout has no target, peak, or
  CPB fields; it is not the bitrate table or a second static bitrate cap.
- **QoS:** `0x639f3344` and its runtime update path `0x63d5c6d8` encode target rate and clamp it
  to an explicit maximum held in QoS state (`+0xa4`, or encoder state `+0xe944`) when that maximum
  is lower. This is a dynamic bound, not a hard-coded 50/60M limit. This pass did not trace the
  runtime QoS maximum's initializer back to the AVC row, so whether a live QoS state can impose a
  lower-than-100M limit remains open.

### Menu/API path and persistence verdict

`SET_MOVIE_FORMAT` (`0x63be4c70`) validates and stores size, frame-rate, aspect, proxy, and raw
format fields at `0x645ff774+0x20..+0x44`; `CheckSetMovieFormat` (`0x63be6120`) compares the
size/frame-rate/aspect/sizeh fields. Neither request contains a bitrate value. The `+0x110`
`hsrec_time` field has two writers (`0x63be403c`, `0x63bea53c`) and one reader in its checker
(`0x63be61c0`); it is unrelated to this format command. No fixed 50/60M menu/API clamp was found.

**Persistence:** the row table at `0x63e34054` is `.rodata`, so a row-value change is in the
RAM-kit persistent data region. The inspected mapper, start-packet builder, and menu path do not
require a `.text` edit to select or pass the table's bitrate fields; `.text` patches would revert
on camera per `test18`. The existing 120M peak is above a 100M target, so the static row surface is
the target field (`+0x38`) with its scale (`+0x3c`) left intact. This is a **DATA-only table
verdict**, conditional on the separate runtime QoS maximum allowing 100M. No firmware or mod
artifact was built.

## 3. `movie_nr` / Movie Noise Reduction — **MAPPED (BSS-BACKED; NO VERIFIED DATA-ONLY TUNE)**

Static, read-only mapping of A7 III FW 4.04 `av-cam.bin` using the Wave 26 presearch, Ghidra 12.2
decompilation, `picxref.py base 0x645ff774`, PIC/GOT resolution, and direct inspection of the mapped
pointer vectors. File offsets below are `VA - 0x635C6000`. The section map used here is `.text`
`0x635C6000..0x63DCE15C`, `.rodata` through `0x64046115`, `.bss` `0x64046115..0x64696C80`
(zero-filled in the file), and persistent `.data` `0x64696C80..0x6475E578`.

### `SET_NR_LEVEL` request state and access audit

The request field is in the object rooted at **`0x645FF774`** (file offset **`0x1039774`**). The
`nr_level` word is **`+0x87c` = `0x645FFFF0`** (file offset **`0x1039FF0`**). `picxref.py base`
reported 674 base-formation instances / 2,032 accesses overall; at `+0x87c` it found exactly two
reads and two writes:

| Role | Function / access site | VA / file offset | Behavior |
|---|---|---|---|
| `SET_NR_LEVEL` handler (`0x4019`) | `0x63BE4530` / write `0x63BE453C` | `0x63BE4530` / `0x61E530`; site `0x63BE453C` / `0x61E53C` | Copies the command's byte at `param+8` into the 32-bit state word, then notifies/logs. |
| Handler readback | `0x63BE4552` | `0x63BE4552` / `0x61E552` | Reads the same word for the handler's notification/log path. |
| `CheckSetNRLevel` (`0x4019` checker) | `0x63BE6870` / read `0x63BE687E` | `0x63BE6870` / `0x620870`; site `0x63BE687E` / `0x62087E` | Compares current state with the requested byte. |
| Bulk command-state initializer | `0x63BEA53C` / write `0x63BEACF0` | `0x63BEA53C` / `0x62453C`; site `0x63BEACF0` / `0x624CF0` | Populates the same field as part of the large command-state copy. |

No other `+0x87c` access was reported. In particular, neither `CAMNRMOV::job_YC_CalcParam` nor the
movie NR parameter consumers below read this command-state field. The separate `kknr_level` request
at `+0x888` is handled by `SET_KKNR_LEVEL` / `CheckSetKKNRLevel`; it is not the movie GNR/CNR
parameter path.

### Still and movie calculation paths

| Path / role | VA / file offset | Consumer summary |
|---|---|---|
| Still `CAMNRSTL::job_YC_CalcParam` | `0x639A11E4` / `0x3DB1E4` | Builds still-capture YC parameters and calls the shared NR helpers. |
| Still `NR::CalcNrBase` | `0x6399F8E8` / `0x3D98E8` | Selects still/base NR fields using mode and sensitivity state. |
| Still `NR::CalcNrLfnr` | `0x639A10AC` / `0x3DB0AC` | Selects still low-frequency NR fields from the same runtime working data. |
| Movie `NR::CalcOnOff` / `NR::CalcRb` / `NR::CalcSk` | `0x639A5A3C` / `0x3DFA3C`; `0x639A5BBC` / `0x3DFBBC`; `0x639A5FC4` / `0x3DFFC4` | Calculate movie NR enable/base blocks and their ISO-dependent fields. |
| Movie `NR::CalcGnrCapParamBase` / `NR::CalcGnr` | `0x639A622C` / `0x3E022C`; `0x639A6428` / `0x3E0428` | Select GNR parameter vectors by the API index at context `+0x60`; the context carries the sensitivity key used by the interpolation helpers. |
| Movie `NR::CalcCnrCapParamBase` / `NR::CalcCnr` | `0x639A6F78` / `0x3E0F78`; `0x639A7204` / `0x3E1204` | Select CNR parameter vectors by the API index at context `+0x68`; table sampling uses the sensitivity key at `+0x70`. |
| Movie `CAMNRMOV::job_YC_CalcParam` | `0x639A7B08` / `0x3E1B08` | Builds the movie context, chooses API/sensitivity indices, and assembles the GNR/CNR and related blocks. |
| Movie `CAMNRMOV::job_YC_SetParam` | `0x639A7CF4` / `0x3E1CF4` | Consumes the calculated block and copies its fields to the YC parameter output. |

The path uses `0x639A55C4` and `0x639A579C` to derive context indices from capture mode/size and
related state. `0x63D46AD0` locates the adjacent sensitivity keys, and `0x6396CA80` / `0x6396C9E0`
interpolate 16-bit / 8-bit values between them. This is the ISO/sensitivity-to-parameter path; it is
separate from the command-state `nr_level` field. Firmware strings name the blocks `Gnr` and `Cnr`;
this pass did not find literal `YNR` or `3DNR` labels, so those names are not asserted as aliases.

### GNR and CNR PIC/GOT pointer vectors

The PIC base is **GOT `0x647538B4`** (file offset `0x11D2CB4`). Each slot below is in `.data` and
contains the listed pointer-vector address. Vectors are also in `.data`; consumers load a 32-bit
entry at `vector + api_idx*4`. The initial entries inspected at these vector heads point into the
zero-filled `.bss` working region, not to in-file strength values. This index-to-pointer layout is
the table shape visible statically; the runtime records and their initialization contents are not
present in the file image.

**GNR (`NR::CalcGnr`, `0x639A6428`):**

| GOT slot VA / file offset | Pointer-vector VA / file offset |
|---|---|
| `0x647552E8` / `0x118F2E8` | `0x6470F974` / `0x1149974` |
| `0x64755928` / `0x118F928` | `0x6470FF88` / `0x1149F88` |
| `0x64757034` / `0x1191034` | `0x647101D4` / `0x114A1D4` |
| `0x647576C0` / `0x11916C0` | `0x64710308` / `0x114A308` |
| `0x64757DAC` / `0x1191DAC` | `0x6470FC94` / `0x1149C94` |
| `0x647584D0` / `0x11924D0` | `0x64710364` / `0x114A364` |
| `0x6475913C` / `0x119313C` | `0x6470FA68` / `0x1149A68` |
| `0x64759AB0` / `0x1193AB0` | `0x6470FABC` / `0x1149ABC` |
| `0x64759C04` / `0x1193C04` | `0x6470FD20` / `0x1149D20` |
| `0x64759DF0` / `0x1193DF0` | `0x6470FDC8` / `0x1149DC8` |
| `0x6475A008` / `0x1194008` | `0x6470FD74` / `0x1149D74` |
| `0x6475A760` / `0x1194760` | `0x64710008` / `0x114A008` |
| `0x6475B214` / `0x1195214` | `0x6471005C` / `0x114A05C` |
| `0x6475BA00` / `0x1195A00` | `0x6470FE68` / `0x1149E68` |
| `0x6475BC74` / `0x1195C74` | `0x6470FEFC` / `0x1149EFC` |
| `0x6475C784` / `0x1196784` | `0x64710228` / `0x114A228` |
| `0x6475CC08` / `0x1196C08` | `0x6470FFC8` / `0x1149FC8` |
| `0x6475CC7C` / `0x1196C7C` | `0x6470FB98` / `0x1149B98` |
| `0x6475D980` / `0x1197980` | `0x6470F934` / `0x1149934` |
| `0x6475D9A0` / `0x11979A0` | `0x6470FC40` / `0x1149C40` |
| `0x6475DA5C` / `0x1197A5C` | `0x6470FB3C` / `0x1149B3C` |
| `0x6475DB1C` / `0x1197B1C` | `0x64710180` / `0x114A180` |
| `0x6475DD34` / `0x1197D34` | `0x6470FEA8` / `0x1149EA8` |
| `0x6475DD58` / `0x1197D58` | `0x6470FBEC` / `0x1149BEC` |
| `0x6475E068` / `0x1198068` | `0x64710268` / `0x114A268` |
| `0x6475E2D8` / `0x11982D8` | `0x6470FA14` / `0x1149A14` |
| `0x6475E528` / `0x1198528` | `0x6470FAFC` / `0x1149AFC` |

**CNR (`NR::CalcCnr`, `0x639A7204`):**

| GOT slot VA / file offset | Pointer-vector VA / file offset |
|---|---|
| `0x647562E4` / `0x11902E4` | `0x647100FC` / `0x114A0FC` |
| `0x64756F44` / `0x1190F44` | `0x64710420` / `0x114A420` |
| `0x647570D8` / `0x11910D8` | `0x647100B0` / `0x114A0B0` |
| `0x64758498` / `0x1192498` | `0x64710348` / `0x114A348` |
| `0x64758700` / `0x1192700` | `0x64710118` / `0x114A118` |
| `0x647587B8` / `0x11927B8` | `0x647103D4` / `0x114A3D4` |
| `0x64758C6C` / `0x1192C6C` | `0x647102BC` / `0x114A2BC` |
| `0x64758E6C` / `0x1192E6C` | `0x64710164` / `0x114A164` |
| `0x64759D28` / `0x1193D28` | `0x6470FE1C` / `0x1149E1C` |
| `0x6475B624` / `0x1195624` | `0x6470FCD4` / `0x1149CD4` |
| `0x6475B9C4` / `0x11959C4` | `0x6470FF3C` / `0x1149F3C` |
| `0x6475C2E0` / `0x11962E0` | `0x6470F9C8` / `0x11499C8` |
| `0x6475CD3C` / `0x1196D3C` | `0x6470FB7C` / `0x1149B7C` |

`NR::CalcCnrCapParamBase` (`0x639A6F78`, file offset `0x3E0F78`) additionally loads GOT slot
`0x64758AF8` (file offset `0x1192AF8`), which points to vector `0x647103B8` (file offset
`0x114A3B8`). The movie path also uses BSS roots `0x6433F8E0` (file offset `0xD798E0`),
`0x64341BF8` (`0xD7BBF8`), and `0x64618626` (`0x1052626`) through GOT slots `0x6475A59C`
(`0x119459C`), `0x647581CC` (`0x11921CC`), and `0x6475BF34` (`0x1195F34`). The still `CalcNrBase`
and `CalcNrLfnr` functions also use the first two BSS roots, so still/movie selection reaches
different parameter blocks in the same runtime working-data region rather than two file-resident
NR-strength arrays.

### Persistence verdict

- **No verified DATA-only strength edit was found.** The persistent `.data` objects above are GOT
  slots and API-index pointer vectors; their inspected entries point into `.bss` working records
  whose contents are zero in the file and are filled at runtime. The vector maps themselves are
  persistent, but no alternate low/off record or safe pointer remap has been identified.
- **The explicit movie-off behavior is in `.text`.** In `CAMNRMOV::job_YC_CalcParam`, the comparison
  at `0x639A7C20` / file offset `0x3E1C20` branches at `0x639A7C22` / `0x3E1C22`; when the runtime
  `CamNrOnOff` input is `1`, the code zeroes the calculated output fields. Forcing this branch or
  changing a code clamp would be a `.text` patch and reverts under the RAM kit (`test18`).
- **Verdict:** the mapped movie parameter values are BSS-backed, and the only confirmed force-off
  path is code. A persistent DATA-only movie NR reduction is **not yet established**; it would need
  a validated persistent source/alternate data record or pointer target. No firmware or mod artifact
  was built.

## 4. `rcraw` / RAW compression and bit-depth — **MAPPED (STATIC; NO DATA-ONLY MODE ENABLE)**

Static, read-only mapping of A7 III FW 4.04 `av-cam.bin` using the Wave 26d presearch,
Ghidra 12.2 decompilation of the listed owners and their narrow callees, `picxref.py base
0x645ff774`, and direct reads of the referenced `.rodata` / MMIO-base tables. File offsets below
are `VA - 0x635C6000`. No firmware or mod artifact was changed or built.

### `SET_STILL_FORMAT` stores an opaque RAW-format byte

`SET_STILL_FORMAT` (`0x63BE4400`) reads four bytes from its request and stores them in the state
object rooted at `0x645FF774`. The field mapping is:

| Request byte | State field | Checker label |
|---|---:|---|
| `param+8` | `+0x5c` | `stl_size_type` |
| `param+9` | `+0x68` | `stl_aspect` |
| `param+10` | `+0x6c` | `stl_jpg_quality` |
| `param+11` | `+0x74` | `stl_raw_format` |

`CheckSetStillFormat` (`0x63BE7038`) compares those bytes with the current state. `picxref.py base
0x645ff774` found 674 base-formation instances and 2,032 accesses overall; `+0x74` has one read
(the checker) and two writes (the setter and bulk state initializer `0x63BEA53C`). No mapped
imager, RCRAW, or encoder consumer reads this field. The raw-format value is therefore an opaque
command-state byte in this image; its numeric values cannot be classified as compressed,
uncompressed, or lossless from this path.

### RCRAW calculation and AIF register selection

- `0x6378CE38` validates the runtime spatial selector at `param+0x42` against `0`, `1`, or `2`
  (other values are logged and coerced to `0`), then calls `0x6378BEE8`. The calculator selects one
  of three packed 32-bit spatial parameter pairs from
  `.rodata` **`0x63E4C39C`** (file offset `0x88639C`): `0x00F00160` (`352×240` as two little-endian
  halfwords), `0x00D00180` (`384×208`), and `0x10000020` (`32×4096`). These are spatial calculation
  values, not named image-compression formats. `0x6378C63C` separately accepts rate arguments `2`
  and `4`; other values take its invalid-rate log path and the code falls back to the shift-by-two
  calculation.
- `0x6378C240` indexes a second `.rodata` table, **`0x63E4C378`** (file offset `0x886378`), using
  `param4*3 + param3`. It contains four groups of three dimension pairs:

  | Table group (`param4`) | Selector 0 | Selector 1 | Selector 2 |
  |---:|---:|---:|---:|
  | 0 | `160×106` | `160×90` | `320×240` |
  | 1 | `320×212` | `320×180` | `640×480` |
  | 2 | `640×424` | `640×360` | `320×240` |
  | 3 | `352×240` | `384×208` | `32×4096` |

  The routine compares these pairs with requested geometry and returns an error when the geometry
  is below the table values. Neither table contains labels for compressed, uncompressed, or
  lossless RAW modes.
- `0x6378CEB0` applies the generated parameters to channel 0 and/or 1 according to the low and
  high bytes of its runtime channel mask. Its callees `0x6379BA08` and `0x6379BA8C` select the AIF
  register banks by channel index. Their `.rodata` base arrays are **`0x63E14D90`** (file offset
  `0x854D90`, entries `0xF3020E40` / `0xF3020F40`) and **`0x63E14D78`** (file offset `0x854D78`,
  entries `0xF3020E00` / `0xF3020F00`). The RCRAW conflict checker `0x6378CB94` validates and
  coordinates AIF resources, including the logged “RCRAW AND SDEV AIF CONFLICT” case.
- The mode selectors consumed by `0x6378C240` are read from BSS slots **`0x641FD3D0`** and
  **`0x641FD3D4`** (file offsets `0xC373D0` and `0xC373D4`); generated parameter blocks are also
  written to BSS. These fields are runtime state, not initialized `.rodata`/`.data` format tables.

### Encoder and raw bit-number path

The two owners of the string `encType must be ENC4 when RAW is precompressed in the imager.` are
**`0x6377A428`** and **`0x6377D1F8`**. Both enforce the `ENC4` requirement in code while constructing
codec input state for imager-precompressed RAW. Their path selects the codec/input surface and
passes codec parameters through encoder setup routines; it does not select a named mode through
`stl_raw_format` or either RCRAW geometry table.

`SetRawBitNum` (`0x636DE750`, `.text`) maps its input selector `0 -> 4`, `1 -> 8`, and `2 -> 16`;
other values log an error and return `0x10`. The callers use this helper while building raw-image
parameter records. Those values establish the helper's bit-count field mapping, but do not prove
sensor precision or a 14-bit continuous-RAW mode. `SetParamInRaw` (`0x636F40BC`) copies raw
parameter fields into the downstream record; it does not translate the `stl_raw_format` byte.

No `lossless` selector or explicit compressed/uncompressed RAW-mode label was found in these
mapped paths. That is a limit of the static mapping: it does not prove such a numeric mode is absent
elsewhere or that the runtime imager never selects it.

### Persistence and A7 III portability verdict

- **Persistent data surface:** the RCRAW spatial and geometry tables at `0x63E4C39C` and
  `0x63E4C378`, and the AIF MMIO-base arrays at `0x63E14D78` / `0x63E14D90`, are in `.rodata` and
  fall within the RAM kit's persistent data range. A value change there could persist, but the
  mapped entries control geometry / channel-base selection; they do not expose a mode-enable row.
- **Code / runtime gate:** the `0/1/2` spatial-selector validation, rate handling, `SetRawBitNum`
  mapping, RCRAW parameter construction, and `ENC4` requirement are `.text`. The table selectors
  and generated working blocks are in `.bss` and are populated at runtime. A `.text` patch reverts
  on camera under `test18`; no persistent `.data` redirect to an alternate compression or depth
  profile was found.
- **Verdict:** **DATA edits can persistently tune existing RCRAW spatial/geometry parameters, but
  this pass found no DATA-only enable for compressed/uncompressed/lossless RAW or 14-bit continuous
  RAW.** The mapped path depends on runtime AIF selection and imager/codec hardware behavior as well
  as code. The RCRAW implementation exists in A7 III `av-cam.bin`, but the experimental A6400
  enable word and AIF/DMA setup do not establish portability to the A7 III sensor path. Feasibility
  of a persistent DATA-only `rcraw` feature port is **not established**; the safe static conclusion
  is that it is not a table-only port.

No firmware patches, `.so`/`.bin` builds, or camera writes were made.
