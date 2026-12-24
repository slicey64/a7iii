# `.mod` Patterns and Architecture

## 1. Static analysis and evidence workflow

The only firmware target in this document is A7 III FW 4.04. Pin `av_cam.bin` to VA base `0x635c6000` and SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Use the cached listing at `cache/av-cam-thumb.asm`, search with `rg`, and disassemble only bounded slices up to `0x2000` bytes around known VAs. Never make a claim from zeros in the file alone when a location may be runtime RAM. (`research/deep_analysis/guidelines.md:19-21,40-45,86-89`.)

Keep evidence provenance explicit: direct A7 binary inspection, exact A7 fingerprint, static inference, and ZV-E10 reference are different categories. The root README uses `[verified]`, `[decomp]`, and `[hypothesis]`; the unified symbol map uses the stricter model/status tags. (`README.md:9-12`; [FW404_SYMBOL_MAP.md](FW404_SYMBOL_MAP.md).)

## 2. Build and relocation pipeline

- Build for Thumb Cortex-A5 / softfp with `-fpie -fvisibility=hidden`, freestanding/no standard library and the repository's target linker layout. The primary `MenuTouchFull` builder also has `-mno-movt`; the private CinemaHUD builder uses the same A5/softfp/PIC/hidden-symbol core. (`pack/src/menu_touch_full/build_menu_touch_full.py:78-85`; `ref_repos/a7iii-mods-private/src/cinema_hud/build_cinema_hud.py:76-90`.)
- Reject `R_ARM_ABS32`, `R_ARM_GOTOFF32`, `R_ARM_GOTPC`, `R_ARM_GOT32`, `R_ARM_PLT32`, `R_ARM_GLOB_DAT`, `R_ARM_JUMP_SLOT`, and `R_ARM_TARGET1`. The primary and private builders check those relocation families (one by name, one by numeric ELF type). (`research/deep_analysis/mods/active/wall_b1_err_trace_mod/build_wall_b1_err_trace.py:74-84`; `ref_repos/a7iii-mods-private/src/cinema_hud/build_cinema_hud.py:25,46-52`.)
- Keep the total `.mod` file length divisible by 4. The pack builder validates SMOD v2 magic/version, hook count, code bounds and FNV; when the header relocation flag bit 2 is set it validates the `RLC1` trailer and checksum. Build and stage through `pack/build_custom_pack.py`; it maintains an allowlist so non-staged modules remain on disk. (`research/deep_analysis/guidelines.md:26-33`; `pack/build_custom_pack.py:32-44,58-97`.)
- `NativeHudTest.mod` is excluded from the everyday ModsUI test pack while Stage 1 remains unresolved; the pack allowlist and manifest do not include it. (`pack/build_custom_pack.py:32-44`; `pack/manifest.json:49-58`.)
- For the static CTX v6 ARM guard, inspect needed symbols such as `__aeabi_read_tp` before stripping, then run `llvm-strip -s`; reject residual `.debug_*`, `.symtab`, and `.strtab` sections and use the stripped binary for both the component and local Unicorn guard test. This keeps DWARF out of `MLV2.TAR` and reduces upload and `/tmp_bt` staging use. (`pack/src/mlv2_v6/build_ctx6.py:132-162`.)
- Before an RTOS hook build is staged, check exact stock hook bytes and firmware SHA, contract values, register/flags preservation, pointer safety, replay of replaced instructions, return VA, pack membership, size and hashes. The guidelines require a per-mod Unicorn selftest before packing. (`research/deep_analysis/guidelines.md:54-66,78-84`.)
- RTOS copied trampolines must have zero relocations and self-contained literals; they must not call back into `.mod` C. Use an aligned 32-bit install/restore store followed by `dmb sy`; never use ARM `cacheflush` for this RTOS path. Drain after restoration with the bounded stable-read method before clearing runtime-proven scratch. (`research/deep_analysis/guidelines.md:78-84`.)
- `RLC1` is a loader relocation trailer, not a universal header requirement: the primary pack validator checks for it only when SMOD v2 flag bit 2 is set. Source: `pack/build_custom_pack.py:77-86`.
- `GpuBlitTest` uses the pinned python-zig toolchain, Cortex-A5 Thumb softfp, `-mfpu=none`, `-fpie`, `-fvisibility=hidden`, and the reference ILCE-7M3 layout. This pinned Clang rejects `-mgeneral-regs-only` for its Thumb target; the build enforces no VFP/NEON with `-mfpu=none` and a Capstone scan. Its builder rejects forbidden relocations and undefined/helper symbols, emits an RLC1 table for six `libObj.so` targets, and keeps `AUTO_ON` and hook patches clear. The offline Unicorn test covers two library bases and callback lifecycle; the static GPU verifier pins the binary hash and disassembles the relevant field accesses. (`pack/src/gpu_blit_test/build_gpu_blit_test.py:89-116,127-134`; `pack/src/gpu_blit_test/test_gpu_blit_unicorn.py:19-47,71-119,374-481`; `pack/src/gpu_blit_test/verify_gpu_abi.py:15-51,82-194`.)

