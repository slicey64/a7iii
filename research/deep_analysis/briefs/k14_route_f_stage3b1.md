# Codex Brief k14 — Build `RouteFStage3B1.mod` (ImolaCreateCh-only `H=2304`, `ValidSize=3456x2160`) and `STAGE3B1_OPERATOR_RUNBOOK.md`

Source: the external reviewer's answer to `OPENGATE_HANDOFF_REPLY41.md`, after auditing the raw
3B-0 camera logs. Transcribed with **path corrections** (§0.1) and with **every patch address
pre-verified by Claude against the pinned binaries** (§0.2) — do not re-derive those.

## 0. Operating rules

- Do NOT run `git commit`, `git push`, `sudo`, or any USB/camera command. **Do NOT run
  `run_a7m3_ram_test.py --check` or `--run`** — `--check` is not USB-free: `:312-316` loads the
  CT1 stack and `:341-346` calls `stack["s2"].libusb_devices()`. Use offline
  `verify_bundle(Path("."))` only.
- Do NOT modify `FINDINGS.md`, any `OPENGATE_HANDOFF*.md` (except **writing**
  `OPENGATE_HANDOFF_REPLY42.md`), `step3a_dump_mod/`, `route_f_stage3b0_mod/`, or any prior mod
  (`RouteFStage2*`, `RouteFStage3A`, `OpenGateProbe`, `LibmprTrace`, `RouteFCanary`).
  **`Step3ADump.mod` must stay byte-identical** at `7,140 B` /
  `0b5ffa2ee1f1040f8717274d26a788bc985284e36779ccc33f20ca5035d876cf` — its `st3b0` range already
  covers `0x64696000..0x6469617f`.
- Create a new self-contained `research/deep_analysis/route_f_stage3b1_mod/`:
  `route_f_stage3b1.c`, `build_route_f_stage3b1.py`, `test_route_f_stage3b1_unicorn.py`, `README.md`.
- Print verbatim command output, exact sizes, SHA-256 digests, disassembly and Unicorn pass lines.
  Mark anything not locally verifiable `UNRESOLVED`. Do **not** tag your own actions `[Inferred]`;
  that tag means "plausible, not confirmed" about *firmware*, and misusing it reads as though
  nothing was verified.

### 0.1 Corrected paths and interpreter — pinned, do not re-derive

| thing | correct location |
|---|---|
| `$DOCS` | `/home/brennan/a7iii-deep-analysis/research/deep_analysis` |
| **write** `STAGE3B1_OPERATOR_RUNBOOK.md` | `$DOCS/` (beside the 3B-0 runbook) |
| **write** `OPENGATE_HANDOFF_REPLY42.md` | `$DOCS/` — **not** "repo root" |
| private pack repo (`build_custom_pack.py`, `MLV2.TAR`, `run_a7m3_ram_test.py`) | `/home/brennan/Downloads/a7iii-mods-private-main/a7iii-mods-private-main` |
| interpreter for every gate/suite | `$DOCS/open_gate_mod/.venv/bin/python` |

The interpreter is the only env with `capstone` **and** `pyelftools` genuinely installed in-tree
(`-I`-safe). `~/.venv-a7iii` also imports both but gets `capstone` by `--system-site-packages`
fallthrough from `/usr/lib`, which `-I` suppresses. If a script needs `Crypto` as well, stack it:
`PYTHONPATH=/home/brennan/.venv-a7iii/lib/python3.14/site-packages $DOCS/open_gate_mod/.venv/bin/python -B …`.

### 0.2 Patch addresses — ALREADY VERIFIED against the pinned binaries

Claude verified all 13 words before this brief was written. Re-verify pre-images at build time as
a gate, but these values are correct:

