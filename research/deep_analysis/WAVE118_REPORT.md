# Wave 118 — `r0` provenance, teardown/open path, and wait loop

**PIPELINE (binding, `HANDOFF.md` §7a):** Claude does the thinking; Codex does the doing. Codex supplies the disassembly and decompilation evidence here. Experiment design, evidence judgement, and verification remain with Claude. The support label below is the static control-flow result for Claude's review; it is not runtime or camera verification.

## Scope

**[Inferred]** This is a read-only static pass against the task-supplied A7 III FW 4.04 image `/home/brennan/a7iii/fw_unpacked/firmware.tar_unpacked/0700_part_image/dev/nflasha3_unpacked/av-cam.bin`, base `0x635c6000`, size `18,449,784` bytes, SHA-256 `e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7`. Image identity and hash are carried from the Wave 117 ground truth; this pass did not re-hash or modify firmware.

**[Proven-from-firmware]** Function extents and CFG spans came from `research/deep_analysis/functions.json` and `structural_map.trace_cfg_lite`; the targeted reference/provenance checks used `scripts/picmap.py`, `scripts/picxref.py`, `scripts/gotxref.py`, and `scripts/recscan.py`. Those four scripts' selftests passed. Addresses below are image VAs; file offsets use `VA - 0x635c6000`.

## Static support for A versus B

**[Inferred]** Static evidence supports **B as an available teardown→open control-flow path**: `FUN_63930bc4` can call the teardown handler and then continue to its event-matched open call under the guards below. It does not show that this path ran repeatedly during either stalled clip, or that it accounts for the supplied `+219` counter change. **A is not established:** none of the three local `0x63776eb0` call paths produces its input from `0x637760d8` or `FUN_63776a44`, and no counter increment occurs in the validation window. Upstream provenance remains unresolved, so this does not rule out an asynchronous or earlier counter-derived value.

**[Inferred]** No verified data/table/flag edit that suppresses only the teardown→open path is identified. Its visible gates are a nonzero result from `FUN_6392fd6c`, event values `0x14/0x15`, the handler's object/status gates, and a nonzero handler return; the semantic meaning of the first status is unresolved. No call-time hook was designed or armed.

## 1. `r0` at the three `0x63776eb0` callers

**[Proven-from-firmware]** At caller `0x63957a10`, the BL to `0x63776eb0` is at `0x63957bee` (file `+0x391bee`). The caller copies incoming `r1` to `r6` at `0x63957a18`, then sets `r0 = r6` with `mov r0,r6` at `0x63957be6` (file `+0x391be6`). This body does not call `0x637760d8` or `FUN_63776a44` before the BL.

**[Proven-from-firmware]** At caller `0x63957d50`, the BL is at `0x63957f72` (file `+0x391f72`). Its `r0` is loaded by `ldr.w r0,[r4,#0xd64]` at `0x63957f68` (file `+0x391f68`); `r4` is the incoming object pointer saved at `0x63957d56`. At caller `0x63957fcc`, the BL is at `0x6395823a` (file `+0x39223a`), with `r0` loaded by `ldr.w r0,[r4,#0xd64]` at `0x63958230` (file `+0x392230`); `r4` is the incoming object pointer saved at `0x63957fd2`.

**[Inferred]** A bounded `recscan.py fields 0xd64 0xd68 --range 0x63950000 0x63960000` pass found 23 reads and no writes to the object field in that function range. The two loads therefore have no resolved producer in the audited region; the first caller's incoming `r1` likewise has no resolved producer in its body. None of these local inputs is proven counter-derived. The field may have been populated upstream; that writer was not identified.

**[Proven-from-firmware]** From each caller's `r0` producer through the compare at `0x63776ed8` (file `+0x1b0ed8`) there are 20 decoded instructions inclusive and four BLs counting the caller's BL into `0x63776eb0`. From the save `mov r7,r0` at `0x63776eb8` through the compare there are 13 instructions inclusive and three internal BLs: `0x63cc8c9a`, `0x63776098`, and `0x637760d8`. Only `0x637760d8` reads the compared counter; none of these calls reaches `0x6377601c`.

**[Proven-from-firmware]** `0x63776eb0` saves entry `r0` in `r7` at `0x63776eb8`, calls the getter `0x637760d8`, and compares the getter result in `r0` with saved `r7` at `0x63776ed8`. A mismatch branches to the code-4 return at `0x6377780a` (file `+0x1b180a`).

**[Inferred]** If the supplied input is not a saved counter value, code 4 means that the supplied value differs from the current profile-selected counter. Calling that a stale-generation race requires the upstream field/argument writer and runtime concurrency, neither of which these three caller bodies establish. A counter change by an asynchronous caller during the short compare window is not excluded.

## 2. Open and teardown callers; state reset

