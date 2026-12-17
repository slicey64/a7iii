# Task: Wave 126b Fix (`k40`) — Fix `r0 ∈ {0x16, 0x17, 0x18}` fast-path routing bug in `wall_b1_teardown_trace_trampoline.S`, extend Unicorn, rebuild & repack `MLV2.TAR`

## Status: Code fix + rebuild + Unicorn + Offline Repack + Gate Suite ONLY. Do NOT touch the camera, service mode, USB, or sudo, do NOT flash, and do NOT commit.

## Exact Bug Found During Claude's Assembly Review
In `research/deep_analysis/wall_b1_teardown_trace_mod/wall_b1_teardown_trace_trampoline.S` (lines 44–56):
```asm
    subs    r2, r0, #0x14
    cmp     r2, #1
    bhi     .Lcounter_other
    adds    r5, #4
    lsls    r2, r2, #2
    add     r5, r2
    b       .Lcount
.Lcounter_other:
    adds    r5, #12
.Lcount:
    ATOMIC_INC
    cmp     r2, #4
    bls     .Lprepare_tuple
```
- When `r0` is `0x16`, `0x17`, or `0x18` (including `FUN_6393018c`'s own recursive `0x16`/`0x17` calls), `subs r2, r0, #0x14` leaves `r2 = 2, 3, 4`.
- `bhi .Lcounter_other` skips `lsls r2, r2, #2`, increments `cnt_other`, and then **`cmp r2, #4; bls .Lprepare_tuple` evaluates TRUE** (`2, 3, 4 <= 4`), causing `r0 ∈ {0x16, 0x17, 0x18}` to skip updating `last_other_sel`/`last_other_lr` and pollute `first_14_15` + `rolling_ring`!

---

## Required Changes (Scoped & Minimal)
1. **Fix `research/deep_analysis/wall_b1_teardown_trace_mod/wall_b1_teardown_trace_trampoline.S`:**
   - Ensure `.Lcounter_other` cannot fall into `.Lprepare_tuple` for ANY `r0 != 0x14 && r0 != 0x15` (e.g., set `movs r2, #8` in `.Lcounter_other` before `.Lcount` OR eliminate the `cmp r2, #4` overload with separate `ATOMIC_INC` / explicit branch). Keep trampoline size within `TRAMP_CAPACITY` (`0x140` B) with `>= 0x20` B slack inside `0x64695f00..0x6469617f`.
2. **Extend `research/deep_analysis/wall_b1_teardown_trace_mod/verify_wall_b1_teardown_trace.py`:**
   - Add `r0 = 0x16`, `0x17`, `0x18`, and `0x19` (`r0` boundary directly above `0x15`) into `selector_specs`, including a cascaded `0x16 -> 0x14` / `0x17 -> 0x15` check confirming:
     - `0x16..0x19` take the fast path (`cnt_other` increments, tuple storage is untouched, `last_other_sel` / `last_other_lr` update), and
     - subsequent `0x14`/`0x15` captures the preceding `0x16..0x19` in `caller_ctx` low 16 bits.
3. **Rebuild, Unicorn-verify, & repack cleanly:**
   - Rebuild `research/deep_analysis/WallB1TeardownTrace.mod` via `build_wall_b1_teardown_trace.py`.
   - Run `/home/brennan/.venv-a7iii/bin/python3 -B research/deep_analysis/wall_b1_teardown_trace_mod/verify_wall_b1_teardown_trace.py --selftest`.
   - Copy rebuilt `WallB1TeardownTrace.mod` to `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/components/WallB1TeardownTrace.mod`, repack `MLV2.TAR` / `libJit.so` / `manifest.json` / `run_a7m3_ram_test.py` pins cleanly (leaving `RouteFYuvProbe.mod`, `WallB1GateTrace.mod`, `WallB1FunnelTrace.mod`, and `WallB1Shrink2048MinusH1.mod` untouched), and verify all 27 `.mod` members match component files.
4. **Update `WAVE126B_REPORT.md` & `WALL_B_TRACE.md` + run all gates:**
   - Run ALL 17 `HANDOFF.md §6` gates (`FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`) + `wave56.py` + `trace_rt_t14_selector.py selftest` + `decode_yuv_probe.py --selftest` + `verify_wall_b1_teardown_trace.py --selftest`.
   - Update `research/deep_analysis/WAVE126B_REPORT.md` and the Wave 126b entry in `research/deep_analysis/WALL_B_TRACE.md` with the fixed build, new hashes (`WallB1TeardownTrace.mod`, `MLV2.TAR`, `libJit.so`), trampoline byte count, and gate outcomes. Check `git diff --check`.
