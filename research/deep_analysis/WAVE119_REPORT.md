# Wave 119 — seq+0xd64 writer and reopen-storm trigger

**PIPELINE (binding, HANDOFF.md §7a):** Claude does the thinking; Codex does the doing. This report records Codex’s static disassembly and decompilation. Experiment design, evidence judgement, and verification stay with Claude.

## Scope and result

- **[Inferred]** This was a read-only static pass against the supplied FW 4.04 image path and the bounded function/index data. No camera, USB, service mode, sudo, Ghidra headless launch, build, staging, hash pinning, hook, firmware edit, .mod edit, MLV2.TAR edit, or libJit.so edit was performed.
- **[Inferred]** The seq+0xd64 question is answered within the scanned 0x63920000–0x63975000 range: the sole field write found clears it to zero in ImageParam_Sync; the FUN_63776a44 return is stored as an outgoing stack argument, not back into that field. A complete whole-image writer census was not obtained, so the result is bounded to that range.
- **[Inferred]** The storm’s control flow is partially identified, but its shrink-dependent trigger and 30–48 Hz cadence remain unknown. The task’s supplied same-event route through 0x63930c66 is contradicted by the selector test in FUN_6392fd6c. A later list-loop teardown route can reach the open dispatch conditionally, but its list contents and runtime returns are not established.

## 1. The seq+0xd64 writer and handle refresh

- **[Proven-from-firmware]** The bounded command `recscan.py fields 0xd64 0xd68 --range 0x63920000 0x63975000` reports 26 accesses and one +0xd64 write: `str.w r3,[r4,#0xd64]` at VA 0x639351c2, image file offset +0x36f1c2, in ImageParam_Sync at 0x639345d8. The function’s entry object base is r0; the store uses its preserved base in r4. `movs r3,#0` at 0x639351c0 produces the stored zero. The adjacent instruction at 0x639351c6 clears +0xd68 as well. Evidence: recscan output and the function CFG/disassembly.
- **[Proven-from-firmware]** In FUN_63930bc4, the only indexed direct call to FUN_63776a44 is BL 0x6393132e (file +0x36b32e). The return is copied from r0 to r8 at 0x63931332, then stored at `[sp,#0]` at 0x6393134e (file +0x36b34e), and passed onward by the tail branch at 0x6393135e. This return sink is not seq+0xd64. Evidence: functions.json call index and the manager CFG span.
- **[Proven-from-firmware]** The bounded field scan shows reads at 0x6394a06c in 0x63949358, throughout the setup functions 0x63957d50 and 0x63957fcc, and a PC-literal access at 0x6396d898 that is not a structure-field access. No second +0xd64 write appears in the bounded scan.
- **[Inferred]** No counter-return refresh of seq+0xd64 is present on the identified reopen/open path: its FUN_63776a44 return goes to a stack argument, while the only bounded +0xd64 writer stores zero in ImageParam_Sync. The manager path does not call ImageParam_Sync. This supports “not refreshed by the identified reopen path,” but does not prove there is no writer elsewhere in the image.
- **[Inferred]** A whole-image recscan attempt produced no output within 30 seconds and was stopped. Accordingly, the single-writer result and the negative about additional writers are restricted to 0x63920000–0x63975000. Indirect or computed call sites are also not excluded by the direct-call index.

## 2. Object identity and the incoming r1 handle

