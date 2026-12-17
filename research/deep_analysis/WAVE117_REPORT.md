# Wave 117 — Static audit of the APL0 retry loop

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This is Codex's disassembly/decompilation work. Experiment design, evidence judgement, and verification remain with Claude.

## Scope and evidence tags

**[Proven-from-firmware]** This is a read-only static audit of `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. The disassembly addresses below are VAs in that image; the image was not modified.

**[Inferred]** `[Proven-from-firmware]` marks conclusions directly supported by the image's instructions, data, or direct-reference scan. `[Inferred]` marks interpretation, limits of the static evidence, externally supplied clip observations, and gate-run results. Evidence addresses or the source of the observation are named with each claim.

**[Inferred]** The Wave 116b clip values in the task brief are operator-supplied measurements, not observations made by this audit. They are used only to calculate the difference and explain what the static code can or cannot establish.

## Finding

**[Proven-from-firmware]** `0x6377601c` increments a selected 32-bit software counter in a profile-indexed, three-entry table. It does not increment a handle value: the helper's data flow is table load, compare, increment/rollover, and store; no handle is loaded or written. **[Inferred]** The code supports calling it a counter, but does not establish session-counter semantics. Evidence: `0x6377601c..0x6377605c`.

**[Proven-from-firmware]** Profile selects the table address; it is not ORed into the value. The helper loads and stores the full 32-bit selected word. If bit 31 was already set, the arithmetic and unsigned comparison treat it as part of that dword; this function does not establish who initially set it or why. Evidence: address arithmetic at `0x6377601e..0x6377602c`, `ldr.w`/`str.w` at `0x6377602c..0x6377604a`, and unsigned `bcs` at `0x63776036`.

**[Inferred]** The supplied profile-0 observation changes from `0x02` to `0xdd`, a net increase of 219. Because both are far below the profile-0 rollover threshold, 219 successful calls selecting table index 0 would account for that arithmetic change if no other writer/reset intervened. The static call graph does not establish 219 such calls in six seconds, a teardown/reopen loop, or a reset of the observed word on each cycle.

## `0x6377601c`: counter behavior and direct callers

**[Proven-from-firmware]** The helper computes slot address `table_base + 12*profile + 4*index`, loads the selected counter, and compares it unsigned against a profile-selected threshold. If the value is below the threshold it stores `value + 1`; otherwise it stores `rollover_seed + 1`. It then returns the stored value. Evidence: `0x6377601e..0x6377605c`; the two data-table pointers are loaded from literal references used at `0x63776030` and `0x63776044`.

**[Proven-from-firmware]** The direct-call scan resolves these call sites and enclosing functions. Each listed guard is the guard for reaching the call; the index argument is `r0` and profile argument is `r1`.

| Call site | Enclosing function and arguments | Guard at the call | Effect on `0x641ef4f4` |
|---|---|---|---|
| **[Proven-from-firmware]** `0x637764ea` | `FUN_637763f8`; `(index=2, profile=local_1c)` | `FUN_63cc8cb0(param2, &local_1c, 2)` returns 0 and normalized profile is 0 or 1; otherwise the wrapper returns before the call. Evidence: decompilation of `FUN_637763f8`, direct call at `0x637764ea`. | Updates slot 2 (`table + 8` for profile 0), not index 0 at the base address. |
| **[Proven-from-firmware]** `0x63776b46` | `FUN_63776a44`; `(index=0, profile=local_1c)` | `FUN_63cc8cb0(..., type 0)` returns 0, profile is 0 or 1, and `FUN_637785d0(profile)` is nonzero. Evidence: decompilation of `FUN_63776a44`, direct call at `0x63776b46`. | For profile 0 this is the direct caller that updates `0x641ef4f4`; profile 1 selects `0x641ef500`. |
| **[Proven-from-firmware]** `0x637792ea` | `FUN_6377926c`; `(index=1, profile=local_14)` | `FUN_63cc8cb0(..., type 1)` returns 0 and profile is 0 or 1. Evidence: decompilation of `FUN_6377926c`, direct call at `0x637792ea`. | Updates slot 1, not index 0 at the base address. The caller's `param_3` affects an earlier subcall, not this call's guard. |

**[Proven-from-firmware]** `FUN_637785d0(profile)`, the extra condition on the index-0 caller, checks software state through `0x63776098` and performs two `0x6396ae2c` operations with timeout argument 10 before reporting success. Its branch conditions are state/IPC outcomes; the disassembled path has no direct height or line-count comparison. Evidence: `FUN_637785d0`, its calls to `0x63776098` and `0x6396ae2c`, and caller `0x63776a44`.

**[Proven-from-firmware]** Across the resolved setter callers and teardown call path, there is no direct height, line-count, or strip-total comparison. There are status/IPC-result conditions in `FUN_637785d0`; the teardown event handler also checks command returns for logging, but those returns do not guard its teardown call in the `0x14/0x15` branch. Evidence: the caller guards above and `FUN_6393018c` around `0x639304xx..0x63930566`.

**[Inferred]** The index-0 counter increment is on a successful command/state path, not an error return from the index-0 caller: errors in the normalization or `FUN_637785d0` checks return before `0x6377601c`. Status-like state/IPC conditions therefore gate whether an increment is reached, but the disassembly does not identify any particular live timeout or mismatch as the source of the supplied `0x02 → 0xdd` change.

**[Inferred]** The image's resolved direct BL references list the three call sites above. The analysis did not establish that no computed/indirect call can target `0x6377601c`; therefore this is a complete direct-call list, not proof against every possible indirect entry.

## `0x63776c18`: teardown and its caller

**[Proven-from-firmware]** The resolved direct caller is `0x63930566` in `FUN_6393018c`. The call is in the handler for event values `0x14` or `0x15`, after the enclosing dispatcher accepts `param1 < 0x2b` and the object's byte at offset `+5` is nonzero. Evidence: switch/guard in `FUN_6393018c` and direct call at `0x63930566`.

**[Proven-from-firmware]** Before teardown, that handler issues six `0x63cc94f4` operations for sub-operations 0, 4, 9, 13, 10, and 11. Nonzero returns are logged; they do not suppress the teardown call in this event branch. Teardown's nonzero result is logged as code `0x516`. Evidence: command-call sequence and post-call return check in `FUN_6393018c`, followed by direct call at `0x63930566`.

**[Proven-from-firmware]** `0x63776c18` performs its own state checks and a wait loop that polls `0x63775f4c(profile)` up to 200 times before taking a timeout/cleanup path. Its body does not call `0x6377601c`; it calls the distinct table helper `0x637760ac` and getter `0x637760d8`. Thus the 200 polls in one teardown are not 200 increments of `0x641ef4f4`. Evidence: `0x63776c18..0x63776e28` and direct call references in that function.

**[Proven-from-firmware]** The teardown and its direct caller contain state/IPC status checks, but no direct height, line-count, or strip-total comparison. The teardown timeout path changes a separate timeout byte; the disassembly does not route that timeout directly through the index-0 counter increment. Evidence: `0x63776c18..0x63776eac` and the caller's `0x63cc94f4` result handling.

**[Inferred]** The static call paths do not show an error, timeout, or mismatch branch that both invokes teardown and then loops back through the successful index-0 setter 219 times in one clip. This does not rule out repeated external/event-driven invocations; static disassembly cannot establish their runtime frequency or ordering.

## Resolving the `0x637760d8` condition

**[Proven-from-firmware]** `0x637760d8` is a getter using the same address formula as the setter: it returns the full dword at `table_base + 12*profile + 4*index`. Evidence: the getter's address arithmetic, indexed `ldr.w`, and `bx lr` beginning at `0x637760d8`.

**[Proven-from-firmware]** In `0x63776eb0`, entry `r0` is saved in `r7`. The function calls `0x63776098(0, profile)` and requires that result to equal 1; it then calls `0x637760d8(0, profile)` and compares the getter result with saved `r7` at `0x63776ed8`. A mismatch branches to return code 4 at `0x6377780a`. The condition is equality to the saved input, not “1 for profile 0, 3 for profile 1.” Evidence: `0x63776ec0..0x63776ef0`, `cmp r0,r7` at `0x63776ed8`, and mismatch target `0x6377780a`.

**[Inferred]** The supplied live reads `0x02` and `0xdd` are values at the getter's table address, not the saved `r7` values at a particular call. They neither prove a pass nor a failure without the corresponding incoming `r0/r7`. The incorrect profile-specific claim in `WALL_B_TRACE.md` was replaced with the equality condition; its Wave 113 description already stated the right condition.

## `.rodata` limits

> **[CORRECTION, added by Claude after review — the table below is WRONG.]** The
> four threshold/seed words were read **misaligned**, at `0x63e0513e`, `+2`, `+6`
> and `+0xa`. `a5 f3` is the tail of the literal at `0x63e0513c` (`0xf3950e00`),
> not the start of a table. The real table is 4-byte aligned at `0x63e05140`:
> P0 threshold `0x7fffffff`, P1 threshold `0xffffffff`, P0 seed `0x00000000`,
> P1 seed `0x80000000` (verified against the pinned image). Counters therefore
> run `0x00000001..0x7fffffff` for profile 0 and `0x80000001..0xffffffff` for
> profile 1, so **bit 31 is a profile tag carried by the seed** and preserved by
> the bounded increment — consistent with `0x63cc8c9a` recovering
> `profile = r0 >> 31`. The conclusion that these are rollover limits rather
> than a geometry bound is unaffected.



**[Proven-from-firmware]** The bytes beginning at `0x63e0513e` are `a5 f3 ff ff ff 7f ff ff ff ff 00 00 00 00 00 00`. The setter reads 32-bit words, one per profile, from each table: threshold words at `0x63e0513e` and `0x63e05142`, and rollover-seed words at `0x63e05146` and `0x63e0514a`. Evidence: image bytes and `ldr.w` references in `0x6377601c..0x6377604a`.

| Profile | 32-bit threshold at `0x63e0513e + 4*profile` | 32-bit seed at `0x63e05146 + 4*profile` | Stored value when threshold reached |
|---|---:|---:|---:|
| **[Proven-from-firmware]** 0 | `0xfffff3a5` | `0x0000ffff` | `0x00010000` |
| **[Proven-from-firmware]** 1 | `0xffff7fff` | `0x00000000` | `0x00000001` |

**[Proven-from-firmware]** These are rollover limits and seeds for the helper's 32-bit software counters. The instructions select them using profile and compare them to the selected counter; they are not used as a height, line-count, or strip-total bound. The direct reader established here is `0x6377601c`; the static xref tool did not resolve other readers, so global uniqueness is not claimed.

## Candidate patch-window facts (report only)

**[Proven-from-firmware]** The byte sequences below are the image bytes at each aligned VA. “No target at `VA+2`” means no direct branch target within the disassembled function was found at that halfword address; it does not cover dynamically computed transfers.

| Candidate | VA | Stock bytes | 4-byte aligned? | Clean 4-byte whole-instruction window? | Direct branch target at `VA+2`? |
|---|---:|---|---|---|---|
| **[Proven-from-firmware]** `0x63776eb0` common exit/return tail | `0x63777824` | `28 46 04 b0` (`mov r0,r5`; `add sp,#0x10`) | Yes | Yes; two complete 16-bit instructions | No |
| **[Proven-from-firmware]** `0x6377601c` setter entry | `0x6377601c` | `30 b5 01 eb` (`push {r4,r5,lr}` followed by first halfword of `add.w`) | Yes | No; the four bytes split a 16-bit instruction and a 32-bit instruction | No |
| **[Proven-from-firmware]** `0x63776c18` teardown entry | `0x63776c18` | `f0 b5 8f b0` (`push {r4,r5,r6,r7,lr}`; `sub sp,#0x3c`) | Yes | Yes; two complete 16-bit instructions | No |

