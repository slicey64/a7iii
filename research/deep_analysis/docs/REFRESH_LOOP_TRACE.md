# Stage F — dump ranges and refresh-loop trace

**Pipeline (binding):** Claude does the thinking; Codex does the doing. Disassembly, decompilation, helper C, builds, and hash pinning are recorded here as Codex work. Experiment design, evidence judgement, and verification stay with Claude.

Evidence tags mark each factual claim. `[Proven-from-firmware]` refers to the local firmware, helper source/build, or static analysis; `[Proven-from-camera]` refers to recorded camera/dump evidence; `[Inferred]` marks interpretation, bounded negative results, and host-gate outcomes.

## Job 1 — correct the dump-only ranges

### Source and build

- [Proven-from-firmware] In `windows/tools/camera_tests/K2_open_gate/helper/m3og_design.h:838-856`, `N_DUMP` is now 28 under `#if LEVEL == 1` and remains 25 in the `#else`. The two new entries are inside a `#if LEVEL == 1` block in the `DUMP[]` initializer, matching the existing `mode_sel` guard. Their records are `rt_t24` at `0x63e4e79c` for `0x98c` bytes and `rt_t28` at `0x63e22724` for `0x34e` bytes.
- [Proven-from-firmware] The requested products are exact: `47 × 0x34 = 0x98c` and `47 × 0x12 = 0x34e`. The source keeps both ranges out of every write-level initializer.
- [Proven-from-firmware] I rebuilt only `LEVEL=1` (`libJit_m3og_dump.so`) with the repository's Zig 0.13.0 dump profile (`-Os`, ARM Cortex-A5 target and the `build_m3og.sh` flags). I did not run the all-level build script. A repeat compile to `/tmp/libJit_m3og_dump_stagef_repro.so` produced the same SHA-256 and `cmp` returned 0.
- [Proven-from-firmware] The committed dump helper hash is `54186c7f4b7a36f361b66e8ce6b7b4c7315f75f78ea2963faaadc20d0309a16e`; the rebuilt and independently repeated hash is `dcf90920e7341b66ae837046e26094035034b32f7b9f8da24ef1de0143d0c3f7`.

| [Proven-from-firmware] Build | SHA-256 |
|---|---|
| Committed dump helper | `54186c7f4b7a36f361b66e8ce6b7b4c7315f75f78ea2963faaadc20d0309a16e` |
| Rebuilt Stage F dump helper, repeat compile | `dcf90920e7341b66ae837046e26094035034b32f7b9f8da24ef1de0143d0c3f7` |

- [Proven-from-firmware] Before pinning, I parsed the range records from the committed and rebuilt ELF files. The rebuilt table has the 26 old records in the same order with every old name, address, and length unchanged, plus exactly `rt_t24` and `rt_t28`. This proves the intended range-table change; it is not a claim that every byte of the two ELF files is identical outside the changed records.
- [Proven-from-firmware] After that comparison, I replaced the dump hash in both `m3og.py`'s `STEPS["dump"]` and `research/deep_analysis/scripts/wave40.py:53` (`DUMP_SHA_W45`) with `dcf90920e7341b66ae837046e26094035034b32f7b9f8da24ef1de0143d0c3f7`.
- [Proven-from-firmware] The corrected build passes the dump pin in `m3og.py --selftest`, `wave40.py selftest`, and `wave45.py selftest`; the full results are listed below.
- [Inferred] `wave45.py` contained a source-layout assertion for the previous 26/25 contract. I updated it to assert the requested 28/25 contract and added an assertion that both new records occur only inside a `LEVEL == 1` initializer block. This corrects and strengthens that stale source assertion; it does not relax a gate. I left the unrelated red gates unchanged.

### Extent and neighboring-table checks