## 3. Zero-flicker GPU `postRender` pattern

The A7 III private Cinema HUD uses Sony `GraphicsEngine::postRender` before `eglSwapBuffers`, then calls the native GPU `fillRect` primitive. Its code checks the exact 16-byte `postRender` fingerprint before registering, resolves the context and handles a null canvas. (`ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud.c:86-100,133-176`; `ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud_trampoline.S:14-32`.)

`postRender` reads `[GraphicsEngine+0x231]` and `[GraphicsEngine+0x22c]`; its first 16 bytes are `90 f8 31 32 b0 b5 05 46 00 af 9b b1 d0 f8 2c 32`. The source reports that it loads the callback slot twice and has no second null check before indirect call. Do not clear `[ge+0x22c]` while the renderer can be in flight. (`ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud.c:91-94`; `ref_repos/a7iii-mods-private/HANDOFF_OSD_BLINK.md:144-159`.)

PRH1 places a permanent dispatcher in one 4 KiB RWX page, installs its Thumb entry into the Sony callback slot, and owns eight stable callback slots. Existing ownership is 0 HUD, 1 Recipe Lab, 2 Film Sims 3D, 3 Arrivederci, 4 LV Probe, and 5 False Color. The staged `GpuBlitTest` probe takes slot 6; slot 7 is free in the currently indexed sources. ModsUI remains on its existing `/dev/stream` backend and does not register PRH1. On OFF, clear only the owned PRH1 slot, issue the barrier, and wait 20 ms for in-flight rendering; keep Sony's callback pointer linked. (`ref_repos/a7iii-mods-private/src/cinema_common/cinema_pr_hub.h:14-23,30-45,92-140`; `ref_repos/a7iii-mods-private/src/lv_probe/lv_probe.c:32`; `ref_repos/a7iii-mods-private/src/false_color/false_color.c:89`; `pack/src/gpu_blit_test/gpu_blit_test.c:6,125-139`; `pack/src/common/a7_pr_hub.h:11-19,34-47`.)

The hub invokes callbacks synchronously from the render path. The A7 III binary shows `fillRect` using r0 as `this`/canvas, r1 as the color pointer, and r2 as the rectangle pointer; it reads canvas `+0x404` and tests bit 0 before its draw path. The helper at `+0x80ad58` reads four color bytes at offsets 0–3 and signed halfwords at rectangle offsets 0, 2, 4, and 6; the probe uses those CColor and Rect16 layouts. It calls begin/end scene only when the existing scene bit is clear and handles a null canvas. (`pack/src/gpu_blit_test/verify_gpu_abi.py:93-126`; `pack/src/gpu_blit_test/gpu_blit_test.c:15-16,52-85`; `ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud.c:133-176`.)

The private hub calls ARM cacheflush once when it writes freshly generated dispatcher instructions. This is distinct from the RTOS hook rule above: the guidelines prohibit cacheflush for copied RTOS trampolines; they do not describe this dynamic GPU dispatcher. `pr_hub_unregister` clears a hub slot and drains 20 ms; it does not call cacheflush. (`ref_repos/a7iii-mods-private/src/cinema_common/cinema_pr_hub.h:64-75,102-140`; `research/deep_analysis/guidelines.md:82-84`.)

