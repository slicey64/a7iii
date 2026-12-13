# Brief k7 — Route F Stage-1 XN Canary (`RouteFCanary.mod`) + `Step3ADump` `canary` `RAWBLK`

**Owner:** codex. **Scope:**
1. Create `research/deep_analysis/route_f_canary_mod/` (`route_f_canary.c`, `build_route_f_canary.py`, `test_route_f_canary_unicorn.py`, `README.md`, `build/RouteFCanary.mod`).
2. Update `research/deep_analysis/step3a_dump_mod/step3a_dump.c` and `test_step3a_dump_unicorn.py` (append the 1 `canary` `RAWBLK` entry) and rebuild `step3a_dump_mod/build/Step3ADump.mod`.

Do NOT touch `FINDINGS.md`, `open_gate_mod/`, `libmpr_trace_mod/`, `libmpr_enum_mod/`, or `/home/brennan/Downloads/a7iii-mods-private-main/`. Do not commit. Do not touch the camera, service mode, USB or `sudo`.

---

## 1. `RouteFCanary.mod` (`research/deep_analysis/route_f_canary_mod/`)

### SMOD v2 & build rules
- Canonical SMOD v2 entry ABI: **`int route_f_canary_life(int on)`** (`r0 = on`; `--bss 0`, `hooks == 0`).
- Build via `open_gate_mod/.venv/bin/python` (`ziglang` `cc -target thumb-linux-gnueabi -mthumb -mcpu=cortex_a5 -mfloat-abi=softfp -mfpu=vfpv4-d16 -Os -fno-vectorize -fno-slp-vectorize -ffreestanding -fno-builtin -nostdlib -fno-stack-protector -fomit-frame-pointer -fstack-usage -Wall -Wextra -Werror -fpie -fvisibility=hidden`).
- Check 0 forbidden relocations (`{2, 21, 22, 24, 25, 26, 27, 38}`) and empty/absent `.bss`/`.data` on BOTH `.o` and `.elf`, stack usage `< 1024 B`, and `hooks == 0`, `bss == 0` on `build/RouteFCanary.mod`.
- Pack with `--name "Route F Canary" --on route_f_canary_life --off route_f_canary_life --bss 0`.

### Exact 13-word Thumb-2 canary stub (52 bytes at VA `0x64695d00` / PA `0x04695d00`)
All 13 `u32` (little-endian) words are already verified by `llvm-objdump`:
```c
static const uint32_t CANARY_STUB[13] = {
    0x4a0ab40cu, /* push {r2, r3}; ldr r2, [pc, #0x28] (-> 0x64695d2c) */
    0x60134b0au, /* ldr r3, [pc, #0x28] (-> 0x64695d30); str r3, [r2, #0x00] */
    0xf1036853u, /* ldr r3, [r2, #0x04]; add.w r3, r3, #1 (hw1) */
    0x60530301u, /* add.w r3, r3, #1 (hw2); str r3, [r2, #0x04] */
    0x60d16090u, /* str r0, [r2, #0x08]; str r1, [r2, #0x0c] */
    0xe010f8c2u, /* str.w lr, [r2, #0x10] */
    0x7d0bb119u, /* cbz r1, 0x64695d22; ldrb r3, [r1, #0x14] */
    0x684b6153u, /* str r3, [r2, #0x14]; ldr r3, [r1, #0x04] */
    0xbc0c6193u, /* str r3, [r2, #0x18]; pop {r2, r3} */
    0xf000f8dfu, /* ldr.w pc, [pc, #0x0] (-> 0x64695d28) */
    0x636b12e5u, /* .word 0x636b12e5 (sfmc_enc_timing::setup, Thumb bit set) */
    0x64695e00u, /* .word 0x64695e00 (scratch VA) */
    0x1337cafeu, /* .word 0x1337cafe (magic) */
};
```

### Constants & addresses (verified against `av-cam.bin`)
- `PHYS_DELTA   = 0x60000000u`
- `AVCAM_PHYS   = 0x035c6000u` (verify 16-byte `LIRO_HDR` before any write)
- `G3C_PHYS     = 0x0433ccacu` (read-only; NEVER write it or `0x635d6106`/`0x63957d66`/`0x63957fe2`; refuse ON if `g3c != 0x00`)
- `VT_SLOT_PA   = 0x046a8650u` (VA `0x646a8650`, `vt_sfmc_timing` slot 2)
- `ORIG_SLOT    = 0x636b12e5u`
- `CANARY_ENTRY = 0x64695d01u` (Thumb bit set)
- `STUB_PA      = 0x04695d00u` (52 bytes)
- `SCRATCH_PA   = 0x04695e00u` (32 bytes = 8 `u32` words)
- `ZERO_CHECK_LEN = 0x140u` (`0x04695d00..0x04695e3f`)
- `/dev/mem` open flags: `O_RDWR | O_SYNC` (`2 | 0x101000` = `0x101002` on Linux ARM).
- Log file: `/tmp_bt/mods/route_f_canary.log` (`O_WRONLY | O_CREAT | O_APPEND`, `0644`), one line per `write()`.

