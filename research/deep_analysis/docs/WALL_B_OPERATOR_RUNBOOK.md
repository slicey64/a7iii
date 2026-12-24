# Wall B read-only capture runbook — A7 III FW 4.04

## Purpose and current artifacts

Use this capture to obtain the first populated `ImolaEncAPicture` snapshot,
correlate it with `McAvcYcData`, and read the live APL bank/port state while the
verified Wall-A geometry path is active. Keep packet words unlabeled: the
kind-`0x10`/sub-1 selector returns them unchanged, and their Y/UV semantics are
not established.

The probe is observation-only and must report `geometry_writes=0`. [Inferred]
Wave 116b rebuilt and preflighted both artifacts and staged them offline; no
module was armed and no camera script or recording was run. Evidence: Wave
116b build, staging, and gate report.

[Inferred] Standalone `RouteFYuvProbe.mod`:

```text
/home/brennan/a7iii-deep-analysis/research/deep_analysis/RouteFYuvProbe.mod
8,040 bytes
SHA-256 ea2561b16473a1de4179b534666dcdab473498328dab696a7284f1d49d8b5c19
```

[Inferred] Standalone `WallB1TextImm.mod`: 2,452 bytes, SHA-256
`5458340be7598dcdd065d376d4c044d4b0bb5ca2c0781900239948ea2e1347a1`.
Evidence: final standalone builder output and SHA-256.

Private bundle directory:

```text
/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
```

[Inferred] Offline bundle verification pins:

```text
MLV2.TAR  409,600 bytes  SHA-256 6c7b0fd9c996137939537b06a8dbff7825909844dd2c058cc8d54a5925f4542b
libJit.so  17,116 bytes  SHA-256 066726784f47bebdcae22a9f848251a7b543308a817c9bf85d1601b3a0d957bf
```

[Inferred] The archive's `RouteFYuvProbe.mod` member byte-matches the
standalone module, and `verify_bundle()` passed after the offline refresh.
Evidence: Wave 116b staging verification output.

## Capture sequence

1. Start from a clean boot with all modules off. Select Movie, Full Frame
   4K24p XAVC-S, matching the verified C0251–C0256 captures.
2. Turn on **VCD Patch 2304**, **Route F Stage 3B-1b**, and
   **Route F Stage 3B-2**. Confirm clean standby live view.
3. Turn on **Route F YUV Trace last**. Record one 6–7 second clip, then stop.
   The tracer increments an atomic `slot136_calls` counter on each callback.
   After the stock callback returns, its atomic latch retries while packet
   dwords `+0x00`, `+0x0c`, `+0x10`, and `+0x14` are all zero. It records the
   packet VA as soon as the owner pointer is available, even before a packet
   is populated.
4. Turn **Route F YUV Trace off first** after recording stops. Confirm
   `route_f_yuv_probe_off hook_after=0x63d5f031`. A successful snapshot reports
   `packet_captured=1`, `apicture_first_nonzero_call`,
   `apicture_snapshot_source_va`, and `apicture_snapshot_bytes=0x60`. If no
   packet latched, OFF reports `packet_captured=0` and reads the retained live
   packet as `apicture_packet_off_live` when its VA is in guarded firmware
   DRAM. Picture-info, YC-table, and APL snapshots still run, then telemetry
   scratch must report zero. `status=INCOMPLETE` alone does not mean Wall A
   failed.
5. Turn off **Route F Stage 3B-2**, **Route F Stage 3B-1b**, then
   **VCD Patch 2304**. Confirm each restores stock state and reports PASS.