- [Proven-from-firmware] The local `av-cam.bin` is based at `0x635c6000`, has length `0x1198578`, and ends at image VA `0x6475e578`. `rt_t24` covers VA `[0x63e4e79c, 0x63e4f128)` and file offsets `[0x88879c, 0x889128)`; `rt_t28` covers VA `[0x63e22724, 0x63e22a72)` and file offsets `[0x85c724, 0x85ca72)`. Both complete intervals are inside the image.
- [Proven-from-firmware] I checked both intervals against every named `DUMP` interval in the rebuilt range table. Neither overlaps a different named dump range. For `rt_t28`, `SELECTOR_TRACE.md` identifies the same base as a separate `0x24`-stride descriptor-source view: 47 such rows end at `0x63e22dc0`; the known zero fallback begins at `0x63e22e88`. The requested `0x12`-stride interval ends at `0x63e22a72`, `0x416` bytes before that fallback. These are different interpretations of data at the same base, so I do not describe the same-base views as disjoint.
- [Inferred] Ghidra does not name a distinct semantic neighbor immediately after the 47th `rt_t24` row. The check establishes image bounds and separation from all named dump intervals, but cannot certify ownership of every unnamed byte after `0x63e4f128`.

### Rebuilt `.so` range table

[Proven-from-firmware] The following 28 records were parsed from the rebuilt `libJit_m3og_dump.so` ELF range table. Removing the two tagged additions leaves the committed 26-record table unchanged by name, address, and length.

| [Proven-from-firmware] Entry | Address | Length |
|---|---:|---:|
| `staging` | `0x64745700` | `0x740` |
| `drvp_ids_cols` | `0x63e20220` | `0x9f0` |
| `size_rows_27_28` | `0x63e22044` | `0x98` |
| `timing_ntsc_27_28` | `0x63e211e0` | `0x30` |
| `timing_pal_27_28` | `0x63e21648` | `0x30` |
| **`rt_t24` (new)** | **`0x63e4e79c`** | **`0x98c`** |
| **`rt_t28` (new)** | **`0x63e22724`** | **`0x34e`** |
| `rt_t10` | `0x64201608` | `0x8d0` |
| `rt_t14` | `0x64200000` | `0x1608` |
| `rt_t18` | `0x641fece8` | `0x98c` |
| `rt_t1c` | `0x6460bb60` | `0x354` |
| `rt_t40` | `0x641ff674` | `0x98c` |
| `rt_t44` | `0x6460b80a` | `0x354` |
| `sgc1_param` | `0x64326dc4` | `0x144` |
| `refresh_state` | `0x64354780` | `0x180` |
| `refresh_latch` | `0x64688a80` | `0x60` |
| `cam_flags` | `0x6433cc70` | `0x100` |
| `cam_status` | `0x6433aa40` | `0x40` |
| `sync_stamps` | `0x64355f80` | `0x4e0` |
| `cam_core_state` | `0x640e0998` | `0x3d00` |
| `dfe_flags` | `0x6404d240` | `0x10` |
| `dfe_last_mode` | `0x646ee8c4` | `0x4` |
| `enc_state_yc` | `0x64134f20` | `0x80` |
| `yc_mode_table` | `0x6433a2ec` | `0x35c` |
| `mov_mode_info` | `0x64356f70` | `0x120` |
| `vt_bias_obj` | `0x643450f8` | `0x100` |
| `pin_param_table` | `0x6461ad46` | `0x400` |
| `mode_sel` | `0x64616546` | `0x20` |

### Write-level status and pins

- [Proven-from-firmware] `git status --short windows/tools/camera_tests/K2_open_gate/helper` shows only:

  ```text
   M windows/tools/camera_tests/K2_open_gate/helper/libJit_m3og_dump.so
   M windows/tools/camera_tests/K2_open_gate/helper/m3og_design.h
  ```

