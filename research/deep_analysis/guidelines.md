`# Sony A7 III (ILCE-7M3, FW 4.04) Mod, Build & Analysis Guidelines

> **Bootstrap Rule:** Read this file before static analysis, code edits, `.mod` builds, or `MLV2.TAR` staging. Treat these rules as binding unless the user explicitly overrides them.

---

## 1. Execution Mode & Hard Prohibitions
- **Use subagents to divide the work cleanly:** Use sub-agents when working with static analysis if required. If the analysis region of addresses is a large area or if you are scanning the callers of many functions, use subagents to divide the work and speed up the process while maintaining a main parent agent overlooking their work. If they hallucinate, get off task or fail, fix their mistakes and route them on the right path. If making .mod files or building/compiling/scripting, only a single agent is required.
- **Never run without explicit user request:** `sudo`, USB/PMCA commands, camera-flashing scripts, or `git commit` / `git push`.
- **Never delete existing `.mod`, `.c`, or `.S` files** when pruning a pack—change the allowlist in `pack/build_custom_pack.py` instead.
- **Never run live camera tests** unless asked. On Linux, live `fetch_mod_log.py` USB capture must run on native Linux (not WSL2 `usbipd-win`, which drops Mass Storage → Service Mode re-enumeration).
- **Blocker rule:** If blocked by missing hardware evidence, toolchain failure, or unresolvable conflict, do **not** guess or loop. Write a concise blocker note under `research/handoffs/` (where stopped, exact cause, evidence, next step) and proceed to the next independent task.

---

## 2. Canonical Environment, Firmware & Extracted Libraries
- **Repo Root:** `/home/brennan/a7iii-deep-analysis/`
- **Pack Root:** `/home/brennan/a7iii-deep-analysis/pack/` *(there is no `research/deep_analysis/pack/`)*
- **Handoffs:** `/home/brennan/a7iii-deep-analysis/research/handoffs/`
- **Python RE Venv:** `/home/brennan/.venv-a7iii/bin/python3` (`unicorn 2.1.4`, `capstone 5.0.7`, `pyelftools 0.33`)
- **Cross-Compiler / Linker:** `/home/brennan/.local/bin/python-zig` (`cc` + `ld.lld`) — **always** set `ZIG_GLOBAL_CACHE_DIR=/home/brennan/.cache/zig-a7iii` (never `/tmp/...`). Avoid hardcoded macOS paths (e.g., `/opt/homebrew/...`, `/Users/lovewaveph/...`).
- **Target RTOS Image (`av-cam.bin`):**
  - Path: `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`
  - Size: `18,449,784` B (`17.60 MiB`), flat VA base `0x635c6000` (`PA = VA - 0x60000000`)
  - SHA-256: `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`
- **Extracted Userspace Shared Libraries (152 `.so` files):** `/home/brennan/a7iii/nflasha15_ext/lib/`
  - Key pinned hashes: `libObj.so` (`1117453a…`), `viewUnified2.so` (`f561a1e5…`), `libtestcmd.so` (`2f90a952…`), `im.elf` (`de26c4b2…`). Record the binary name, base, SHA-256, and exact offset for every cited symbol.

---

## 3. Fast Static Analysis & Evidence Standards
- **Use cached Thumb-2 listing first:** Search `/home/brennan/a7iii-deep-analysis/cache/av-cam-thumb.asm` with `rg` / `sed` / `awk` for xrefs, branches, callers, and struct accesses.
- **No whole-binary Capstone scans:** Restrict Capstone disassembly to slices `<= 0x2000` bytes around known VAs or to verifying generated hook/trampoline bytes.
- **Whole-image indexes are candidates, not APIs:** `research/deep_analysis/functions.json` (112,059 rows; ~91.2% of code span), `litmap.json`, `picmap.json`, `dispatch.json`, and `mmio.json` do not prove semantic names, C ABIs, or hook safety. Verify exact stock bytes and call conventions before use.
- **Evidence tagging:** Keep status explicit on every symbol/offset:
  - `CONFIRMED_A7III` (verified in A7 III FW 4.04 binary with hash + fingerprint/disassembly)
  - `UNCONFIRMED_A7III` (candidate/inferred/missing fingerprint or ABI proof)
  - `ZVE10_ONLY` / other model tag (reference only—**never** use raw value in A7 III `.mod` code)
  - `CONFLICT` (disagreeing sources—do not silently pick a winner)
- **Cross-model hard guardrail:** Never transplant raw addresses, vtable indices, struct offsets, key IDs, partition maps, USB IDs, or BootROM ranges from `ZV-E10`, `ILCE-6400`, `A7C`, `A7R4A`, or `Astra` into A7 III FW 4.04 without independent verification against A7 III binaries.
- **Known doc traps (verify against source/binary, not prose):**
  - `docs/unified/` is a partial seed index, not an exhaustive dump of the repo or `ref_repos/`.
  - `pack/docs/HANDOFF_MENU_TOUCH.md:63-65` quotes **ILCE-6400** VAs (`0x14579428`, `0x14286c03`, `0x14286ba7`); A7 III 4.04 values live in `pack/src/menu_touch_full/menu_touch_full.c:135-169`.
  - `docs/09-bitrate-table-map.md` has a stale peak-Mbps column for 56/66 rows (real formula: `raw * 2^(cpb1+6) / 1e6`; `+0x20` is GOP `2N`).
  - `pack/src/quick_menu/quick_menu.c:8-9` (C3=`0x150103b2/b1`) conflicts with `prism-research` E0869 (C2=`0x150103b0`). Also note A7 III key IDs are shifted `+0x10` relative to ILCE-6400 (`mods_ui.c`).
  - `a7iii-mods-private/src/false_color/false_color.c:21` comment says `c0=G,c1=B,c2=R`; camera-verified order is `R,G,B`.
  - `a7iii-mods-private` has diverging `MLV2.TAR` builds vs `pack/`—always check `manifest.json` + SHA-256 before assuming what is staged.

---

## 4. `.mod` Compile ABI, `SMOD v2` & Pack Rules
1. **Strict 4-byte alignment:** Total `.mod` size **must** satisfy `len(mod) % 4 == 0`.
2. **Required compile ABI:** 32-bit ARM Cortex-A5, Thumb-2, `-mfloat-abi=softfp`, `-fpie`, `-fvisibility=hidden`, `-ffreestanding -fno-builtin -nostdlib -nostartfiles -fno-stack-protector`.
   - Use `-mgeneral-regs-only` (no VFP/NEON, no libgcc div/memcpy/memset helpers) for UI/loader modules like `ModsUI` and `core.bin`.
   - Use `-mno-movt` when library/firmware addresses must sit in literal pools for `RLC1` relocation.
   - Avoid conflicting `-mfpu=` flags in the same builder command.
3. **Forbidden ELF relocations (reject at build time):** `R_ARM_ABS32`, `R_ARM_GOTOFF32`, `R_ARM_GOTPC`, `R_ARM_GOT32`, `R_ARM_PLT32`, `R_ARM_GLOB_DAT`, `R_ARM_JUMP_SLOT`, `R_ARM_TARGET1`.
4. **`SMOD v2` header & trailers:**
   - Validate magic (`0x444F4D53`), version (`2`), `hook_count <= 8`, code bounds, `fnv1a_32`, and unique human-readable Tab 7 display name.
   - Validate `RLC1` magic + checksum whenever flag bit 2 (`SMOD_V2_FLAG_RELOC`) is set.
   - Respect loader core limits (`CTX_VERSION 2`: 12 mods; `CTX_VERSION 6`: 16 mods / 3 pages / 4 folders).
   - Keep submenu option bytes explicit (`--submenu-bss-off`) and separate from module state inside `__smod_bss`.
5. **Deterministic staging & paired digest:**
   - Stage only through `/home/brennan/a7iii-deep-analysis/pack/build_custom_pack.py`.
   - Verify `tar -tvf MLV2.TAR` sizes (`% 4 == 0`) and `sha256sum` match built `.mod` files.
   - Always deploy `MLV2.TAR` and its matching digest-patched `libJit.so` **together**, followed by `sync` before ejecting.
   - **Volatile code ≠ volatile state:** RAM-loaded `.mod` code clears on battery pull, but writes to Sony settings/Picture Effect/`Backup.bin` can persist across power-off. Avoid `Backup.bin`/flash writes unless explicitly requested with tested rollback.

---

## 5. Hook Architecture, Cacheflush & Hardware Safety
Distinguish the two hook classes—**never mix their rules**:

### A. RTOS copied trampolines (`av-cam.bin` hooks/probes)
1. **Self-contained trampoline:** Zero relocations in the trampoline `.o`; literal pools must lie wholly inside the copied image; no `BL`/`BLX` into `.mod` C (only replay an existing indirect `blx rN` when replacing one).
2. **Runtime-proven scratch only:** Never trust static zero bytes in `av-cam.bin` (may be live BSS/RAM). Reuse a scratch range proven clean by a mutually exclusive hardware probe and document provenance.
3. **Mandatory ON precheck:** Verify exact stock bytes at every hook VA and scan the entire scratch window for zeros; abort and log `precheck=FAIL window_not_zero` on any foreign byte.
4. **Install/restore:** Open `/dev/mem` (`O_RDWR | O_SYNC`), `mmap2`, patch with one aligned 32-bit store followed by `dmb sy`. **Never call ARM `cacheflush` (`svc #0`) on this RTOS hook path.**
5. **Mandatory OFF drain:** Restore exact stock bytes, drain up to `30 x 50 ms` with three stable reads, verify scratch magic before clearing (else log `status=FAIL foreign_scratch_kept`).