`verify_gpu_abi.py` pins the extracted A7 III `libObj.so` hash and checks the `sys_getInstance`, `postRender`, canvas, scissor, begin/end scene, and `fillRect` 16-byte windows. It checks the `GraphicsContext3DOGL` RTTI name and relocation, the vtable header and address point at VMA `+0x01253650`, and slot `+0x7c` containing Thumb-relative `0x00812345` for `fillRect`. A complete 88-entry raw slot/fingerprint dump now records the rest of the primary table. Slots `+0x84`, `+0x88`, and `+0x8c` are likely textured-image/quad candidates, but their callable ABIs remain unresolved. (`pack/src/gpu_blit_test/verify_gpu_abi.py:15-51,138-181`; `research/handoffs/GC3DOGL_VTABLE_DUMP_2026-12-23.md`.)

The `addFullScreen` candidate at code `+0x829b4a` builds and writes a full-canvas rectangle into a current slot. Its body has no queue, callback registration, or direct `postRender` call; its callers do not establish thread serialization or safe static-screen redraw behavior. (`pack/src/gpu_blit_test/verify_gpu_abi.py:30-31,128-136,193-194`; `research/handoffs/BLOCKER_gc3dogl_texquad_2026-12-23.md`.)

The 196 fixed-stride GLES/EGL API-name strings do not establish a callable function-pointer table. Pointer/relocation and bounded literal-reference scans found no links into the name block; the generic `dlsym` callers resolve `glslc_*` shader compiler functions. Texture format/alpha behavior and GL state preservation remain unproven. Keep texture drawing blocked and do not change ModsUI to a textured PRH1 path until these contracts are resolved against the pinned A7 III library. (`research/handoffs/BLOCKER_gc3dogl_texquad_2026-12-23.md`; `research/handoffs/GC3DOGL_VTABLE_DUMP_2026-12-23.md`.)

## ModsUI `/dev/stream` refresh recovery

ModsUI leaves Sony's tab strip at `y=0..65` intact and draws only in `y=66..479`. Its flush compares rendered scanlines with the saved frame and writes changed lines to both OSD buffers; while the overlay is active it also forces a complete content-area repaint every 250 ms, which repairs Sony writes even when the UI model is idle. (`pack/src/mods_ui/mods_ui.c:25-27,555-585,1218-1230`.)

The core refresh hook returns early when `api->ui_active` is set on Tab 7, so it does not rebuild Sony menu rows over the overlay. The non-Tab-7 branch runs before that guard and still clears `on_mods_tab` during an exit transition. (`pack/src/mlv2_v6/core.c:1365-1399`.)

The current ModsUI flush is still driven by its worker polling `/dev/stream`. A future Photo/Movie compositor path can call the flush from the synchronous PRH1 `postRender` callback; that path must keep its callback on Sony's render thread and follow PRH1 slot ownership, cache-flush, and 20 ms unregister-drain rules above. (`pack/src/mods_ui/mods_ui.c:1105-1232`; `research/deep_analysis/guidelines.md:81-84`.)

## 4. Submenu and BSS layout

In Cinema HUD, submenu option bytes begin at `__smod_bss+0`, and module state begins at `__smod_bss+16` (`STATE_OFF=16`). The builder reserves 272 bytes, passes `--submenu-bss-off 0`, and selects `hud_cfg`. Keep the offset and BSS budget explicit so the loader's menu bytes and module state do not overlap. (`ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud.c:29-38,59-84`; `ref_repos/a7iii-mods-private/src/cinema_hud/build_cinema_hud.py:25-34,91-99`.)

Keep exported `.mod` entrypoints and relocation tables hidden under `-fpie`; Cinema HUD comments that the hidden callback address remains PC-relative instead of becoming a GOT load. (`ref_repos/a7iii-mods-private/src/cinema_hud/cinema_hud.c:40-44,133-135`; `ref_repos/a7iii-mods-private/src/cinema_hud/build_cinema_hud.py:76-79`.)

