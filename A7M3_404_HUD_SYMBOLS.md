# A7 III FW 4.04 Native Layer and HUD Telemetry Symbols

**Scope:** Offline inspection of the extracted ELF libraries in `/home/brennan/a7iii/nflasha15_ext/lib/`, using their dynamic symbol tables and targeted ARM Thumb disassembly. No camera commands were run and `/home/brennan/a7iii-deep-analysis/pack` was not modified.

`st_value` below is the ELF symbol value, including the Thumb bit where present. The file offset is the offset of the first instruction with that bit cleared. The listed bytes are from the actual A7 III FW 4.04 files, not from the ZV-E10 reference.

## Executive Summary

1. `libObj.so` exports the core WidgetSystem, layer, image resource, and GRM bitmap APIs needed for a native one-rectangle experiment.
2. The A7 III `GEN_CacheInsImg` constructor confirms embedded `ImageData` at object offset `+0x15c`, `Sprite` at `+0x164`, and initialization bytes through `+0x20e`; these match the ZVE10-Plugin source assumptions.
3. The A7 III `WidgetBase::onAnimate` symbol is present. Its relocation entry is at vtable address-point offset `0x80`, i.e. slot 32, matching the reference fallback slot. `WidgetSystem` frame step is read at `+0x480`.
4. A7 III does not dynamically export the sprite/element dirty or invalidation functions used by ZVE10-Plugin. Its ZV-E10 hardcoded offsets cannot be reused. The ZVE10 `WidgetSystem+0x10` interval field is also not confirmed for A7 III.
5. Exposure mode, recording state, ISO, shutter, aperture, white balance, and focus getters are exported by A7 III `viewUnified2.so`. Remaining-capacity APIs exist in `libmpr.so`; a direct battery-percent getter and current movie-resolution/framerate getter were not resolved.

## 1. Target Library Inventory

Files are the three requested targets under `/home/brennan/a7iii/nflasha15_ext/lib/`.

| File | Size (bytes) | SHA-256 | Finding |
|---|---:|---|---|
| `libObj.so` | 19,825,596 | `1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23` | Native WidgetSystem, layer, image, and GRM APIs below |
| `libMWF.so` | 238,028 | `a232c2221a47b68152765b3accdd61ba98ddbe12ff873d2d8f769a5eff5ecc51` | No requested native canvas or telemetry symbols found in its dynamic table |
| `viewUnified2.so` | 10,854,816 | `f561a1e5fa0d10d55727dd4a10ced97c9613b698a40b489ff9317634485e5129` | Main A7 III model and HUD getter symbols below |

All three are 32-bit little-endian ARM EABI shared objects. The directory contains 152 `.so` files; the scan included the other libraries for telemetry candidates. Addresses below are ELF VMAs, not runtime load addresses.

## 2. Native Layer and Compositor APIs

### Availability by symbol group

| Group | A7 III FW 4.04 result | Zero-flicker test status |
|---|---|---|
| WidgetSystem singleton, layer create/get/activate, widget attachment | Present in `libObj.so` | Resolved |
| Cache image, `CreateImageParam`, ResourceManager image creation | Present in `libObj.so` | API resolved; RGBA4444 numeric enum `7` not independently proven on A7 III |
| GRM bitmap write lock/unlock | Present in `libObj.so` | Resolved |
| Sprite dirty-mark / element invalidation after unlock | No matching exported dynamic symbols found | Unresolved; do not copy ZVE10 hardcoded offsets |
| `WidgetBase::onAnimate`, vtable slot, WidgetSystem cadence | Callback and slot 32 resolved; frame-step field `+0x480` resolved | Interval field at `+0x10` remains unverified |

### Defined `libObj.so` functions