### B. Linux userspace hooks & GPU `postRender` (`PRH1`)
1. **SMP cacheflush (userspace code patching only):** When installing userspace trampolines/dispatchers (e.g., `prism-loader` `core.bin`/`shim.c` or initial `PRH1` dispatcher setup), flush I-cache across CPUs using `ml_flush_all()` (`sched_setaffinity`, Cortex-A5 `cacheflush` is per-core!).
2. **`PRH1` GPU `postRender` rules:** Verify `postRender`'s 16-byte fingerprint; keep callbacks synchronous on Sony's UI thread (no background render thread); **never** clear Sony's `[GraphicsEngine+0x22c]` after linking the hub. On OFF, clear only the mod's hub slot (`0–7`), issue barrier, and wait `20 ms`. Check current slot assignments (`0` HUD, `1` RecipeLab, `2` FilmSims3D, `3` Arrivederci, `4` LvProbe, `5` FalseColor, `6–7` free) and note the dispatcher iterates 9 pointers (`prev_cb` + `slots[0..7]`).
3. **Cross-mod collision check:** Before staging, confirm zero overlap in patched VAs, `PRH1` slots, key hooks, and scratch RAM ranges against every other mod enabled in the same pack.

---

## 6. Mandatory Pre-Staging Checks & Log Sync
Before declaring any `.mod` or pack ready for camera testing, finish edits first and run build + verification in a single clean pass (exit `0`):
1. **Binary & contract checks:** Confirm firmware/library SHA-256, exact stock hook bytes, ABI flags, forbidden-relocation check, `size % 4 == 0`, slot/scratch bounds.
2. **Capstone check:** Confirm patched hook + trampoline entry/exit preserve `r0-r12`, `lr`, `apsr`, NULL-safety, stock-instruction replay, and exact return VA.
3. **Unicorn selftest (`verify_<mod>.py --selftest` or `test_*_unicorn.py`):** Must emulate `ON`, multiple invocations, register/SP/stack preservation, stock replay, clean `OFF`, timeout/abort `OFF`, nonmatching inputs, and NULL/invalid/unaligned pointers without faults. For `RLC1` mods, test at **two distinct library load bases**.
4. **Log collector sync:** Whenever building a **new** `.mod`, register it in `/home/brennan/a7iii-deep-analysis/research/deep_analysis/scripts/fetch_mod_log.py` (not required for static-analysis-only tasks).
5. **Pack check:** `build_custom_pack.py` exits `0`; print confirmation of `MLV2.TAR` verification + `fetch_mod_log.py` sync (if applicable).

---

## 7. Standard Final Report Format
Report concisely:
1. **Mode & Safety:** Single-agent confirmation, target hashes, scratch/slot/hook overlap check, confirm no camera/USB/flash commands were run.
2. **Build & Verification:** PASS/FAIL table for ABI/reloc check, `size % 4 == 0`, Capstone check, Unicorn selftest, and `fetch_mod_log.py` sync.
3. **Pack & Artifacts:** Exact paths and SHA-256 hashes of `MLV2.TAR`, `libJit.so`, built `.mod`s, and any blocker docs written.
