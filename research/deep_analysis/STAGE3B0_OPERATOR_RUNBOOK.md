# Stage 3B-0 operator runbook — FF 4K24p XAVC-S

## Pipeline (binding)

Claude does the thinking, Codex does the doing. Disassembly, decompilation,
helper C, builds, and hash pinning are Codex's work. Experiment design,
evidence judgement, and verification stay with Claude. The operator runs the
camera.

## Artifacts

[Inferred] The byte sizes and SHA-256 values below were checked against the final built and staged files.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `RouteFStage3B0.mod` | 14,180 | `748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494` |
| `Step3ADump.mod` | 7,140 | `0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf` |
| `MLV2.TAR` | 337,920 | `fcbba12e7cf893aa8de57c1ab4bb0579fb9ef56a0dde5816d2ef866463fc171a` |

[Inferred] `RouteFStage3B0.mod` was rebuilt from the analysis repo; the staged
`Step3ADump.mod` remains byte-identical to K13's 7,140-byte pin. The private
repo's `build_custom_pack.py` staged and repacked the artifacts. Evidence:
packer output and SHA-256 verification. [Inferred] A direct local
`verify_bundle(Path("."))` check passed for `MLV2.TAR` and `libJit.so`; it did
not enumerate or contact USB devices.

## Pre-flight

[Inferred] The stack build and both Unicorn suites use the pinned interpreter shown in the commands below.

Use `/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python`
for the stack build and both Unicorn suites:

```sh
cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
python3 run_a7m3_ram_test.py --check

cd /home/brennan/a7iii-deep-analysis/research/deep_analysis
/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python -I /home/brennan/a7iii-deep-analysis/research/deep_analysis/step3a_dump_mod/build_step3a_dump.py --python /home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python
/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python -I /home/brennan/a7iii-deep-analysis/research/deep_analysis/step3a_dump_mod/test_step3a_dump_unicorn.py
/home/brennan/a7iii-deep-analysis/research/deep_analysis/open_gate_mod/.venv/bin/python -I /home/brennan/a7iii-deep-analysis/research/deep_analysis/route_f_stage3b0_mod/test_route_f_stage3b0_unicorn.py
```

[Inferred] The stack-gate command is the `build_step3a_dump.py` invocation
above; it enforces every measured path below 1,024 bytes, including both
`dump_rawblk` exits. Evidence: the builder's path table and build output.

[Inferred] **Pre-flight limitation:** `python3 run_a7m3_ram_test.py --check` was not run
for this handoff. [Inferred] In the local runner, `--check` loads the CT1
stack and then calls `stack["s2"].libusb_devices()` to enumerate USB devices
(`run_a7m3_ram_test.py`, lines 312–346); that conflicts with the standing
no-USB constraint. [Inferred] The private packer completed and direct local
bundle verification passed. The `--check` result remains **UNRESOLVED** until
it can be run in an environment where USB enumeration is authorized.

## Mandatory preparation

- [Inferred] If any Route-F mod ran earlier in this camera session, cold-boot the camera
  or pull the battery before arming 3B-0.
- [Inferred] After Stage 3A's mid-record reset, remove the SD card safely and
  run a card filesystem check (`fsck`) before this experiment. Evidence:
  `OPENGATE_HANDOFF_REPLY33.md:55` recommends a card check after the reset.
- [Inferred] The authoritative live pre-arm gate checks every byte in VA
  `0x64695d00..0x6469617f` (`0x480` bytes) before writing a stub or publishing
  any of the seven `.data` pointers. A clean window logs exactly
  `rfs3b0_precheck_zero=PASS (0x480 B)`; refusal logs the first dirty VA and
  byte value. Each log line is opened with `O_SYNC`, written, and followed by
  `fsync()`. Evidence: Route F source and Unicorn ordering checks.
- [Inferred] The checked window is `0x160` bytes larger than the
  `0x320`-byte region checked by Stage 3A. Evidence:
  `route_f_stage3a_mod/route_f_stage3a.c:57` and
  `route_f_stage3b0_mod/route_f_stage3b0.c:42`.
- [Inferred] The module accepts only `vfat`, `exfat`, or `msdos` `rw` mounts in
  `/proc/mounts` for the durable sink, and retains `/tmp_bt/mods/route_f_stage3b0.log`
  as a mirror. If no eligible mount can be opened, the mirror is marked
  `NON-DURABLE` and the log says it will not survive a reset. The camera's
  actual mount list and which path is on its SD card remain **UNRESOLVED — verify
  `/proc/mounts` on camera**.