- **[Proven-from-firmware]** The base used by Sequence_Movie setup methods is also used by the Sequence_MovieSplit path. The setup callers pass the result of BL 0x63d2c33e as r0 into 0x63957d50 or 0x63957fcc; those functions preserve it as the object base and read +0xd64. Sequence_MovieSplit at 0x639475f8 uses the same getter-return base and accesses +0xe58 and +0xe74. Its minimum accessed span reaches +0xe78, so +0xd64 lies inside that layout. Evidence: functions.json CFG spans and recscan field results.
- **[Inferred]** The common getter and overlapping offsets strongly support the same Sequence_Movie object layout, but static analysis cannot prove that the runtime pointer is identical across separate invocations.
- **[Proven-from-firmware]** FUN_63957a10 has two indexed callers. Sequence_MovieSplit at 0x639475f8 calls it at 0x639484f8 with r1 loaded from `[r7]`; r7 is the global table at 0x64355958, reached through GOT slot 0x6475dee8. That caller advances r7 by four bytes and loops over two entries. The second caller, 0x63949358, calls at 0x6394a074 with r1 loaded from `[r4,#0xd64]` at 0x6394a06c. Evidence: caller CFG spans, recscan, and GOT/table references.
- **[Proven-from-firmware]** Inside 0x63957a10, entry r1 is copied to r6 at 0x63957a18 and later passed as validator r0; the validator profile argument is explicitly set to zero at 0x63957be2. Thus this path validates an incoming handle against profile 0. The global table’s two entries are not identified as profile pairs or as Standby/REC handles by the available static evidence.
- **[Inferred]** The incoming r1 at 0x63957a10 is not uniformly seq+0xd64: one caller supplies a two-entry global-table value, while another supplies `[seq+0xd64]`. The table entries’ operational meaning and the runtime state that selects each caller remain unresolved.

## 3. What gates the manager and what can reach open

### Correction to the supplied Ground Truth

- **[Proven-from-firmware — correction]** The supplied claim that event 0x14/0x15 reaches handler 0x63930c66 through the nonzero result of FUN_6392fd6c is false. At 0x63930c56 the manager sets r0=r6 and calls FUN_6392fd6c at 0x63930c5a; r6 is also the TBH selector used at 0x63930ec8. FUN_6392fd6c only continues past its selector comparisons for selector 3 or 6. For every other selector, including 0x14 and 0x15 (20 and 21), it returns zero at 0x6392fdc2. Therefore `cbz r0` at 0x63930c5e skips 0x63930c66 for those same-event selectors. Evidence: the CFG spans and instruction conditions at 0x63930c56–0x63930c66 and 0x6392fd80–0x6392fdc2.
- **[Proven-from-firmware]** Before its selector tests, FUN_6392fd6c computes a 0x34-byte manager row, returns zero if row byte +5 is zero or row byte +4 is nonzero, and compares row dword +0x10 against its entry r1; equality returns zero. For selectors 3/6 with those guards passed and unequal dword/argument values, it calls conversion helpers and 0x63d261b6, using mode r2=0 for selector 3 and r2=1 for selector 6. The inspected gate has no direct geometry, width/height, descriptor-count, or MMIO-status read. Evidence: its CFG disassembly and bounded recscan of row offsets +0x4..+0x24.

### Conditional teardown route and event source

- **[Proven-from-firmware]** A separate later list loop in FUN_63930bc4 can call handler FUN_6393018c at 0x63930e7c. The manager-row byte +5 must be zero at 0x63930de4 and row dword +0x20 (list count) must be nonzero at 0x63930dec. The handler receives r0=`[list+4]`, r1=0, r2=0. A zero return exits the loop at 0x63930e82; nonzero continues it. After the count is exhausted, control reaches dispatch at 0x63930ec2. If a list item is 0x14/0x15 and the handler’s own guards pass, this route can lead to the matching open case. Static evidence does not establish the list contents or handler return values at runtime.
- **[Proven-from-firmware]** The TBH at 0x63930ec8 maps selectors 0x14 and 0x15 to case 0x6393131c (table halfwords at file offsets +0x36aef4/+0x36aef6). The case sets r1=1 for 0x14 and r1=2 for 0x15, r2=0, then calls FUN_63776a44 at 0x6393132e.
- **[Proven-from-firmware]** Indexed direct callers of FUN_63930bc4 are wrapper call sites 0x638e61be and 0x638e626a, plus self-calls at 0x6393161c and 0x6393168c. Each wrapper requires the selected 0x20-stride row’s status byte to equal 1 and passes its row+4 value as the manager selector. Each self-call is guarded by FUN_6392ff70(0x1a)==0 and uses nested selector 0x1a. functions.json indexes 25 and 9 upstream caller functions for the two wrappers, including 0x639475f8; that breadth does not establish a frame-driven cadence.
- **[Inferred]** gotxref resolves no exact image pointer word to FUN_63930bc4. This is a bounded negative for stored pointers, not proof against computed or non-GOT dispatch.

