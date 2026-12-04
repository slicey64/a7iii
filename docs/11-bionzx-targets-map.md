# BIONZ X Mod Targets Map (`ILCE-7M3` / A7 III FW 4.04)

Static, read-only mapping of candidate `bionz-x-research` mod targets on Sony A7 III (`ILCE-7M3`) FW 4.04 `av-cam.bin` (`18,449,784` bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, flat load `VA = file_offset + 0x635C6000`).

> **RAM-kit persistence constraint:** On A7 III (`test18`), executable `.text` (`0x635C6000..0x63DCE15C`) code-byte patches do **not** persist under the RAM patch kit, whereas `.rodata` (`0x63DCE15C..0x64046115`) and `.data` (`0x64696C80..0x6475E578`) table/pointer patches **do** persist. Each target below therefore records an explicit **DATA-vs-CODE persistence verdict** before any mod authoring.

---

## 1. `slog3_ext` / `Arrivederci` (S-Log3 Highlight Clip at Code `803`) — **MAPPED (DATA-ONLY)**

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

#### Persistence & Mod Layout Verdict
- **Verdict: PERSISTENT DATA-ONLY PATCH (no `.text` modification needed).** **[verified, decomp]**
- **Patch surface:** Either:
  1. Modify `[65..95]` (`0x63e7d98e..0x63e7d9cb`, `.rodata` file offset `0x8b798e..0x8b79cb`) — or just the flat plateau `[87..95]` (`0x63e7d9ba..0x63e7d9cb`, 18 bytes) — in Q6 units (`desired_10bit * 64 <= 0xffc0`), **or**
  2. Redirect the 4-byte `.data` pointer at **`0x6472949c`** (`file offset 0x116349c`) to a custom `0xda`-byte EC gamma record in unused `.data`/RAM-kit space.
- **Safety caveat:** Keep the patched `[0..95]` Y values monotonic and `<= 0xffc0` (`1023 * 64`) or `0xffff` (`bgamma` table upper index `0xffff >> 6 = 1023`, reading `bgamma[1023..1024]`).

---

## 2. Remaining Wave 26 Targets — **PENDING**

- `HD 50->100M` (`movie_bitrate` / `config_start_param_avc` at `0x63e34054`): pending static audit of `0x63e34054` HD XAVC S rows vs `100M` bitrate fields (`docs/09-bitrate-table-map.md`).
- `movie_nr` (movie noise reduction): pending string/PIC/GOT trace (`NR`, `CNR`, `YNR`, `CheckSetNRLevel`).
- `rcraw` (RAW bit-depth / compression): pending string/PIC/GOT trace (`RAW_COMP`, `SET_STILL_FORMAT`).
