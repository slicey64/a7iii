# Wave 123b — cold-window gate stops the build (2026-12-15)

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does
the doing. This report records Codex's read-only firmware checks and gate
execution. Experiment design, evidence judgement, and verification stay with
Claude.

## Result

- **[Inferred]** Track 1 **FAILS**, so the required stop condition applies and
  neither module was built. Track 2 **PASSES**. Evidence: the two read-only
  confirm-gate results below and the task's “any referenced address => STOP”
  rule.
- **[Proven-from-firmware]** `gotxref.scan` found a reference into the
  proposed window: function `0x63a873ec`, loader `0x63a87436`, slot
  `0x6475410c`, static value `0x646961a0`. That value lies inside
  `0x64695f00..0x646962ff`. Evidence: `gotxref.py` scan of the pinned image.
- **[Proven-from-firmware]** The same scan found a reference into the
  `RouteFYuvProbe` window: loader `0x63a87426`, slot `0x6475cd2c`, static
  value `0x646963a0`, inside `0x64696300..0x646964ff`. Candidate and probe
  slot-address hit counts were zero; these are value references. Evidence:
  `gotxref.py` scan of the pinned image.
- **[Proven-from-firmware]** The proposed `0x400` candidate range is all zero
  in the static image and lies inside the stated zero-fill range
  `0x64045400..0x64696c00`. Evidence: byte check against the pinned image.
- **[Proven-from-firmware]** The nearest PIC-referenced base reported below the
  candidate is `0x64695310`; its single byte read and single byte write are at
  offset zero, so the reported extent does not reach the candidate window.
  Evidence: `picxref.py base 0x64695310`, formation site `0x63c0b7e8`.
- **[Inferred]** The existing `picmap.json` reports no PIC target entries in
  either window, but the fresh full `picmap.scan` attempt did not complete.
  This is not recorded as a fresh PIC-map pass. Evidence: Track 1 command
  record.
- **[Proven-from-firmware]** On the code-2 and code-4 paths, the branches at
  `0x63776ecc` and `0x63776eda` bypass every listed code-0 `r7`/`r8` rewrite;
  `r7` therefore remains the validated handle at `0x63777824` for `r5=2/4`.
  The conditional call through `0x63777820` to logger `0x6396abc0` preserves
  `r6`/`r7` and leaves `r8` untouched. Evidence: `functions.json` CFG spans
  and static Thumb/ARM instruction review of the pinned image, including the
  logger's direct helpers and AAPCS call paths.
- **[Inferred]** No build followed the failed Track 1 gate. The YUV probe
  source/decoder were not changed; no `WallB1GateTrace.mod` was produced; no
  trampoline or OFF path was tested in Unicorn. Evidence: the stop rule and
  this pass's command record.

## Artifact baseline

- **[Inferred]** No new `.mod` hashes or refreshed bundle digest exist for
  Wave 123b. The current standalone `RouteFYuvProbe.mod` is 8,284 bytes,
  SHA-256 `e9bf4e75e6748054dd6339b35362a2ab855d22a9b813b9d89f9ca7a13aa178aa`;
  it is the pre-existing artifact, not the requested fix. Evidence: local file
  hash and absence of a build.
- **[Inferred]** The unchanged current `MLV2.TAR` is 409,600 bytes, SHA-256
  `890950ef92f999b6f193eccf93435059d05838698d6221dd3888e39e6e37b25c`.
  Its existing `RouteFYuvProbe.mod` member byte-matches that pre-existing
  standalone artifact; it has no `WallB1GateTrace.mod` member. Evidence:
  read-only archive digest and member comparison.
- **[Inferred]** The pre-existing module and bundle baseline do not satisfy
  the requested new build/pinning result. They are recorded only to identify
  what remains on disk; the bundle was not modified.

## Required gate suite

**[Inferred]** All 17 mandated offline selftests passed with `FW` set to the
pinned `av-cam.bin`; command outputs are saved in `/tmp/wave123b_gate_suite/`.
Evidence: per-command exit status and selftest output.

| Gate | Result |
|---|---:|
| **[Inferred]** `wave40.py selftest` | **[Inferred]** PASS — 47/47 |
| **[Inferred]** `wave45.py selftest` | **[Inferred]** PASS — 26/26 |
| **[Inferred]** `wave47.py selftest` | **[Inferred]** PASS — 16/16 |
| **[Inferred]** `wave48.py selftest` | **[Inferred]** PASS — 34/34 |
| **[Inferred]** `wave51.py selftest` | **[Inferred]** PASS — 22/22 |
| **[Inferred]** `wave52.py selftest` | **[Inferred]** PASS — 29/29 |
| **[Inferred]** `wave53.py selftest` | **[Inferred]** PASS — 15/15 |
| **[Inferred]** `wave55.py selftest` | **[Inferred]** PASS — 21/21 |
| **[Inferred]** `wave49.py selftest` | **[Inferred]** PASS — 37/37 |
| **[Inferred]** `wave50.py selftest` | **[Inferred]** PASS — 33/33 |
| **[Inferred]** `wave54.py selftest` | **[Inferred]** PASS — 35/35 |
| **[Inferred]** `linux/rt_table.py --selftest` | **[Inferred]** PASS — 37/37 |
| **[Inferred]** `linux/diff_dump.py --selftest` | **[Inferred]** PASS |
| **[Inferred]** `linux/extract_result.py --selftest` | **[Inferred]** PASS — 6/6 |
| **[Inferred]** `m3og.py --selftest` | **[Inferred]** PASS — 0 failed |
| **[Inferred]** `wave56.py selftest` | **[Inferred]** PASS — 35/35 |
| **[Inferred]** `scripts/trace_rt_t14_selector.py selftest` | **[Inferred]** PASS — 66/66 |

## Limits and pending operator sequence

- **[Inferred]** This pass cannot show which live path reaches `0x63777824`,
  whether `[seq+0xd64]` is stale at runtime, whether the probe's repeated page
  mappings caused the reported `EBADF`, or how either proposed module behaves
  during recording. No module was built, armed, or run on a camera. Evidence:
  static-only gates and absence of camera/runtime data.
- **[Inferred]** The requested sequence remains pending a newly cleared
  scratch window and successful build. Clip 1: stock plus hook; ON hook while
  `0x641ef4f4 == 2`, then probe; OFF probe, then hook. Clip 2: shrink plus
  hook; ON hook while `0x641ef4f4 == 2`, then shrink, then probe; OFF probe,
  then shrink, then hook. Do not use the current artifacts for these clips.
  Evidence: task-specified sequence and this pass's failed gate.
- **[Inferred]** Nothing was armed; no camera, service mode, USB, or `sudo` was
  used; no firmware or live `.text` was modified; and no commit was made.
  Evidence: read-only confirm-gates and offline selftests only.