- **12 RTOS `.rodata` words, 12/12 read stock `0x08700f00`** in `av-cam.bin`
  (`e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, load base VA
  `0x635c6000`, `PA = VA - 0x60000000`, file offset `= VA - 0x635c6000`):
  - `config_start_param_avc` (`st=4`, rows `0..5`, `+0x04`): `0x63e34058`, `0x63e340bc`,
    `0x63e34120`, `0x63e34184`, `0x63e341e8`, `0x63e3424c`
  - `create_ch` (`st=4`, rows `0..5`, `+0x18`): `0x63e389f0`, `0x63e38a18`, `0x63e38a40`,
    `0x63e38a68`, `0x63e38a90`, `0x63e38ab8`
  - All `0x08700f00` -> **`0x09000d80`** (`3456x2304`).
- **1 userspace `libmpr.so` word** (`16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`):
  - `map_base + 0x85d7d4`: stock **`0x800b6370`** (verified) -> **`0x800b6358`**.
  - Disassembly confirms the effect and its scope: stock `0x85d7d2 mov.w r3, #0xf00` becomes
    **`mov.w r3, #0xd80`** (3840 -> 3456), while `0x85d7d6 strh r3, [r1]` and
    `0x85d7d8 mov.w r3, #0x870` (2160) are **unchanged**.
  - **Leave `map_base + 0x85d7d8` STOCK** — verified `0x6307f44f`. **Leave `0x94d584` untouched**
    (Wave 83: single xref, benign-miss attribute map, dead on XAVC-S).

### 0.3 Two 3B-0 findings this build must act on

1. **`elem + 0x08` (`Adr`) and `elem + 0x0c` (`Size`) are both `0x00000000` on live stock 4K24p**
   (Wave 84, measured). `ImolaCreateCh` is not handed a pre-sized DMM buffer from pool 665, so
   rewriting `elem + 0x10` alone cannot create a `Size` mismatch inside the elem. This is why
   3B-1 needs **zero** DMM / Slot-1 edits.
2. **Fix the OFF hex logger.** 3B-0 printed each individual byte as an 8-digit `%08x` word
   (`0x13373b00` emitted as `000000000000003b0000003700000013`), which obscured the `Q`/`elem`
   structure. Emit clean `u32` words, **four per line**, as `Step3ADump`'s `rawblk` lines do.

## 1. Read-first inspection

1. `route_f_stage3b0_mod/route_f_stage3b0.c` — the `/proc/mounts` sink filter
   (`ignored_fs` `:459`, `removable_fs` `:467`, `try_mount_log` `:531`, `resolve_log_sink` `:539`),
   the `vt2` blob (to root-cause why `0x64696140` captured `0x71769658` records instead of
   `McAvcYcData`), and the OFF hex logger.
2. `route_f_stage2b_mod/` and `route_f_stage3a_mod/route_f_stage3a.c` — the **proven** Path-A
   `vt5`/`vt14` scoped wrapper and the `libmpr.so` patcher.
3. `scripts/fetch_mod_log.py`, and the private repo's `build_custom_pack.py`.

## 2. Target spec

Stage 3B-1 isolates **Wall A** (`ImolaCreateCh` / `vcd_firmware.bin` at `H = 2304`) with zero
YC/DMM overrun:

- `ImolaCreateCh` / `EncOpen` / `config_start_param_avc` / `create_ch` = **`3456x2304`** (`0x09000d80`)
- `ValidSize` (`P + 0x9c`, Path-A scoped) = **`3456x2160`** (`0x08700d80`) — strictly inside stock
  `CanvasSize` (`P + 0x94` = `0x08700f00`) and stock DMM idx-4 (`3840x2160`)
- `libmpr.so` `GetPictureSize` W only = **3456** (§0.2)

Build flags: `--bss 0`, `-fno-vectorize -fno-slp-vectorize`, zero FP/SIMD in every blob.

### 2.1 `.data` pointers — ONLY FOUR

Leave `st3cch[7]`, `st3vsy[6]`, `st3vsy[7]`, DMM idx-4, Slot 1 and `0x63e08b3c/4c` **completely
stock**. Wave 84 measured `st3cch[7]` and `st3vsy[6]` as never firing, and `st3vsy[7]` as firing
3432 times — hooking it would add 3432 pointless cold-`.bss` calls per run.

| pointer | VA | stock | publish |
|---|---|---|---|
| `vt_sfmc_timing[2]` | `0x646a8650` | `0x636b12e5` | `0x64695d01` |
| `vt_sfmc_timing[5]` | `0x646a865c` | `0x636b17ad` | `0x64695e41` |
| `vt_sfmc_timing[14]` | `0x646a8680` | `0x636b199d` | `0x64695e4d` |
| `st3cch[6]` | `0x64717b58` | `0x63d56f21` | `0x64695f01` |

### 2.2 Cold-`.bss` layout `0x64695d00..0x6469607f` (`0x380` B) — pre-verify ALL `0x380` B zero before arming

- **`0x64695d00..0x64695dff` — `vt2` stub.** The proven Stage-2A/2B `vt_sfmc_timing[2]` stub,
  magic `0x13373b10`, logs `w0..w7` at `0x64695e00..0x64695e1f`. When `[r1+4] != 0` and
  `*(u32*)([r1+4] + 0x38) == 0x08700f00`, rewrite it to `0x09000d80`; store the post-write word
  in `w7`.
- **`0x64695e00..0x64695e3f` — `w0..w15` scratch.** `w0..w7` for `vt2`, `w8..w15` for `vt5`/`vt14`.
- **`0x64695e40..0x64695eff` — `vt5`/`vt14` Path-A wrapper** (`0x64695e41` / `0x64695e4d`). The
  proven Stage-2B scoped pre/post wrapper, except it rewrites **`P + 0x9c` (`ValidSize`)**
  `0x08700f00` -> **`0x08700d80`** before `blx orig` and **restores `0x08700f00` immediately on
  return**. **`P + 0x94` (`CanvasSize`) MUST be left untouched at `0x08700f00`.** Log `w8..w15`:
  `vt5_hits`, `vt14_hits`, `P`, `CanvasSize`, `pre_ValidSize`, `post_ValidSize`, `gate_bytes`,
  `restored_ValidSize`.
- **`0x64695f00..0x64695fff` — `st3cch[6]` trampoline.** Save `{r0-r4, r12, lr}` and `APSR`
  (`mrs` / `msr apsr_nzcvq`); operate on `0x64696000..0x6469605f`:
  - magic `0x13373b16` at `0x64696000`; increment `hits` at `+0x04`; store `r0` (`S_sm`) at
    `+0x08` and `M = *(u32*)r0` at `+0x0c`.
  - Guards: `r0 != 0`; `M != 0`; `Q = M + 0xb8c0`; `count = *(u32*)Q` in `{1,2}`;
    `ridx = *(u32*)(Q+8) <= 1`; `elem = *(u32*)(Q + 0x0c + 4*ridx) != 0`; `*(u8*)(elem+4) == 0`.
  - First valid hit (`latched == 0` at `+0x10`): set `latched = 1`, copy the `0x14`-byte `Q` to
    `+0x14..+0x27` and the `0x28`-byte **pre-write** `elem` to `+0x28..+0x4f`.
    (Wave 84 confirms this is exactly the 3B-0 layout, so the decode is already known-good.)
  - Rewrite guard: if `*(u32*)(elem + 0x10)` is `0x08700f00` **or** `0x08700d80`, write
    **`0x09000d80`**; store pre-write `wh` at `0x64696050`, the post-write readback at
    `0x64696054`, increment `rewrite_count` at `0x64696058`, and set a done-marker
    `0x1337d001` at `0x6469605c`.
  - **Leave `elem + 0x08` and `elem + 0x0c` untouched** (both `0` — §0.3).
  - Restore `APSR` and `{r0-r4, r12, lr}` fully, then tail-branch via `ldr.w pc, [pc, #0]` to
    `0x63d56f21` (Thumb; lands at `0x63d56f20`).

### 2.3 Strict removable-SD mount filter, and loud failure

3B-0's filter chose **internal NAND**: `sink mount=/tmp source=/dev/nflasha10 fs=vfat`. A
filesystem-type allowlist is insufficient because Sony formats internal flash as vfat. Accept a
mount **only if ALL** of:

1. fstype is `vfat`, `exfat` or `msdos`;
2. options contain an `rw` token;
3. source device starts with `/dev/mmcblk` or `/dev/sd` — explicitly reject `/dev/nflasha*`,
   `/dev/mtd*`, `/dev/ubi*`, `/dev/loop*`, `/dev/ram*`;
4. mountpoint is **not** `/`, `/tmp`, `/tmp_bt`, `/setting`, `/var`, `/etc` or `/dev`.

If nothing matches: **do not write to internal flash.** Log
`sink=NON-DURABLE reason=no_removable_sd_mount` to `/tmp_bt/mods/route_f_stage3b1.log`, and emit
**every** non-virtual `rw` line of `/proc/mounts` as `proc_mounts_rw <source> <mount> <fs>`
(skipping `proc`, `sysfs`, `devpts`, `tmpfs`, `devtmpfs`, `cgroup`, `debugfs`, `rootfs`) so the
real A7 III SD mountpoint is discovered on the next clean run. Open every log fd
`O_WRONLY | O_CREAT | O_APPEND | O_SYNC` and `fsync()` after each line.

**Leave the existing 1,778 B `/tmp/route_f_stage3b0.log` on `nflasha10` alone** — no extra writes
or unlinks to internal NAND.

### 2.4 ON / OFF lifecycle

**ON:** verify the 12 `.rodata` words, the 4 `.data` pointers, `libmpr.so + 0x85d7d4`
(`0x800b6370`), and all `0x380` bytes of `0x64695d00..0x6469607f` zero; log `rfs3b1_precheck=PASS`;
write the 12 `.rodata` words, the 3 cold-`.bss` blobs and the init magics; publish the 4 `.data`
pointers; patch `libmpr.so + 0x85d7d4 -> 0x800b6358` (`mprotect` RWX -> `cacheflush` -> RX); full
rollback on any error; log `rfs3b1_armed=4/4 rodata=12/12 libmpr=1/1` and `fsync()`.

**OFF, in this exact order:** (a) restore the 4 `.data` pointers **and** `libmpr.so + 0x85d7d4`
first; (b) log `w0..w15` (`0x64695e00..0x64695e3f`) and `st3cch[6]`
(`0x64696000..0x6469605f`) as clean `u32` words four per line, then `fsync()`; (c) only after
`fsync()` returns, clear the 3 code blobs while **preserving** the scratch
(`0x64695e00..0x64695e3f`, `0x64696000..0x6469605f`) and restore the 12 `.rodata` words.

## 3. Build, verify, pack, runbook

1. `build_route_f_stage3b1.py`: ELF zero-forbidden-relocs gate (K13's first `.rodata` attempt
   failed with `FORBIDDEN RELOCS [2,2,2,2,2,2]` and needed inline bytes rather than pointers —
   expect and check for this), empty `.bss`/`.data`, and an objdump stack-frame gate that
   **names every call path** (`< 1024 B` preferred, `< 4096 B` hard cap).
2. `test_route_f_stage3b1_unicorn.py` must verify:
   - pinned `av-cam.bin` and `libmpr.so` pre-images, **including `0x85d7d8` untouched stock
     `0x6307f44f`**;
   - zero FP/SIMD in all three Thumb-2 blobs;
   - `vt2` rewrites `[r1+4]+0x38` `0x08700f00 -> 0x09000d80` and leaves `1920x1080` alone;
   - `vt5`/`vt14` rewrites `P + 0x9c` `0x08700f00 -> 0x08700d80` during `blx orig`, leaves
     `P + 0x94` at `0x08700f00`, and restores `P + 0x9c` to `0x08700f00` on return;
   - `st3cch[6]` rewrites `elem + 0x10` (`0x08700f00` or `0x08700d80`) -> `0x09000d80`, leaves
     `elem + 0x08`/`+0x0c` at `0`, preserves `r0-r4, r12, lr, sp, APSR`, lands at `0x63d56f20`,
     skips non-encode / non-4K / empty-queue cases, and logs `pre_wh`, `post_wh=0x09000d80`,
     `rewrite_count=1`;
   - the mount filter **rejects `/dev/nflasha10` at `/tmp` (`vfat,rw`)**, accepts
     `/dev/mmcblk0p1` at `/av` (and at `/mnt/sd`), and emits `proc_mounts_rw` lines plus
     `sink=NON-DURABLE` when only `/dev/nflasha10` is present;
   - full ON/OFF order (restore -> log + `fsync()` -> clear blobs + restore `.rodata`),
     idempotence, refusal on a dirty last byte `0x6469607f`, and rollback.
3. Add `/tmp_bt/mods/route_f_stage3b1.log` to `scripts/fetch_mod_log.py`; stage
   `RouteFStage3B1.mod` into the private repo; run `build_custom_pack.py`; run offline
   `verify_bundle(Path("."))`.
4. Write `$DOCS/STAGE3B1_OPERATOR_RUNBOOK.md`:
   - **Single pass, NO intermediate USB fetch before `Step3ADump` ON.** Wave 84 established that
     the 3B-0 mid-run fetch tore down Movie state and restored the RTOS `.data` vtables, zeroing
     `s3a_timing`'s fields and the `pintab` REC row and freezing `st3vsy[7]`. Sequence: cold boot
     / battery pull -> `sudo python3 run_a7m3_ram_test.py --run` -> toggle **ONLY
     `Route F Stage 3B-1` ON** in FF 4K24p XAVC-S -> verify clean Standby Live View -> read the
     `rfs3b1_` sink line and **abort if `NON-DURABLE`** -> record a 3 s clip -> while 3B-1 is
     still ON, toggle `Step 3A Dump` ON -> toggle `Route F Stage 3B-1` OFF -> **one**
     `fetch_mod_log.py` + `ffprobe`. Confirm `s3a_timing` returns `sig=PASS`.
   - Outcome tree:
     - **Clean `3456x2160` MP4 + `rewrite_count=1` / `post_wh=0x09000d80`** -> **Wall A PASS**;
       advance to Stage 3B-2 (out-of-mode Option A: DMM idx-4 `3456x2304`, `P+0x94`/`P+0x9c` =
       `0x09000d80`).
     - **Reset or record refusal, with zero YC overrun and `rfs3b1_armed=4/4`** ->
       `ImolaCreateCh` / `vcd_firmware.bin` rejected `H = 2304`, **or** `ImolaEncStart` rejected
       `ValidSizeY (2160) != CreateCh_H (2304)`. `w0..w15` plus `st3cch[6]` distinguish these.
       Inspect before deciding whether to test `0x63e08b3c/4c` or close Wall A.

## 4. Deliverable — write and print `OPENGATE_HANDOFF_REPLY42.md`

Save at `$DOCS/OPENGATE_HANDOFF_REPLY42.md` and print it verbatim in your final message. The
reviewer has **no file access**: inline every address, digest, count and quoted line. Keep it
near `REPLY39`/`REPLY41` in length (~12-14 KB); `REPLY40` ran to 108 KB of transcripts and buried
its own findings. Sections:

1. Exact byte sizes and SHA-256 for `RouteFStage3B1.mod`, `Step3ADump.mod` (must be unchanged),
   `MLV2.TAR`, `libJit.so`, plus `verify_bundle(Path("."))` output and `git diff --stat`.
2. A 2-3 line root cause for why 3B-0's `vt2` blob captured `0x71769658` records at `0x64696140`
   instead of `McAvcYcData` — i.e. whether it copied `r0 + 0x7c` rather than `*(r0 + 0x10) + 0x7c`,
   or whether `P + 0x7c` is simply unpopulated until `vt_sfmc_timing[5,14]` (start), where
   Stage 2B observed `P = 0x7176a0b0` holding `0x08700f00` at `+0x94` and `+0x9c`.
3. Verbatim `build_route_f_stage3b1.py` output: ELF checks and per-path stack frame sizes.
4. Verbatim `test_route_f_stage3b1_unicorn.py` output, all groups PASS, **including the
   `/dev/nflasha10` rejection case**.
5. Confirmation of the `fetch_mod_log.py` update and the runbook, and the exact armed-state lines
   the operator should expect.
6. Open `UNRESOLVED` items and risks.