**[Proven-from-firmware]** The common return tail at `0x63777824` does not contain all four raw gate results. By that point the second getter result has been consumed by the equality comparison, the third result held in `r5` is overwritten with success/return state, and the common tail sets `r0` from `r5`; only residual values such as the first check in `r8` and final check in `r6` remain. Evidence: `0x63776ec0..0x63776ef0`, later gate and state logic around `0x637777f8..0x63777824`, and the common-tail instructions.

**[Inferred]** For distinguishing repeated setter/teardown callers in the stated hypothesis, the entry sites carry more caller information: `LR` identifies the direct call site and `r0..r3` carry the call arguments. The common return tail carries the return code and only some residual gate state, so it cannot provide the four raw gate outcomes described in the task prompt. This is an information-content comparison from static register flow, not an experiment design or hook recommendation.

## What this audit cannot show

**[Inferred]** Static disassembly cannot show how many times these wrappers ran during either clip, whether a higher-level event loop repeatedly invoked them, what actual values were passed in `r0..r3`, or whether another writer changed the table. It cannot identify a live timeout/IPC response, prove a teardown→reopen cycle, or prove that such a cycle reset the observed counter/state. Those facts require runtime evidence, which this read-only task did not collect.

## Required gate suite

**[Inferred]** The full HANDOFF.md §6 suite was run, with the additionally required `wave56.py` and `scripts/trace_rt_t14_selector.py`. `wave40.py` and `wave45.py` were rerun with the pinned image supplied explicitly through `FW`; both final runs passed. The initial attempts without `FW` exited with setup errors (“set FW to av-cam.bin”), not failing assertions. No gate was edited or weakened.

