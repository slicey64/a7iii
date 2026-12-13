# Stage 3B-1 operator runbook — FF 4K24p XAVC-S

## Pipeline (binding)

Claude does the thinking, Codex does the doing. Disassembly, decompilation,
helper C, builds, and hash pinning are Codex's work. Experiment design,
evidence judgement, and verification stay with Claude. The operator runs the
camera.

## Artifacts

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `RouteFStage3B1.mod` | 14,112 | `8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2` |
| `Step3ADump.mod` | 7,140 | `0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf` |
| `MLV2.TAR` | 358,400 | `d88bec8c699aa3ae93bf348735e57a1fd1f567bf54ba43d7e2c1e13821204ef6` |
| `libJit.so` | 17,116 | `164e5cada58cc64eb686b3e5538d8b5b6732fdd4b1922f92b20509bb3a90599a` |

`Step3ADump.mod` is byte-identical in the analysis tree and staged bundle. The
private bundle pack was rebuilt and passed offline `verify_bundle(Path("."))`;
the runner's `--check` and `--run` commands were not executed in this preparation.

## What this pass isolates

[Proven-from-firmware] The 12 `config_start_param_avc` and `create_ch` words
target `3456x2304` (`0x09000d80`). Path-A temporarily sets only
`P + 0x9c` (`ValidSize`) to `3456x2160` (`0x08700d80`) for the original call,
then restores `0x08700f00`; `P + 0x94` (`CanvasSize`) remains
`0x08700f00`. The `libmpr.so` patch changes only `map_base + 0x85d7d4`
(`0x800b6370` to `0x800b6358`) and leaves `+0x85d7d8` stock at
`0x6307f44f`.

[Proven-from-firmware] The module publishes only the four `.data` pointers at
`0x646a8650`, `0x646a865c`, `0x646a8680`, and `0x64717b58`, and changes no
DMM, Slot-1, or `0x63e08b3c/0x63e08b4c` word. The queue trampoline changes only
`elem + 0x10`; `elem + 0x08` (`Adr`) and `elem + 0x0c` (`Size`) are not written.
Wave 84 measured both queue fields as zero on live stock 4K24p.

[Proven-from-firmware] A build-time precheck refuses unless all 12 firmware
words, all four pointers, `libmpr.so + 0x85d7d4`, the untouched next word
`+0x85d7d8`, and all `0x380` bytes of `0x64695d00..0x6469607f` have the
expected pre-images. A dirty final byte at `0x6469607f` refuses before writes.

## Single-pass camera sequence

[Inferred] Wave 84's log comparison attributes the zeroed `s3a_timing` fields,
the wiped REC `pintab` row, frozen `st3vsy[7]`, and restored RTOS `.data`
vtables to the intermediate USB service-mode fetch. Evidence: `FINDINGS.md`,
Wave 84, subsection “CORRECTED — `s3a_timing` is NOT dead”; `OPENGATE_HANDOFF_REPLY41.md`.
Therefore do not fetch logs between arming and turning `Step 3A Dump` ON.

1. Cold boot or pull the battery to start with fresh RTOS state.
2. From the private bundle repository, the operator runs:

   ```sh
   sudo python3 run_a7m3_ram_test.py --run
   ```

3. In Full-Frame 4K24p XAVC-S, toggle **only `Route F Stage 3B-1` ON**.
   Confirm clean Standby Live View.
4. Read the new `rfs3b1_` sink line. **Abort if it says**
   `rfs3b1_sink=NON-DURABLE reason=no_removable_sd_mount`.
   If so, immediately toggle Stage 3B-1 OFF to restore the patch state, record
   no clip, and stop. Continue only when the line names the removable SD mount
   and source.
5. Record a 3-second clip.
6. While Stage 3B-1 is still ON, toggle **`Step 3A Dump` ON**.
7. Toggle **`Route F Stage 3B-1` OFF**.
8. Fetch logs exactly once with `fetch_mod_log.py`, then inspect the clip with
   `ffprobe`. Confirm `s3a_timing` returns `sig=PASS`.

Expected successful arm lines (exact):

```text
rfs3b1_precheck=PASS
rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1
```

The successful sink line has the form `rfs3b1_sink mount=<SD mountpoint>
source=<SD device> fs=<vfat|exfat|msdos> opts=<mount options>`. The actual A7 III
SD source and mountpoint remain unobserved until the operator reads that line.

After OFF, check the raw queue snapshot. A successful rewrite emits a line of
this form (the first word may be `08700f00` or `08700d80`):

```text
rawblk st3cch6 64696050 <pre_wh> 09000d80 00000001 1337d001
```

## Outcome tree

- A clean `3456x2160` MP4 plus `rewrite_count=1` and
  `post_wh=0x09000d80` is **Wall A PASS**. Advance to Stage 3B-2, out-of-mode
  Option A: DMM idx-4 `3456x2304`, with `P + 0x94` and `P + 0x9c` both
  `0x09000d80`.
- A reset or record refusal, with zero YC overrun and
  `rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1`, means either
  `ImolaCreateCh` / `vcd_firmware.bin` rejected `H = 2304`, or
  `ImolaEncStart` rejected `ValidSizeY = 2160` against `CreateCh_H = 2304`.
  Compare `w0..w15` with the `st3cch[6]` queue snapshot before choosing whether
  to test `0x63e08b3c/0x63e08b4c` or close Wall A.
- Any `NON-DURABLE` sink line is an abort: no clip should be recorded for this
  experiment because the log is not on a verified removable SD mount.

## Limits

[UNRESOLVED] Offline build and Unicorn checks cannot establish whether the
camera accepts `H = 2304`, whether the encoder accepts this `ValidSize`, whether
the camera records a clean clip, or which mount path on this body is the SD
card. The operator's single-pass log and MP4 are required to decide Wall A.
