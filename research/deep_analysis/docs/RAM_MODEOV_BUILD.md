# RAM mode-override helper build report

## Pipeline and scope

[Inferred] This follows the binding pipeline: Claude owns experiment design, evidence judgement, and verification; Codex handled helper C, builds, hash pins, and gates. No camera, USB, service-mode, sudo, or flash action was used. No commit was made.

## Firmware evidence used

- [Proven-from-firmware] `FUN_63937a30` at `0x63937abc..0x63937ac4` loads `cam_status` at `0x6433aa40`, reads the word at `0x6433aa50` (`+0x10`), and stores a nonzero word as the pre-remap mode code. Its sole BL caller is `0x63953cfa`. Evidence: `research/deep_analysis/briefs/j_modeov_6433aa50.md`, including those instruction addresses.
- [Proven-from-firmware] `FUN_63933290` calls `FUN_63d42290` only when the APS-C/S35 flag is set. That remap maps `0x13` to `0x4c` in S35; `0x4c` is unchanged. In full-frame, `0x13` passes through. The selector uses a 32-bit word load/store. Evidence: the same brief's remap and call-site addresses.
- [Proven-from-firmware] Stock `*(0x6433aa50)` is zero in both camera dumps cited by the brief. The `0x4c` drive has output height 2160 and sensor extent no greater than 3376, the supplied freeze-safe and Stage-H-safe control in any FOV. Evidence: `research/deep_analysis/briefs/j_modeov_6433aa50.md`.

## Build and pins

[Inferred] `build_m3og.sh` built all listed helper levels with the existing Zig 0.13.0 pipeline. The default Zig cache was read-only in this sandbox on the first attempt; the successful build used `ZIG_GLOBAL_CACHE_DIR=/tmp/a7iii-zig-cache` and `ZIG_PYTHON=$HOME/.venv-a7iii/bin/python3`. The new levels use the writing-level `-O1` profile.

| Level | Step / library | SHA-256 | Bytes |
|---:|---|---|---:|
| 88 [Inferred] | `modeov4c` / `libJit_m3og_modeov4c.so` | `ebb6b26d9453724641a6198d8b1f21b957f910ebda49bea7449e7769c4c0a478` | 57,860 |
| 89 [Inferred] | `modeov13` / `libJit_m3og_modeov13.so` | `4868ae82e9516183f25055c01db93677fbe41b77568a6cd8ad59a1fb3de9961b` | 57,992 |
| 90 [Inferred] | `modeov_off` / `libJit_m3og_modeov_off.so` | `a5b5a09265260f6899c97fa6da7b2ce755d2a92a7ec0c52c156c7c1713d3bd48` | 57,596 |

[Inferred] The pins above are the build script's SHA-256 output and match the three `STEPS` entries in `windows/tools/camera_tests/K2_open_gate/m3og.py`; that script's self-test accepted every pinned library.

[Inferred] During development, the first targeted emulator assertions expected level markers without the helper's `0x` prefix, and the first runner self-test exposed a canned-state bug after undo (stock was encoded as the text `stock`, not word zero); a syntax typo also stopped one intermediate runner self-test. These were errors in the new test scaffolding. I corrected the expectations/state and reran the final emulator and runner checks successfully; no existing gate was changed or weakened.

## Writes and helper behavior

| Level | Address | Exact bytes written | Guard and verification |
|---:|---|---|---|
| 88 [Inferred] `modeov4c` | VA `0x6433aa50`, physical `0x0433aa50` | `4c 00 00 00` (`u32 0x0000004c`, little-endian) | Requires stock word `0`; reads back `0x4c`; on failure attempts to restore the original word and verifies it. |
| 89 [Inferred] `modeov13` | VA `0x6433aa50`, physical `0x0433aa50` | `13 00 00 00` (`u32 0x00000013`, little-endian) | Requires stock word `0`; reads back `0x13`; on failure attempts to restore the original word and verifies it. The printed hard precondition is full-frame, APS-C/S35 OFF. |
| 90 [Inferred] `modeov_off` | VA `0x6433aa50`, physical `0x0433aa50` | `00 00 00 00` (`u32 0`, little-endian) | Requires current word `0x4c` or `0x13`; reads back zero; on failure attempts to restore the prior known value and verifies it. |

[Inferred] All three use the existing `/dev/mem` `mem_rd`/`mem_wr` path. The modeov Unicorn checks recorded exactly one four-byte write at physical `0x0433aa50` for each successful step. A simulated write failure on level 88 restored and read back the original zero word. Stock or unknown values were refused by level 90; nonzero values were refused by levels 88/89 with the `modeov_off` instruction.

## Emulator and runner checks

