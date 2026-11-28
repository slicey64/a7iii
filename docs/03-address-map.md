# 03 — Address map (4.04)

All VAs for `av-cam.bin` at flat base `0x635C6000`.

## Open gate
| What | VA |
|---|---|
| **VTOTAL generator `FUN_63b74f28`** (writes receiver timing entry at r8) | `0x63b74f28` |
| Mode base constant `0x1296` (4758) literals in the generator | `0x63b7536c`, `0x63b7539c`, `0x63b75414` |
| Receiver VTOTAL runtime tables (3734, invariant; **zero at rest in image**) | `rt_t18 0x641fece8`, `rt_t40 0x641ff674` |
| VTOTAL arithmetic | `3734 = 4758 − 0x400`; `3478 = 4758 − 0x500` |
| og_forced_stop / retry `cmp #0xa` / crash `str r7,[r7]` | `0x63935730` / `0x6393579a` / `0x639357b0` |
| img SGC frame-start / "started" predicate | `0x637a8948` / `0x637a8928` |
| ZpdPre SGC frame-start / predicate | `0x637abd88` / `0x637abd68` |
| `SetZpdPreOutParams` resource-busy check (`tst r1,[this+0x28]`) | `0x637a1e26` |
| Output active height (2160) ROM / runtime | `0x63de8ed8/f80/9028` / `rt_t14 0x64200b90,0x64200c08` |
| Output raster H455×V3300 ROM / runtime | `0x63e21120/68/b0` / `0x642008f4,0xa5c,0xbc4` |
| Capture height 3376 ROM / runtime | `size_rows 0x63e22044` / `rt_t14 +0xcf8,+0xd70` |
| Sensor-window reglist (working 4-byte reposition) | `0x646f0320 +0x10aa/+0x10c2/+0x10da/+0x10f2` |
| log strings (DrvSgc0Start / misfire / imgSGC / ZpdPreSGC) | `0x63efc394 / 0x63efc3ee / 0x63efd3da / 0x63efe240` |

## 10-bit
| What | VA |
|---|---|
| Row selector `FUN_639f1e78` / field-copy `FUN_639f12bc` | `0x639f1e78` / `0x639f12bc` |
| AVC profile table (148 × 100) | `0x63e34054` |
| HEVC profile table (4 × 96) | `0x63e33e74` |
| AVC row fields | Profile `+0x25`, Level `+0x26`, Chroma `+0x27`, BitDepth `+0x28` |
| 4K rows (8-bit, to flip for a test) | rows 0–5 @ `0x63e34054`, rows 37–42 @ `0x63e34ec8` |
| 1080p 10-bit rows (already 122/2/1) | rows 43–65 @ `0x63e35120…` |
| `avsc_open_param` self-dump block | `0x63ebfce4…0x63ec02ee` |
| selectors `targetVideoFormat` / `pictureQuality` | `0x63ebffb8` / `0x63ec0256` |
| codec-class enum names (`220_422_10BIT` etc.) | `0x63ebfb97…` |

## Kit internals
| What | Where |
|---|---|
| Step table (STEPS dict, SHA pins) | `.../K2_open_gate/m3og.py` |
| Patch source / block struct | `.../K2_open_gate/helper/m3og.c`, `m3og_design.h` |
| Per-step helpers | `.../K2_open_gate/helper/libJit_m3og_<step>.so` |
| Block struct | `{name, va, len, *stock, u16 poff[15], u8 npatch[15]}` |
