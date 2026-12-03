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

## Encoder / YC shard (deep-analysis waves 17–24 — see [11](11-deep-analysis-findings.md))

All **[verified]** unless marked. Mnemonics only; no image bytes.

### Addressing infrastructure
| What | VA |
|---|---|
| **GOT base** (channel 5: `ldr rB,[pc]; ldr rO,[pc]; add rB,pc; ldr rT,[rB,rO]`) | `0x647538b4` |
| Thumb `.text` extent | `0x635C6000`–`0x63DCE15C` |
| `.bss` zero run (6,622,059 bytes) | `0x64046115`–`0x64696c80` |
| ARM32 block | `0x64696c00`–`0x6469bc00` |
| Hand-verified channel-5 control site (slot `GOT+0x6964`) | `0x635e3c74` |

### `fileformat` -> `stream_type`
| What | VA |
|---|---|
| `tbb` mapper table base (`subs r1,#1; cmp r1,#0x30; bhi; tbb [pc,r1]`) | `0x63689430` |
| Mapper reject target | `0x63689508` |
| Mapper entry | `0x63689420` |
| `ff=5 -> st=4` XAVCS_MP4 (active) / `ff=6 -> st=5` XAVC_MXF_L / `ff=15 -> st=14` HEVC_MP4 | — |
| Accepted `fileformat` set | `{1,2,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18}` |

### The `sfmc_enc_timing` object
| What | VA |
|---|---|
| **vtable** (= `*(GOT+0x7628)` + 8) | `0x646a8648` |
| GOT slot holding `0x646a8640` | `0x6475aedc` (`GOT+0x7628`) |
| Constructor (installs the vtable) | `0x63651850` |
| Constructor chain | `0x63651ca0` -> `0x63651b58` -> `0x636519ec` -> `0x63651850` |
| Sub-object offset within the composite | `composite + 0x6b0` |
| Containing class's vtable slot | `GOT+0x556c` = `0x64758e20` |
| vtable slot 0 / 1 (Itanium D1/D0 pair; slot 1 = symbol `sfmc_enc_timing_dtor`) | `0x636515a0` / `0x63c237c4` |
| vtable slot 2 = `sfmc_enc_timing_setup` (**0 direct callers**) | `0x636b12e4` |
| vtable slot 3 (unnamed by design, R12) | `0x636af7d0` |
| Interior label switching on `[sb,#0x14]`, explicit `cmp #5` / `cmp #6` | `0x636b1436` |
| Control vtable with 3 PIC refs (used to discount the MOVW/stored-word zeros) | `0x646e231c` |

### `fileformat` provenance chain (arg2 -> mapper)
| Step | VA |
|---|---|
| `sfmc_enc_timing_setup`; `sb = r1` (arg2), `fileformat = *(sb+0x14)` | `0x636b12e4` |
| `mov r1, sb` | `0x636b175c` |
| `r5 = r1` | `0x63c641da` |
| `bl` with `r1 = r5` | `0x63c641fc` -> `0x63c4724c` |
| copies `[r1+0x14]` -> `[r0+0x67f8]` | `0x63c4724c` |
| `bl` | `0x63c4726a` -> `0x6368b7f4` |
| `r7 = r1`; `r5 = [r1+4]` (`0x68`-byte block, memcpy to `this+0x360`) | `0x6368b7f4` |
| `ldrb r1,[r7,#0x14]` — the `fileformat` argument | `0x6368b8ae` |

### YC bit depth
| What | VA / value |
|---|---|
| `McAvcYcData` record size | `0x3c` bytes |
| Bit-depth byte within it | `+0x36` |
| External `.dynsym` `SetData_YcBitDepth` (body: `strb.w r1,[r0,#0x4a]`) | `0x235f3` |
| Setter block actually linked into `av-cam.bin` (writes `+0x42..+0x48`, **not** `+0x4a`) | — |
| `SyncYCOut.cpp` link-time `.bss` YC pin array (**not** an alias of the codec's `P+0x7c`) | `0x64356e58` |
| Memory-manager accessor returning the codec's runtime buffer base | `0x63ca6390` |
| Two-key dispatcher often misread as an alignment helper (R12) | `0x63c0cddc` |

### AVC profile rows carrying `st=5`
| What | VA |
|---|---|
| AVC ROM Table 1 (29 `st=5` rows; 23 with `BitDepth=1`) | `0x63e34054` |
| 3840x2160 `st=5` rows 37–42 | `0x63e34ec8` |
| 1920x1080/540 and 1280x720 `st=5` rows 43–65 | `0x63e35120`... |

> `st=5` is **not statically excluded and not demonstrated** — see [11 §4](11-deep-analysis-findings.md)
> and [11 §5](11-deep-analysis-findings.md) before drawing a capability conclusion from these rows.
