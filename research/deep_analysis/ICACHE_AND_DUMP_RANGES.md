# Stage E — read-only dump ranges and I-cache assessment

**PIPELINE (binding):** Claude does the thinking; Codex does the doing. This report records the helper edit, static source inspection, disassembly, build, and hash pins. Experiment design, evidence judgement, and verification stay with Claude.

Evidence tags mark direct static evidence as `[Proven-from-firmware]` and conclusions or limits as `[Inferred]`. Each tagged statement names its source.

## Job 1 — dump ranges

- [Proven-from-firmware] Wave 60 lays out the `FUN_63ced432` output fields at `+0x0fc` from context `+0x24` (`0x63e4e79c`, stride `0x34`) and `+0x130` from context `+0x28` (`0x63e22724`, stride `0x12`); see `research/deep_analysis/scripts/wave60.py` `LAYOUT` and `STAGE_VERIFICATION.md`.
- [Proven-from-firmware] `DUMP` now includes read-only entries `rt_t24` at `0x63e4e79c` and `rt_t28` at `0x63e22724`. `N_DUMP` is 28 at `LEVEL == 1` and 27 otherwise in `windows/tools/camera_tests/K2_open_gate/helper/m3og_design.h:842-854`; no write block or level was added.
- [Proven-from-firmware] The task's stated byte products were arithmetically off. `47 × 0x34 = 0x98c`, and `47 × 0x12 = 0x34e`. The final ranges use those exact lengths. The stated `0x9ac` would read 32 bytes past 47 `rt_t24` rows; `0x342` would stop 12 bytes short of a full 47th `rt_t28` row.
- [Inferred] I superseded the first build after finding the size arithmetic error, corrected the two range lengths, and rebuilt. Hashes below describe only the corrected final build.

| Tagged claim | Address interval (end exclusive) | Length | File interval from base `0x635c6000` |
|---|---:|---:|---:|
| [Proven-from-firmware] `rt_t24`, 47 rows at stride `0x34` | `[0x63e4e79c, 0x63e4f128)` | `0x98c` | `[0x88879c, 0x889128)` |
| [Proven-from-firmware] `rt_t28`, 47 rows at stride `0x12` | `[0x63e22724, 0x63e22a72)` | `0x34e` | `[0x85c724, 0x85ca72)` |

