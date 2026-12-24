# Codex Brief k13b — tighten the Stage 3B-0 log-sink mount filter, add the missing fetch path

The reviewer's pre-camera check on `route_f_stage3b0.c:539-611` has **already been performed**
(by Claude, read-only). The verdict is **REBUILD NEEDED**: the filter is indiscriminate. Do not
re-do the inspection — §1 records what was found. Your job is the fix, the rebuild and the repack.

## 0. Operating rules

- Do NOT run `git commit`, `git push`, `sudo`, or any USB/camera command.
- Do NOT touch `FINDINGS.md`, any `OPENGATE_HANDOFF*.md`, or any unrelated mod.
- Change only what §2 and §3 name. Print verbatim output, exact sizes and SHA-256 digests.
- Keep the module **read-only with respect to DRAM**: this fix touches only the log sink.

## 1. What the inspection found (do not re-derive)

**(a) `ignored_fs()` at `route_f_stage3b0.c:458-464` is a denylist of pseudo/volatile
filesystems only:**

```c
return c_equal(fs, "tmpfs") || c_equal(fs, "rootfs") ||
       c_equal(fs, "proc") || c_equal(fs, "sysfs") ||
       c_equal(fs, "devtmpfs") || c_equal(fs, "devpts") ||
       c_equal(fs, "ramfs");
```

It does **not** exclude `jffs2`, `ubifs`, `yaffs2`, `ext2/3/4` or `squashfs` — i.e. every
filesystem Sony internal flash actually uses. `resolve_log_sink` (`:539-611`) then walks
`/proc/mounts` in file order and accepts the **first** non-pseudo mount carrying the `rw`
option, via `try_mount_log` (`:531-537`). Root (`/`) is correctly deferred to a last-resort
fallback, but a non-root internal-flash mount such as `/setting` or `/var` is **not** deferred
and will be selected ahead of the SD card. This is an allowlist by omission. The reviewer's
case 2 applies.

**(b) `scripts/fetch_mod_log.py` does not fetch this module's log.** Its path list (`:24-33`)
carries `route_f_stage2/2a/2b/3a`, `route_f_canary`, `libmpr_trace`, `step3a_dump`,
`libmpr_enum`, `open_gate_probe` and `mod_loader` — but **not**
`/tmp_bt/mods/route_f_stage3b0.log`.