6. Fetch logs once, after every module is off:

   ```sh
   sudo python3 /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

7. Run `ffprobe` on the new clip and retain the output with all module restore
   logs.

## Expected OFF log

The log is `/tmp_bt/route_f_yuv_probe.log`. With eight active records it should
be about 4–6 KB, below the previous ~50 KB USB read-back stall range. The
probe emits:

- `slot136_calls`, `packet_captured`, and the successful APicture call ordinal;
- either 24 latched `apicture_packet` words or, when latch is incomplete,
  24 live `apicture_packet_off_live` words from `owner+0x4bc8`;
- each active `0xb3c` picture-info row's `+0x00..+0x3f` header and
  `+0x174/+0x178` summary;
- seven complete `0x24`-byte rows from `0x6433a354..0x6433a44f`;
- the `0x20`-byte APL bank state at `0x641f0974` and `0x1c0` bytes of eight
  port rows at `0x641ef754`.

The bank and port spans are mutable `.bss` inside the firmware zero-fill range
`0x64045400..0x64696c00`. The probe validates its guarded DRAM bounds and maps
these snapshots with `PROT_READ`. Raw values may be compared between runs, but
do not call them pitches or physical plane addresses without tracing their
consumers.

`McAvcYcData` Row 1 at `0x6433a378` contains `0x02d7` at `+0x04` and `0x02d9`
at `+0x10`; `+0x0a/+0x0c` are 3840/2160 and feed sequence `+0x14e/+0x150`.
Selector kind `0x10`/sub-1 is an identity operation. Keep all APicture words
raw; a pointer-shaped value alone does not establish a Y or UV base.

Save the full probe log, the four module ON/OFF/restore logs, and `ffprobe`
output together. Do not change geometry on this capture.

## Experiment 1A — APL 2048 height isolation (prepared offline)

`WallB1Apl2048.mod` applies only the eight guarded `.rodata` edits listed in
the Wave 100 section of `WALL_B_TRACE.md`. The test keeps the clip mode at
Movie Full Frame 4K24p XAVC-S and leaves all Wall-A geometry modules off. It
checks whether the profile/geometry words that feed APL0 are involved in the
active write height; it does not assume that the recorded file or all downstream
buffers become 2048 lines. No camera run has been performed.

Standalone module:

```text
/home/brennan/a7iii-deep-analysis/research/deep_analysis/WallB1Apl2048.mod
SHA-256 399d39f3997aa3ce7ef1feb81a2f763a13ccf6ef005df1f5c6b86645f81577cc
```

The offline private bundle was refreshed and `verify_bundle()` passed:

```text
MLV2.TAR  SHA-256 3c6e6ede6216a0b5a97fbf4f131ae9df7850da66c308af789222baa93e8b4ed0
libJit.so SHA-256 b54d75ca6707f06cb28eed21ea4479f67027d122170bacd955bee90ec4e01bb5
```

1. Begin with a clean cold boot. Select Movie, Full Frame 4K24p XAVC-S.
2. Confirm **VCD Patch 2304**, **Route F Stage 3B-1b**, and
   **Route F Stage 3B-2** are OFF.
3. Turn **Wall B1 APL 2048** ON. Require
   `/tmp_bt/wall_b1_apl2048.log` to report `precheck=PASS` and `armed=PASS`.
4. Turn **Route F YUV Trace** ON, then record a 5-second clip and stop
   recording.
5. Turn **Route F YUV Trace** OFF first so it snapshots the live APL state.
   Then turn **Wall B1 APL 2048** OFF and require
   `status=PASS stock_restored`.
6. Fetch the logs with `scripts/fetch_mod_log.py`. Check the APL table/port
   snapshots and both module logs before evaluating the clip.
7. Use `ffprobe` to confirm stream geometry, then extract a representative
   frame and inspect decoded rows 2048–2159. Record whether those rows contain
   image data, are black/constant, or show corruption; retain the frame, clip,
   probe log, and restore log together.

## Experiment 1B — YC and APL 2048 shrink (prepared offline)

`WallB1Shrink2048.mod` combines the two live YC Row 1 heights, the two
`apl_mov_get_table` row heights, and the eight already pinned APL words. It
leaves the unverified `0x63e08c7c`, `0x63e09058`, and `0x63e05150` templates
stock; the module log reports
`optional_templates=unchanged formula_not_proven`. The static VCD checker
accepts 3840x2048 with stock CREATE_CH 3840x2160, but later codec behavior and
the active pixel-writer result are not yet known. This run has not been done.

Standalone module:

```text
/home/brennan/a7iii-deep-analysis/research/deep_analysis/WallB1Shrink2048.mod
SHA-256 950fa5313577ebea116aa99f41d9d2d3458bda2af05c3cadb96779d2b1ca7352
```

The private bundle was refreshed offline and `verify_bundle()` passed:

```text
MLV2.TAR  SHA-256 12291194b03277a5f6e0c1a13c10621ad2391120ae35ff523f97450d59e2d004
libJit.so SHA-256 db1e7923577469e4b66fb96c0d7817a4293df59ec72b5980be94bdc7e2fb8c53
```

1. Start from a clean cold boot. Select Movie, Full Frame 4K24p XAVC-S.
2. Confirm **VCD Patch 2304**, **Route F Stage 3B-1b**, **Route F Stage 3B-2**,
   and **Wall B1 APL 2048** are all OFF.
3. Turn **Wall B1 Shrink 2048** ON. Require
   `/tmp_bt/wall_b1_shrink2048.log` to report `precheck=PASS all_stock`,
   `optional_templates=unchanged formula_not_proven`, and `armed=PASS`.
4. Turn **Route F YUV Trace** ON, record a 5-second clip, and stop recording.
5. Turn **Route F YUV Trace** OFF first to capture the live YC/APL state.
   Then turn **Wall B1 Shrink 2048** OFF and require
   `status=PASS stock_restored`.
6. Fetch both logs with `scripts/fetch_mod_log.py`. Run `ffprobe` on the clip
   and record the H.264 coded/display geometry.
7. Extract a representative decoded frame and inspect rows 2048–2159. Record
   whether they contain real image pixels, are black/constant, repeat, or show
   compression corruption. Keep the frame, MP4, both logs, and `ffprobe`
   output together. Do not enable any Wall-A module during this test.

## Wave 116b — one-clip sequence

[Inferred] This sequence is for the operator after a cold boot. The build task
did not arm modules, run a camera script, or record a clip. Evidence: task
scope and build/staging actions in the Wave 116b report.

[Inferred] Standalone `WallB1TextImm.mod`: 2,452 bytes, SHA-256
`5458340be7598dcdd065d376d4c044d4b0bb5ca2c0781900239948ea2e1347a1`.
[Inferred] `RouteFYuvProbe.mod`: 8,040 bytes, SHA-256
`ea2561b16473a1de4179b534666dcdab473498328dab696a7284f1d49d8b5c19`.
[Inferred] The existing `WallB1Shrink2048MinusH1.mod` remains 2,460 bytes,
SHA-256
`f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d`.
Evidence for these artifacts: standalone module hashes and bundle verification
output.

1. Begin from a clean cold boot. Select Movie, Full Frame 4K24p XAVC-S. Confirm
   the prior Wall B, Wall A, VCD, and Route F modules are OFF.
2. Turn ON **Wall B1 Shrink 2048 Minus H1**. [Inferred] Expect
   `apl_templates=patched targets=28`, `precheck=PASS all_stock`, and
   `armed=PASS`. Evidence: `wall_b1_shrink2048_minus_h1.c` lifecycle log
   strings and its 28-target build gate.
3. Turn ON **Wall B1 Text Imm**. [Inferred] Expect these three full-byte
   precheck lines, then the aggregate precheck and armed lines:

   ```text
   wall_b1_text_imm on_precheck site=00000000 va=63779132 bytes=4ff40772
   wall_b1_text_imm on_precheck site=00000001 va=6377916a bytes=4ff48762
   wall_b1_text_imm on_precheck site=00000002 va=637779a8 bytes=4ff48762
   wall_b1_text_imm precheck=PASS all_stock
   wall_b1_text_imm armed=PASS edits=3 cache_maintenance=none
   ```

   [Inferred] These lines are emitted only after every site passed its exact
   four-byte stock comparison. Evidence: `wall_b1_text_imm.c` precheck and
   readback lifecycle.
4. Turn ON **Route F YUV Trace** last. [Inferred] Expect
   `route_f_yuv_probe_on precheck_window_bytes=0x00000200`,
   `route_f_yuv_probe_on precheck=PASS hook_stock scratch_zero`,
   `route_f_yuv_probe_on armed_hook=0x646963e9`, and
   `route_f_yuv_probe_on armed=PASS geometry_writes=0`. Evidence:
   Wave 116b probe source and passing scratch/trampoline gates. The hook value
   is `0x646963e9`; earlier notes that say `0x646963e1` predate this layout.
5. Record one short clip on the first REC of this boot, then stop recording.
   This is the requested single-clip order; it is not a camera result from the
   build task.
6. Turn modules OFF in reverse order: **Route F YUV Trace**, **Wall B1 Text
   Imm**, then **Wall B1 Shrink 2048 Minus H1**. [Inferred] Expected restore
   checks are probe `hook_after=0x63d5f031` plus `status=PASS ... scratch_zero`
   (or `status=INCOMPLETE ... scratch_zero` if the packet did not latch), text
   `precheck=PASS stock_or_patched` and `status=PASS stock_restored`, and
   shrink `precheck=PASS stock_or_patched` and `status=PASS stock_restored`.
   Evidence: each module's OFF lifecycle and log strings.
7. Fetch the logs after all modules are OFF. The probe's OFF path dumps both
   full cached rows and the 18-word mid-REC snapshot when call 0x20 was
   captured. [Inferred] This proves only what the logs contain; camera-side
   interpretation and recording verification remain Claude's evidence review.
   Evidence: `route_f_yuv_probe.c` OFF dump calls and the updated decoder.

[Inferred] Pipeline (binding): Claude owns experiment design, evidence
judgement, and verification; Codex owns disassembly, decompilation, helper C,
builds, and hash pinning. The operator runs the camera; Codex's task ends at
built, pinned, gated code and this written report.

## Wave 124 — Two-clip `WallB1GateTrace` + `RouteFYuvProbe` capture

All pre-flight gates passed and match the cleared Reply 61 specification (zero
deviations). RAM-only; nothing is flashed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---|---|
| `MLV2.TAR` | 409,600 B | `b84b34cdbbff1a41c19b46bdf51ec02938e59c3706885c45f8d7ef5b5f4d8323` |
| `libJit.so` | 17,116 B | `d3bbd0a58ef42c9dc18c85a229e9b24deb79bd34a9e1d0eb74a2a60d00d13ddd` |
| `WallB1GateTrace.mod` | 4,404 B | `dd3e3f6636122b4ef3b9e6185e68f6d77f047934d9147585199628a0373355c1` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do **not** change shooting modes while `WallB1GateTrace` (`Wall B1 Gate Trace`) is armed.
3. Confirm all three Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF** (`Wall B1 Gate Trace` overlaps `0x64695f00..0x6469617f` and is mutually exclusive with them).
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline (validates hook on flowing 24 fps)

1. Turn **ON** in order:
   1. **Wall B1 Gate Trace** first (confirm `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x941cf31e`, `armed=PASS telemetry_only` in log, or verify after Clip 1/2).
   2. **Route F YUV Trace** second (confirm `precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **~5 s**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Gate Trace** OFF second (`off_hook_raw=0x941cf31e`, `off_hook_after=0xb0044628`, matching `total_calls_drain1 == total_calls_drain2`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored`).
4. Fetch Clip 1 logs before Clip 2 (so logs are cleanly separated per clip, using `fetch_mod_log.py` — note `run_a7m3_ram_test.py --fetch-logs` omits the newer log paths):

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Same cold boot, shrink + hook (arm hook while `0x641ef4f4` is quiet)

1. Remain in the same cold boot, settled **Movie / Full Frame / XAVC S 4K 24p 100M**, with all Wall-A modules **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Gate Trace** first (arms while `0x641ef4f4` is still quiet at `0x00000002`).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **~5 s**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first (captures all 29 mid-REC words + shrink-armed OFF dumps including manager rows `0x14`/`0x15`/`0x1a`).
   2. **Wall B1 Shrink 2048 Minus H1** OFF second (stops the ~24 Hz open storm before restoring `.text`).
   3. **Wall B1 Gate Trace** OFF third (logs `off_hook_raw` at `0x63777824`, restores `0xb0044628`, drains 2×50 ms, verifies 260-B trampoline + 28-B slack, dumps header/latches/ring, zeroes `0x280` scratch).
5. Fetch Clip 2 logs before power-cycling:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

6. Decode both probe logs with `scripts/decode_yuv_probe.py`, retain `wall_b1_gate_trace.log` and `wall_b1_shrink2048_minus_h1.log` with both `route_f_yuv_probe.log` captures, and bring back all logs for `OPENGATE_HANDOFF_REPLY62.md`.

## Wave 125b — Two-clip `WallB1FunnelTrace` + `RouteFYuvProbe` capture

All pre-flight gates passed and match the cleared Reply 63 retarget to funnel `0x63930bc4` (`WallB1FunnelTrace.mod`). RAM-only; nothing is flashed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---|---|
| `MLV2.TAR` | 419,840 B | `fa29d8a9060964f3168fb1a5e1abacc624d9e0688bf373cf905739d535d8643e` |
| `libJit.so` | 17,116 B | `af626e935e0e018435ee39b4b974770b87804da37593b49da6d1c3934b4c1e28` |
| `WallB1FunnelTrace.mod` | 4,524 B | `f0a032a917ac188d995a43efbf7decc2fcd68c5d98742b99582bac9f430f716c` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do **not** change shooting modes while `Wall B1 Funnel Trace` is armed.
3. Confirm **Wall B1 Gate Trace** and all three Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF** (`Wall B1 Funnel Trace` shares `0x64695f00..0x6469617f` and is mutually exclusive with them).
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline (validates `0x63930bc4` hook & baseline selector counts)

1. Turn **ON** in order:
   1. **Wall B1 Funnel Trace** first (`precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x922cf165`, `trampoline_bytes=0x00000130`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **~5 s**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Funnel Trace** OFF second (`off_hook_raw=0x922cf165`, `off_hook_after=0x4ff0e92d`, matching `total_calls_drain1 == total_calls_drain2`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored`).
