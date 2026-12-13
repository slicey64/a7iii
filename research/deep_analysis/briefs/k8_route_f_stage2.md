# Brief k8 — Route F Stage 2 (`RouteFStage2.mod`): Width-Only `3264x2160` Probe on Stock `st=4`

**Owner:** codex. **Scope:** Create `research/deep_analysis/route_f_stage2_mod/`
(`route_f_stage2.c`, `build_route_f_stage2.py`, `test_route_f_stage2_unicorn.py`, `README.md`,
`build/RouteFStage2.mod`).

Do NOT touch `FINDINGS.md`, `route_f_canary_mod/`, `step3a_dump_mod/`, `open_gate_mod/`,
`libmpr_trace_mod/`, `libmpr_enum_mod/`, or `/home/brennan/Downloads/a7iii-mods-private-main/`.
Do not commit. Do not touch the camera, service mode, USB or `sudo`.

---

## 1. SMOD v2, ABI & Build Rules
- Canonical SMOD v2 entry ABI: **`int route_f_stage2_life(int on)`** (`r0 = on`, `--bss 0`, `hooks == 0`).
- Pack with `--name "Route F Stage 2" --on route_f_stage2_life --off route_f_stage2_life --bss 0`.
- Build with `open_gate_mod/.venv/bin/python`:
  `ziglang cc -target thumb-linux-gnueabi -mthumb -mcpu=cortex_a5 -mfloat-abi=softfp -mfpu=vfpv4-d16 -Os -fno-vectorize -fno-slp-vectorize -ffreestanding -fno-builtin -nostdlib -fno-stack-protector -fomit-frame-pointer -fstack-usage -Wall -Wextra -Werror -fpie -fvisibility=hidden`.
- Verify 0 forbidden relocations (`{2, 21, 22, 24, 25, 26, 27, 38}`) and empty/absent `.bss`/`.data` on BOTH `.o` and `.elf`, stack `< 1024 B`, `hooks == 0`, `bss == 0`.
- **CRITICAL ARM EABI syscall rule (learned on K7):**
  All `/dev/mem` `pread64` (`180`) and `pwrite64` (`181`) calls MUST use `sc6` with 64-bit offset aligned to `(r4, r5)`:
  `sc6(nr, fd, buf, count, 0, pa, 0)` (`r3 = 0` padding, `r4 = pa`, `r5 = 0`), with full partial-I/O loops.
- **CRITICAL `G+0x3c` rule:** Read `G+0x3c` (`0x0433ccacu`) as a **1-byte `u8`** (`pread_exact(fd, G3C_PHYS, &g3c, 1)`), NEVER as a 4-byte `u32`. Refuse `ON` if `g3c != 0x00`; NEVER write `G+0x3c` or forbidden addresses `0x635d6106`, `0x63957d66`, `0x63957fe2`.
- Open `/dev/mem` with `O_RDWR | O_SYNC` (`0x101002`).
- Log line-by-line (`O_WRONLY | O_CREAT | O_APPEND`, `0644`) to `/tmp_bt/mods/route_f_stage2.log`.

---

## 2. Exact Targets (21 words total: 20 `/dev/mem` + 1 `libmpr.so` + 80-byte Thumb-2 stub)

### 2.1 Stage A `.rodata` (`18` aligned `u32` words, `PA = VA - 0x60000000u`)
1. **`config_start_param_avc` (`st=4`, rows 0..5 `+0x04`):** `0x08700f00 -> 0x08700cc0`
   - `0x63e34058`, `0x63e340bc`, `0x63e34120`, `0x63e34184`, `0x63e341e8`, `0x63e3424c`
2. **`create_ch` (`st=4`, rows 0..5 `+0x18`):** `0x08700f00 -> 0x08700cc0`
   - `0x63e389f0`, `0x63e38a18`, `0x63e38a40`, `0x63e38a68`, `0x63e38a90`, `0x63e38ab8`
3. **`DMM idx-4` (`+0x00` & `+0x08`, 3 tables):** `0x00000f00 -> 0x00000cc0`
   - `0x63de8ed8`, `0x63de8ee0`, `0x63de8f80`, `0x63de8f88`, `0x63de9028`, `0x63de9030`