**(c) The SD mount path is `UNRESOLVED — not in repo logs`.** Neither this repo nor
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main/camera_logs` contains
a `/proc/mounts` capture, a `/dev/mmcblk*` reference, or any observed `vfat`/`exfat` mount. The
`/av*` hits in the tree are `av-cam.bin` / `av_command_*` filenames, not mountpoints.

## 2. Task A — tighten the filter by filesystem **type**, not by path prefix

**Design constraint, and the reason this is not a path allowlist.** Because (1c) leaves the
mountpoint unknown, a path-prefix allowlist (`/mnt/sd*`, `/media/*`, …) could fail to match the
real SD mount and silently fall through to the `/tmp_bt/mods/route_f_stage3b0.log` mirror. That
mirror is **not durable** — the code itself distinguishes the `durable` sink from the `mirror`,
and `/tmp_bt` does not survive a reset. Silently landing there would destroy exactly the
reset-survival proof (`precheck_zero=PASS` + `armed=7/7`) that the sink exists to preserve.

So gate on **filesystem type**, which is knowable a priori: the camera must write XAVC-S `.MP4`
files that a host card reader can mount, so the card is FAT-family with near-certainty.

1. Add an **allowlist** predicate (e.g. `removable_fs()`) accepting **only** `vfat`, `exfat`
   and `msdos`. Use it in `try_mount_log` and in the `resolve_log_sink` scan in place of the
   bare `!ignored_fs(...)` test, so **only** a FAT-family `rw` mount can become the durable
   sink.
2. Keep `ignored_fs()` as a second, independent rejection (belt and braces); do not delete it.
3. **Drop the root (`/`) fallback entirely for the durable sink.** Under a type allowlist, root
   on these bodies will never be FAT; leaving the branch in only invites an internal-flash
   write. If you keep it, it must pass `removable_fs()` too — state which you chose and why.
4. **Fail loudly, not silently.** When no FAT-family `rw` mount is found, the module must still
   open the `/tmp_bt` mirror, but `emit_sink_choice` (`:622`) must say **explicitly** that the
   sink is non-durable and will not survive a reset — e.g.
   `rfs3b0_sink=NON-DURABLE path=/tmp_bt/mods/route_f_stage3b0.log why=no vfat/exfat/msdos rw mount in /proc/mounts`.
   The operator has to be able to read that line **before** pressing Record and abort.
5. Keep the existing emitted detail (chosen mountpoint, source, fstype, options) so the log
   records which card it wrote to.

## 3. Task B — add the missing fetch path

Add `/tmp_bt/mods/route_f_stage3b0.log` to `scripts/fetch_mod_log.py`'s path list. Check
`run_a7m3_ram_test.py`'s `FETCH_LOG_PATHS` in
`/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` for the same gap and
report it; fix it there too if that file is writable, otherwise report it as a needed edit.

## 4. Task C — rebuild, re-verify, repack, update the runbook

Run all of these and print the output verbatim. Use
`$DOCS/open_gate_mod/.venv/bin/python` (the only env with `pyelftools` **and** `capstone`;
`$DOCS` = `/home/brennan/a7iii-deep-analysis/research/deep_analysis`):

1. `build_route_f_stage3b0.py` — including the ELF relocation gate. A new `static const`
   string table can introduce `R_ARM_ABS32` relocations: K13's first `.rodata` attempt failed
   with `FORBIDDEN RELOCS [2,2,2,2,2,2]` and needed inline bytes rather than pointers. Expect
   and check for this.
2. `test_route_f_stage3b0_unicorn.py` — all **8/8** groups must still pass. Add or extend a
   case covering the new filter: a `/proc/mounts` fixture offering an internal-flash `rw` mount
   (`jffs2` or `ubifs`) **before** a `vfat` mount must choose the `vfat` one; a fixture with no
   FAT mount must emit the `NON-DURABLE` line.
3. The geometry-constant scan: zero `0x09000d80`, `0x08700cc0`, `0x08700d80`, `0x85d7d4`,
   `libmpr`.
4. `build_custom_pack.py` and `verify_bundle(Path("."))` in the private repo, to repack
   `MLV2.TAR` with the rebuilt module. `Step3ADump.mod` is unchanged — confirm its digest still
   reads `7140 B / 0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf`.
5. Update the artifact table in `$DOCS/STAGE3B0_OPERATOR_RUNBOOK.md` with the new
   `RouteFStage3B0.mod` and `MLV2.TAR` sizes and digests.
6. Add a step to the runbook's camera sequence, **between arming and recording**: read the
   `rfs3b0_sink=` line and **abort if it says `NON-DURABLE`**, because in that state an instant
   reset on Record press loses every snapshot *and* the arming proof.

## 5. Deliverable

Print verbatim, in this order:

1. The final `route_f_stage3b0.c` lines covering `ignored_fs`, `removable_fs`, `try_mount_log`
   and `resolve_log_sink`, with line numbers.
2. The `scripts/fetch_mod_log.py` diff, and the `FETCH_LOG_PATHS` finding from the private repo.
3. The relocation-gate result, the full `8/8` Unicorn summary including the two new filter
   cases, and the geometry-constant scan result.
4. Final `RouteFStage3B0.mod` and `MLV2.TAR` byte sizes and SHA-256 digests, plus confirmation
   `Step3ADump.mod` is byte-identical to K13's.
5. Confirmation the runbook's artifact table and the new abort-on-`NON-DURABLE` step are written.
6. Anything still `UNRESOLVED` before the camera run.

Do **not** write a new `OPENGATE_HANDOFF_REPLY*.md`; this is a focused fix, and its deliverable
above is what gets relayed.
