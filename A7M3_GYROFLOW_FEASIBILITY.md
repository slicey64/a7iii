# A7 III FW 4.04 Gyroflow feasibility audit

## Verdict

**NOT PRACTICAL** for an internal camera-side Gyroflow source with the evidence available here. Linux userspace has digital-level notification/UI plumbing and small gyro-related metadata fields, but no identified raw, timestamped three-axis stream. The cached RTOS image contains gyro/IBIS diagnostic names, but no verified Linux-readable sample ring, sample-rate contract, or safe `/dev/mem` address. A7-specific hardware state and whether the named ACTSENS path is active remain unproven.

The most direct path is an external hotshoe IMU logger. An internal route would need more reverse engineering than a `.mod` that reads a known buffer.

## 1. Linux userspace surfaces

I scanned all 153 `.so` paths under `/home/brennan/a7iii/nflasha15_ext/lib/` (116 ELF objects; 37 linker-script/non-ELF entries) for gyro, IMU, accelerometer, angular, IBIS, level, pitch/roll/yaw, and RTMD/RTMF terms. No semantic RTMD/RTMF hook or raw XYZ gyro getter appeared. The only RTMD-regex matches were ordinary `StrtMdia` / `CrtMdTop` strings in `libObj.so`.

- **Digital-level control, not a sample getter:** `/home/brennan/a7iii/nflasha15_ext/lib/libObj.so` exports `InputService::startDigitalLevelNotify()` at ELF VMA `0x1139dd` (code/file offset `0x1139dc`, size `0x50`) and `stopDigitalLevelNotify()` at VMA `0x113a2d` (offset `0x113a2c`, size `0x50`). The start method sends opcode `3`, the stop method opcode `4`, to queue `0x012f0335`; neither returns sensor values. `/home/brennan/a7iii/nflasha15_ext/lib/viewUnified2.so` imports these and has the `PAS_WaterLeveling` widget. It also contains `MDT_0140_00_DIGITAL_LEVEL()` at file offset `0x720dd6` and `MDT_7126_00_GYROSCOPE_SENSOR()` at `0x7211b0`; these are menu/resource identifiers, not a motion-data transport.
- **Level worker:** `/home/brennan/a7iii/nflasha15_ext/lib/libdig_level.so` exports lifecycle entries `dig_level_init` (`0x4cf9`), `dig_level_sus` (`0x5039`), and `dig_level_res` (`0x5229`), with no named gyro/IMU getter. Its dynamic imports include OSAL queue functions and `atan2`, `sincos`, and `sqrt`, consistent with a level/inclination service rather than an XYZ angular-rate interface. No sampling rate or monotonic timestamp contract is exposed.
- **Gyro-named dataflow is metadata-sized:** `/home/brennan/a7iii/nflasha15_ext/lib/dataflowInfraFramework.so` exports `C_DataflowInfra_Entry_MovieQualityInfo::GetData_GyroInfo(unsigned char*)` at VMA `0x2374d` (Thumb code/file offset `0x2374c`). Disassembly reads one byte from object `+0x2c`. `GetData_GyroDataTiming(PIN_YC_IMAGE_OUT_CREATE_TIME*)` is at VMA `0x23713` (code/file offset `0x23712`) and copies eight bytes from object `+0x24`. Neither is an XYZ sample reader; the latter is tied by its type name to image-output timing, not per-sample gyro timestamps.
- **Calibration/configuration strings only:** `/home/brennan/a7iii/nflasha15_ext/lib/libInfraMediaCommon.so` has `C_GYRO_GAIN` at `0x33264`, `A_GYRO_SENS` at `0x36c54`, and `A_GYRO_FILTER_ADJ` at `0x3750c`; `/home/brennan/a7iii/nflasha15_ext/lib/libJiritsu.so` has corresponding strings at `0x10fdc`, `0x149cc`, and `0x15284`. These are not callable sample APIs. `libmpr.so`, `libmprctrl.so`, and `viewUnified2.so` expose no raw angular-rate getter in the scanned names.

So the only identifiable Linux surface relevant to orientation is the UI digital-level service. It may expose filtered inclination to Sony UI consumers, but this scan did not establish its rate or a plug-in-readable pitch/roll record. It is not sufficient evidence for Gyroflow's ≥100–500 Hz raw three-axis requirement.

## 2. RTOS / IBIS evidence

`/home/brennan/a7iii-deep-analysis/cache/av-cam.elf` is an ARM ET_REL wrapper with a single `.data` section (VMA base `0x635c6000`, size `0x1198578`, file offset `0x1e8`) and only the wrapper's four symbol-table entries; it has no internal function symbols. The adjacent 320 MB `av-cam-thumb.asm` is a linear disassembly of that blob. The cache image SHA-256 is `9909bec117b4cccd0687c8580b0457c3a581d5e90aeac6e68bb8ef79feb66be8`.

Relevant strings in the `.data` blob (offsets below are `.data`-relative; add `0x1e8` for ELF file offsets) are:

