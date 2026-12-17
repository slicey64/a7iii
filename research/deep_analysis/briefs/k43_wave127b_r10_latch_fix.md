# Task: Wave 127b Fix (`k43`) — Initialize `r10 = 4` on `.Lskip` path in `wall_b1_mask_trace_trampoline.S`, test incoming `r10 ∈ {0, 1, 2, 3}` in Unicorn, rebuild & repack `MLV2.TAR`

## Status: Code fix + rebuild + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Exact Bug Found During Claude's Final Assembly Audit
In `research/deep_analysis/wall_b1_mask_trace_mod/wall_b1_mask_trace_trampoline.S` (lines 70, 84–88, 134–138):
- On `.Lskip` (`r0 == 0`), line 70 `cbz r0, .Lprepare_tuple` skips lines 73–86 (`movs r10, #4`), leaving **`r10` equal to whatever incoming value the caller had in `r10` (`sl`) before entering `0x639301c8`**!
- Line 134 then tests `cmp r10, #4; bhs .Lring`. Whenever the caller's incoming `r10` is `0`, `1`, `2`, or `3`, a `skip` call will **overwrite `enter_14_15[r10]`** with a skip tuple!

---

## Required Changes (Scoped & Minimal)
1. **Fix `research/deep_analysis/wall_b1_mask_trace_mod/wall_b1_mask_trace_trampoline.S`:**
   - Add label `.Lskip_no_latch:` right before `movs r10, #4` inside `.Llatch_full:` (lines 84–86), and change line 70 from `cbz r0, .Lprepare_tuple` to `cbz r0, .Lskip_no_latch` (zero extra instructions, keeps trampoline at `304 B` / `<= 320 B` with `0x30 B` slack).
2. **Extend `research/deep_analysis/wall_b1_mask_trace_mod/verify_wall_b1_mask_trace.py`:**
   - Explicitly seed incoming **`r10 ∈ {0, 1, 2, 3}`** on `.Lskip` (`r4 ∈ {0x14, 0x15}`, `r0 != 0, r6 == 0`) calls (and verify incoming `r10` is still preserved on exit AND `enter_14_15` slots `0..3` remain untouched / all-zero before any `enter` call and retain the first-4 `enter` tuples afterward!).
3. **Rebuild, Unicorn-verify, repack, & re-gate:**
   - Rebuild `research/deep_analysis/WallB1MaskTrace.mod` via `build_wall_b1_mask_trace.py`.
   - Run `/home/brennan/.venv-a7iii/bin/python3 -B research/deep_analysis/wall_b1_mask_trace_mod/verify_wall_b1_mask_trace.py --selftest`.
   - Copy rebuilt `WallB1MaskTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1MaskTrace.mod`, repack `MLV2.TAR` / `libJit.so` / `manifest.json` / `run_a7m3_ram_test.py` pins cleanly (keeping all 5 protected modules untouched), and verify all 28 `.mod` members byte-match `components/`.
   - Run ALL 15 literal `HANDOFF §6` gates (`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`) + `wave56.py` + `trace_rt_t14_selector.py selftest` + `decode_yuv_probe.py --selftest` + `verify_wall_b1_mask_trace.py --selftest`.
   - Update `research/deep_analysis/WAVE127B_REPORT.md` and `research/deep_analysis/WALL_B_TRACE.md` Wave 127b entry with the fixed hashes, extended `r10` test result, and gate results. Verify `git diff --check`.