**[Proven-from-firmware]** The only direct open BL in the indexed function CFG is `FUN_63930bc4` → `0x63776a44` at `0x6393132e` (file `+0x36b32e`). Its TBH dispatch at `0x63930ec8` maps event values `0x14` and `0x15` to this case. At the call, `r0 = r7 + 52*r6 + 12`, `r1 = 1` for event `0x14` and `2` for event `0x15`, and `r2 = 0`.

**[Proven-from-firmware]** The only direct teardown BL in the indexed function CFG is `FUN_6393018c` → `0x63776c18` at `0x63930566` (file `+0x36a566`). Its event `0x14/0x15` branch requires `param1 < 0x2b` and the owning object's byte at `+5` to be nonzero. The six preceding command results are logged and do not guard teardown.

**[Proven-from-firmware]** `FUN_63930bc4` calls handler `FUN_6393018c` at `0x63930c66`, `0x63930dd4`, and `0x63930e7c`. The resolved same-event path at `0x63930c66` is reached when `FUN_6392fd6c`, called at `0x63930c5a`, returns nonzero (`cbz r0` skips the handler). With event `0x14/0x15`, the handler can take its teardown branch if its `param1` and object-byte guards pass. A nonzero handler return lets the parent continue; its matching event case can then reach open at `0x6393132e`. A zero handler return exits that parent path.

**[Inferred]** This is a static status-gated teardown→open path in one manager function, so B has a concrete control-flow route. The meaning of `FUN_6392fd6c`'s nonzero result, the guards on the other two handler call sites, and the runtime repetition rate/order are not resolved. The indexed direct-call census plus `gotxref resolves` found no image words/GOT slots containing pointers to `0x63776a44` or `0x63776c18`; computed or non-GOT function-table calls remain outside that negative.

**[Proven-from-firmware]** `FUN_63776a44` calls byte-zero helper `0x6377650c` at `0x63776b3e` (file `+0x1b0b3e`) with the normalized profile from `[sp,#0x24]`. The helper stores zero to `0x64653a78 + profile` at `0x63776510` (file `+0x1b0510`). CFG verification shows the call is reached when `FUN_637785d0(profile)` returns **nonzero**: `cbnz r0,0x63776adc` at `0x63776aca` takes the path to the helper; zero falls through the error path and returns before it. The same successful-open path reaches the `0x6377601c` counter call at `0x63776b46`.

**[Inferred]** Correction to the Track 2 preliminary note: the branch direction at `0x63776aca` was inverted there. The CFG disassembly above establishes that a successful open reaching the index-0 counter increment also zeroes the state byte; earlier failed opens do not. The earlier Wave 117 description of the nonzero `FUN_637785d0` guard is consistent with this correction.

**[Proven-from-firmware]** The later successful `0x63776eb0` path increments the state byte at `0x637777f8/fa` and sets return code zero; the store is at `0x637777fa` (file `+0x1b17fa`).

**[Inferred]** A reopen after a code-0 validation can reset state back to zero, but a snapshot taken after a code-0 return and before a subsequent reset should see the incremented state. Reopen alone therefore does not explain persistent `[0,0]` at an unspecified sample point; event ordering and any intervening validation failures are unknown.

## 3. The 200-poll wait and timeout byte

**[Proven-from-firmware]** `0x63775f4c` (file `+0x1aff4c`) selects base `0xf3850700`, `0xf3950700`, or `0xf3a50700` for input `r0=0,1,2`; the aligned literal words are at `0x63775f90/94/98` (file `+0x1aff90/+0x1aff94/+0x1aff98`). It reads dwords at offsets `{0, 0xc8, 0xcc, 0xd0, 0xd4, 0xe8, 0xec}`, ORs them, and returns zero only if all seven are zero. Unsupported input returns `-1`. Teardown calls it with profile `r4` at `0x63776cc6`.

**[Proven-from-firmware]** Teardown loads a maximum poll count of `0xc8` at `0x63776c9e` (file `+0x1b0c9e`), calls the poll helper, decrements at `0x63776cd2`, and retries at `0x63776cd4`; exhaustion branches at `0x63776cd6` to cleanup `0x63776e28` (file `+0x1b0e28`). The maximum is 200 calls, with early exit if all reads are zero.

**[Proven-from-firmware]** Timeout increments the byte `0x64653a25 + profile`: load at `0x63776e34`, increment at `0x63776e36`, store at `0x63776e38`. The two profile bytes are initialized to zero at `0x637769d4/da`. `picxref.py base 0x64653a25` found the initializer, an open-path logging read at `0x63776bb6`, teardown logging/read accesses, and the timeout update. The indexed references show no compare or branch testing this byte; it is not a statically evidenced control flag.