4. Fetch Clip 1 logs before Clip 2 using `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Same cold boot, shrink + funnel trace

1. Remain in the same cold boot, settled **Movie / Full Frame / XAVC S 4K 24p 100M**, with **Wall B1 Gate Trace** and all Wall-A modules **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Funnel Trace** first (arms while `0x641ef4f4` is still quiet at `0x00000002`).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **~5 s**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second (stops the ~24 Hz reopen storm before restoring `.text`).
   3. **Wall B1 Funnel Trace** OFF third (restores `0x4ff0e92d`, drains 2×50 ms, verifies 304-B trampoline + 48-B slack, dumps header + 4 `first_14_15` latches + 4 `rolling_ring` tuples, zeroes `0x280` scratch).
5. Fetch Clip 2 logs before power-cycling:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

6. Retain `wall_b1_funnel_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for decoding and `OPENGATE_HANDOFF_REPLY64.md`.

## Wave 126b — Two-clip `WallB1TeardownTrace` + `RouteFYuvProbe` capture

All pre-flight gates passed and match the cleared Wave 126b spec hooking `0x6393018c` (`FUN_6393018c`, `WallB1TeardownTrace.mod`). RAM-only; nothing is flashed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---|---|
| `MLV2.TAR` | 419,840 B | `fb3d7c020a0c705a116b8324b1d587a64179003a9d2cb02824eac144686975ec` |
| `libJit.so` | 17,116 B | `19491ab44dee14848cadff67b6d2ac8488f85da4d5835e775207c42485b0ec6a` |
| `WallB1TeardownTrace.mod` | 4,624 B | `f3323bc81a8804e012cf9cb3dd80574ded5cf6571953fad3c01cab74b89b5f48` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do **not** change shooting modes while `Wall B1 Teardown Trace` is armed.
3. Confirm **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, and all three Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF** (`Wall B1 Teardown Trace` reuses `0x64695f00..0x6469617f` and is mutually exclusive with them).
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline (validates `0x6393018c` hook & baseline teardown counts)