| API | Mangled symbol → demangled name | ELF VMA / file offset | First bytes | ABI and notes |
|---|---|---|---|---|
| Singleton getter | `_ZN2ux6wgtsys12WidgetSystem15sys_getInstanceEv` → `ux::wgtsys::WidgetSystem::sys_getInstance()` | `0x005e5dc1` / `0x005e5dc0` | `03 4b 04 4a 7b 44 80 b5 00 af 9b 58` | No explicit args; returns singleton in `r0` |
| Get layer | `_ZNK2ux6wgtsys12WidgetSystem8getLayerERKNS_4core2IDE` → `ux::wgtsys::WidgetSystem::getLayer(ux::core::ID const&) const` | `0x005e7ae1` / `0x005e7ae0` | `98 b5 00 af ff f7 d4 ff 04 46 38 b1` | `this` in `r0`, ID reference in `r1`; returns pointer in `r0` |
| Create layer | `_ZN2ux6wgtsys12WidgetSystem11createLayerERKNS_4core2IDE` → `ux::wgtsys::WidgetSystem::createLayer(ux::core::ID const&)` | `0x005e5fd9` / `0x005e5fd8` | `b0 b5 3c 20 00 af 0d 46 1b f7 a0 e7 04 46 10 b1` | `this` in `r0`, ID reference in `r1`; returns pointer in `r0` |
| Activate layer | `_ZN2ux6wgtsys5Layer9setActiveEb` → `ux::wgtsys::Layer::setActive(bool)` | `0x005e41bf` / `0x005e41be` | `40 6b 80 b5 00 af 03 68 db 68 98 47` | `this` in `r0`, bool in `r1` |
| Widget constructor | `_ZN2ux6wgtsys6WidgetC1Ev` → `ux::wgtsys::Widget::Widget()` | `0x005e263d` / `0x005e263c` | `2d e9 f0 41 00 af df f8 98 80 04 46` | `this` in `r0` |
| Attach widget to layer | `_ZN2ux6wgtsys6Widget10setLayerIDERKNS_4core2IDE` → `ux::wgtsys::Widget::setLayerID(ux::core::ID const&)` | `0x005e259d` / `0x005e259c` | `2d e9 f0 41 05 46 12 4c 00 af 12 4b 88 46 7c 44` | `this` in `r0`, ID reference in `r1` |
| Set widget position | `_ZN2ux6wgtsys6Widget11setLocalPosERKNS_4core7Vector2E` → `ux::wgtsys::Widget::setLocalPos(ux::core::Vector2 const&)` | `0x005e24ed` / `0x005e24ec` | `80 b5 30 30 00 af bd e8 80 40 1f f7` | `this` in `r0`, vector reference in `r1` |
| Set widget size | `_ZN2ux6wgtsys6Widget7setSizeEff` → `ux::wgtsys::Widget::setSize(float, float)` | `0x005e2ab9` / `0x005e2ab8` | `2d e9 f0 47 00 af 04 46 89 46 90 46` | `this` in `r0`, float args in `r1`/`r2` per AAPCS soft-float argument passing |
| Cache-image constructor | `_ZN15GEN_CacheInsImgC1Ev` → `GEN_CacheInsImg::GEN_CacheInsImg()` | `0x00145f8d` / `0x00145f8c` | `f8 b5 00 af 20 4d 04 46 19 f0 90 ff 1f 4b 7d 44` | `this` in `r0`; disassembly directly shows embedded object offsets below |
| Set cache-image size | `_ZN15GEN_CacheInsImg7setSizeEff` → `GEN_CacheInsImg::setSize(float, float)` | `0x00145add` / `0x00145adc` | `90 b5 2d ed 02 8b 08 ee 90 1a 83 b0` | `this` in `r0`; float args in `r1`/`r2` |
| Image-param constructor | `_ZN5libra16CreateImageParamC1Etti` → `libra::CreateImageParam::CreateImageParam(unsigned short, unsigned short, int)` | `0x0082071b` / `0x0082071a` | `90 b5 04 46 42 80 00 af 43 60 00 23` | `this` `r0`, width `r1`, height `r2`, format `r3`; format stored at object `+4` |
| Create image | `_ZN2ux6resmgr15ResourceManager11createImageERKN5libra16CreateImageParamEPNS2_9ImageDataE` → `ux::resmgr::ResourceManager::createImage(libra::CreateImageParam const&, libra::ImageData*)` | `0x005df609` / `0x005df608` | `03 46 05 48 80 b5 0a 46 00 af 78 44` | `this` `r0`, param reference `r1`, ImageData pointer `r2` |
| Lock bitmap for write | `GRM_bitmapWriteLockBits` | `0x0064f9f9` / `0x0064f9f8` | `80 b5 00 af 1a f0 06 f9 bd e8 80 40` | C API; ZVE source typedef uses bitmap `r0`, plane `r1`, output-bits pointer `r2` |
| Unlock bitmap write | `GRM_bitmapWriteUnlockBits` | `0x0064fa09` / `0x0064fa08` | `80 b5 00 af 1a f0 16 f9 bd e8 80 40` | C API; bitmap in `r0` |
| Optional row-pixel helper | `GRM_bitmapGetRowPixelCount` | `0x0064fb23` / `0x0064fb22` | `80 b5 00 af 1a f0 85 fa bd e8 80 40` | Exported helper also present in A7 `libObj.so` |