- [Proven-from-firmware] Both corrected intervals are within the initialized `av-cam.bin` image: SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`, file length `0x1198578`, mapped image end `0x6475e578`. Ghidra returned complete bytes through both corrected ends; boundary reads are `ev_95fffd5ec162c22e4b9977fc45caf3e65e15258fd16d1feec2ea671dd8aefcc3` and `ev_b28cadafedf789a531f10b5749cb68ae7c01613b8e9b8c14f440c6642f05acaa`.
- [Proven-from-firmware] A pairwise interval check of the 27 non-Level-1 `DUMP` entries found no overlaps. The Level-1-only `mode_sel` entry is at `0x64616546`, outside both intervals. Ghidra's symbol inventory returned no named symbol at the corrected endpoints (`ev_f04b7f8ede792866cca491a435fa7429af6e01399949de08eec7ae479bbfca4c`, `ev_fa388f891a42d26c19976c879a1ba76e53543e3a1e8f5831383e5d36d70613f9`); that inventory excludes some variable and no-address records, so an empty endpoint lookup does not establish the absence of every unnamed object.
- [Proven-from-firmware] `0x63e22724` is also documented in `SELECTOR_TRACE.md` as the base of a `0x24`-stride descriptor source. Its 47-row span would end at `0x63e22dc0`; the known zero fallback begins at `0x63e22e88` and contains 120 zero bytes (`ev_095799dd2089a95438a8de5d03db8942cb30492723abd6c8b0947466e18ccfc2`). The corrected `rt_t28` interval is contained within that wider same-base source and ends `0x416` before the fallback. This is an overlapping interpretation at one source address; no distinct adjacent range is crossed by the corrected dump extent.
- [Inferred] For `rt_t24`, the corrected extent stays within initialized image bytes and crosses no separately listed dump interval or identified neighboring table. The exact semantic boundary after its 47th row is not named in Ghidra; this check establishes image bounds and known-table separation, not ownership of every unnamed byte.
- [Proven-from-firmware] The final build used Zig 0.13.0 and `build_m3og.sh`. Three helper artifacts differ from their prior pins; `m3og.py` now pins each rebuilt hash:

| Tagged claim | Helper artifact | SHA-256 | Bytes |
|---|---|---|---:|
| [Proven-from-firmware] rebuilt dump helper | `libJit_m3og_dump.so` | `dcf90920e7341b66ae837046e26094035034b32f7b9f8da24ef1de0143d0c3f7` | 37,540 |
| [Proven-from-firmware] rebuilt hook helper | `libJit_m3og_hook.so` | `53fbae8ffe3589400e42b78c297d1c9c49cb4672103e49877320b9548c4122c6` | 58,036 |
| [Proven-from-firmware] rebuilt hook-off helper | `libJit_m3og_hook_off.so` | `99b17c26211caeb976ba054456e668da91aa6ba60d1dd49b086b517f3c04c5ac` | 56,464 |

- [Proven-from-firmware] A comparison of all 59 `STEPS` pins with the built files found all 59 match. `m3og.py --selftest` ended with `0 failed`; every helper fits the packet limit.

## Job 2 — I-cache question

### 1. Film-sim pack behavior

- [Proven-from-firmware] I inspected the supplied Film Sims archive at `/home/brennan/.claude/uploads/866522a5-1661-4124-9a8b-7fdb72cece32/e353f90e-A7III-FW404-RecipeLab-FilmSims3D-RAM-Pack.zip` (SHA-256 `8e25fab1d3822413e37b2baa56c5c6c965157e7941f3651824b015323aa95a2f`). In `source/film_sims_3d/film_sims_3d.c`, `phys_write` maps each physical page with `mmap2(PROT_READ|PROT_WRITE, MAP_SHARED)`, writes via volatile stores, executes `dsb`, then calls `munmap` (archive lines 159-184). The installer clears SHM, writes the LIRO code blob, writes and reads back SHM metadata, then patches the vtables last (lines 395-405, 415-435, 438-467). Its `/dev/mem` descriptor requests flags `0x101002`; the same source explicitly labels `0x101000` as `O_RDONLY|O_SYNC` at line 1003.
- [Proven-from-firmware] The installer contains no explicit I-cache invalidate, D-cache clean, `cacheflush`, `__clear_cache`, or deliberate wait between writing the code and patching the vtable. Its observed sequence is code write, SHM initialization and readback, then vtable redirection. It uses an `O_SYNC` `/dev/mem` mapping, a `DSB`, and an unmap; those are present in the source and are not an explicit I-cache synchronization sequence.
- [Inferred] The pack README reports Film Sims 3D as “Works” and says it was tested on one A7 III. This is the pack author's report, not an independent cache measurement or a captured runtime proof. It shows that this installation approach reportedly ran on one body; it does not prove the helper's separate `pread64`/`pwrite64` path is equivalent or establish cross-core I-cache visibility.
- [Inferred] So, as written, the pack activates its redirect without an explicit cache-maintenance step. If its one-body success report is accurate, that implies the approach happened to work in that reported setup; it does not establish which mapping or cache behavior made it work, or make this helper's path safe.
- [Proven-from-firmware] The local helper uses `/dev/mem` with `pread64` and `pwrite64`; `m3og.c:199-200, 230-232, 444-446, 2621` shows those syscalls and opens the file as `O_RDONLY` for dump levels or `O_RDWR` for write levels. It does not request `O_SYNC` there. `linux/vtotal_bias_stage2.sh:235-236` still says the hook lacks explicit instruction-cache synchronization and remains blocked.
- [Inferred] Arm's Armv7-A guidance for self-modifying code calls for cleaning the relevant D-cache lines to the point of unification, invalidating I-cache lines, and using barriers; its example also invalidates branch prediction before `DSB`/`ISB`. A `DSB` alone does not perform those cache-line operations. Sources: [Arm Cortex-A Programmer's Guide, cache maintenance](https://support.arm.com/documentation/den0013/0400/Caches/Invalidating-and-cleaning-cache-memory) and [Arm Architecture Reference Manual, Armv7-A/R, self-modifying-code sequence](https://documentation-service.arm.com/static/5f8daeb7f86e16515cdb8c4e#page=1288).
- [Proven-from-firmware] `HOOK_MECHANISM.md` records the pack's code and LIRO addresses. The repository's root `PROVENANCE.json` has top-level `kit`, `files`, and `kit2` entries and contains no Film Sims or RecipeLab archive entry; I separately recorded the supplied archive hash above.

### 2. LIRO-tail memory attributes

- [Proven-from-firmware] The analyzed `av-cam.bin` image ends at `0x6475e578`; the LIRO tail `0x6481b300–0x648c5ffd` lies outside that initialized image. `HOOK_MECHANISM.md` and the helper source identify the runtime tail, code, and SHM addresses.
- [Proven-from-firmware] A routine at `0x6469af14` writes `r0` to CP15 `TTBR0` (`c2`) and `r1` to `DACR` (`c3`), reads `SCTLR`, uses `r2` bits `0x1000`, `0x4`, and `0x1` to control SCTLR I-cache, D-cache, and MMU bits, then writes SCTLR. The instruction sequence was disassembled from the pinned image SHA above with Capstone in ARM state.

```text
0x6469af14  mcr p15, #0, r0, c2, c0, #0
0x6469af18  mcr p15, #0, r1, c3, c0, #0
0x6469af1c  mrc p15, #0, r0, c1, c0, #0
0x6469af20  tst r2, #0x1000          ; SCTLR I bit
0x6469af2c  tst r2, #4               ; SCTLR D bit
0x6469af38  cmp r2, #0                ; MMU bit 0
0x6469af40  mcr p15, #0, r0, c1, c0, #0
```
- [Inferred] This routine proves that firmware code sets translation/cache controls, but it does not expose the TTBR/DACR values or the translation descriptors for `0x6481b300–0x648c5ffd`. Ghidra did not provide an actionable call path or descriptor table for this routine; the xref inventory has incomplete coverage, so that result does not prove there are no callers. I cannot classify the LIRO tail as cacheable, device, executable, or non-cacheable from this evidence.
- [Inferred] Wave 59 reports 791 changed bytes of 16,384 in the LIRO code window after restart (4.83%), 765 of those in the `0xAA` family. This supports that the window is not byte-stable and is consistent with scratch memory; it does not identify an MMU attribute.

### 3. Which caches matter

- [Proven-from-firmware] A captured dump, `windows/camera_private/M3K2_20261207T184319Z_vheight_off/old_result_0.txt`, reports Linux 3.0.27, processors 0-3, ARM architecture 7, CPU part `0xc05`, and hardware `ARM-CXD900X0`. The Cortex-A5 identification is consistent with Arm's [Cortex-A comparison table](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/Cortex-A%20R%20M%20datasheets/Arm%20Cortex-A%20Comparison%20Table_v4.pdf?revision=ff02efe8-e170-4cc0-ae66-9b1ef1dd3b8b#page=1).
- [Inferred] The dump establishes four Linux CPU entries. It does not map the `av-cam` execution context to one of those entries or prove whether the camera-core code runs on separate silicon cores, shares an L1/L2 domain with Linux, or uses an independent cache/coherency path. The helper's VMA-to-physical conversion and the LIRO image establish separate software address conventions; they do not establish CPU topology.
- [Inferred] If the writer's Linux mapping is write-back cacheable, the writer's D-cache state can matter. If the executing camera core has a stale I-cache line for the LIRO address, that I-cache can matter too. The target translation attributes, cache-sharing domain, alias behavior, and execution CPU are unresolved. The helper's `pread64`/`pwrite64` calls do not reveal those properties.
- [Inferred] Linux-side cache maintenance would be adequate only if the exact kernel implementation and cache-maintenance scope reach the cache used by the executing core and handle the physical/virtual aliases correctly. That relationship is not established by the captured CPU info, helper source, or firmware disassembly.

### 4. Fix assessment

- [Inferred] No cache fix was added to `m3og.c`. A `DSB` or a delay/eviction interval alone has no evidence here that it would clean the writer's data to the required point or invalidate the executing core's I-cache. Selecting a non-cacheable window also lacks evidence: the camera-core mapping attributes are unknown, and changing only the Linux mapping would not prove the camera-core mapping changed.
- [Inferred] A cache-maintenance helper cannot be called safe until the exact Linux `/dev/mem` behavior, the camera-core translation/cache domain, and a supported operation that reaches the executing core are established. A camera-core maintenance routine or a documented/coordinated cache-flush path would need to be identified and its scope shown before redirect activation.
- [Inferred] This static work cannot show actual camera cache hits, the LIRO tail's live page attributes, or whether a Linux cache operation reaches the camera-core instruction cache. The Unicorn harness does not model hardware cache behavior; no camera or service-mode operation was performed.
- [Inferred] No camera, USB, sudo, `--go`, or commit operation was performed; evidence here comes from local files, offline disassembly, builds, and selftests.

## Gate results

The following are the full offline gates from HANDOFF section 6 plus the requested newer gates. The selftests read local firmware, source, and dump fixtures; they are not camera runs.

| Gate | Result |
|---|---|
| [Proven-from-firmware] `wave40.py selftest` | **FAIL — 46 passed, 1 failed.** The one failure expects the previous Wave 45 dump library hash; the rebuilt dump has hash `dcf90920…`. |
| [Proven-from-firmware] `wave45.py selftest` | **FAIL — 24 passed, 1 failed.** Its unchanged assertion expects `N_DUMP` 26/25; the requested entries make it 28/27. |
| [Proven-from-firmware] `wave47.py selftest` | PASS — 16 passed, 0 failed. |
| [Proven-from-firmware] `wave48.py selftest` | PASS — 34 passed, 0 failed. |
| [Proven-from-firmware] `wave51.py selftest` | PASS — 22 passed, 0 failed. |
| [Proven-from-firmware] `wave52.py selftest` | PASS — 29 passed, 0 failed. |
| [Proven-from-firmware] `wave53.py selftest` | PASS — 15 passed, 0 failed. |
| [Proven-from-firmware] `wave55.py selftest` | PASS — 21 passed, 0 failed. |
| [Proven-from-firmware] `wave49.py selftest` | **FAIL — 33 passed, 1 failed.** Its unchanged “no committed library is modified in the working tree” assertion sees the three rebuilt `.so` files. |
| [Proven-from-firmware] `wave50.py selftest` | PASS — 32 passed, 0 failed. |
| [Proven-from-firmware] `wave54.py selftest` | **FAIL — 34 passed, 1 failed.** Its unchanged working-tree assertion sees the same three rebuilt `.so` files. |
| [Proven-from-firmware] `linux/rt_table.py --selftest` | PASS — 37 of 37 gates. |
| [Proven-from-firmware] `linux/diff_dump.py --selftest` | PASS. |
| [Proven-from-firmware] `linux/extract_result.py --selftest` | PASS — 6 of 6 gates. |
| [Proven-from-firmware] `wave56.py selftest` | PASS — 35 passed, 0 failed. |
| [Proven-from-firmware] `wave57.py selftest` | PASS — 17 passed, 0 failed. |
| [Proven-from-firmware] `wave58.py selftest` | PASS — 18 passed, 0 failed. |
| [Proven-from-firmware] `wave59.py selftest` | PASS — 42 passed, 0 failed. |
| [Proven-from-firmware] `wave60.py selftest` | PASS — 34 passed, 0 failed. |
| [Proven-from-firmware] `trace_rt_t14_selector.py selftest` | PASS — 62 passed, 0 failed. |
| [Inferred] `hook_harness.py selftest` | PASS — 18 passed, 0 failed; this is offline emulation and makes no cache-behavior claim. |
| [Inferred] `m3og.py --selftest` | PASS — 0 failed; all 59 library pins match the built artifacts. |

- [Inferred] No gate was edited to make it pass. The four red results above are the stale Wave 40/45 expectations and working-tree checks that conflict with the requested rebuild; they remain visible for Claude's review.

## Verdict on --hook

[Inferred] **UNRESOLVED — STAY BLOCKED.** The film-sim source has no explicit I-cache synchronization, but its reported single-camera success does not establish this helper's cache path. The firmware contains code that writes translation/cache controls, but the LIRO-tail descriptors and cache domain remain unknown. Keep the existing block in `linux/vtotal_bias_stage2.sh`.

[Inferred] Evidence that would settle this includes the live camera-core translation descriptors for the LIRO physical range, the CPU/core and cache-coherency topology for Linux and `av-cam`, and a supported cache-maintenance operation proven to reach the core that will fetch the injected instructions. Without those items, `/dev/mem` writes alone do not establish safe instruction visibility.
