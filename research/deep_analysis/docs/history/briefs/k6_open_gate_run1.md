# Brief k6 — update `OpenGateProbe.mod` for Run 1 (12 Stage-A words + 4 `libmpr.so` words)

**Owner:** codex. **Scope:** `research/deep_analysis/open_gate_mod/` only.
Do not touch `FINDINGS.md`, `step3a_dump_mod/`, `libmpr_trace_mod/`, `libmpr_enum_mod/`,
or `/home/brennan/Downloads/a7iii-mods-private-main/`. Do not commit. Do not touch the camera,
service mode, USB or `sudo`.

## Why
The Run-1 spec (`RUN1_OPERATOR_RUNBOOK.md`, `FINDINGS.md` Waves 77 & 82) requires:
1. Leaving `create_ch` rows 37..42 (`0x63e38fb8..0x63e39080`) at **stock `3840x2160`** so
   `Step3ADump.mod` reads `s3a_stagea patched=12/18 stock=6 other=0 rerr=0`.
2. Patching **all four** `FileFormat` sites in `libmpr.so` (`0x35ea60`, `0x35e64c`, `0x35e328`,
   and `0x85d630`) rather than only `0x85d630` (which is dead for the `MovieEncoderIf`
   vtable route).

`open_gate_probe.c` currently still has the Step-3A table (all 18 Stage-A blocks and only
`0x85d630` in `libmpr.so`), which blocks Run 1.

## 1. Stage A changes (`av-cam` `.rodata` via `/dev/mem`)

Remove the 6 `create_ch` rows (`0x63e38fb8`, `0x63e38fe0`, `0x63e39008`, `0x63e39030`,
`0x63e39058`, `0x63e39080`) from `BLK[]` so `N_BLOCKS == 12` and ONLY the 12
`config_start_param_avc` alignment words remain:

| VA | stock (LE u32) | target (LE u32) | role |
|---|---|---|---|
| `0x63e34ee8` | `0x08004650` | `0x0800001e` | row 37 `+0x20` |
| `0x63e34f4c` | `0x08004650` | `0x0800001e` | row 38 `+0x20` |
| `0x63e34fb0` | `0x08003840` | `0x08000018` | row 39 `+0x20` |
| `0x63e35014` | `0x08003840` | `0x08000018` | row 40 `+0x20` |
| `0x63e35078` | `0x08003840` | `0x08000018` | row 41 `+0x20` |
| `0x63e350dc` | `0x08003840` | `0x08000018` | row 42 `+0x20` |
| `0x63e34f28` | `0x00000008` | `0x00000000` | row 37 `+0x60` |
| `0x63e34f8c` | `0x00000008` | `0x00000000` | row 38 `+0x60` |
| `0x63e34ff0` | `0x00000008` | `0x00000000` | row 39 `+0x60` |
| `0x63e35054` | `0x00000008` | `0x00000000` | row 40 `+0x60` |
| `0x63e350b8` | `0x00000008` | `0x00000000` | row 41 `+0x60` |
| `0x63e3511c` | `0x00000008` | `0x00000000` | row 42 `+0x60` |

Keep all Stage-A safety invariants unchanged:
- Verify `LIRO_HDR` at `AVCAM_PHYS = 0x035c6000`.
- Read `G+0x3c` (`0x6433ccac`, PA `0x0433ccac`) and refuse `ON` unless `0x00`; never write it
  or the forbidden addresses (`0x635d6106`, `0x63957d66`, `0x63957fe2`).
- Check all 12 blocks hold stock or target before writing any; read back every write; full
  rollback on failure.
- `og_avcam_on 0000000c` / `og_avcam_off 0000000c` when all 12 flip; full `og_pre_on 00000fff`
  when repeated `ON`.

## 2. Stage B changes (`libmpr.so` `.text`, in-process)

Replace the single `LIBMPR_OFF` with a 4-entry table (`N_LIBMPR = 4`), verified against
`/home/brennan/a7iii/nflasha15_ext/lib/libmpr.so` (`12,516,292 B`):

| file offset | stock (LE u32) | stock bytes | target (LE u32) | target bytes | site |
|---|---|---|---|---|---|
| `0x35ea60` | `0xf107465b` | `5b 46 07 f1` | `0xf1072306` | `06 23 07 f1` | builder `0x35ea08` (`0x3002`) |
| `0x35e64c` | `0x465b9304` | `04 93 5b 46` | `0x23069304` | `04 93 06 23` | builder `0x35e5ec` (`0x3005`) |
| `0x35e328` | `0x465b9304` | `04 93 5b 46` | `0x23069304` | `04 93 06 23` | builder `0x35e2c8` (`0x3007`) |
| `0x85d630` | `0x3b1b600b` | `0b 60 1b 3b` | `0x3b1a600b` | `0b 60 1a 3b` | `MprLibCore::PreProc` (`0x85d632`) |