### Dirty notification, animation slot, and structure comparison

- The A7 `libObj.so` dynamic table has no matching `Sprite::invalidate` / `ImageSprite::reloadFromResource`, `Element::invalidate`, `Element::markDirty`, or `GraphicsImage::setDirty` export. `LayoutableWidgetBase::handleDirtyEvent()` exists, but it is not enough evidence that it can replace the post-unlock sprite commit path. ZVE10-Plugin’s `hal_canvas.c::zvp_bridge_commit_sprite` uses dirty-mark/invalidate calls after unlock; its hardcoded ZV-E10 offsets (`0x00624dd5`, `0x00624eb5`, `0x0062798b`, `0x008646f1`, `0x006427c9`, relative to its libObj base) must not be applied to this A7 library without new signatures.
- `GEN_CacheInsImg::GEN_CacheInsImg()` in A7 sets up `ImageData` at `this+0x15c`, `Sprite` at `this+0x164`, and clears state at `+0x1f4..+0x20e`. Those are the same offsets declared by ZVE10-Plugin’s `include/zvp_abi.h`; the A7 constructor independently confirms these embedded offsets. Its writes extend through `+0x20e`, so the reference’s `0x400` allocation has room, although the allocation size itself is not a field in the target binary.
- A7 `CreateImageParam` writes width to `+0` and `+8`, height to `+2` and `+0xa`, and the supplied format integer to `+4`. ZVE10-Plugin’s `zvp_abi.h` defines its RGBA4444 enum as `7`; the A7 binary does not label that numeric enum. A7’s own `GEN_CacheInsImg::initializeImageData()` invokes the constructor with `r3=0x300` for its internal cache image, which is a different use and does not establish the RGBA4444 enum. Therefore `fmt=7` remains an A7 assumption pending a specific caller/enum cross-check.
- `WidgetBase::onAnimate()` is exported at `0x005fb683` (file offset `0x005fb682`, bytes `80 b5 00 af 80 bd`; the function is six bytes and simply returns). A7 `.rel.dyn` entries place this function at `0x0121cee8`; in the matching vtable sequence the function address point is `0x0121ce68`, so the entry is `+0x80`, slot 32. The `_ZTV...WidgetBase` object itself is not exported, so this slot is derived from the vtable relocations. It matches the ZVE10 source fallback `ZVP_WIDGETBASE_ONANIMATE_SLOT_DEFAULT=32`.
- A7 `WidgetSystem::sys_getFrameStep() const` is at `0x005e5dff` / file `0x005e5dfe` and starts `d0 f8 80 04 80 b5 01 30 00 af c0 b2`; it reads `[this+0x480]`, adds one, and returns the low byte. `sys_calcInterpRatio(float) const` at `0x005e5e0d` / file `0x005e5e0c` starts `d0 f8 80 34 07 ee 90 1a 80 b5 02 2b` and also reads `+0x480`. ZVE10-Plugin `hal_canvas.c::init_ws_timing_snapshot` reads the same `+0x480` step field and additionally assumes a 64-bit microsecond interval at `WidgetSystem+0x10`; no A7 method or disassembly evidence here verifies that `+0x10` is the same interval.

