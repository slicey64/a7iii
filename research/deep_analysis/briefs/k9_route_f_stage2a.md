# Brief k9 — Route F Stage 2A (`RouteFStage2A.mod`): EncOpen-Only Width Probe, plus the `st3tbl` Step3ADump Row

**Owner:** codex. **Two independent deliverables in one task.**

**Deliverable 1:** `research/deep_analysis/route_f_stage2a_mod/`
(`route_f_stage2a.c`, `build_route_f_stage2a.py`, `test_route_f_stage2a_unicorn.py`,
`README.md`, `build/RouteFStage2A.mod`).

**Deliverable 2:** one new `rawblk` row in `step3a_dump_mod/step3a_dump.c`, with
`Step3ADump.mod` rebuilt, re-gated and re-pinned.

Do NOT touch `route_f_stage2_mod/` (the full Stage 2 artifact must stay byte-identical and
pinned), `route_f_canary_mod/`, `open_gate_mod/`, `libmpr_trace_mod/`, `libmpr_enum_mod/`,
`FINDINGS.md`, or `/home/brennan/Downloads/a7iii-mods-private-main/`. Do not commit.
Do not touch the camera, service mode, USB or `sudo`. Claude deploys the pack; the operator
runs the camera.

---

## 0. Why Stage 2A exists (design rationale — read before building)

Full Stage 2 writes 20 `/dev/mem` words. Two of its groups are **live during 4K Movie
Standby**, before Record is ever pressed:

- **DMM idx-4** (`0x63de8ed8`/`ee0`, `0x63de8f80`/`f88`, `0x63de9028`/`9030`) — VDF
  (`VdfInputCmdUpdateYuv`, `0x6373c990`, `0x6373df22`) is already producing into a
  pool-665 `3840x2160` allocation in Standby. Shrinking the DMM width/stride under a
  live 3840 producer is a line-stride mismatch.
- **Slot 1** (`0x6433a378`, `0x6433a380`) — the REC descriptor word pair is **shared with
  Standby 4K EE**: in Step3ADump run `20261209_181929`, `id = 0x2d9` (729) appears in
  pintab Row 1 (REC, `0x64356e94`) *and* Row 3 (4K EE, `0x64356f0c`), with Row 2 (PROXY,
  `0x64356ed0`) all zeros. Writing Slot 1 in Standby perturbs live 4K EE output.

For a **width-only `3264x2160`** probe neither group is needed: height stays 2160 and
`3264 <= 3840`, so the narrower active width fits inside the existing 3840-stride buffer.

**Stage 2A is therefore full Stage 2 minus those eight words** — Record-time targets only.
Nothing else about the module changes. This is a subtraction, not a redesign: do not
re-derive the stub, do not change the magic, do not change the ABI.

---

## 1. Stage 2A target set (13 writes total: 12 `/dev/mem` words + 1 `libmpr.so` word, plus the 80-byte stub and the VT slot)

Start from `route_f_stage2_mod/route_f_stage2.c` and **remove** exactly these eight words
and every code path that exists only to serve them (Slot-1 precheck, the `0x6433a380`
upper/lower-halfword merge, Slot-1 rollback and Slot-1 restore):

- dropped `.rodata`: `0x63de8ed8`, `0x63de8ee0`, `0x63de8f80`, `0x63de8f88`, `0x63de9028`, `0x63de9030`
- dropped `.bss` Slot 1: `0x6433a378`, `0x6433a380`

### 1.1 Retained `.rodata` (12 aligned `u32` words, `PA = VA - 0x60000000u`)
1. **`config_start_param_avc` (`st=4`, rows 0..5, `+0x04`):** `0x08700f00 -> 0x08700cc0`
   - `0x63e34058`, `0x63e340bc`, `0x63e34120`, `0x63e34184`, `0x63e341e8`, `0x63e3424c`
2. **`create_ch` (`st=4`, rows 0..5, `+0x18`):** `0x08700f00 -> 0x08700cc0`
   - `0x63e389f0`, `0x63e38a18`, `0x63e38a40`, `0x63e38a68`, `0x63e38a90`, `0x63e38ab8`

### 1.2 Retained stub + VT slot (unchanged from Stage 2)
- `STAGE2_STUB[20]`, **byte-identical** to the array in `route_f_stage2.c`, at
  `VA 0x64695d00` / `PA 0x04695d00`; entry `0x64695d01` (Thumb); scratch `0x64695e00`;
  magic `0x1337c0de`; chains to `0x636b12e5` (`sfmc_enc_timing::setup`).
- `VT_SLOT_PA = 0x046a8650u`: `ORIG_SLOT = 0x636b12e5u -> STAGE2_ENTRY = 0x64695d01u`.
- Fresh-ON zero check over `PA 0x04695d00..0x04695e3f` (`0x140` B) is retained as-is.
- Write order retained: stub -> readback -> VT slot -> readback.