| Gate command | Result |
|---|---|
| `python3 -I -B research/deep_analysis/scripts/wave40.py selftest` (`FW` set to pinned image) | **[Inferred] PASS — 47 passed, 0 failed.** |
| `python3 -I -B research/deep_analysis/scripts/wave45.py selftest` (`FW` set to pinned image) | **[Inferred] PASS — 26 passed, 0 failed.** |
| `python3 -I -B research/deep_analysis/scripts/wave47.py selftest` | **[Inferred] PASS — 16/16.** |
| `python3 -I -B research/deep_analysis/scripts/wave48.py selftest` | **[Inferred] PASS — 23/23.** |
| `$HOME/.venv-a7iii/bin/python3 -B research/deep_analysis/scripts/wave49.py selftest` | **[Inferred] PASS — 37/37.** |
| `$HOME/.venv-a7iii/bin/python3 -B research/deep_analysis/scripts/wave50.py selftest` | **[Inferred] PASS — 33/33.** |
| `python3 -I -B research/deep_analysis/scripts/wave51.py selftest` | **[Inferred] PASS — 22/22.** |
| `python3 -I -B research/deep_analysis/scripts/wave52.py selftest` | **[Inferred] PASS — 29/29.** |
| `python3 -I -B research/deep_analysis/scripts/wave53.py selftest` | **[Inferred] PASS — 15/15.** |
| `$HOME/.venv-a7iii/bin/python3 -B research/deep_analysis/scripts/wave54.py selftest` | **[Inferred] PASS — 35/35.** |
| `python3 -I -B research/deep_analysis/scripts/wave55.py selftest` | **[Inferred] PASS — 21/21.** |
| `python3 -I -B research/deep_analysis/scripts/wave56.py selftest` | **[Inferred] PASS — 35/35.** |
| `python3 -I -B linux/rt_table.py --selftest` | **[Inferred] PASS — 37/37.** |
| `python3 -I -B linux/diff_dump.py --selftest` | **[Inferred] PASS — command completed; included structure gate passed 37/37.** |
| `python3 -I -B linux/extract_result.py --selftest` | **[Inferred] PASS — 6/6.** |
| `$HOME/.venv-a7iii/bin/python3 -B windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` | **[Inferred] PASS — 26 passed, 0 failed; offline simulator selftest.** |
| `python3 -I -B research/deep_analysis/scripts/trace_rt_t14_selector.py selftest` | **[Inferred] PASS — 66/66.** |

**[Inferred]** No `.mod` was built, no files were staged, no hook was designed or armed, no `MLV2.TAR` or firmware data was changed, and no camera was accessed. The required `m3og.py --selftest` ran only its offline selftest mode.