### 2.2 RTOS `.bss` Slot 1 (REC descriptor, `2` aligned `u32` words)
- `VA 0x6433a378` (`PA 0x0433a378`): stock `0x08700f00u -> 0x08700cc0u`
- `VA 0x6433a380` (`PA 0x0433a380`): `+0x0a` W sits in the **upper 16 bits** (`0x0f000001` observed on silicon).
  - Precheck on ON: `(val & 0xffff0000u) == 0x0f000000u` (or `0x0cc00000u` if already patched).
  - Write on ON: `(cur & 0x0000ffffu) | 0x0cc00000u`.
  - Restore on OFF: `(cur & 0x0000ffffu) | 0x0f000000u` (preserves low 16 bits in case runtime updates them!).

### 2.3 Route F Stage-2 Thumb-2 Stub (`VA 0x64695d00`, `20` `u32` words = `80 B`) + `vt_sfmc_timing[2]` (`0x646a8650`)
Exact verified `zig cc` + `llvm-objdump` output at VA `0x64695d00` (entry `0x64695d01` Thumb, zero FP/SIMD, chains to `0x636b12e5` via `ldr.w pc, [pc, #8]`):
```c
static const u32 STAGE2_STUB[20] = {
    0x4a10b41cu, /* +00 push {r2, r3, r4}; ldr r2, [pc, #0x40] (0x64695e00) */
    0x60134b10u, /* +04 ldr r3, [pc, #0x40] (0x1337c0de); str r3, [r2] */
    0xf1036853u, /* +08 ldr r3, [r2, #0x4]; add.w r3, r3, #1 (hw1) */
    0x60530301u, /* +0c add.w r3, r3, #1 (hw2); str r3, [r2, #0x4] */
    0x60d16090u, /* +10 str r0, [r2, #0x8]; str r1, [r2, #0xc] */
    0xe010f8c2u, /* +14 str.w lr, [r2, #0x10] */
    0x7d0bb189u, /* +18 cbz r1, +0x22 (done_stub); ldrb r3, [r1, #0x14] */
    0x684b6153u, /* +1c str r3, [r2, #0x14]; ldr r3, [r1, #0x4] */
    0xb1636193u, /* +20 str r3, [r2, #0x18]; cbz r3, +0x18 (done_stub) */
    0xf5b48f1cu, /* +24 ldrh r4, [r3, #0x38]; cmp.w r4, #0xf00 (hw1) */
    0xd1066f70u, /* +28 cmp.w r4, #0xf00 (hw2); bne log_wh */
    0xf5b48f5cu, /* +2c ldrh r4, [r3, #0x3a]; cmp.w r4, #0x870 (hw1) */
    0xd1026f07u, /* +30 cmp.w r4, #0x870 (hw2); bne log_wh */
    0x644cf44fu, /* +34 mov.w r4, #0xcc0 */
    0x6b9c871cu, /* +38 strh r4, [r3, #0x38]; log_wh: ldr r4, [r3, #0x38] */
    0xbc1c61d4u, /* +3c str r4, [r2, #0x1c]; done_stub: pop {r2, r3, r4} */
    0xf008f8dfu, /* +40 ldr.w pc, [pc, #0x8] (-> 0x64695d4c) */
    0x64695e00u, /* +44 .word 0x64695e00 (scratch VA) */
    0x1337c0deu, /* +48 .word 0x1337c0de (Stage-2 magic) */
    0x636b12e5u, /* +4c .word 0x636b12e5 (sfmc_enc_timing::setup, Thumb bit) */
};
```
- `VT_SLOT_PA = 0x046a8650u`: `ORIG_SLOT = 0x636b12e5u` -> `STAGE2_ENTRY = 0x64695d01u`.
- Zero check before fresh ON: `PA 0x04695d00..0x04695e3f` (`0x140` B) must be all `0x00`.
- Write stub to `PA 0x04695d00`, read back all 20 words, THEN write `0x64695d01` to `VT_SLOT_PA` and read back.

### 2.4 Userspace `libmpr.so` `.text` (1 word, in-process)
- Offset `0x85d7d4`: stock `0x800b6370u` (`70 63 0b 80`) -> target `0x800b634cu` (`4c 63 0b 80`).
- Streaming `/proc/self/maps` RX parse (`r-x` + `libmpr.so`, handling >256B lines and `off >= pgoff && vaddr + 4 <= end`), precheck before `mprotect(RWX)`, `cacheflush`, restore `mprotect(RX)`, readback.
- If `libmpr.so` is not mapped in this process: log `libmpr_not_in_self`, leave RTOS writes applied, and return `1` (same safe sentinel contract as `OpenGateProbe.mod`).