| Evidence | `.data` offset | ELF VMA | Interpretation |
|---|---:|---:|---|
| `[ACTSENS_R_I]: %s %d gyro x[%06d],y[%06d],z[%06d]` | `0x9aa811` | `0x63f70811` | Diagnostic format for three printed values |
| `api_get_gyro_act_sens_rsrc` | `0x9aa843` | `0x63f70843` | Diagnostic/API name lead; not a demonstrated Linux export |
| `[    LC->LENS] GyroStart` | `0x93dbfa` | `0x63f03bfa` | Explicit lens-control gyro path |
| `Gyro Data >>` / `gyro_sync_id` | `0x9b8f5e` / `0x9b8f3d` | `0x63f7ef5e` / `0x63f7ef3d` | Gyro-labelled algorithm/diagnostic data, not proof of sensor-origin samples |

The image also has internal steady-shot/mount-controller gyro diagnostic strings, including `KDGyro_AD_0` and `GyroPOS_IIR2_Dly2_0` (blob offset `0x940eb8`). These show gyro-related control/diagnostic code exists in the firmware, but not that it publishes raw body-gyro data to Linux. I found no named polling task, ≥100 Hz rate, per-sample timestamp, RTMD/RTMF hook, or shared-memory ring contract in the cached ELF/symbols. No safe Linux `/dev/mem` sample address or ownership/lifetime contract is established; arbitrary searching or reading cannot be considered compatible with IBIS or `av-cam` stability.

The RTOS artifact has useful reverse-engineering leads, but the evidence does not support a direct read-only `.mod` implementation. The names and diagnostic output alone do not identify units, sensor origin (body versus lens/algorithm), update rate, or timestamp alignment.

## 3. Prior art

- `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/docs/evidence/2169-avcam-motion-sample-matrices-and-signed-report-operands.md` and `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/docs/evidence/2731-avcam-discardctrl-decision-and-actsens-rows.md` explicitly analyze **ILCE-6400 FW 2.00**, not this A7 III image. That work verifies ACTSENS routines that read a shared three-halfword record at offsets `+0x91..+0x96`, use separate matrices at `+0xb4` / `+0xbd`, and condition reports on a flag at `+0xc7`. It does not establish physical units, sample origin, camera behavior, or rate, and those A6400 addresses must not be transplanted to FW 4.04.
- `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/docs/evidence/9838-libmpr-stock-xavc-muxer-ownership.md` documents an ILCE-6400 FW 2.00 QEMU recording whose MP4 contains a `meta` track with sample entry `rtmd`. This is useful recorder-path prior art, but the evidence uses modeled codec samples and does not establish that the payload contains Gyroflow-ready XYZ rates, the required cadence/timestamps, or an A7 III implementation.
- `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/docs/evidence/notes/2026-11-06-motion-sensor-findings.md` documents accelerometer-based digital-level math and gyro-labelled diagnostic leads on a separately surveyed camera. Its body identity is not stated in the note, so its live-state conclusions are not counted as A7 4.04 proof. It also says no working gyro logger or usable body-gyro stream was demonstrated.
- `prism-research` has offline investigation helpers `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/tools/research/gyro_firmware_xrefs.py` and `/home/brennan/a7iii-deep-analysis/ref_repos/prism-research/tools/research/capture_gyro_state.py`; I inspected but did not run them. No working Gyroflow `.gcsv` writer or A7-specific RTMD path was found in the requested `prism-mods`, `ZVE10-Plugin`, or `ZVE10-Astra-Public` trees.
- The existing A7 notes `/home/brennan/a7iii-deep-analysis/A7M3_404_HUD_SYMBOLS.md` and `/home/brennan/a7iii-deep-analysis/BIONZ_X_CFW_AUDIT.md` do not identify a gyro/IMU sample API.

## 4. Practical blockers and effort

The missing pieces are an A7 4.04 sensor-origin proof, a verified active sample source, raw three-axis angular velocity rather than UI inclination or transformed diagnostic values, a monotonic per-sample clock at the required rate, video-frame synchronization, and a safe RTOS-to-Linux delivery mechanism. If the ACTSENS or IBIS path is disabled or only lens/algorithm data, an RTOS hook cannot manufacture the missing body-gyro stream.

Estimate: **roughly 2–4 weeks of focused reverse engineering and camera validation** to determine whether an internal path can be made viable, with no guarantee it can. A patch would need to preserve IBIS timing and validate camera stability while adding sample capture and timestamped output. An external hotshoe logger (such as ESP32-S3 plus ICM-42688-P) is objectively the smarter starting point: it provides a direct sensor-to-sidecar design without changing camera control paths. It still needs rigid mounting, axis calibration, and video/logger time alignment.

## Scope

This was a static, read-only audit of the named assets and reference trees. No build, camera command, USB command, or access under `/home/brennan/a7iii-deep-analysis/pack` was performed.