- [Proven-from-firmware] No write-level `.so` was rebuilt or modified. The other Stage F source changes are the dump pin in `windows/tools/camera_tests/K2_open_gate/m3og.py`, the second dump pin in `research/deep_analysis/scripts/wave40.py`, and the corrected source assertion in `research/deep_analysis/scripts/wave45.py`.
- [Inferred] Other dirty or staged paths were already present when this task began; they were left untouched. `stash@{0}` was inspected as reference with `git stash show -p` and was not popped.
- [Inferred] The pre-existing staged `research/deep_analysis/ICACHE_AND_DUMP_RANGES.md` still says the non-dump count is 27 and describes a prior multi-library build. I left that separate pre-existing file untouched; its count statement is stale relative to the corrected helper in this report.

## Job 2 — refresh handler and the `sgc1_param` path

### R15 positive control

- [Inferred] R15 positive criterion: a resolved static call path must lead from the periodic refresh entry/body to `FUN_6394fc24`, `FUN_6394f350`, `FUN_638e4814`, or `FUN_63ced0d0`. If it reaches `FUN_63ced0d0`, it must also resolve its fifth argument to the output block; matching `param_1[2] + 0x160` would close the producer link.
- [Proven-from-firmware] The known consumer control is `FUN_6394fc24 → FUN_6394f350 → FUN_638e4814`, with the writer call at `0x6394f44c` copying `0x144` bytes from `param_1[2] + 0x160` to `sgc1_param` at `0x64326dc4` (`CONSUMER_TRACE.md:11-15`).
- [Proven-from-firmware] The control establishes that Ghidra resolves that direct consumer route. It does not establish that the refresh handler is its caller.

### 1. Switch byte and refresh body

