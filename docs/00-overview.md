# 00 — Overview

## Goals
1. **Open gate** — full-height 3:2 (full-sensor-height) video readout instead of the cropped 16:9 4K.
2. **10-bit 4:2:2** — internal 10-bit recording instead of 8-bit 4:2:0.

## Hardware / firmware
- Body: Sony A7 III (ILCE-7M3), processor **BIONZ X** (8-bit-era video pipeline).
- Firmware under analysis: **4.04**.
- Internal video today: 8-bit 4:2:0 H.264 (XAVC S), 4K ≤100 Mbit/s; 8-bit even over HDMI.
- Reference for what a *newer* gen does: A7 IV / A7S III = BIONZ XR, 10-bit 4:2:2 internal + HEVC. Different
  processor generation — the firmware shares a codebase with those bodies, so a lot of capability *names*
  appear in 4.04 that this chip can't actually do (important trap; see 02-ten-bit).

## The firmware image (`av-cam.bin`)
- Single LIRO image (`ORIL` magic at file +0x04), ~18.4 MB.
- **Flat load: VA = file-offset + `0x635C6000`.** Confirmed for code and data regions.
- The runtime/BSS tables (addresses `0x64xxxxxx`) are **zero at rest in the image** — they're built in RAM at
  mode-init. This matters a lot for open gate (see 01).
- Codec chip firmware is a separate blob: `.../nflasha15_unpacked/codec/vcd_firmware.bin`.

## Pipeline (capture → output)
`sensor → DFE front end → camera core → receiver → output`
- Capture-side stages (sensor window, DFE record/link/image/port tables, drive table, core timing) are
  patchable ROM/runtime and the kit raises them correctly through test14.
- The **receiver** stage is where open gate jams (01).

## Tooling
- Ghidra / Antigravity for decompilation (raw binary, base `0x635C6000`, Thumb-2).
- ArcaneLantern K2 kit (`m3og`): RAM/ROM patcher. Per-step helper `.so` built from `m3og.c` with `zig cc`
  (arm-linux-gnueabi, cortex-a5, no FP/SIMD), SHA-256 pinned in `m3og.py`. Guards: identity check,
  stock-or-target, read-back, rollback. Reverts on battery pull.
- Container-side: capstone 5.0.7 for static scans of `av-cam.bin`.

## Naming note
Test numbers collide. "test16/test17" in the **kit** (author's v14) are *open-gate sensor-row* experiments.
Earlier in my own work "test16" meant a size-row raise. The author's tests and mine are not the same thing.