**Reference anchors:** `ZVE10-Plugin/src/hal/hal_canvas.c::resolve_libobj_symbols`, `init_ws_timing_snapshot`, `zvp_bridge_ensure_canvas`, and `zvp_bridge_commit_sprite`; `ZVE10-Plugin/include/zvp_abi.h` for cache-image offsets, pixel-format constant, and vtable fallback. These are ZV-E10 FW 2.03 assumptions; the A7 symbol/prologue evidence above is from A7 III FW 4.04.

### Focused A7 III disassembly (2026-12-22)

The three entries below were decoded from `/home/brennan/a7iii/nflasha15_ext/lib/libObj.so`, SHA-256 `1117453a969c9dedeb9bf6b006514fd9c2644a79085590a797189df109d64d23`. The file's `.text` VMA equals its file offset; addresses below use that file-offset/code-address convention. The REA Ghidra session maps the image at `0x10000`, so its displayed analysis addresses were normalized by subtracting `0x10000`. `code` is the even address; the Thumb call target is `code+1`. No runtime or camera behavior is inferred from this static listing. REA Evidence: `ev_5a5abd1ce188f4fd8caf3d279c4ad77f72cbe342499c7a975ea91587ef0af4de`, `ev_c7322ade4da2f6b9c30faf3f0aa26d3c7703649e6a3c8e2ee18f4103b09dc5d7`, `ev_b82239b6a143edf66e4cfb6bd10e1a2835aa9d1a6533914da90f68be7a3fa99a`.

`Widget::setLayerID` — code `libObj.so+0x005e259c`, Thumb target `+0x005e259d`, fingerprint `2d e9 f0 41 05 46 12 4c 00 af 12 4b 88 46 7c 44`:

```text
005e259c  push {r4,r5,r6,r7,r8,lr}
005e25a0  mov r5,r0
005e25a2  ldr r4,[0x005e25ec]
005e25a4  add r7,sp,#0
005e25a6  ldr r3,[0x005e25f0]
005e25a8  mov r8,r1
005e25aa  add r4,pc
005e25ac  ldr r3,[r4,r3]
005e25ae  ldr r0,[r3,#0]
005e25b0  blx 0x00106e80
005e25b4  adds r1,r5,#4
005e25b6  mov r6,r0
005e25b8  add.w r0,r0,#0x18
005e25bc  bl 0x008270bc
005e25c0  ldr r0,[r6,#0x34]
005e25c2  bl 0x005e4a1c
005e25c6  mov r1,r0
005e25c8  add.w r0,r5,#0x30
005e25cc  bl 0x005f6808
005e25d0  ldr r3,[0x005e25f4]
005e25d2  mov r0,r8
005e25d4  ldr r3,[r4,r3]
005e25d6  ldr r1,[r3,#0]
005e25d8  blx 0x00100ae0
005e25dc  cbz r0,0x005e25e8
005e25de  ldr r3,[r5,#0]
005e25e0  mov r0,r5
005e25e2  movs r1,#0
005e25e4  ldr r3,[r3,#0x48]
005e25e6  blx r3
005e25e8  pop.w {r4,r5,r6,r7,r8,pc}
```

`GEN_CacheInsImg::GEN_CacheInsImg` — code `libObj.so+0x00145f8c`, Thumb target `+0x00145f8d`, fingerprint `f8 b5 00 af 20 4d 04 46 19 f0 90 ff 1f 4b 7d 44`:

```text
00145f8c  push {r3,r4,r5,r6,r7,lr}
00145f8e  add r7,sp,#0
00145f90  ldr r5,[0x00146014]
00145f92  mov r4,r0
00145f94  bl 0x0015feb8
00145f98  ldr r3,[0x00146018]
00145f9a  add r5,pc
00145f9c  add.w r6,r4,#0x15c
00145fa0  mov r0,r6
00145fa2  ldr r3,[r5,r3]
00145fa4  adds r3,#8
00145fa6  str r3,[r4,#0]
00145fa8  blx 0x00101a74
00145fac  add.w r5,r4,#0x164
00145fb0  mov r0,r5
00145fb2  blx 0x00101618
00145fb6  movs r3,#0
00145fb8  mov r0,r4
00145fba  str.w r3,[r4,#0x1f4]
00145fbe  str.w r3,[r4,#0x1f8]
00145fc2  str.w r3,[r4,#0x1fc]
00145fc6  str.w r3,[r4,#0x200]
00145fca  str.w r3,[r4,#0x204]
00145fce  str.w r3,[r4,#0x208]
00145fd2  strb.w r3,[r4,#0x20c]
00145fd6  strb.w r3,[r4,#0x20d]
00145fda  strb.w r3,[r4,#0x20e]
00145fde  blx 0x00100e8c
00145fe2  mov r0,r4
00145fe4  mov r1,r5
00145fe6  movs r2,#1
00145fe8  blx 0x00105ac0
00145fec  mov r0,r5
00145fee  movs r1,#1
00145ff0  bl 0x005f3cfc
00145ff4  mov r0,r4
00145ff6  pop {r3,r4,r5,r6,r7,pc}
```