---

## 3. Lifecycle Atomicity, Rollback & Logging
- **ON (`on != 0`):**
  1. Verify `LIRO_HDR` at `0x035c6000` and 1-byte `G+0x3c == 0x00`.
  2. Precheck **ALL** `/dev/mem` targets (18 `.rodata`, 2 Slot-1, `vt_slot`, and `0x140`-byte zero window if `vt_slot == ORIG_SLOT`) **AND** `libmpr.so` `0x85d7d4` (if mapped) BEFORE writing ANY word. If anything is unexpected, refuse with zero writes.
  3. Idempotent if all 20 `/dev/mem` words + stub + `libmpr` (if mapped) are already in target state.
  4. Write 18 `.rodata` + 2 Slot-1 + 20-word stub -> read back -> write `vt_slot` -> read back -> verify `G+0x3c == 0x00` -> patch `libmpr` `0x85d7d4`. Roll back prior `/dev/mem` writes on any `/dev/mem` failure (and on `libmpr` failure!).
  5. Log `rfs2_on`.
- **OFF (`on == 0`):**
  1. Verify `LIRO_HDR`.
  2. Restore `vt_slot` -> `0x636b12e5` first (and read back), read & log all 8 scratch words from `0x04695e00..0x04695e1c` (`rfs2_scratch w0=... w7=...`, leaving scratch intact for `Step3ADump`), then restore Slot 1 (`0x6433a378`, `0x6433a380`), the 18 `.rodata` words, and `libmpr` `0x85d7d4` (if mapped). Log `rfs2_off`.

---

## 4. Unicorn Selftest (`test_route_f_stage2_unicorn.py`)
Must pass with `open_gate_mod/.venv/bin/python -I`:
1. Verify all 18 `.rodata` stock words and `vt_slot` (`0x636b12e5`) and `0x140`-byte zero window against real `av-cam.bin`, and `0x85d7d4` (`0x800b6370`) against real `libmpr.so`.
2. Disassemble `STAGE2_STUB` with `llvm-objdump` (verify `push`, `ldrh`, `cmp.w`, `mov.w`, `strh`, `pop`, `ldr.w`).
3. Emulate `0x64695d01` in Unicorn (`UC_MODE_THUMB`):
   - **3840x2160 (`0x08700f00`)**: rewrites `[r3+0x38]` to `3264`, scratch `+0x00 == 0x1337c0de`, `+0x04 == 1`, `+0x1c == 0x08700cc0`, chains to `0x636b12e4`, `r0..r4/sp/lr` preserved!
   - **1920x1080 (`0x04380780`)**: leaves `[r3+0x38]` untouched (`0x04380780`), scratch `+0x04 == 2`, `+0x1c == 0x04380780`, chains to `0x636b12e4`, `r0..r4/sp/lr` preserved!
   - **Null `r1` (`r1 == 0`)** and **null `[r1+4]` (`r3 == 0`)**: safe early exit to `done_stub` with no fault!
4. Emulate full `route_f_stage2_life(1)` and `route_f_stage2_life(0)` on live-populated RAM (`0x6433a378=0x08700f00`, `0x6433a380=0x0f000001`):
   - Enforce ARM EABI `pread64`/`pwrite64` (`r3 == 0 and r5 == 0`, `pa == r4`) and `O_RDWR | O_SYNC`.
   - Test `ON` writes stub before `vt_slot`, patches all 18+2+1+1 targets, preserves `0x6433a380` low16 (`0x0001` -> `0x0cc00001`), and `G+0x3c == 0` with non-zero `G+0x3d..0x3f` works.
   - Test idempotent second `ON`, `OFF` byte-identical restoration (while keeping scratch intact and restoring Slot 1 even if low16 changed to `0x0002` during recording!), all refusal paths (zeroed/uninitialized Slot 1, dirty stub window, bad `LIRO`, nonzero `G+0x3c`, unexpected `.rodata`, unexpected `libmpr` refusing before ANY `/dev/mem` write), rollback on write/readback fail, and `libmpr` unmapped (`ret == 1`).
5. Run regression on `route_f_canary_mod`, `step3a_dump_mod`, `libmpr_trace_mod`, `open_gate_mod`, and §6 gates (`FW=...`). Report built `.mod` size, sha256, all test counts, and `[Proven-from-firmware]`/`[Inferred]` tags.