## 5. Input and C2 hooks

The repository contains A7 4.04 key-event handling in native mods, but C2's ID is not canonical yet. Root QuickMenu comments use `0x150103a2/0x150103a1` for C2, while prism E0869 calls `0x150103b0` the C2 base; E0869 and the picker header also disagree on whether suffix 1 or 2 means press. Keep each candidate tagged `CONFLICT` and verify the A7 key list and handler semantics before an A7 hook uses it. (`pack/src/quick_menu/quick_menu.c:8-9`; `ref_repos/prism-research/docs/evidence/0869-ilce-7m3-404-color-mods-movie-osd-picture-profile-preset-key.md:69-75`; `ref_repos/prism-research/mods/ilce_7m3/color/banner/a7_picker_common.h:19-24,53-72`.)

**[ZV-E10 Pattern — Verify Offsets on FW 4.04]** ZVE10-Plugin resolves exported `GRM_bitmap*` functions, computes body-relative addresses for dirty/invalidation calls, and uses prefix checks before dispatch. The A7 report independently finds some corresponding internal A7 behavior but explicitly says ZVE offsets cannot be applied directly; its own function addresses and argument shapes must be resolved for the A7 binary. (`ref_repos/ZVE10-Plugin/src/hal/hal_canvas.c:34-43,150-168`; `ref_repos/ZVE10-Plugin/include/zvp_abi.h:58-67`; `A7M3_404_HUD_SYMBOLS.md:61,107-124`.)

**[ZV-E10 Pattern — Verify Offsets on FW 4.04]** The ZV-E10 ABI header uses `WidgetBase::onAnimate` slot 32 and a `WidgetSystem+0x480` step field. A7 independently confirms slot 32 and `+0x480`, but the ZV `WidgetSystem+0x10` interval assumption is explicitly unverified on A7. (`ref_repos/ZVE10-Plugin/include/zvp_abi.h:64`; `A7M3_404_HUD_SYMBOLS.md:64-65`.)

## 5a. Read-only SD config-store pattern

`pack/src/common/a7_cfg_store.h` is a freestanding store with two fixed directories: `/mnt/sd/MLV2/cfg`, falling back to `/tmp_bt/cfg` when the SD directory is absent. Its `CFG1` header includes schema version, payload size, and an FNV-1a checksum over the schema/size and payload. Saving requires the caller to write and sync a same-directory temporary file, then atomically rename it; callers serialize saves per filename. Missing, corrupt, and version-mismatched files return explicit defaults statuses. There are no paths or APIs for `Backup.bin`, Sony `/setting`, or flash. (`pack/src/common/a7_cfg_store.h:4-16,20-48,75-90,137-210`.)

The host Unicorn test covers missing-SD fallback, missing-file defaults, atomic rename, torn-write preservation, checksum failure, and schema mismatch. The callback contract is part of the design: the filesystem adapter must implement write-all/fsync/close and same-directory atomic rename; the test does not validate a camera filesystem implementation. (`pack/src/common/test_a7_cfg_store.c`; `pack/src/common/test_a7_cfg_store_unicorn.py:28-53,95-101`.)

## 5b. Telemetry boundary

**[ZV-E10 Pattern — Verify Offsets on FW 4.04]** The ZV bridge groups exposure, recording, ISO, shutter, aperture, white-balance, and focus reads behind a native bridge. A7 `viewUnified2.so` has named getter symbols, but its report does not establish a safe `ViewBaseProduct` instance/lifetime or all helper call conventions. Keep the pattern architectural until those A7 conditions are resolved; do not copy the ZV pointer path. (`ref_repos/ZVE10-Plugin/src/zvp_native_bridge.c`; `A7M3_404_HUD_SYMBOLS.md:71-85,89-94`; `research/handoffs/BLOCKER_phase3.3_2026-12-22.md`.)

## 6. USB RAM patching and log transport