`WidgetSystem::createLayer` — code `libObj.so+0x005e5fd8`, Thumb target `+0x005e5fd9`, fingerprint `b0 b5 3c 20 00 af 0d 46 1b f7 a0 e7 04 46 10 b1`:

```text
005e5fd8  push {r4,r5,r7,lr}
005e5fda  movs r0,#0x3c
005e5fdc  add r7,sp,#0
005e5fde  mov r5,r1
005e5fe0  blx 0x00101f24
005e5fe4  mov r4,r0
005e5fe6  cbz r0,0x005e5fee
005e5fe8  ldr r1,[r5,#0]
005e5fea  bl 0x005e4294
005e5fee  mov r0,r4
005e5ff0  pop {r4,r5,r7,pc}
```

## 3. HUD Telemetry Getters

### Direct A7 III getters in `viewUnified2.so`

| HUD value | Mangled symbol → demangled name | ELF VMA / file offset | First 12 bytes | Calling shape |
|---|---|---|---|---|
| Active exposure mode | `_ZN33CmnViewModelWrpCameraExposureMode21getExposureModeActValEv` → `CmnViewModelWrpCameraExposureMode::getExposureModeActVal()` | `0x003af961` / `0x003af960` | `90 b5 87 b0 00 af 00 21 38 1d ad f5` | Member getter, `this` in `r0` |
| Exposure mode wrapper | `_ZN18WrapperSettingUtil15getExposureModeEP15ViewBaseProduct` → `WrapperSettingUtil::getExposureMode(ViewBaseProduct*)` | `0x002ee16d` / `0x002ee16c` | `f0 b5 89 b0 00 af 04 46 0d 46 f2 f0` | Wrapper method; product pointer is explicit |
| Movie recording state | `_ZN18WrapperSettingUtil16isMovieRecordingEP15ViewBaseProduct` → `WrapperSettingUtil::isMovieRecording(ViewBaseProduct*)` | `0x002eddb3` / `0x002eddb2` | `80 b5 16 22 00 af 03 23 bd e8 80 40` | Wrapper method; product pointer is explicit; bool/status result in `r0` |
| ISO | `_ZN10WrapperIso9getIsoNewEP15ViewBaseProductPNS_11WRAPPER_ISOES3_S3_S2_` → `WrapperIso::getIsoNew(ViewBaseProduct*, WRAPPER_ISO*, WRAPPER_ISO*, WRAPPER_ISO*, WRAPPER_ISO)` | `0x00396e59` / `0x00396e58` | `2d e9 f0 43 89 b0 02 af 07 f1 18 06` | Member method; product pointer plus output enum pointers/argument |
| Shutter value helper | `_ZN12CmnFnWrapper20GetShutterspeedValueEP15ViewBaseProduct` → `CmnFnWrapper::GetShutterspeedValue(ViewBaseProduct*)` | `0x002d32b1` / `0x002d32b0` | `2d e9 f0 47 2d ed 02 8b 8c b0 05 46` | Product pointer in its explicit signature; verify caller before assuming an implicit `this` |
| Shutter model | `_ZN28CmnViewModelWrpCameraShutter15getShutterSpeedEv` → `CmnViewModelWrpCameraShutter::getShutterSpeed()` | `0x002e603d` / `0x002e603c` | `90 b5 87 b0 00 af 00 21 38 1d 77 f6` | Member getter, `this` in `r0` |
| Aperture helper | `_ZN12CmnFnWrapper16GetApertureValueEP15ViewBaseProduct` → `CmnFnWrapper::GetApertureValue(ViewBaseProduct*)` | `0x002d3ac9` / `0x002d3ac8` | `2d e9 f0 43 87 b0 80 46 02 af 08 46` | Product pointer in its explicit signature; verify caller before assuming an implicit `this` |
| White balance | `_ZN19WrapperWhiteBalance15getWhiteBalanceEP15ViewBaseProductPNS_21WRAPPER_WHITE_BALANCEEPiS4_S4_S2_` → `WrapperWhiteBalance::getWhiteBalance(ViewBaseProduct*, WRAPPER_WHITE_BALANCE*, int*, int*, int*, WRAPPER_WHITE_BALANCE)` | `0x00406149` / `0x00406148` | `2d e9 f0 4f 0e 46 ad f5 25 7d df f8` | Member method with product and output pointers; not a simple zero-argument getter |
| Focus mode | `_ZN26CmnViewModelWrpCameraFocus12getFocusModeEv` → `CmnViewModelWrpCameraFocus::getFocusMode()` | `0x003e09a5` / `0x003e09a4` | `90 b5 87 b0 00 af 00 21 38 1d 7c f5` | Member getter, `this` in `r0` |