- [Inferred] `M3_AVCAM=$HOME/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin $HOME/.venv-a7iii/bin/python3 -B emu_m3og.py --modeov` completed **18 checks, 0 failed** against the supplied 4.04 image. Each library fit the 65,520-byte packet limit, had no imports, and had zero FP/SIMD instructions. `modeov4c` and `modeov13` each had 8,592 decoded instructions; `modeov_off` had 8,584. Each had 137 `svc` sites; observed syscall numbers were `[3, 4, 5, 6, 20, 118, 180, 181, 201]`.
- [Inferred] The focused `--modeov` emulator checked level markers `0x58/0x59/0x5a`, the target address, exact word writes, read-back, refusal states, rollback, and the full-frame/output caveats. Its minimal model does not initialize the full TV-system tables or simulate a camera mode cycle, so it cannot say which drive a real camera selects.
- [Inferred] The legacy full `emu_m3og.py` suite was also attempted, but cannot initialize in this checkout because its expected `windows/tools/modding/designs/og_m3_v2.json` is absent. The focused `--modeov` run avoids that unrelated design-file dependency.
- [Inferred] `$HOME/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` completed with **0 failed**. It accepted the three hashes, `writes=True` registrations, recipe text, full-frame caveat, stock refusal, and the modeov control/probe/undo ladder. The service-flow portion used the runner's canned camera model; the helper ARM code was separately run by the Unicorn command above.

## Gate suite

[Inferred] All commands below were rerun with `FW` set to the unpacked 4.04 `av-cam.bin`. Results are listed individually.

| Gate | Result |
|---|---|
| `wave40.py selftest` | [Inferred] PASS — 47 passed, 0 failed |
| `wave45.py selftest` | [Inferred] PASS — 26 passed, 0 failed |
| `wave47.py selftest` | [Inferred] PASS — 16 passed, 0 failed |
| `wave48.py selftest` | [Inferred] PASS — 34 passed, 0 failed |
| `wave49.py selftest` | [Inferred] FAIL — exits with `TypeError` when `rt_t40` is missing from `M3K2_20261208T225544Z_dump`; that dump contains `rt_t18` but no `mem_rt_t40_0x641ff674.bin`. |
| `wave50.py selftest` | [Inferred] FAIL — 31 passed, 1 failed. Its two-case e25 mismatch assertion sees 7 disagreements but classifies 6: `M3K2_20261208T225544Z_dump` has e25 `(455,3300)` and live drive `(455,3911)`, outside its two listed 3620 cases. |
| `wave51.py selftest` | [Inferred] PASS — 22 passed, 0 failed |
| `wave52.py selftest` | [Inferred] PASS — 29 passed, 0 failed |
| `wave53.py selftest` | [Inferred] PASS — 15 passed, 0 failed |
| `wave54.py selftest` | [Inferred] PASS — 35 passed, 0 failed |
| `wave55.py selftest` | [Inferred] PASS — 21 passed, 0 failed |
| `wave56.py selftest` | [Inferred] PASS — 35 passed, 0 failed |
| `linux/rt_table.py --selftest` | [Inferred] PASS — 37 of 37 gates |
| `linux/diff_dump.py --selftest` | [Inferred] PASS |
| `linux/extract_result.py --selftest` | [Inferred] PASS — 6 of 6 gates |
| `trace_rt_t14_selector.py selftest` | [Inferred] PASS — 66 passed, 0 failed |
| `m3og.py --selftest` | [Inferred] PASS — 0 failed |

[Inferred] The Wave 49/50 failures are in unmodified data-analysis gates and concern the named prior dump, not these new helpers. No gate was changed or weakened to address them.

## What the control and probe can show

[Inferred] `modeov4c` can test whether the override redirects the 4K-movie drive to the remap-identity `0x4c` control and show the selected drive in a dump; it cannot establish real-camera behavior until the operator runs it. `modeov13` can test whether `0x13` redirects the 4K-movie drive in full-frame; it cannot show S35 behavior (the firmware remaps `0x13` to `0x4c`) or promise a taller file, because downstream output assertions are untouched.

[Inferred] No camera result, recording geometry, freeze outcome, or selected live drive is established by this build or emulator work. Claude still verifies the addresses, values, and hashes against `av-cam.bin` before any camera run.

## Claude verification + recipe correction (2026-12-09)

[Proven-from-firmware] Verified independently of this report: the three `.so`
SHA-256 match the `m3og.py` pins; my own `emu_m3og.py --modeov` run shows 18/0
with exactly one 4-byte write to VA `0x6433aa50` / phys `0x0433aa50` per level,
value `0x4c`/`0x13`/`0x0`; the stock/unknown refusals and restore-on-failure
hold; `m3og.py --selftest` is 0 failed.

[Proven-from-firmware] **Recipe corrected by Claude after the build.** The brief
(written before Wave 68's addendum) carried a `4K 24p -> HD 120p -> 4K 24p`
cycle. The override is NOT 4K-gated (`bl 0x63937a30` at `0x63953cfa` is on the
general movie-mode path; the tail applies the word on a bare nonzero check), so
recording in HD 120p while armed would force the 4K drive code (w1=3 SLVS) onto
HD 120p (w1=0). The modeov levels now print **`4K 24p -> 4K 30p -> 4K 24p` (stay
in the 4K family; do NOT record in HD 120p while armed)**. Only the modeov recipe
text changed; `modeov4c`/`modeov13` were rebuilt and re-pinned (`modeov_off`
unchanged). The e19-family levels keep their HD 120p cycle, which is correct for
the HD/LV row they target.