The A7 pack is RAM-only and pairs `MLV2.TAR` with `libJit.so`; the host runner imports the Sony service interface from the local `pmca` package, and the host requirements pin PyUSB and its libusb package. Follow the repository's native-Linux live-capture rule and never treat an unrelated camera's USB identity or service sequence as an A7 value. (`pack/requirements.txt:1-4`; `pack/run_a7m3_ram_test.py:1-3,132,300,353-359`; `research/deep_analysis/guidelines.md:22,31-33`.)

Avoid making live USB or service-mode changes during static research. The exact test flow and paired pack/logging requirements belong to the separately authorized camera test task. The guidelines also require `fetch_mod_log.py` to be updated for newly built mods. (`research/deep_analysis/guidelines.md:11,22,31-33,93-94`.)

## 7. Hardware, BootROM and cross-model boundary

The A7 root README identifies BIONZ X, `av-cam.bin` as a flat-loaded image, runtime/BSS regions as zero at rest in the image and populated during mode initialization, and codec firmware as a separate file. Those facts are target-specific and do not license writes to static zero regions. (`README.md:36-39`; `research/deep_analysis/guidelines.md:40-45`.)

**[ZV-E10 Pattern — Verify Offsets on FW 4.04]** `zv-e10-toolkit` documents ZV-E10 Linux service reads and BootROM/fastboot recovery, with official USB service coverage on Windows for system 2.03. Its target partition tables, BootROM read ranges, USB IDs and recovery scripts are ZV-E10-specific; use them only as an architectural example, never as A7 III operational instructions or addresses. (`ref_repos/zv-e10-toolkit/README.md:1-13,56-63`.)

**[ZV-E10 Pattern — Verify Offsets on FW 4.04]** ZV-E10 QEMU work is useful for learning emulator instrumentation and renderer lifecycle. QEMU addresses and simulated device state are not A7 III runtime addresses. (`external/zve10-qemu/README.md:5-13`; `ref_repos/ZVE10-Astra-Public/README.en.md:5`.)

## 8. External A7 extraction and address-corpus use

The external Ghidra log records importing `/home/brennan/a7iii/.../av-cam.bin` as a raw binary at base `0x635c6000` with the ARM Cortex language. Its SHA-256 matches the pinned A7 III FW 4.04 image hash, so VAs in that Ghidra project can be compared directly with the primary A7 `av_cam.bin` index. For an RVA, compute `VA - 0x635c6000`; for a Thumb call pointer, set bit 0 only after validating the instruction boundary. (`a7iii/ghidra_work/appdata/ghidra/ghidra_12.2_PUBLIC/application.log:3867-3871`; `research/deep_analysis/docs/FINDINGS.md:3-5`.)

The merged symbol map carries 26 function starts exported from those Ghidra notes with exact 16-byte fingerprints read from the extracted image. Auto-labels such as `FUN_...` and the decompiler's `undefined1` / `undefined4` types are preserved as analysis output; they do not establish a semantic name or complete C ABI. The function starts also exist in the primary `functions.json` map, which is a useful address cross-check. (`a7iii/ghidra_work/decomp1.txt:1,15`; `a7iii/ghidra_work/decomp_encinfo.txt:1,6-8`; `research/deep_analysis/docs/FINDINGS.md:1800-1804`.)

For example, `sfmc_enc_codec_video` loads halfwords from its `param_2` object at `+0x18`, `+0x1a`, `+0x1c`, `+0x1e`, `+0x20`, `+0x22`, `+0x24`, `+0x26`, `+0x28`, and `+0x2a`, plus bytes at `+0x2f` and `+0x36`. These are verified field-use observations in this function, not a named or complete structure layout. (`a7iii/ghidra_work/decomp_encinfo.txt:16-31`.)

The primary address corpus is much larger than the symbol table: `functions.json` has 112,059 records; separate literal, PIC, dispatch, and MMIO maps have their own evidence and uncertainty. Use those datasets to find candidates, then resolve the specific binary, base, exact bytes, and call ABI before promoting a row into `.mod` code. (`research/deep_analysis/docs/FINDINGS.md:1800-1840,2517-2519,4258-4260`.)