These symbol names are defined in A7 III `viewUnified2.so`; the same image has many importing HUD/view classes. The symbols establish callable entrypoints and signatures, not the lifetime/validity of a `ViewBaseProduct` or the enum encoding returned by each model.

### Bonus candidates and gaps

| Data | A7 III evidence | Assessment |
|---|---|---|
| Remaining still photos | `libmpr.so`: `_ZN5MprIf14GetStillRemainEm` → `MprIf::GetStillRemain(unsigned long)`, VMA `0x00864319`, file `0x00864318`, bytes `b0 b5 05 46 00 af 08 46 0c 46 06 f0` | Named API exists; argument meaning, units, and safe model context need validation |
| Remaining movie capacity/time | `libmpr.so`: `_ZN5MprIf14GetMovieRemainEmN3MPR11ContentTypeE` → `MprIf::GetMovieRemain(unsigned long, MPR::ContentType)`, VMA `0x008668f5`, file `0x008668f4`, bytes `2d e9 f0 41 0d 46 14 46 11 46 00 af`; parameterized overloads also exist | Named API exists, but this is an MPR capacity/remaining API, not yet proven to return the HUD’s current recording timer directly |
| Battery level | `libmprctrl.so` exports `UpmWrapper::GetAcBatteryCheckInfo(...)` at `0x000252e1` and `CallBackPointForBatteryLevel(...)` at `0x000248d5`; `viewUnified2.so` has battery widget update functions | No clean A7 percentage getter identified; AC/battery-check API semantics are not a substitute without inspecting its outputs |
| Current movie resolution/framerate | `viewUnified2.so` exports `CmnViewModelWrpCameraEeStatus::setCameraDispResolutionEEFrameRateNoAdapter(int)` and `...WithAdapter(int)`, which are setters. `libmpr.so` has `MprLibCore::GetPictureSize` and `FeaCore::GetFrameRate` conversion/helper APIs. | No direct current-setting getter resolved; helper/conversion functions do not establish current camera values |

## 4. Readiness and Next Static Checks

**All five native-layer groups are not yet ready for a zero-flicker A7 III one-rectangle test.** Groups 1–3 are present. Group 4 needs A7-specific dirty/invalidation symbol or signature resolution. Group 5 has the callback slot and frame-step field, but not the interval assumption. Also validate the A7 RGBA4444 enum before creating the image. The next offline checks should identify the A7 equivalents of the ZVE10 sprite/element dirty paths and inspect callers of `CreateImageParam` for the intended format value; no raw framebuffer polling is needed to establish these API facts.

This report refines the earlier inventory note in `BIONZ_X_CFW_AUDIT.md`: the FW 4.04 libraries are present in the separately specified `nflasha15_ext/lib/` directory.


## 5. Internal Dirty/Invalidation & Format Resolution

