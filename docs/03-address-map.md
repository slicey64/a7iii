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

## Movie-format command path (Wave 33)
| What | VA |
|---|---|
| `SET_MOVIE_FORMAT` handler (av command `0x4000`) | `0x63be4c70` |
| `CheckSetMovieFormat` (companion checker) | `0x63be6120` |
| Format state struct (`+0x20` size, `+0x24` fr, `+0x2c` asp, `+0x30` sizeh, `+0x34` proxy, `+0x38` proxyfr, `+0x3c` raw) | `0x645ff774` |
| Forced-format override (`size=4, fr=2, asp=0, sizeh=6`) | `0x63be4e02`…`0x63be4e2c` |
| Deferred-completion record `{flag, u16, u32, fnptr}` | `0x645ff614` |
| Completion-queue poster / drainer | `0x63be4c10` / `0x63be5770` |
| Completion predicate (`SET_MOVIE_FORMAT_COMP`) | `0x63be40d8` |
| Legality: size × fr (7×6 bytes) / validator | `0x63f939a0` / `0x63bdf914` |
| Legality: size × sizeh (7×8 words) / validator | `0x63e48f94` / `0x63bdf944` |
| Legality: proxysize × raw (7×6 bytes) | `0x63f93268` |
| Legality: fr × raw (6×6 bytes) | `0x63f93244` |
| `av_command_table` (322 × 16 bytes, Wave 6) | `0x64739ca0` |

## Property-notification subsystem (Wave 33) — report path, not a control path
| What | VA |
|---|---|
| Notification pump (walks both tables) | `0x63bdf3ac` |
| Init-dump table (70 rows × 8, bound `0x230`) | `0x647395c8` |
| Dirty-pump table (149 rows × 8, bound `0x4a8`) | `0x647397f8` |
| Per-ID dirty byte array (`+ id`) | `0x646924aa` |
| Mark / read / clear dirty | `0x63bdf320` / `0x63bdf398` / `0x63bdf384` |
| Per-property value caches (142 packed blobs) | `0x64694408`…`0x64694bf6` |
| `0x2044` handler / its 9-byte cache | `0x63bda810` / `0x646944e7` |
| Pump context getter / context | `0x6394d760` / `0x64356128` |
| Packet emitter | `0x63d3e670` |
| Generic publish primitive (223 callers) | `0x6396a2dc` |

## Movie-format apply path (Wave 34)
| What | VA |
|---|---|
| SyncTask vertical-drive pre-handler (`VD_Pre S`, `SyncTask.cpp`) | `0x639526ac` |
| Sibling high-speed sync handler (`HS0_Mai S` …) | `0x63951780` |
| Snapshot + completion transfer (drainer; one caller) | `0x63be5770` |
| AV state record: live / VD snapshot / VD committed | `0x645ff774` / `0x640e0998` / `0x640e50b8` |
| Composite state copier (`0x9dc` + `0x50` + `0xce8` + blocks) | `0x63d43916` |
| CaptureManager object (GOT+`0x3d84`) / its copy at `+0x40` | `0x6432f3cc` / `0x6432f40c` |
| CaptureManager copy site (`CaptureManager_FunctionIF.cpp`) | `0x638efdc0` |
| CaptureManager accessor family | `0x638efc7c`…`0x638f0114` |
| Query-record consumers (`size`/`fr`, not `asp`) | `0x63d4300c`, `0x6394cc48` |
| Mode-predicate selector object (`byte[…]>>4`) | `0x640e1a4c` |
| Descriptor builder + slot-0 sub-builder | `0x63d432a6` / `0x63d43122` |
| State descriptors: VD / HS | `0x64356310` / `0x6435606c` |
| Per-frame appliers (`f(descriptor, out, index)`) | `0x63bd4b4c`, `0x637cabfc`, `0x63bd7da8`, `0x63ae8c58`, `0x639ce21c`, `0x63c02350`, `0x6392f644`, `0x63becef8` |
| Descriptor cache of applier `0x637cabfc` | `0x6420e0ec` |
| In-flight completion record / `_COMP` predicates | `0x64600154` / `0x63be40d8`, `0x63be4074` |

## Descriptor channel (Wave 35)
| What | VA |
|---|---|
| Descriptor sub-builders (slot map; 46 slots, 30 resolvable) | `0x63d43122`, `0x63d43220`, `0x63d43238`, `0x63d43250`, `0x63d4326a`, `0x63d4327a`, `0x63d43292` |
| `desc+0x00` = the movie-format record | `state_base + 0` |
| Per-applier descriptor caches (`0xbc` = 47 slots each) | `0x645f38a8`, `0x6420e0ec`, `0x645ff048`, `0x643b1658`, `0x64360508`, `0x64607ab0`, `0x6460188c`, `0x64346dcc` |
| Accepted-format shadow group (other AV commands; unmapped) | `0x645ff774+0x144`…`+0x164` |
| Its writers / readers | `0x63be4138`, `0x63be4178`, `0x63be45dc`, `0x63be467c`, `0x63be46e0` / `0x63be86dc`, `0x63be8710`, `0x63be8744`, `0x63be88b0`, `0x63be8d9c` |

## SGC reporting layer (Wave 37) — diagnostics, not control
| What | VA |
|---|---|
| Frame-started flag getter / setter (`obj + 0xa1410`, bit 0) | `0x637a8928` / `0x637a8938` |
| Stage reset (clears the flags) | `0x63ce6f16` |
| `imgSGC` reporter (log-only branch; sets the flag on both arms) | `0x637a8948` |
| `ZpdPreSGC` getter / reporter (`obj + 0x99110`) | `0x637abd68` / `0x637abd88` |
| `zpd_pre_sgc_check` (locked bool wrapper) | `0x63ce98b4` |
| The ten stage reporters | `0x637a7b14`, `0x637a8234`, `0x637a852c`, `0x637a8948`, `0x637a9634`, `0x637aa028`, `0x637ab048`, `0x637ab99c`, `0x637abbcc`, `0x637abd88` |
| `SetZpdPreOutParams` tail (misfire arm at `0x637a36dc`) | `0x637a3688` |
| Counter dumper `HVcnt`/`Fcnt` | `0x637a2b50` |
| Status dumper `Satus`/`Start` | `0x637a2d5c` |
| 29-entry `{mask, listener}` publish loop (not a busy check) | `0x637a1de4`, loop at `0x637a1e1c` |
| `DrvSGC` bit-field setters (`+0xa1108`, `+0xa112c`, `+0xa1130`) | `0x637ab648`, `0x637ab6e4`, `0x637ab6f0` |