### 1.3 Retained `libmpr.so` word (unchanged)
- In-process offset `0x85d7d4`: `0x800b6370u -> 0x800b634cu`, same streaming
  `/proc/self/maps` RX parse, same `mprotect(RWX)`/`cacheflush`/`mprotect(RX)` sequence,
  same `libmpr_not_in_self` -> return `1` contract.

### 1.4 Retained safety rules (all unchanged, all still mandatory)
- `LIRO_HDR` at `0x035c6000`; `G+0x3c` (`0x0433ccacu`) read as a **1-byte `u8`**, refuse ON
  unless `0x00`, never written. Never write `0x635d6106`, `0x63957d66`, `0x63957fe2`.
- `/dev/mem` opened `O_RDWR | O_SYNC` (`0x101002`).
- ARM EABI `sc6` for `pread64` (180) / `pwrite64` (181): `sc6(nr, fd, buf, count, 0, pa, 0)`
  with `r3 = 0`, `r4 = pa`, `r5 = 0`, and full partial-I/O loops.
- Precheck **every** retained target (12 `.rodata`, `vt_slot`, the `0x140` zero window when
  `vt_slot == ORIG_SLOT`, and `libmpr` when mapped) **before the first write**; refuse with
  zero writes on any surprise. Idempotent re-ON. Rollback of prior `/dev/mem` writes on any
  `/dev/mem` or `libmpr` failure.
- OFF restores the VT slot first and reads back, logs all eight scratch words from
  `0x04695e00..0x04695e1c` and **leaves the scratch intact** for Step3ADump, then restores
  the 12 `.rodata` words and `libmpr`.

### 1.5 Module identity
- Entry: **`int route_f_stage2a_life(int on)`**, one-argument SMOD v2 ABI, ON and OFF share
  the entry, `--bss 0`, `hooks == 0`.
- Pack: `--name "Route F Stage 2A" --on route_f_stage2a_life --off route_f_stage2a_life --bss 0`.
- Log file `/tmp_bt/mods/route_f_stage2a.log`, `O_WRONLY|O_CREAT|O_APPEND`, `0644`,
  line-by-line. Log tags `rfs2a_on`, `rfs2a_off`, `rfs2a_scratch w0=... w7=...`, and
  `libmpr_not_in_self` — distinct from Stage 2's `rfs2_*` so the two runs can never be
  confused in a fetched log.
- Same build flags and gates as k8: `ziglang cc -target thumb-linux-gnueabi -mthumb
  -mcpu=cortex_a5 -mfloat-abi=softfp -mfpu=vfpv4-d16 -Os -fno-vectorize -fno-slp-vectorize
  -ffreestanding -fno-builtin -nostdlib -fno-stack-protector -fomit-frame-pointer
  -fstack-usage -Wall -Wextra -Werror -fpie -fvisibility=hidden`; 0 forbidden relocations
  `{2,21,22,24,25,26,27,38}`; empty/absent `.bss`/`.data` on both `.o` and `.elf`; stack
  `< 1024 B`; `hooks == 0`; `bss == 0`.

---

## 2. `test_route_f_stage2a_unicorn.py` — must pass with `open_gate_mod/.venv/bin/python -I`

Mirror the k8 harness, then add the three checks that are specific to Stage 2A. Do not
weaken or delete any inherited check.

