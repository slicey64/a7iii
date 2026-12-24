# Codex Task — Build & Selftest `Step3ADump.mod` (Read-Only Step 3A Bisect + Option-2 Prep)

Build a tiny, strictly read-only SMOD v2 lifecycle mod (`Step3ADump.mod`) inside
`research/deep_analysis/step3a_dump_mod/` using `research/deep_analysis/libmpr_enum_mod/`
and `research/deep_analysis/open_gate_mod/` as templates.

## Scope & Paths

Create `research/deep_analysis/step3a_dump_mod/` containing:
1. `step3a_dump.c`
2. `build_step3a_dump.py`
3. `test_step3a_dump_unicorn.py`
4. `README.md`
5. Built output `build/Step3ADump.mod` (+ `build/step3a_dump.o`, `build/step3a_dump.elf`)

Use `research/deep_analysis/open_gate_mod/.venv/bin/python` (has `ziglang`, `pyelftools`,
`unicorn`) and `/home/brennan/bionz-x-research` (`tools/native_camera/mlv2/mod_v2.ld`,
`tools/research/pack_mod_v2.py`).

## Exact Requirements

1. **Read-only contract**:
   - Open `/dev/mem` with **`O_RDONLY` (`0`) ONLY** (never `O_RDWR`, never write to `/dev/mem`).
   - NEVER issue `pwrite64` (181), `mprotect` (125), `ptrace` (26), or `cacheflush` (0xf0002).
   - No `.bss` or `.data`, no pointer arrays (`0` hooks, `0` forbidden relocs,
     `--name "Step 3A Dump" --on step3a_dump_life --off step3a_dump_life --bss 0`).
   - Keep stack usage strictly under **1 KiB** (`512`-byte chunk buffer, NO `64 KiB` stack
     buffer!) and verify via `.su` or object prologue in `build_step3a_dump.py`.