**Method:** Targeted Capstone disassembly of `libObj.so` code and relocation-resolved xrefs. `.text` has VMA and file offset both `0x00107a10`, so code VMA equals its file offset. Direct Thumb calls to the PLT stubs were checked by decoding the branch target; this section distinguishes the exported bitmap-unlock API from other nearby GRM wrappers.

### Sprite/ImageData dirty path

`GEN_CacheInsImg::GEN_CacheInsImg()` (`0x00145f8c` code) constructs its embedded `Sprite` at `this+0x164` by calling the `Sprite` constructor. `Sprite::Sprite()` (`0x005faea4`) installs vptr `0x0124bef8` at Sprite offset `+0`; that vtable address point is at file offset `0x01243ef8`. Its slot 23 (`vptr+0x5c`, table entry VA `0x0124bf54`) resolves to Thumb target `0x005f3ea6` (`0x005f3ea7` in the table). This unexported method checks/updates the Sprite rectangle via `0x005e3414`, then routes a changed rectangle to `0x005f6762`, the common element invalidation dispatcher. This is the strongest A7 match for the reference `Sprite::invalidate` path; there is no exported A7 method name for the slot.

The internal image-update chain is visible in `GEN_CacheInsImg::setImage()` (`0x001468f2`): it dispatches the GEN object's `+0x14c` method and enters `0x001467c4`. The valid-image branches at `0x00146846` and `0x00146888` call `0x005f3bac` with the embedded Sprite, then `0x005f3c8c`. The latter reloads the Sprite's resource data and calls `0x00611c32`; that tiny wrapper branches to `0x006132bc`, which performs the direct store `strh r3,[r0,#0x22]` after setting `r3=1`. This exactly matches the reference's observed GraphicsImage dirty halfword at `+0x22`. `0x005f3bac` and the vtable slot-23 method both reach `0x005f6762`; when its second argument is nonzero it first calls `0x005f6578`, and, if the WidgetSystem-side accessor at `0x00105520` is non-null, it tail-calls `0x005e1340` to invalidate/notify the associated element/system state.

| A7 internal candidate | Role supported by disassembly | ELF VMA / file offset | First 12 bytes |
|---|---|---|---|
| Sprite vtable slot 23 → `Sprite::invalidate`-like method | Rectangle change check then `0x005f6762` | `0x005f3ea6` / `0x005f3ea6` | `b0 b5 0a 46 00 af 00 f1 7c 01 04 46` |
| Sprite image setter | Validates resource/flags and routes changes to element invalidation | `0x005f3bac` / `0x005f3bac` | `b1 f1 ff 3f 2d e9 f0 43 85 b0 04 46` |
| Sprite resource refresh | Refreshes the image/resource then requests GraphicsImage dirty state | `0x005f3c8c` / `0x005f3c8c` | `f0 b5 00 f1 48 04 85 b0 06 46 20 46` |
| Element invalidation dispatcher | Optional `0x005f6578` update followed by WidgetSystem-side invalidation | `0x005f6762` / `0x005f6762` | `b0 b5 04 46 00 af 09 b1 ff f7 05 ff` |
| Element update helper | Called by the dispatcher when its second argument is nonzero | `0x005f6578` / `0x005f6578` | `90 b5 85 b0 00 af 04 46 38 46 ff f7` |
| System/element notification | Clears/updates state at the object returned by the manager accessor (`+0x224`) | `0x005e1340` / `0x005e1340` | `80 b5 00 af 1e f7 1c e5 10 b1 00 23` |
| GraphicsImage dirty setter | Sets the halfword `[image+0x22]` to `1` | `0x006132bc` / `0x006132bc` | `80 b5 01 23 00 af 43 84 80 bd c0 69` |
| Wrapper/thunk to dirty setter | Tail branch to `0x006132bc` | `0x00611c32` / `0x00611c32` | `80 b5 00 af bd e8 80 40 01 f0 3f bb` |