**[Inferred]** The bounded caller/write checks did not identify a writer to the exact polled MMIO read set. Teardown writes at `0xf3850514` and `0xf3850500`, and a neighboring waiter writes at `0xf3850b00`/`0xf3950b00`; those are outside the seven polled offsets. Hardware status is a plausible interpretation, but its producer and the reason those values clear are unresolved.

## 4. Register contents at `0x63777824`

**[Proven-from-firmware]** `0x63777824` (file `+0x1b1824`) executes `mov r0,r5; add sp,#0x10`. The four requested registers are path-dependent:

| Path reaching `0x63777824` | `r5` | `r6` | `r7` | `r8` |
|---|---|---|---|---|
| **[Proven-from-firmware]** Early code-2/code-4 return | Return code 2/4, set at `0x63777806` / `0x6377780a` | Entry `r1`, saved at `0x63776eb4` | Entry `r0`, saved at `0x63776eb8` | First `0x63776098` gate result, saved at `0x63776eca` |
| **[Proven-from-firmware]** Later path after descriptor checks | 0, set at `0x637777fe` | Return from `0x63778d8c`, saved at `0x637777be` | Profile-coded value set at `0x6377774a/4c`: profile 0→1, profile 1→3 | Profile-coded value set at `0x6377773c/3e`: profile 0→0, profile 1→2 |

**[Inferred]** Wave 117's statement that `r5` is the return code is correct on both paths. Its `r6` residual from `0x63778d8c` is correct only on the later path; on early code-2/code-4 returns `r6` remains the entry `r1`. `r7` and `r8` also change meaning by path. The common tail does not preserve the current getter result from the equality check, so it cannot by itself show the operands that caused code 4.

## Recommendation and limits

**[Inferred]** If one call-time site is selected for its information about A, the direct equality compare at `0x63776ed8` is the most discriminating point: immediately before it, `r7` is the caller-supplied value and `r0` is the current getter result. The return tail at `0x63777824` loses the latter. This comparison alone does not measure B's runtime repetition rate; the static manager path is known, but its frequency is not.

**[Inferred]** No writable `.data`/GOT callback slot or vtable entry for either target was found: `gotxref resolves` found zero pointer words for both functions, and the call sites are direct BLs. This bounded check does not exclude computed non-GOT dispatch. No data-slot substitute is established; obtaining these register values at run time would require a debugger or `.text` instrumentation, whose design remains Claude's responsibility.

**[Inferred]** This pass cannot show whether the manager path ran during the stalled clip, whether it repeated dozens of times per second, which upstream writer supplied each `r0`, which status caused the manager to continue, who clears the MMIO read set, or the event ordering at the supplied snapshots. Clip counter/state values in the task brief remain operator-supplied measurements. No camera, USB, service mode, sudo, hook, build, staging, firmware edit, `.mod`, `MLV2.TAR`, or `libJit.so` operation was performed.

## Required HANDOFF §6 gates

**[Inferred]** The complete §6 suite plus the required `wave56.py` and `trace_rt_t14_selector.py` selftests ran with the pinned image supplied through `FW` where needed. Every command exited 0. No gate was edited or weakened.

| Gate | Result |
|---|---|
| `wave40.py selftest` | **[Inferred] PASS — 47/47** |
| `wave45.py selftest` | **[Inferred] PASS — 26/26** |
| `wave47.py selftest` | **[Inferred] PASS — 16/16** |
| `wave48.py selftest` | **[Inferred] PASS — 34/34** |
| `wave49.py selftest` | **[Inferred] PASS — 37/37** |
| `wave50.py selftest` | **[Inferred] PASS — 33/33** |
| `wave51.py selftest` | **[Inferred] PASS — 22/22** |
| `wave52.py selftest` | **[Inferred] PASS — 29/29** |
| `wave53.py selftest` | **[Inferred] PASS — 15/15** |
| `wave54.py selftest` | **[Inferred] PASS — 35/35** |
| `wave55.py selftest` | **[Inferred] PASS — 21/21** |
| `wave56.py selftest` | **[Inferred] PASS — 35/35** |
| `linux/rt_table.py --selftest` | **[Inferred] PASS — 37/37** |
| `linux/diff_dump.py --selftest` | **[Inferred] PASS**; embedded `rt_table.py` structure gates passed 37/37 |
| `linux/extract_result.py --selftest` | **[Inferred] PASS — 6/6** |
| `windows/tools/camera_tests/K2_open_gate/m3og.py --selftest` | **[Inferred] PASS — 0 failed** |
| `scripts/trace_rt_t14_selector.py selftest` | **[Inferred] PASS — 66/66** |

**[Inferred]** The required static-tool selftests also passed: `picmap.py` (`SELFTEST PASS`), `picxref.py` (`SELFTEST PASS`), `gotxref.py` (`SELFTEST PASS`), and `recscan.py` (`SELFTEST PASS`).