2. **Behaviour (`int step3a_dump_life(void *bss, int on)`)**:
   - `(void)bss;`, same read-only dump on `on=1` and `on=0`, return `0` on success (negative
     only if `/dev/mem` open fails or LIRO magic fails).
   - Log line-by-line (`O_WRONLY|O_CREAT|O_APPEND`, `0644`) to `/tmp_bt/mods/step3a_dump.log`.
   - Emit `s3a_begin on=<0|1>`.
   - Verify LIRO header (16 bytes `0a 00 00 ea 4f 52 49 4c 04 00 00 00 44 60 5c 63`) at
     `PA 0x035c6000`. If mismatch or read fail, log `s3a_liro_bad` and return `-2`.
   - **Check 1 — `sfmc_enc_timing` (`vptr = 0x646a8648u`):**
     a. First check `SFMC_SINGLETON` at `PA 0x041ae8a4` (7 u32s; slots `4..6`: if `p !=
        0xffffffffu && p >= 0x10000u`, convert `PA = (p >= 0x60000000u ? p - 0x60000000u : p)
        + 0x1ce8u` and inspect if `vptr == 0x646a8648u`).
     b. Scan `PA 0x11000000u .. 0x12000000u` in `512`-byte chunks via `pread64` (`sc6`) for
        4-byte-aligned `0x646a8648u`.
     c. For every hit `phys` (cap printed hits at 32, still count total), read individual fields
        via `pread64` (no big `0x3b0` stack struct!):
        - `+0x1f4` (u32 `ff`)
        - `+0x1f8..+0x201` (`f1f8`, `f1f9`, `f1fa`, `f1fb`, `f200`)
        - `+0x2b8 + 0x34` (`src34` u8), `+0x38` (`w` u16), `+0x3a` (`h` u16), `+0x42` (`codec` u8),
          `+0x48` (`src48` u8), `+0x4e` (`fps` u16)
        - `+0x39c` (`w39c` u32), `+0x3a0` (`w3a0` u32), `+0x3a4` (`b3a4` u8)
        - Wave-28 signature: `sig_ok = (f1f8 == 0x50 || f1f8 == 0x20) && (f1f8 == f200)`.
        - Emit:
          `s3a_timing src=<singleton|scan> phys=<8hex> ff=<8hex> f1f8=<2hex> f200=<2hex> w=<dec> h=<dec> fps=<dec> codec=<2hex> src34=<2hex> src48=<2hex> w39c=<8hex> w3a0=<8hex> sig=<PASS|FAIL>`
     d. Emit `s3a_timing_done hits=<dec> sig_pass=<dec> rerrs=<dec>`.
   - **Check 2 — Stage-A `.rodata` readback (18 u32s, `PA = VA - 0x60000000u`):**
     Read all 18 blocks matching `open_gate_probe.c` (`BLK[18]`):
     - `create_ch` rows 37–42 `+0x18`: `0x63e38fb8, fe0, 0x63e39008, 030, 058, 080`
       (stock `0x08700f00`, expected patched `0x08700cc0`)
     - `config` `+0x20`: `0x63e34ee8, f4c` (stock `0x08004650`, patched `0x0800001e`);
       `0x63e34fb0, 0x63e35014, 078, 0dc` (stock `0x08003840`, patched `0x08000018`)
     - `config` `+0x60`: `0x63e34f28, f8c, ff0, 0x63e35054, 0b8, 0x63e3511c`
       (stock `0x00000008`, patched `0x00000000`)
     Count `patched`, `stock`, `other`, `rerr`. For any word != expected patched, emit:
     `s3a_blk_diff idx=<dec> va=<8hex> val=<8hex> state=<stock|other|err>`
     Emit `s3a_stagea patched=<dec>/18 stock=<dec> other=<dec> rerr=<dec>`.
   - **Check 3 — Option-2 (Route F) prep ranges:**
     - Hex-dump `vt_sfmc_timing` (`PA 0x046a8640`, `0x50` bytes) as 4-u32 lines:
       `s3a_vt1 va=<8hex> <8hex> <8hex> <8hex> <8hex>`
     - Hex-dump `vt_imager_prod` (`PA 0x046bb138`, `0x180` bytes) as 4-u32 lines:
       `s3a_vt2 va=<8hex> <8hex> <8hex> <8hex> <8hex>`
     - Scan `bss_cold_tail` (`PA 0x04695000`, `0x1b00` bytes) in `512`-byte chunks; track
       contiguous all-zero byte runs. Log every run `>= 0x100` bytes (cap 16 lines) and emit
       longest run:
       `s3a_bss_zero_best pa=<8hex> va=<8hex> len=<8hex>`
   - Emit `s3a_done`.

3. **Selftest (`test_step3a_dump_unicorn.py`)**:
   - Load real `av-cam.bin` (for `PA 0x035c6000..0x04800000`), verify `vt_sfmc_timing`,
     `vt_imager_prod`, `bss_cold_tail` zero runs, and Stage-A stock vs patched detection.
   - Emulate `PA 0x11000000..0x12000000` (map only needed pages or a sparse memory hook/backed
     window in Unicorn — `0x11000000..0x12000000` is only 16 MiB so `uc.mem_map` isn't even
     needed if `pread64` reads from a Python bytearray/dict in `hook_intr`!) with:
     - Case 1: configured `sfmc_enc_timing` hit (`ff=6, f1f8=0x50, f200=0x50, w=3840, h=2160`)
       AND an unconfigured poison slot (`0xaaaaaaaa` at `+0x1f8`/`+0x200`) -> `sig=PASS` vs `FAIL`.
     - Case 2: Stage-A all-18 patched (`patched=18/18`) vs 2 reverted to stock (`patched=16/18 stock=2`).
     - Case 3: Bad LIRO header -> refuses with `-2` and `s3a_liro_bad`.
     - Case 4: Read-only invariant across every run (`open("/dev/mem")` flags `== O_RDONLY`,
       zero `pwrite64`/181, `mprotect`/125, `ptrace`/26, `cacheflush`/0xf0002).

## Exclusions
- Do NOT touch `open_gate_mod/`, `libmpr_enum_mod/`, `FINDINGS.md`, camera, USB, `sudo`, or git.
- Run `build_step3a_dump.py` and `test_step3a_dump_unicorn.py` (plus regression on
  `open_gate_mod/test_open_gate_probe_unicorn.py` and `libmpr_enum_mod/test_libmpr_enum_unicorn.py`).