## 4. Shrink sensitivity, storm status, and next step

- **[Inferred]** No condition directly tying 2160→2048, sub_h 540→512, byte_step, or a known strip/descriptor total to the inspected manager selector gate or open case was identified. The manager does use table-row counts/values and helper results; whether those data are derived from geometry was not traced, so that is a remaining path to investigate.
- **[Inferred]** The storm trigger is partially identified only at the control-flow level: the manager can dispatch selectors 0x14/0x15 to open, and a conditional list loop can invoke the handler before that dispatch. The reason those selectors recur at 30–48 Hz only with the shrink armed is unknown. No frame/VSYNC source or runtime call cadence was established, and no direct data/table/flag fix without a hook is supported by this pass.
- **[Inferred]** The supplied live counter and stall samples are operator-provided evidence; static disassembly cannot independently establish that the manager route ran during those clips, which row/list values were live, or why the shrink changes their behavior.
- **[Inferred]** Since the failure mode remains ambiguous, the next diagnostic remains the specified aligned .text return-code hook candidate at 0x63777824, logging r5, r7, [0x641ef4f4], [0x641ef500], a call counter, and an OFF-time site readback. This wave does not design or place it; experiment design remains with Claude.

## 5. Gate suite and static-tool record

- **[Inferred]** The initial gate invocation omitted FW: wave40 and wave45 exited 1 with “set FW to av-cam.bin,” and wave48 reported that its static gates were skipped. The full suite was rerun with FW set to the supplied av-cam.bin path; the results below are the complete runs. No gate was edited.

| Command | Result |
|---|---|
| **[Inferred]** wave40.py selftest | PASS — 47/47 |
| **[Inferred]** wave45.py selftest | PASS — 26/26 |
| **[Inferred]** wave47.py selftest | PASS — 16/16 |
| **[Inferred]** wave48.py selftest | PASS — 34/34 |
| **[Inferred]** wave49.py selftest | PASS — 37/37 |
| **[Inferred]** wave50.py selftest | PASS — 33/33 |
| **[Inferred]** wave51.py selftest | PASS — 22/22 |
| **[Inferred]** wave52.py selftest | PASS — 29/29 |
| **[Inferred]** wave53.py selftest | PASS — 15/15 |
| **[Inferred]** wave54.py selftest | PASS — 35/35 |
| **[Inferred]** wave55.py selftest | PASS — 21/21 |
| **[Inferred]** wave56.py selftest | PASS — 35/35 |
| **[Inferred]** linux/rt_table.py --selftest | PASS — 37/37 |
| **[Inferred]** linux/diff_dump.py --selftest | PASS — includes rt_table 37/37 |
| **[Inferred]** linux/extract_result.py --selftest | PASS — 6/6 |
| **[Inferred]** m3og.py --selftest | PASS — 0 failed |
| **[Inferred]** trace_rt_t14_selector.py selftest | PASS — 66/66 |

- **[Inferred]** picmap.py selftest and picxref.py selftest both passed. The targeted recscan field query completed with 26 accesses and one +0xd64 write. gotxref resolves 0x63930bc4 returned zero exact pointer words. A picxref base query was stopped after 30 seconds with no output and is not used as evidence. picmap resolves 0x6475dee8 returned an empty list; that query is not used as a negative for GOT dispatch.
- **[Inferred]** This report cannot show actual runtime pointer identity, the global table entries’ meanings, live manager row/list values, the event producer’s cadence, or which upstream condition changes under the 2048 shrink. It contains no camera-confirmed result and does not establish a successful taller recording.