1. **Stock-binary pins:** the 12 retained `.rodata` stock words, `vt_slot == 0x636b12e5`,
   the `0x140`-byte zero window against the real `av-cam.bin`
   (18,449,784 B, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`),
   and `0x85d7d4 == 0x800b6370` against the real `libmpr.so`
   (12,516,292 B, SHA-256 `16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d`).
2. **Stub identity (new):** assert the 20-word `STAGE2_STUB` in `route_f_stage2a.c` is
   **byte-for-byte equal** to the array in `route_f_stage2_mod/route_f_stage2.c` — parse the
   k8 source, do not re-type the literals. Then re-run the k8 stub checks: `llvm-objdump`
   disassembly (`push`, `ldrh`, `cmp.w`, `mov.w`, `strh`, `pop`, `ldr.w`), and Thumb-mode
   emulation of entry `0x64695d01` for all four cases — `3840x2160` (`0x08700f00`) rewrites
   `[r3+0x38]` to `3264` with scratch `+0x00 == 0x1337c0de`, `+0x04 == 1`,
   `+0x1c == 0x08700cc0`; `1920x1080` (`0x04380780`) leaves it untouched with
   `+0x04 == 2`, `+0x1c == 0x04380780`; null `r1`; null `[r1+4]`. Every case chains to
   `0x636b12e4` and preserves `r0..r4`, `sp`, `lr`.
3. **Full lifecycle:** emulate `route_f_stage2a_life(1)` then `(0)` on live-populated RAM.
   Enforce `O_RDWR|O_SYNC` and the EABI register rule (`r3 == 0`, `r5 == 0`, `pa == r4`) on
   every `pread64`/`pwrite64`. Cover: ON patches all 12+1+1 targets and writes the stub
   before the VT slot; `G+0x3c == 0` with nonzero `G+0x3d..0x3f` still works; idempotent
   second ON; OFF restores byte-identically while keeping the scratch record; all refusal
   paths (bad `LIRO`, nonzero `G+0x3c`, unexpected `.rodata`, unexpected `libmpr` refusing
   before **any** `/dev/mem` write, dirty `0x140` stub window); rollback on write and on
   readback failure; short partial I/O; `libmpr` unmapped -> `ret == 1`; `/proc/self/maps`
   lines longer than 256 B.
4. **No-write proof (new, the point of Stage 2A):** record every `pwrite64` PA in ON and in
   OFF and assert the set contains **none** of
   `0x03de8ed8`, `0x03de8ee0`, `0x03de8f80`, `0x03de8f88`, `0x03de9028`, `0x03de9030`,
   `0x0433a378`, `0x0433a380`.
5. **Standby-state insensitivity (new):** ON must succeed and OFF must still restore cleanly
   with those eight words holding, in three separate runs, (a) their stock values,
   (b) Slot 1 live as `0x6433a378 = 0x08700f00`, `0x6433a380 = 0x0f000001`, and
   (c) Slot 1 zeroed and the DMM words already at `0x00000cc0`. Stage 2A must neither read-gate
   nor refuse on any of them.
6. **Regression:** run the Unicorn selftests of `route_f_stage2_mod`, `route_f_canary_mod`,
   `step3a_dump_mod` (post-change), `libmpr_trace_mod` and `open_gate_mod`, and the full
   HANDOFF section 6 gate suite with `FW` set to the pinned `av-cam.bin`, including
   `wave56.py` and `scripts/trace_rt_t14_selector.py`. Report every count. Wave 49
   (`TypeError` on `rt_t40`) and Wave 50 (one failed classification gate) were already red
   before this task — report them as still red if they are, and do not edit any gate.

---

## 3. Deliverable 2 — the `st3tbl` row in `step3a_dump.c`

`dump_rawblk()` currently builds a four-entry stack table. Add a fifth:

```c
rawblk[4].pa = 0x04717aacu; rawblk[4].len = 0x060u; rawblk[4].tag = "st3tbl";
```

- Grow `volatile rawblk_t rawblk[4]` to `[5]` and the loop bound `block < 4u` to `block < 5u`.
- `VA 0x64717aac` is `FUN_639e7f9c`'s 8-state dispatch table — the Stage-3 ImolaEncOpen
  target. `0x060 / 16 = 6` exact full 16-byte lines, so `emit_rawblk_line` still needs no
  short-tail case; total rawblk lines go from 37 to 43. Update the block comment and the
  README line count. The start PA is 4-byte but not 16-byte aligned, which is already the
  case for the `desc` row at `0x0433a2ec`, so no alignment handling changes.
- The tag is exactly 6 characters, which is the pad width `emit_rawblk_line` uses — confirm
  the emitted line still has its single separating space and does not shift columns.
- Keep the module read-only: no new write path, no new target, nothing else changed.
- Rebuild, re-run `test_step3a_dump_unicorn.py` (update only the line-count and table-length
  expectations the new row legitimately changes — never relax a check), and report the new
  `Step3ADump.mod` size and SHA-256. Also report, from the pinned `av-cam.bin`, the **24
  stock `u32` words at `VA 0x64717aac..0x64717b0b`** as hex, with the file offset you read
  them from, so the live DRAM dump can be diffed against stock.

---

## 4. Report

Build from `research/deep_analysis`:

```sh
open_gate_mod/.venv/bin/python -I route_f_stage2a_mod/build_route_f_stage2a.py
open_gate_mod/.venv/bin/python -I route_f_stage2a_mod/test_route_f_stage2a_unicorn.py
open_gate_mod/.venv/bin/python -I step3a_dump_mod/build_step3a_dump.py
open_gate_mod/.venv/bin/python -I step3a_dump_mod/test_step3a_dump_unicorn.py
```

Report: both `.mod` sizes and SHA-256s, every test and gate count, the 24 stock `st3tbl`
words, and the diff summary of what you removed from the Stage 2 source. Mark every claim
`[Proven-from-firmware]` or `[Inferred]`. State plainly what this cannot show — in
particular that offline work cannot establish that the camera selects the `st=4` rows, that
`3264` survives to the encoded raster, or that recording is stable. Push back before
building if you think the subtraction is wrong.