1. Turn **ON** in order:
   1. **Wall B1 Teardown Trace** first (`precheck_hook_raw=0x41f0e92d`, `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x9748f165`, `trampoline_bytes=0x00000140`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **~5 s**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Teardown Trace** OFF second (`off_hook_raw=0x9748f165`, `off_hook_after=0x41f0e92d`, matching `total_calls_drain1 == total_calls_drain2`, `trampoline_readback=PASS`, `unused_slack=PASS`, `status=PASS stock_restored`).
4. Fetch Clip 1 logs before Clip 2 using `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Same cold boot, shrink + teardown trace

1. Remain in the same cold boot, settled **Movie / Full Frame / XAVC S 4K 24p 100M**, with **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, and all Wall-A modules **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Teardown Trace** first (arms while `0x641ef4f4` is quiet at `0x00000002`).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **~5 s**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second (stops the ~24 Hz reopen storm before restoring `.text`).
   3. **Wall B1 Teardown Trace** OFF third (restores `0x41f0e92d`, drains 2×50 ms, verifies 320-B trampoline + 32-B slack, dumps header + 4 `first_14_15` latches + 4 `rolling_ring` tuples, zeroes `0x280` scratch).
5. Fetch Clip 2 logs before power-cycling:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

6. Retain `wall_b1_teardown_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for decoding and `OPENGATE_HANDOFF_REPLY65.md`.

## Wave 127b — Two-clip `WallB1MaskTrace` + `RouteFYuvProbe` capture

All pre-flight gates passed and match the cleared Wave 127b spec hooking `0x639301c8` inside `FUN_6393018c` (`WallB1MaskTrace.mod`, rebuilt via `k43` to clear `r10` on `.Lskip`). RAM-only; nothing is flashed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---|---|
| `MLV2.TAR` | 430,080 B | `3e051ce20fb487a7fc045fb09ca737ca8969749ad0729608cebfe092327a9811` |
| `libJit.so` | 17,116 B | `ac7066d2bcc15452a2a5d5dcb707cc6b5f3da11d5aea15105008c4012daf7187` |
| `WallB1MaskTrace.mod` | 4,764 B | `05b6190fa8a2c0075b3a19b91e5747c2724f6f84bb358ca4e47696da1af121f7` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do **not** change shooting modes while `Wall B1 Mask Trace` is armed.
3. Confirm **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, and all three Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF** (`Wall B1 Mask Trace` reuses `0x64695f00..0x6469617f` and is mutually exclusive with them).
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline (validates `0x639301c8` hook & bounded OFF drain)

1. Turn **ON** in order:
   1. **Wall B1 Mask Trace** first (`precheck_hook_raw=0xb92eb130`, `precheck=PASS stock_hook zero_0x280`, `trampoline_bytes=0x00000130`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **~5 s**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Mask Trace** OFF second (`off_hook_after=0xb92eb130`, bounded 50 ms quiescence poll logging `drain_polls`, `drain_first`, `drain_final`, `trampoline_readback_bytes=0x00000130`, `trampoline_readback=PASS`, `unused_slack=PASS`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`).
      - **Safety check before Clip 2:** Inspect `/tmp_bt/wall_b1_mask_trace.log` after Clip 1 fetch. If `drain_ok=FAIL`, the module intentionally sets `zero_window=SKIPPED_DRAIN_FAIL` and leaves the trampoline intact in RAM so any cached `B.W` stays safe — in that case, cold-boot before arming `Wall B1 Mask Trace` again (arm-time `zero_0x280` will block re-arming without a reboot).
4. Fetch Clip 1 logs before Clip 2 using `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Same cold boot (if Clip 1 `drain_ok=PASS`), shrink + mask trace

1. Remain in the same cold boot, settled **Movie / Full Frame / XAVC S 4K 24p 100M**, with **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, and all Wall-A modules **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Mask Trace** first (arms while `0x641ef4f4` is quiet at `0x00000002`).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **~5 s**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second (stops the ~24 Hz reopen storm before restoring `.text`).
   3. **Wall B1 Mask Trace** OFF third (restores `0xb92eb130`, runs bounded 50 ms quiescence poll until 3 consecutive reads match / up to 1500 ms, verifies 304-B trampoline + 48-B slack, dumps `header` + 4 `enter_14_15` latches + 4 `rolling_ring` tuples, zeroes `0x280` scratch only if `drain_ok=PASS`).
5. Fetch Clip 2 logs before power-cycling:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

6. Retain `wall_b1_mask_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for decoding and `OPENGATE_HANDOFF_REPLY66.md`.

## Wave 128b — Two-clip `WallB1WrapperTrace` + `RouteFYuvProbe` capture

All pre-flight gates passed and match the cleared Wave 128b spec hooking `0x638e62c0` (`FUN_638e62c0`, `WallB1WrapperTrace.mod` via `k46`, self-contained `336 B` Thumb-2 trampoline in `0x64696020..0x6469616f` with `16 B` zero slack). RAM-only; nothing is flashed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---|---|
| `MLV2.TAR` | 430,080 B | `da7d3043816ab1633b476c1f6de381c61c19dee64293317dfb1cd3c3cf20cdd5` |
| `libJit.so` | 17,116 B | `f30b83cd725e5678809910b7b54dcadb1196106f3c232ae67f8bca1478fc217d` |
| `WallB1WrapperTrace.mod` | 5,128 B | `88faaeccab311b2e3aff7b319c3f9e7ff012bffa310d7dd3284cebab87f1a0c9` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do **not** change shooting modes while `Wall B1 Wrapper Trace` is armed.
3. Confirm **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, **Wall B1 Mask Trace**, and all three Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF** (`Wall B1 Wrapper Trace` reuses `0x64695f00..0x6469617f` and is mutually exclusive with them).
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline (validates `0x638e62c0` hook, `active_r1_9 == 0`, & bounded OFF drain)

1. Turn **ON** in order:
   1. **Wall B1 Wrapper Trace** first (`precheck_hook_raw=0x43f8e92d`, `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x96aef1af`, `trampoline_bytes=0x00000150`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **~5 s**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Wrapper Trace** OFF second (`off_hook_raw=0x96aef1af`, `off_hook_after=0x43f8e92d`, bounded 50 ms quiescence poll logging `drain_polls`, `drain_first`, `drain_final`, `trampoline_readback_bytes=0x00000150`, `trampoline_readback=PASS`, `unused_slack=PASS`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`).
      - **Safety check before Clip 2:** Inspect `/tmp_bt/wall_b1_wrapper_trace.log` after Clip 1 fetch. If `drain_ok=FAIL`, the module sets `zero_window=SKIPPED_DRAIN_FAIL` and leaves the trampoline intact in RAM — in that case, cold-boot before re-arming `Wall B1 Wrapper Trace`.
4. Fetch Clip 1 logs before Clip 2 using `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Same cold boot (if Clip 1 `drain_ok=PASS`), shrink + wrapper trace

1. Remain in the same cold boot, settled **Movie / Full Frame / XAVC S 4K 24p 100M**, with **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, **Wall B1 Mask Trace**, and all Wall-A modules **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Wrapper Trace** first (arms while `0x641ef4f4` is quiet at `0x00000002`).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **~5 s**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second (stops the ~24 Hz reopen storm before restoring `.text`).
   3. **Wall B1 Wrapper Trace** OFF third (restores `0x43f8e92d`, runs bounded 50 ms quiescence poll up to 1500 ms until 3 consecutive reads match, verifies 336-B trampoline + 16-B slack, dumps `header`, `active_r1_9` `0..3`, and `burst_calls` `0..3`, zeroes `0x280` scratch only if `drain_ok=PASS`).
5. Fetch Clip 2 logs before power-cycling:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

6. Retain `wall_b1_wrapper_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for decoding and `OPENGATE_HANDOFF_REPLY68.md`.

## Wave 129 — Two-clip `WallB1ErrTrace` + `RouteFYuvProbe` capture

Offline build, Unicorn, repack, and gate checks passed for the `0x639383a4` error-return hook. The 308-byte self-contained Thumb-2 trampoline is installed at `0x64696020`; 44 bytes remain zero after it in the shared `0x280` scratch window. The module traces the RCV dataset caller, `SpicaApiExpandParam`, `SpicaApiExecute`, and other callers. RAM-only; this section is an operator plan and no camera run has been performed.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 440,320 B | `db6f48b451bd626055f50287b2234b34b703c9bff52a49be2074bbc210a1a97a` |
| `libJit.so` | 17,116 B | `9b0e288afca1448b1c36a0362f4419911989a9e2ee85014c73b250e4abc794ce` |
| `WallB1ErrTrace.mod` | 4,920 B | `dbb862d82e404171a24eaf0db2660104e5e555d05d27a46b03c406adc6136c42` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do not change shooting modes while `Wall B1 Err Trace` is armed.
3. Confirm **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, **Wall B1 Mask Trace**, **Wall B1 Wrapper Trace**, and all Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch 2304**, **Route F Stage 3B-2**) remain **OFF**. These modules share or overlap the scratch window used by `Wall B1 Err Trace`.
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline and hook reachability

1. Turn **ON** in order:
   1. **Wall B1 Err Trace** first (`precheck_hook_raw=0x22014b02`, `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x963cf15d`, `trampoline_bytes=0x00000134`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **about 5 seconds**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Err Trace** OFF second (`off_hook_after=0x22014b02`, bounded 50 ms quiescence drain, `trampoline_readback_bytes=0x00000134`, `trampoline_readback=PASS`, `unused_slack=PASS`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`). It logs the header, the first four tuples, and the last-four rolling ring.
      - **Safety check before Clip 2:** Inspect `/tmp_bt/wall_b1_err_trace.log` after fetching Clip 1. If `drain_ok=FAIL`, `zero_window=SKIPPED_DRAIN_FAIL` leaves the trampoline in RAM; cold-boot before re-arming because the all-zero arm-time guard will reject the remaining scratch contents.
4. Fetch Clip 1 logs before Clip 2 with `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Shrink plus error trace

1. If Clip 1 reports `drain_ok=PASS`, remain in the same cold boot and settled recording mode. Keep all modules listed in the preconditions **OFF**.
2. Turn **ON** in strict order:
   1. **Wall B1 Err Trace** first (confirm the stock hook and all-zero scratch prechecks pass).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **about 5 seconds**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second, stopping the reopen storm before restoring `.text`.
   3. **Wall B1 Err Trace** OFF third. It restores `0x22014b02`, polls every 50 ms until three equal reads or 30 polls, verifies the 308-byte trampoline and remaining zero slack, logs its header and both tuple banks, then clears the window only after a successful drain.
5. Fetch Clip 2 logs before power-cycling with the same `fetch_mod_log.py` command.
6. Retain `wall_b1_err_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for decoding and the next handoff.

## Wave 130b — Two-clip `WallB1SpicaRetTrace` + `RouteFYuvProbe` capture

Offline build, Unicorn verification, repack, and the 19 requested gates passed for the Spica API return hook at `0x63a45850`. The self-contained Thumb-2 trampoline is 312 bytes in `0x64696020..0x64696157`, with 40 bytes of zero slack after it in the shared `0x280` window. This section is an operator plan; no camera run was performed during the build.

### Verified artifacts and SHA-256 pins

Private bundle directory: `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 450,560 B | `60552024f8bb87509d3976dba7a8bb37181b39ae02edd4c4cd87315e4cd8499f` |
| `libJit.so` | 17,116 B | `626b4584cf6612c791f30556aaaa625c408a562b681e8f31a79835a59342690a` |
| `WallB1SpicaRetTrace.mod` | 5,248 B | `a417831cc09a9686d7443e43deaf61c43ec304b7d21d0347d9b6a324e2fb32ca` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |

### Preconditions (single cold boot)

1. Cold-boot the camera into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Do not change shooting modes while `Wall B1 Spica Ret Trace` is armed.
3. Keep **Wall B1 Gate Trace**, **Wall B1 Funnel Trace**, **Wall B1 Teardown Trace**, **Wall B1 Mask Trace**, **Wall B1 Wrapper Trace**, and **Wall B1 Err Trace** OFF. These reuse the `0x64695f00..0x6469617f` scratch window. Keep Wall-A modules **Route F Stage 3B-1b**, **VCD Patch 2304**, and **Route F Stage 3B-2** OFF as in the prior Wall-B trace runs.
4. Stage the repacked `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — Stock baseline and hook reachability

1. Turn **ON** in order:
   1. **Wall B1 Spica Ret Trace** first (`precheck_hook_raw=0x4c0eb57f`, `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x93e6f050`, `trampoline_bytes=0x00000138`, `armed=PASS telemetry_only`).
   2. **Route F YUV Trace** second (`precheck=PASS hook_stock scratch_zero`, `armed_hook=0x64696415`, `armed=PASS geometry_writes=0`).
2. Record **about 5 seconds**, then **STOP**.
3. Turn **OFF** in reverse order:
   1. **Route F YUV Trace** OFF first (`hook_after=0x63d5f031`, `scratch_zero`).
   2. **Wall B1 Spica Ret Trace** OFF second (`off_hook_raw=0x93e6f050`, `off_hook_after=0x4c0eb57f`, bounded 50 ms drain with at most 30 polls, `trampoline_readback_bytes=0x00000138`, `trampoline_readback=PASS`, `unused_slack=PASS`, `header_magic=PASS`, `drain_ok=PASS`, `status=PASS stock_restored`). It records the raw `r3` handle, caller LR, `r1` tag, exact nonzero `r2`, Spica manager flags, state, and packed `p0/p1` in first-four and rolling-ring tuples. The `r2 == 0` success path increments only `total_calls`.
      - **Safety check before Clip 2:** Fetch Clip 1 and inspect `/tmp_bt/wall_b1_spica_ret_trace.log`. If `drain_ok=FAIL`, `zero_window=SKIPPED_DRAIN_FAIL` means the scratch window was deliberately retained; cold-boot before re-arming because the all-zero arm-time guard will reject it.
4. Fetch Clip 1 logs before Clip 2 with `fetch_mod_log.py`:

   ```sh
   sudo /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/.venv/bin/python \
     /home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py
   ```

### Clip 2 — Shrink plus Spica return trace

1. If Clip 1 reports `drain_ok=PASS`, remain in the same cold boot and settled recording mode. Keep the precondition modules OFF.
2. Turn **ON** in strict order:
   1. **Wall B1 Spica Ret Trace** first (confirm the stock hook and all-zero scratch prechecks pass).
   2. **Wall B1 Shrink 2048 Minus H1** second (28-target shrink; leave H1 stock).
   3. **Route F YUV Trace** third.
3. Record **about 5 seconds**, then **STOP**.
4. Turn **OFF** in strict reverse order:
   1. **Route F YUV Trace** OFF first.
   2. **Wall B1 Shrink 2048 Minus H1** OFF second, stopping the reopen storm before restoring `.text`.
   3. **Wall B1 Spica Ret Trace** OFF third. It restores `0x4c0eb57f`, polls every 50 ms until three equal reads or 30 polls, verifies the 312-byte trampoline and trailing zero slack, logs the header and both tuple banks, and clears the window only after a successful drain.
5. Fetch Clip 2 logs before power-cycling with the same `fetch_mod_log.py` command.
6. Retain `wall_b1_spica_ret_trace.log`, `route_f_yuv_probe.log`, and `wall_b1_shrink2048_minus_h1.log` from both fetches for review.

## Wave 131b — Two-clip Spica 2048 fallback fix + error/YUV traces

The Path 1A module patches five aligned words on firmware page PA
`0x03a45000` / VA `0x63a45000`. It leaves the stock `(0x7c0, 0x870)`
1984x2160 case unchanged and routes `(0x7c0, 0x800)` 1984x2048 through the
special-case writes. This is an operator procedure only; Wave 131b built and
emulated the artifacts offline and did not arm a module or run a camera.

### Verified offline artifacts

Private bundle directory:
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 450,560 B | `e9c9488d08c7cda920c1616f556aa9c56f8a6b28799e95348df1777a242fef14` |
| `libJit.so` | 17,116 B | `8102152edcc6ecf398e808f48f308adf4891f58dca9bf0ca0136271c3dec77b9` |
| `WallB1Spica2048Fix.mod` | 2,600 B | `4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5` |

### Preconditions (one cold boot)

1. Cold-boot into settled **Movie / Full Frame / XAVC S 4K 24p 100M**.
2. Keep the other Wall B trace modules (**Wall B1 Gate Trace**, **Funnel
   Trace**, **Teardown Trace**, **Mask Trace**, **Wrapper Trace**, and **Spica
   Ret Trace**) OFF. Keep Wall-A modules (**Route F Stage 3B-1b**, **VCD Patch
   2304**, and **Route F Stage 3B-2**) OFF.
3. Stage the refreshed pack to RAM using the normal operator workflow:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo .venv/bin/python run_a7m3_ram_test.py --run
   ```

### Clip 1 — stock 1984x2160 baseline

1. Turn ON in order: **Wall B1 Spica 2048 Fix**, **Wall B1 Err Trace**, then
   **Route F YUV Trace**. Require the Spica fix log to show
   `precheck=PASS all_stock` and `armed=PASS`; require the other modules' usual
   stock-hook and scratch prechecks to pass.
2. Record about 5 seconds, then STOP. The Spica fix should leave the stock
   1984x2160 dimensions on the existing branch.
3. Turn OFF in reverse order: **Route F YUV Trace**, **Wall B1 Err Trace**,
   then **Wall B1 Spica 2048 Fix**. Require the Spica log to report
   `status=PASS stock_restored`; require the error tracer to report
   `drain_ok=PASS` before continuing. If its drain fails, cold-boot before
   re-arming it.
4. Fetch the logs before Clip 2 with `fetch_mod_log.py` and keep this fetch
   with the Clip 1 file.

### Clip 2 — 1984x2048 shrink and fallback fix

1. Stay in the same cold boot and settled recording mode. Turn ON in this
   order: **Wall B1 Spica 2048 Fix**, **Wall B1 Err Trace**, **Wall B1 Shrink
   2048 Minus H1**, then **Route F YUV Trace**. The shrink module must sit
   between Err Trace and the YUV probe in this sequence.
2. Record about 5 seconds, then STOP.
3. Turn OFF in strict reverse order: **Route F YUV Trace** → **Wall B1 Shrink
   2048 Minus H1** → **Wall B1 Err Trace** → **Wall B1 Spica 2048 Fix**.
   Require the shrink and Spica logs to report `status=PASS stock_restored`,
   and Err Trace to report `drain_ok=PASS`. If the drain fails, cold-boot
   before another arm.
4. Fetch the logs before power-cycling. Preserve both clips and the Clip 2
   logs (`wall_b1_spica_2048_fix.log`, `wall_b1_err_trace.log`,
   `wall_b1_shrink2048_minus_h1.log`, and `route_f_yuv_probe.log`) for review.

The operator log path for the new module is
`/tmp_bt/wall_b1_spica_2048_fix.log`. Fetching this path is included in
`scripts/fetch_mod_log.py`'s default list.

## Wave 132b — Archived procedure: Spica ISR trace with 2048 fix and YUV probe

**Historical build only.** `WallB1SpicaIsrTrace.mod` has been moved unchanged
to the sibling `components_archive/` directory and is not in the current
16-module pack. Wave 133b below replaces this trace in the current procedure.

`WallB1SpicaIsrTrace.mod` hooks the Spica epilogue at `0x63a45340`. It records
the already-computed `r5` status and guarded fields from the RAM object in
`r4`; it does not read a Spica MMIO register. The `0x280` scratch window at
`0x64695f00..0x6469617f` is shared with the earlier Wall B trace modules.
`WallB1Spica2048Fix` uses no scratch, and `RouteFYuvProbe` uses a disjoint
window, so those modules can be co-armed in the order below.
At the time of the Wave 132b build, the pack kept exactly 16 modules to fit
the loader's `cmp r3, #0xf` slot cap; older modules are stored under the
sibling `components_archive/` directory and are not packaged.

### Verified offline artifacts

Private bundle directory:
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 337,920 B | `639a3d1fef0c165f0bb0730ff93fa770e60a4f95ecfb245701db9eeb758abe32` |
| `libJit.so` | 17,116 B | `511aa607369b8900faa4fefa0bbdee04594e8f54df353f16d510eee207e4976f` |
| `WallB1SpicaIsrTrace.mod` | 5,400 B | `a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac` |
| `WallB1Spica2048Fix.mod` | 2,600 B | `4663e302853e7e7ff5cce2a98a3c21955bd38d38727771d8dde4ea1fa6aa50f5` |
| `WallB1Shrink2048MinusH1.mod` | 2,460 B | `f8122c3ee6eaa6f6f2712559ea32c56a709c42ef41caf8a2ca35875f640d742d` |
| `RouteFYuvProbe.mod` | 9,388 B | `2eeb59c4124dd279eefa1827f7221ca98b69172f91f6a9109950ee9dace026d6` |

The rebuilt TAR contains 16 `.mod` files (19 members including the 3 core
files). The 17 archived modules are outside `components/` and are not
loaded or displayed by this pack.

### Preconditions (one settled Movie 4K 24p 100M session)

1. Cold-boot into **Movie / Full Frame / XAVC S 4K 24p 100M** and wait for
   the camera to settle. Keep **Wall B1 Gate Trace**, **Funnel Trace**,
   **Teardown Trace**, **Mask Trace**, **Wrapper Trace**, **Err Trace**,
   **Spica Ret Trace**, and every other module using
   `0x64695f00..0x6469617f` OFF for both clips.
2. Keep Wall-A modules **Route F Stage 3B-1b**, **VCD Patch 2304**, and
   **Route F Stage 3B-2** OFF. **Route F YUV Trace** is safe to co-arm because
   its scratch range is disjoint.
3. Stage the refreshed pack to RAM with the normal operator workflow.

### Clip 1 — stock Spica geometry

1. Turn ON in this order:
   1. **Wall B1 Spica ISR Trace**. Require
      `precheck_hook_raw=0xbd384628`,
      `precheck=PASS stock_hook zero_0x280`,
      `armed_hook_raw=0x966ef050`, and `armed=PASS telemetry_only`.
   2. **Wall B1 Spica 2048 Fix**. Require its all-stock precheck and armed
      status to pass.
   3. **Route F YUV Trace**. Require its stock-hook and zero-scratch prechecks
      to pass.
2. Record about five seconds, then STOP.
3. Turn OFF in strict reverse order:
   1. **Route F YUV Trace**.
   2. **Wall B1 Spica 2048 Fix**; require `status=PASS stock_restored`.
   3. **Wall B1 Spica ISR Trace**; require
      `off_hook_after=0xbd384628`, `drain_ok=PASS`,
      `trampoline_readback=PASS`, `unused_slack=PASS`, and
      `status=PASS stock_restored`.
4. Fetch Clip 1 logs before Clip 2. If the ISR trace reports
   `drain_ok=FAIL` and `zero_window=SKIPPED_DRAIN_FAIL`, the scratch is kept
   for safety; cold-boot before another arm.

### Clip 2 — shrink plus Spica 2048 fix

1. If Clip 1 drained cleanly, remain in the same cold boot and settled mode.
2. Turn ON in this order:
   1. **Wall B1 Spica ISR Trace**.
   2. **Wall B1 Spica 2048 Fix**.
   3. **Wall B1 Shrink 2048 Minus H1** (leave H1 stock).
   4. **Route F YUV Trace**.
3. Record about five seconds, then STOP.
4. Turn OFF in strict reverse order:
   1. **Route F YUV Trace**.
   2. **Wall B1 Shrink 2048 Minus H1**; require stock restoration.
   3. **Wall B1 Spica 2048 Fix**; require `status=PASS stock_restored`.
   4. **Wall B1 Spica ISR Trace**; require the live hook restore, clean drain,
      trampoline/slack readbacks, and `status=PASS stock_restored`.
5. Fetch logs before power-cycling. Retain
   `wall_b1_spica_isr_trace.log`, `wall_b1_spica_2048_fix.log`,
   `wall_b1_shrink2048_minus_h1.log`, and `route_f_yuv_probe.log` for both
   clips.

The ISR log reports `total_calls`, per-channel success/error counts, four
write-once tuples, and a four-entry rolling ring. `r5_status=0xffffffff`
marks the error return. A zero `total_calls` means this epilogue was not
observed during the clip and points to an earlier completion-path stall; it
does not by itself identify which upstream stage stopped progress. The fetcher
includes `/tmp_bt/wall_b1_spica_isr_trace.log` in its default paths.

## Wave 133b — Current RCV ISR trace, Spica 2048 fix, and YUV probe procedure

`WallB1RcvIsrTrace.mod` replaces the archived `WallB1SpicaIsrTrace.mod` in the
current 16-module pack. It hooks `0x63a374d8`, reads no MMIO registers, and
uses the shared scratch window `0x64695f00..0x6469617f`. This window is
mutually exclusive with the Wall-B1 diagnostic traces listed in the Wave 132b
preconditions and with the three Wall-A modules. `WallB1Spica2048Fix`,
`WallB1Shrink2048MinusH1`, and `RouteFYuvProbe` are co-armable with this trace;
the YUV probe uses a disjoint scratch range.

### Current offline bundle pins

Private bundle directory:
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main`

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 337,920 B | `f0a478c0faf06558c2e1b2a105b97d5e6bf95aecc1f39a5e2d1f42dcf3195307` |
| `libJit.so` | 17,116 B | `30e2d36f3831a916cb6b9a37a75d8b8ec258972972bf50095dd82ad4efce85ad` |
| `WallB1RcvIsrTrace.mod` | 5,280 B | `0fb83b362485b907a0a2df9a1df2622881e9a61114056defe540578a7d675266` |
| archived `WallB1SpicaIsrTrace.mod` | 5,400 B | `a426073bad2fdce699de4cd5bbc370a0692559dec4a9bf4b87245a59157fbaac` |

The current TAR has exactly 16 `.mod` members. All 19 TAR files match their
same-named `components/` inputs byte-for-byte. The previous Spica trace hash
is unchanged in `components_archive/` and is not packed.

### Preconditions

1. Use one settled Movie / Full Frame / XAVC-S 4K 24p 100M session.
2. Keep `WallB1ErrTrace`, `WallB1SpicaRetTrace`, `WallB1MaskTrace`,
   `WallB1WrapperTrace`, `WallB1TeardownTrace`, `WallB1FunnelTrace`,
   `WallB1GateTrace`, the archived `WallB1SpicaIsrTrace`, and Wall-A modules
   OFF because they share or conflict with this scratch range.
3. `WallB1Spica2048Fix`, `WallB1Shrink2048MinusH1`, and `RouteFYuvProbe`
   can be co-armed in the order below. Stage the current pack through the
   normal operator workflow.

### Clip 1 — stock geometry

1. Turn ON in order: `WallB1RcvIsrTrace`, `WallB1Spica2048Fix`, then
   `RouteFYuvProbe`. For the RCV trace require
   `precheck=PASS stock_hook zero_0x280`, `armed_hook_raw=0x95a2f05e`, and
   `armed=PASS telemetry_only`.
2. Record about five seconds, then STOP.
3. Turn OFF in strict reverse order: `RouteFYuvProbe`,
   `WallB1Spica2048Fix`, then `WallB1RcvIsrTrace`. For the RCV trace require
   `off_hook_after=0x815df000`, `drain_ok=PASS`,
   `trampoline_readback=PASS`, `unused_slack=PASS`, and
   `status=PASS stock_restored`.
4. Fetch logs before Clip 2. If the trace reports
   `zero_window=SKIPPED_DRAIN_FAIL`, leave the retained scratch untouched and
   cold-boot before another arm.

### Clip 2 — shrink plus Spica 2048 fix

1. If Clip 1 drained cleanly, remain in the same settled session.
2. Turn ON in order: `WallB1RcvIsrTrace`, `WallB1Spica2048Fix`,
   `WallB1Shrink2048MinusH1`, then `RouteFYuvProbe`.
3. Record about five seconds, then STOP.
4. Turn OFF in strict reverse order: `RouteFYuvProbe`,
   `WallB1Shrink2048MinusH1`, `WallB1Spica2048Fix`, then
   `WallB1RcvIsrTrace`. Require each hook to restore stock and require the
   trace's clean drain, trampoline/slack readbacks, and
   `status=PASS stock_restored`.
5. Fetch `wall_b1_rcv_isr_trace.log`, `wall_b1_spica_2048_fix.log`,
   `wall_b1_shrink2048_minus_h1.log`, and `route_f_yuv_probe.log` for both
   clips. The fetcher includes `/tmp_bt/wall_b1_rcv_isr_trace.log` by default.

## Wave 134b — APL DMA ACK trace, Spica 2048 fix, and YUV probe

Wave 133b is historical. `WallB1RcvIsrTrace.mod` has moved unchanged into
`components_archive/`; it is mutually exclusive with the Wave 134b tracer
because both use `0x64695f00..0x6469617f`. `WallB1AplDmaIsrTrace.mod` hooks
the APL0/APL1 DMA status ACK at `0x637751cc`, reads no DMA MMIO register, and
uses only the shared scratch window. It is co-armable with
`WallB1Spica2048Fix`, `WallB1Shrink2048MinusH1`, and `RouteFYuvProbe`.

Current offline bundle pins:

| Artifact | Size | SHA-256 |
|---|---:|---|
| `MLV2.TAR` | 337,920 B | `5505ea1ce54876655b634db106c483e5e3f84e92dbb117b6d255420367b0aafc` |
| `libJit.so` | 17,116 B | `02e18f74318c7502d43ea3b0a4b668093fea93eebcef6537992c145a83e14531` |
| `WallB1AplDmaIsrTrace.mod` | 5,500 B | `239cc2040b84e89e1840350b191bf9e69c374969740ff3ab66ba4ba1044f883c` |
| archived `WallB1RcvIsrTrace.mod` | 5,280 B | `0fb83b362485b907a0a2df9a1df2622881e9a61114056defe540578a7d675266` |

The pack contains exactly 16 `.mod` files (19 TAR members). Every member
matches its `components/` input. All 34 pre-existing active and archived
module hashes were checked unchanged; the RCV trace is byte-identical to its
former active copy.

Use one settled Movie / Full Frame / XAVC-S 4K 24p 100M session. Keep all
other traces that use the shared scratch window OFF.

### Clip 1 — stock geometry

1. Turn ON in order: **Wall B1 APL DMA ISR Trace**, **Wall B1 Spica 2048
   Fix**, then **Route F YUV Trace**. Require the APL tracer to report
   `precheck=PASS stock_hook zero_0x280` and `armed=PASS telemetry_only`.
2. Record about five seconds, then STOP.
3. Turn OFF in strict reverse order: **Route F YUV Trace**, **Wall B1 Spica
   2048 Fix**, then **Wall B1 APL DMA ISR Trace**. Require the hook restore,
   clean drain, trampoline/slack readbacks, and
   `status=PASS stock_restored`.
4. Fetch the logs before Clip 2. If the trace reports
   `zero_window=SKIPPED_DRAIN_FAIL`, leave scratch intact and cold-boot before
   another arm.

### Clip 2 — shrink plus Spica 2048 fix

1. After a clean Clip 1 drain, turn ON in order: **Wall B1 APL DMA ISR
   Trace**, **Wall B1 Spica 2048 Fix**, **Wall B1 Shrink 2048 Minus H1**, then
   **Route F YUV Trace**.
2. Record about five seconds, then STOP.
3. Turn OFF in strict reverse order: **Route F YUV Trace**, **Wall B1 Shrink
   2048 Minus H1**, **Wall B1 Spica 2048 Fix**, then **Wall B1 APL DMA ISR
   Trace**. Require each restore and the trace's clean drain/readbacks.
4. Fetch `wall_b1_apl_dma_isr_trace.log`,
   `wall_b1_spica_2048_fix.log`, `wall_b1_shrink2048_minus_h1.log`, and
   `route_f_yuv_probe.log`. The fetcher includes the APL DMA trace log by
   default.
