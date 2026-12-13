# Stage 3B-1b operator runbook — FF 4K24p XAVC-S

## Scope

This is a one-hook probe for `ImolaCreateCh` at full `3840` width. The module
changes the queue element's `elem + 0x10` from `3840x2160`
(`0x08700f00`) to `3840x2304` (`0x09000f00`). It publishes only
`st3cch[6]` at VA `0x64717b58` / PA `0x04717b58`. The firmware's
`config_start_param_avc` and `create_ch` values, `libmpr.so`, all three
`vt_sfmc_timing` hooks, `st3cch[7]`, `st3vsy[6]`, `st3vsy[7]`, DMM idx-4,
and Slot 1 remain untouched.

The scratch block is at VA `0x64696000..0x6469605f` and lies inside the
existing `Step 3A Dump` `st3b0` snapshot range. ON writes magic
`0x13373b1b`; a successful queue rewrite records `pre_wh`, `post_wh`,
`rewrite_count`, and sentinel `0x1337d001` at offsets `0x50..0x5c`.

## Artifacts

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `RouteFStage3B1b.mod` | 7,460 | `d26ae24c633f8e5eb26aab2d747419aad034da9648eb35b52290e958d5d43d3e` |
| `Step3ADump.mod` | 7,140 | `0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf` |
| `RouteFStage3B0.mod` | 14,180 | `748dcf068310142c882421960f0b80e0607e1491ec859eb61feffbce7c0b8494` |
| `RouteFStage3B1.mod` | 14,112 | `8eb5e85191fef5592430046fda2c6900f36756e117f64167aaf0af34f0e4f4c2` |
| `MLV2.TAR` | 358,400 | `2fad21cad3dd7f4e01285c36e37fbfd570bf96fca8d43a7ae570cde974a3c579` |
| `libJit.so` | 17,116 | `da691b0d9b6787a189d55f08d860350bd8fa2c6ed0aed7a636d2e63d64cb8e05` |

The staged bundle was rebuilt with `build_custom_pack.py` and checked offline
with `verify_bundle(Path("."))`. The camera runner's `--check` and `--run`
commands are not part of offline preparation.

## Single-pass camera sequence

1. Cold boot the camera, or remove the battery for 10 seconds, before starting
   so the RTOS state and the cold `.bss` window are fresh.
2. Deploy `MLV2.TAR` from the private bundle repository:

   ```sh
   sudo python3 run_a7m3_ram_test.py --run
   ```

3. Select Movie mode, Full Frame 4K24p XAVC-S. In the mod menu, toggle **only
   `Route F Stage 3B-1b` ON**. Exit the menu and verify clean Standby Live View.
4. Press Record and record for 3 seconds. Do not perform an intermediate USB
   log fetch during this sequence.
5. While `Route F Stage 3B-1b` is still ON, toggle **`Step 3A Dump` ON**.
6. Toggle **`Route F Stage 3B-1b` OFF**. OFF restores the pointer first, writes
   the six four-word scratch snapshot lines, fsyncs the log, then clears only
   the 256-byte trampoline while preserving scratch.
7. Fetch logs once, after both toggles:

   ```sh
   sudo python3 scripts/fetch_mod_log.py
   ffprobe -hide_banner -show_streams <clip>
   ```

`rfs3b1b_sink=NON-DURABLE reason=no_removable_sd_mount` is expected in Movie
Standby because the RTOS owns the SD card then. It is not an abort condition;
the module still writes its mirror log to `/tmp_bt/mods/route_f_stage3b1b.log`
with `O_SYNC` and fsyncs every line. The abort condition is the camera remaining
frozen at `STBY` for more than 10 seconds after Record is pressed. Recover from
that freeze with a 10-second battery pull.

Expected arm line:

```text
rfs3b1b_armed=1/1 target=3840x2304 (0x09000f00)
```

After the single fetch, inspect the `Step 3A Dump` scratch snapshot at
`0x64696000`. A successful rewrite has magic `13373b1b`, `hits=1`,
`pre_wh=08700f00`, `post_wh=09000f00`, `rewrite_count=00000001`, and
`sentinel=1337d001`. The four scratch words at `0x64696050..0x6469605c`
appear in a line such as:

```text
rawblk st3cch6 64696050 08700f00 09000f00 00000001 1337d001
```

## Outcome tree

- A clean `3840x2160` clip with `rewrite_count=1` and
  `post_wh=0x09000f00` is **Wall A (`ImolaCreateCh H=2304` at full `3840`
  width) PASS**. Proceed to Stage 3B-2: coherent out-of-mode DMM idx-4 with
  `CanvasSize`, `ValidSize`, and `EncOpen` aligned.
- A freeze at `STBY` lasting more than 10 seconds after Record on this one-hook
  module isolates the failure to `ImolaCreateCh(3840x2304)`. The next bisect is
  `3840x2176` (`+1` MB row), separating an `H=2160` gate from a `32,400`-MB
  pool cap.

## Offline limits

The build and Unicorn suite validate the pinned firmware pre-image, write
ordering, queue guards, and trampoline behavior. They cannot establish whether
the camera accepts `H=2304`, records a clean clip, or freezes at `STBY`; the
single-pass camera log and clip decide Wall A.