### Lifecycle behaviour (`int route_f_canary_life(int on)`)
- **Toggle ON (`on != 0`):**
  1. Open `/dev/mem` with `O_RDWR | O_SYNC`. Verify `LIRO_HDR` at `AVCAM_PHYS`, and read `G+0x3c` (`G3C_PHYS`); refuse if `!= 0` (log `rfc_g3c_nonzero`).
  2. Read `VT_SLOT_PA`.
     - If `slot == CANARY_ENTRY` AND all 13 words at `STUB_PA` already match `CANARY_STUB`: log `rfc_already_armed` and return `0` (idempotent).
     - Otherwise require `slot == ORIG_SLOT` (`0x636b12e5`) AND all `0x140` bytes at `0x04695d00..0x04695e3f` == `0x00`; on any mismatch, log error (`rfc_slot_unexpected` / `rfc_bss_nonzero`) and return negative with zero writes.
  3. Write the 13 `u32` words to `STUB_PA..STUB_PA+0x30` and read back all 13 words to confirm DRAM persistence. On failure, zero `STUB_PA` back and return negative before touching `VT_SLOT_PA`.
  4. Write `CANARY_ENTRY` (`0x64695d01`) to `VT_SLOT_PA` and read back to confirm; on failure, restore `ORIG_SLOT` and zero `STUB_PA`.
  5. Log `rfc_armed 646a8650->64695d01` and return `0`.
- **Toggle OFF (`on == 0`):**
  1. Open `/dev/mem` with `O_RDWR | O_SYNC`, verify `LIRO_HDR`.
  2. Read `VT_SLOT_PA`. If `!= ORIG_SLOT`, write `ORIG_SLOT` (`0x636b12e5`) to `VT_SLOT_PA` and read back to confirm (log `rfc_restored` or `rfc_restore_err`). If already `ORIG_SLOT`, log `rfc_already_stock`.
  3. Read the 8 `u32` words from `SCRATCH_PA..SCRATCH_PA+0x1c` (`0x04695e00..0x04695e1c`) and log them clearly to `/tmp_bt/mods/route_f_canary.log` (e.g. `rfc_scratch w0=<magic> w1=<hits> w2=<r0> w3=<r1> w4=<lr> w5=<ff> w6=<p4> w7=<w7>`). **Leave `0x04695e00` populated** so `Step3ADump.mod` can independently confirm it.

### Unicorn selftest (`test_route_f_canary_unicorn.py`)
Must run with `open_gate_mod/.venv/bin/python -I` and verify against real `av-cam.bin`:
1. Confirm `av-cam.bin` at VA `0x646a8650` holds `0x636b12e5` and `0x64695d00..0x64695e3f` is all zero.
2. Disassemble the 13 stub words via `llvm-objdump` (if present on PATH; wrap in minimal ELF or check bytes) AND emulate calls to `0x64695d01` in Unicorn (`UC_MODE_THUMB`):
   - Call 1 with mock `PRM_AVSC_CMD` (`r1 != 0`, `*(u8*)(r1+0x14) = 5`, `*(u32*)(r1+0x04) = 0x12345678`, sentinel `r0 = 0x64112233`, `r2 = 0xaaaaaaaa`, `r3 = 0xbbbbbbbb`, `lr = 0x636b1001`, non-default APSR flags): stop at `0x636b12e4` (`uc_emu_start(..., until=0x636b12e4)`), assert `r0..r3`, `sp`, `lr`, and `cpsr` (APSR) are 100% preserved, hit count == 1, magic == `0x1337cafe`, and scratch words `0..6` match.
   - Call 2 with `r1 == 0`: assert no fault (cbz skips `r1` derefs), hit count == 2, `r0..r3`/`sp`/`lr`/`cpsr` preserved.
3. Emulate `route_f_canary_life(1)` and `route_f_canary_life(0)` through `/dev/mem` (`O_RDWR | O_SYNC` verified!), checking:
   - `ON` writes stub first, verifies readback, then writes `0x64695d01` to `0x046a8650`.
   - Second `ON` is idempotent (0 writes).
   - `OFF` restores `0x046a8650 -> 0x636b12e5` and logs all 8 scratch words while leaving `0x04695e00` intact.
   - Refusal paths: non-zero `0x64695d00..0x64695e3f`, unexpected slot `0x646a8650`, bad `LIRO`, `G+0x3c != 0`, stub readback failure (zero writes to `0x046a8650`), and forbidden addresses never written.

---

## 2. `Step3ADump.mod` Addition (`research/deep_analysis/step3a_dump_mod/`)

1. In `step3a_dump.c` (`dump_rawblk`), change `rawblk[3]` to `rawblk[4]` and append:
   ```c
   /* VA 0x64695e00 len 0x020 -- Route F Stage-1 XN canary scratch (2 full 16-byte lines). */
   rawblk[3].pa = 0x04695e00u; rawblk[3].len = 0x020u; rawblk[3].tag = "canary";
   ```
   Every `rawblk` line stays a full 16-byte read (35 + 2 = **37** lines total).
2. Rebuild `Step3ADump.mod` via `step3a_dump_mod/build_step3a_dump.py` using `open_gate_mod/.venv/bin/python`.
3. Update `test_step3a_dump_unicorn.py`: add `("canary", 0x04695E00, 0x020)` to `RAWBLK`, update the line count assertions from `35` to `37` (and `34` to `36` in the read-error case), and assert non-zero canary scratch bytes in `firmware_window` (or a separate case) emit accurately.

---

## 3. Verification & Reporting
Run:
1. `open_gate_mod/.venv/bin/python -I research/deep_analysis/route_f_canary_mod/test_route_f_canary_unicorn.py`
2. `open_gate_mod/.venv/bin/python -I research/deep_analysis/step3a_dump_mod/test_step3a_dump_unicorn.py`
3. `open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_trace_mod/test_libmpr_trace_unicorn.py`
4. `open_gate_mod/.venv/bin/python -I research/deep_analysis/open_gate_mod/test_open_gate_probe_unicorn.py`
5. Full §6 gate suite with `FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`.

Report `RouteFCanary.mod` and `Step3ADump.mod` sizes and SHA-256 hashes, all test results, and mark claims `[Proven-from-firmware]` or `[Inferred]`.