Requirements for Stage B:
1. **Mapping check (`find_libmpr_self`):** Parse the `r-x` `libmpr.so` mapping(s) in
   `/proc/self/maps` (`start-end perms pgoff ... libmpr.so`) so every offset `off` resolves via
   `vaddr = start + (off - pgoff)` and verify `off >= pgoff` and `vaddr + 4 <= end` (in case
   `/proc/self/maps` splits RX or has a non-zero `pgoff`). Keep stack-only parsing (no `.bss`/`.data`).
   If `libmpr.so` is not mapped in this process, log `libmpr_not_in_self` and return `1`
   (Stage A applied, Stage B deferred) without writing any Stage-B address.
2. **All-or-nothing pre-check + rollback:** Before calling `mprotect(RWX)` on any Stage-B page,
   inspect **all 4** Stage-B addresses and verify every site matches either `stock` or `target`.
   If any site holds unexpected bytes, log `libmpr_unexpected <vaddr>` and return `-9` with
   **zero** writes to `libmpr.so` (and if ON, wait: keep Stage-B pre-check atomic so partial
   Stage-B state cannot be written; if a later write/readback fails, restore any already-written
   Stage-B words with `mprotect` + `cacheflush` + `mprotect(RX)` before returning `-9`).
3. **Cache coherency & scalar code:** For each Stage-B word that needs changing, `mprotect` its
   4 KiB page `PROT_READ|PROT_WRITE|PROT_EXEC`, write the 4 bytes, call `__ARM_NR_cacheflush`
   (`vaddr` to `vaddr + 4`), restore `PROT_READ|PROT_EXEC`, and read back to verify. Keep
   `-fno-vectorize -fno-slp-vectorize` in `build_open_gate_probe.py` if needed, and ensure
   zero forbidden relocations and empty `.bss`/`.data`.
4. **Log clearly:** Keep `og_libmpr_on` / `og_libmpr_off` logging (e.g. `og_libmpr_on <mask_or_base>`
   plus/or existing format so `og_libmpr_on` / `og_libmpr_off` remain grep-friendly).
5. **Non-overlap with `LibmprTrace.mod`:** Assert in `test_open_gate_probe_unicorn.py` that none
   of the 4 Stage-B `[off, off+4)` ranges overlap any of `LibmprTrace.mod`'s 8-byte detour
   ranges (`0x85d574+8`, `0x35a48c+8`, `0x35ea08+8`, `0x35e5ec+8`).

## 3. Build, selftest, and regression gates

1. Build using `open_gate_mod/.venv/bin/python`:
   ```sh
   research/deep_analysis/open_gate_mod/.venv/bin/python -I \
     research/deep_analysis/open_gate_mod/build_open_gate_probe.py \
     --python research/deep_analysis/open_gate_mod/.venv/bin/python
   ```
   Verify `hooks == 0`, 0 forbidden relocs, `.bss`/`.data` empty.
2. Update `research/deep_analysis/open_gate_mod/test_open_gate_probe_unicorn.py` and run it:
   - Check all 12 Stage-A stock/target words AND all 4 `libmpr.so` stock words against the
     real `av-cam.bin` and `libmpr.so` binaries.
   - Verify `ON` patches the 12 Stage-A words + all 4 `libmpr.so` words, and **leaves the 6
     `create_ch` words (`0x63e38fb8..0x63e39080`) byte-identical to stock `0x08700f00`**.
   - Verify `OFF` restores all 12 Stage-A words and all 4 `libmpr.so` words byte-identically.
   - Verify idempotent second `ON` (`og_pre_on 00000fff`, 0 av-cam writes, 0 libmpr writes)
     and idempotent second `OFF`.
   - Verify all refusal & rollback cases (including unexpected bytes on Stage-B site #3 refusing
     with `-9` and **zero** writes to sites #1/#2, plus non-overlap with `LibmprTrace.mod`
     detours).
3. Run regression on the sibling Unicorn selftests:
   - `open_gate_mod/.venv/bin/python -I research/deep_analysis/step3a_dump_mod/test_step3a_dump_unicorn.py`
   - `open_gate_mod/.venv/bin/python -I research/deep_analysis/libmpr_trace_mod/test_libmpr_trace_unicorn.py`
4. Run the §6 gates with `FW=/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`.
5. Update `research/deep_analysis/open_gate_mod/README.md` to match the Run-1 12+4 behavior, and
   report `build/OpenGateProbe.mod` size + sha256, all test results, and `[Proven-from-firmware]`
   / `[Inferred]` tags.