- [Proven-from-firmware] The switch-gated refresh handler is `FUN_63935730`, body `0x63935730–0x63935840` (274 bytes) in the Ghidra analysis of the pinned `av-cam.bin` SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7` (REA evidence `ev_0277fe24a5399ac1669f4f12c842032107a457a4d3cf95ad953f07017cc79bbb`). The `ldrb.w r7,[r3,#0xee]` at `0x6393575c` reads `0x6433cd5e`.
- [Proven-from-firmware] The address calculation is: the PIC/GOT lookup at `0x63935758–0x6393575a` resolves the `cam_flags` base `0x6433cc70`; the load adds `0xee`, yielding `0x6433cd5e`. This agrees with `GUARD_VA 0x6433cd5e` in `m3og_design.h:753` and the dump table's `cam_flags` entry.
- [Proven-from-firmware] At `0x63935760`, the function tests bit `0x02`; when set it takes the bypass/return path. At `0x6393578a`, it masks the same byte with `0x40`; the nonzero path branches at `0x6393578e` past the forced-restart block. `m3og.py:145-147` documents `0x40` as `norestart` and `0x02` as `nocheck`.
- [Proven-from-firmware] In the refresh branch, instructions `0x639357fe–0x63935806` increment `refresh_state + 0x15c`, address `0x643548dc`; `0x6393580e` clears `refresh_state + 0x18`, address `0x64354798`. The function also references the firmware strings “S-Ele Refresh ng force exception” and “S-Ele Refresh!” at its logging sites. Together these identify a switch-gated refresh handler, rather than a guess based only on the two data-range names.
- [Proven-from-firmware] Ghidra resolves direct callers at `FUN_63935c38` (`0x63935db0`) and `FUN_63936310` (`0x6393634c`). The latter is called by `FUN_6394e2b4`; the former by `FUN_6394efe4` (REA evidence `ev_dfd75674ab8b503523c13603d24132a481d82698638a433945c2479c5fe32f07`, `ev_b93569450f04f86716c6c51a2d9297f573bc246fad1b73b538bc97401b5494bf`, and `ev_e578c4589ce1074156420ea1455eaebe9f9c27eca55fd71919f5b5c39be3e032`).
- [Inferred] The scheduler/timer that invokes this handler was not identified. The body is located and switch-gated, but the static evidence here does not show its external cadence or prove that every invocation is periodic.

### 2. Does the refresh path reach the staging-block writer?

- [Proven-from-firmware] `FUN_63935730`'s resolved direct callees are `FUN_637b2374`, `FUN_638e607c`, `FUN_6395884c`, `FUN_6396abc0`, `FUN_63cecae8`, `FUN_63d267e4`, and `FUN_63d42be0`; they do not include `FUN_6394fc24`, `FUN_6394f350`, `FUN_638e4814`, or `FUN_63ced0d0` (REA evidence `ev_0277fe24a5399ac1669f4f12c842032107a457a4d3cf95ad953f07017cc79bbb`).
- [Inferred] Forward searches from `FUN_63935730` to `FUN_6394fc24` and `FUN_63ced0d0` returned `goal_status: unknown`; searches to `FUN_6394f350` and `FUN_638e4814` returned `unknown` with partial graph discovery (REA evidence `ev_d81cbb2d164416f4e0339de3f5fd09a0984d0feac98c6ea77566ceae21cde3b0`, `ev_490fdd24506a844db8709714825620733f7cd505585a1c05b44602ea4d69549f`, `ev_38043cb7e47fc4b136f0395dfa445c48ed8bda4164f6f0ce7def43adfd62eba6`, `ev_beec73c45ee0cee7e59e2448733121599f4628ccb28565a58bed3574a0b7556e`). These are not proofs of absence: the provider-observed call graph cannot resolve all indirect dispatches or infer caller continuation as a forward callee edge.
- [Proven-from-firmware] A relevant direction check shows `FUN_6394fc24 → FUN_6394e2b4 → FUN_63936310 → FUN_63935730`, while the same `FUN_6394fc24` also calls `FUN_6394f350` on mode-event branches (REA evidence `ev_ce0af938fdf761afa37e9a6c7785f8bf64b94ebcb1cd7155db8860abdaf0c6d3`, `ev_c2692a9f0b7af841395bff41cea19cd2e74953d10814227a4ee1b11607300291`, and `ev_dfd75674ab8b503523c13603d24132a481d82698638a433945c2479c5fe32f07`). `FUN_6394fc24` has no resolved direct caller (`CONSUMER_TRACE.md:14`). This is a mode-event route into the refresh handler and a separate consumer branch in the same dispatcher; it does not identify a periodic caller of that dispatcher or establish that the refresh loop triggers the copy.
- [Inferred] No resolved path from the periodic refresh entry to the `sgc1_param` writer was established. The target remains open because the scheduler entry and unresolved callback edges are not in the resolved call path.

### 3. Fifth argument to `FUN_63ced0d0`

- [Proven-from-firmware] The existing producer trace establishes that `FUN_63ced0d0` forwards its caller's fifth argument as the output block and is reached through the controller vtable route (`STAGE_VERIFICATION.md:272-289`; `PRODUCER_CALLER_TRACE.md:49-58`).
- [Inferred] Because no call from the located periodic refresh body to `FUN_63ced0d0` was resolved, this work cannot resolve the fifth argument for a periodic invocation. It therefore does not tie that argument to `param_1[2] + 0x160` and does not close the Wave 60 producer link.

### 4. Period

- [Proven-from-camera] The existing camera observation in `m3og.py:66` says its two frame counters were one apart and the refresh loop ran about nine times a second; Wave 56's camera-backed gates record the counter relationship. Wave 61 records the staging value change 62 seconds after the e19 write, with no clip written after 21:14:00Z and no restart (`FINDINGS.md:6951-6974`).
- [Proven-from-firmware] The located handler increments the `refresh_state +0x15c` counter on its refresh branch. No timer interval, sleep, or frame-period constant was identified in this function.
- [Inferred] Nine calls per second for 62 seconds would be about 558 calls, arithmetically consistent with “roughly 550.” This is only a consistency check against the historical camera observation; the static handler does not supply a measured 9 Hz interval, and this correlation does not prove a trigger.

## Gate results

[Inferred] These are offline selftests from HANDOFF §6 plus the requested newest gates. Wave 61 has a camera finding in `FINDINGS.md`, but no `wave61.py` exists, so there was no Wave 61 selftest to run.

| Gate | Result |
|---|---|
| `wave40.py selftest` | [Inferred] PASS — 47 passed, 0 failed |
| `wave45.py selftest` | [Inferred] PASS — 26 passed, 0 failed |
| `wave47.py selftest` | [Inferred] PASS — 16 passed, 0 failed |
| `wave48.py selftest` | [Inferred] PASS — 34 passed, 0 failed |
| `wave49.py selftest` | [Inferred] **FAIL — 33 passed, 1 failed.** Its unchanged `no committed library is modified in the working tree` gate detects the intentionally rebuilt `libJit_m3og_dump.so`. |
| `wave50.py selftest` | [Inferred] PASS — 32 passed, 0 failed |
| `wave51.py selftest` | [Inferred] PASS — 22 passed, 0 failed |
| `wave52.py selftest` | [Inferred] PASS — 29 passed, 0 failed |
| `wave53.py selftest` | [Inferred] PASS — 15 passed, 0 failed |
| `wave54.py selftest` | [Inferred] **FAIL — 34 passed, 1 failed.** Its unchanged working-tree gate detects the same intentionally rebuilt `libJit_m3og_dump.so`. |
| `wave55.py selftest` | [Inferred] PASS — 21 passed, 0 failed |
| `linux/rt_table.py --selftest` | [Inferred] PASS — 37 of 37 gates |
| `linux/diff_dump.py --selftest` | [Inferred] PASS |
| `linux/extract_result.py --selftest` | [Inferred] PASS — 6 of 6 gates |
| `m3og.py --selftest` | [Inferred] PASS — 0 failed; the dump pin and helper checks pass |
| `wave56.py selftest` | [Inferred] PASS — 35 passed, 0 failed |
| `wave57.py selftest` | [Inferred] **FAIL — 16 passed, 1 failed.** The unchanged assertion `every other session carries stock 3300` is contradicted by the new Wave 61 session `M3K2_20261208T211557Z_dump`, where e19 V and `sgc1_param +0x3c` are both 3620 (`FINDINGS.md:6985-7000`). |
| `wave58.py selftest` | [Inferred] PASS — 18 passed, 0 failed |
| `wave59.py selftest` | [Inferred] PASS — 42 passed, 0 failed |
| `wave60.py selftest` | [Inferred] PASS — 34 passed, 0 failed |
| `trace_rt_t14_selector.py selftest` | [Inferred] PASS — 62 passed, 0 failed |
| `hook_harness.py selftest` | [Inferred] PASS — 18 passed, 0 failed |

- [Inferred] The three red results are reported as found. I did not change the Wave 49, Wave 54, or Wave 57 assertions to hide them. The only gate-source update was Wave 45's stale dump-layout assertion described above; its corrected contract passes.

## Limits

- [Inferred] Static reachability is not execution. This work cannot establish that the refresh loop caused Wave 61's staging change; a mode change without recording and imaging-path resumption when the helper releases the camera remain alternatives (`FINDINGS.md:6967-6974`).
- [Inferred] The scheduler/period owner, the periodic path's connection to the `sgc1_param` writer, and a periodic call's fifth producer argument remain unresolved. No camera, service mode, USB, sudo, firmware write, `--go`, or commit operation was performed.

## Verdict on the refresh-loop trigger

[Inferred] **LOOP FOUND, PATH OPEN**

- [Proven-from-firmware] The switch-gated refresh handler at `FUN_63935730` reads `0x6433cd5e`, tests the `0x40` no-forced-restart bit, and updates refresh state.
- [Inferred] A periodic scheduler entry is not resolved, and no resolved static path from that periodic refresh path reaches the staging-block writer or proves a call to the producer with output block `param_1[2] + 0x160`. The trigger remains unproven.