## Camera sequence — Full-Frame 4K24p XAVC-S

[Inferred] The steps below are the operator sequence specified for this 3B-0 run.

1. From the private bundle repo, stage `MLV2.TAR` to RAM:

   ```sh
   cd /home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main
   sudo python3 run_a7m3_ram_test.py --run
   ```

   Omit `--yes` so the confirmation prompt is shown.

2. Toggle **only** `Route F Stage 3B-0` ON. `OpenGateProbe`, `LibmprTrace`,
   and every other Route-F mod stay OFF.
3. Exit Menu and confirm Standby Live View is clean.
4. [Inferred] Before pressing Record, read the first sink-choice line from the
   module log. Abort if it starts with `rfs3b0_sink=NON-DURABLE`, or if no
   sink-choice line can be read before recording. An instant reset then loses
   the mirror log, the precheck and arming proof, and every in-memory snapshot.
   The pre-record method for reading this file is not established by the
   current runbook and must be arranged before the camera run.
5. Record one **3-second Full-Frame 4K24p XAVC-S** clip. Do nothing else: no
   zoom, mode change, or S&Q/HFR; those run `Sequence_ShsMovie`, a different
   path.
6. While 3B-0 is still ON, toggle `Step 3A Dump` ON to capture live DRAM.
7. Toggle `Route F Stage 3B-0` OFF. [Inferred] OFF restores all seven `.data`
   pointers, logs the four disjoint `0x50`-byte slot blocks and the complete
   `0x40`-byte `P+0x7c` block (the `0x3c` copied bytes plus its four-byte latch
   flag), calls `fsync()`, and only then clears the cold code blobs. Evidence:
   source order and the OFF Unicorn test.
8. Fetch the volatile logs and the SD log, then inspect the clip:

   ```sh
   cd /home/brennan/a7iii-deep-analysis/research/deep_analysis
   sudo python3 scripts/fetch_mod_log.py /tmp_bt/mods/route_f_stage3b0.log /tmp_bt/mods/step3a_dump.log
   ffprobe -hide_banner -show_streams <clip>
   ```

   [Inferred] The fetch script's default path list now includes the Stage 3B-0
   log; this command names the two requested paths explicitly. Copy
   `<selected SD mountpoint>/route_f_stage3b0.log` from the card after the run.
   The selected mountpoint is only known from the camera's first
   `sink mount=` log line; its SD identity remains **UNRESOLVED** until checked
   on camera.

## Reset-survival limit

[Inferred] Stage 3A reset the camera body on Record press and erased its RAM
state and volatile logs. Evidence: `OPENGATE_HANDOFF_REPLY39.md:159`; this
handoff contains no new camera run. If the RTOS core triggers an instant reset
before the operator can toggle 3B-0 OFF, the four volatile DRAM snapshots will
likely still be lost. If the actual sink was a writable SD mount, its
`O_SYNC`/`fsync()` log should retain `rfs3b0_precheck_zero=PASS (0x480 B)` and
`rfs3b0_armed=7/7`; those two records are the planned evidence for Cause 4 and
the trigger for the two-slot bisect. SD persistence across the reset is not
hardware-verified yet.

## Outcome decision tree

- **Clean stock `3840x2160` clip plus logs:** [Inferred] Cause 4 is eliminated.
  Inspect the four disjoint slot counters (`0x64696000..0x6469613f`), live
  `Q = M + 0xb8c0`, active `elem` (`+0x08` Adr, `+0x0c` Size, `+0x10` W/H),
  `P+0x7c`, and DMM idx-4. Then proceed to Stage 3B-1:
  `ImolaCreateCh` only, `H=2304`, `ValidSize=3456x2160`.
- **Pre-arm refusal (`rfs3b0_precheck_zero=DIRTY`):** do not force it. Pull the
  battery/cold-boot, check the card, and retry.
- **Instant reset on Record press:** [Inferred] the volatile snapshots are
  expected to be lost. Read the surviving SD log for
  `rfs3b0_precheck_zero=PASS (0x480 B)` and `rfs3b0_armed=7/7`. If both are
  present on the verified SD sink, follow the planned Cause 4 branch and bisect
  `table[9] @ 0x64717b0c` slots 6/7 (`st3cch`) only; use two slots and drop
  `table[4] @ 0x6471792c`.