The exported `GRM_bitmapWriteUnlockBits` is a different path. Its resolved ARM PLT stub is `0x00104afc`. Direct callers in this ELF are `0x001f9b56`, `0x001f9b5e`, `0x0064d848`, `0x0064e1bc`, and `0x0066709e`. The two `0x64d8xx/0x64e1xx` callers subsequently call the separate internal wrapper at `0x0064fa28` for their object cleanup; the other callsites continue their respective bitmap/date or data-conversion paths. None of these direct unlock callsites is inside `GEN_CacheInsImg` or is the post-`unlock` dirty path used by `zvp_bridge_commit_sprite`.

The A7 export wrappers at `GRM_bitmapWriteLockBits` (`0x0064f9f8`) and `GRM_bitmapWriteUnlockBits` (`0x0064fa08`) preserve the incoming argument registers while dispatching to internal GRM targets. At unlock callers `0x0064d848` and `0x0064e1bc`, a bitmap pointer is loaded into `r0` and the raw `r0` result is tested for zero/nonzero. This establishes only the A7 unlock register shape (`r0` bitmap input, raw 32-bit result in `r0`); it does not establish result signedness, status meanings, or the `GRM_bitmapWriteLockBits` output-pointer argument mapping. Keep the lock/unlock typedefs `UNCONFIRMED_A7III` until those remaining types are resolved from A7 callers.

`pack/src/native_hud_test/verify_a7_grm_api.py` pins the three dynamic symbol values/sizes and exact 16-byte windows for `GRM_bitmapWriteLockBits`, `GRM_bitmapWriteUnlockBits`, and `GRM_bitmapGetRowPixelCount` against the A7 `libObj.so` hash. These fingerprints confirm entry bytes and locations; they do not prove the ZV-derived pointer/return typedefs (`pack/src/native_hud_test/verify_a7_grm_api.py:11-17,20-46`).

`GEN_CacheInsImg::initializeImageData()` passes its cache-image format `0x300` to the parameter constructor at call `0x00145a54`; `clearImage()` also builds a `0x300` parameter at `0x0014659a`. Those values are for the GEN cache-image path, not evidence for RGBA4444. A7 callsite audit for `libra::CreateImageParam::CreateImageParam(unsigned short,unsigned short,int)` (`0x0082071a`, called through PLT `0x0010232c`) found these distinct argument sources:

| Call VA | Caller/context | `r3` format argument immediately before call |
|---|---|---:|
| `0x0012169c` | `GEN_QRCode::GEN_QRCode()` | `7` |
| `0x001217f8` | `GEN_QRCode::setQRCodeImage(char*)` | `7` |
| `0x0012943a` | `GEN_AudioLvMeterBI` image path | `0x302` |
| `0x0013e7c0` | `GEN_BarImage::setProgressSlider(...)` | `0x302` |
| `0x00145a54` | `GEN_CacheInsImg::initializeImageData()` | `0x300` |
| `0x0014659a` | `GEN_CacheInsImg::clearImage(...)` | `0x300` |
| `0x0016021e` | Unnamed caller | copied from `r4` |
| `0x0016131c` | Unnamed caller | incoming `r3` preserved to call |
| `0x0081921a` | Unnamed ImageData/resource path | loaded from `[r4+4]` |

Thus `7` is an A7 FW 4.04 format value used by generated UI images (both QR-code construction paths). The A7 ELF is stripped of the enum's semantic name; the RGBA4444 label is corroborated by `ZVE10-Plugin/include/zvp_abi.h` (`ZVP_PIXEL_FMT_RGBA4444=7`) and its `hal_canvas.c` use, while A7 callsites independently confirm that `7` is valid on this target. The A7 callsites do not alone prove the pixel-channel naming, so a runtime format/one-rectangle check remains the final confirmation.

### Readiness

The A7 post-image dirty and invalidation chain is now mapped to A7-specific code landmarks: the Sprite slot-23 target `0x005f3ea6` and the dirty setter chain `0x00611c32` → `0x006132bc`. This does not establish complete callable C prototypes for the internal Sprite/dispatcher entries, the A7 GRM lock/unlock ABI, or the channel layout represented by format value `7`; `WidgetSystem+0x10` timing also remains unverified. The evidence is sufficient to guide further bounded caller analysis, but not to claim a complete one-rectangle HAL or `.mod` implementation. See `research/handoffs/BLOCKER_phase3.1_2026-12-22.md`.
