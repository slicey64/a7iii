# Sensor timing hook points — static analysis

**[Inferred] Status: proposal only.** No helper was built, firmware was not changed, no camera action was taken, and this task made no commit. This report identifies static observation points; it does not approve or implement an experiment.

## Scope and pipeline

- **[Inferred] PIPELINE (binding, HANDOFF.md §7a): Claude does the thinking, Codex does the doing.** Firmware disassembly/decompilation, helper C, builds, and hash pinning are Codex's work. Experiment design, evidence judgment, and verification stay with Claude. Carry this rule into anything written from this report, including a handoff.
- **[Inferred]** The task named HEAD 31fa79b, while the checkout at task start was 3a5ffa06e0a2590ea2b9c481189e890906ff65a0, a direct child of that commit. During this work the shared checkout advanced through 67a6174 (HOOK_PLAN.md and Wave 57) to 4f265a1 (HOOK_MECHANISM.md). This report uses those present files and does not claim those commits. Evidence: git log at report preparation.
- **[Proven-from-firmware]** REA/Ghidra 12.2 analyzed raw ARM image av-cam.bin, SHA-256 e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7, mapped from 0x635c6000 through 0x6475e578. The image is 18,449,784 bytes. The row-accessor and writer disassembly below is from this image. Evidence: accessor pseudocode ev_c478852fca3432142578c3a90b31658c6c876cbc88f62794a048436bc17e5616; accessor bytes ev_83dcbfa83dc342692fa06750b16af3c9d19daafe8f862b540fec7dce7fa41167; writer assembly ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41.
- **[Inferred]** The supplied Wave 56 facts and the task's dead-end list were treated as verified inputs; the seven pointer searches explicitly marked complete in the task were not repeated.

## 1. Dispatch on the mode-change and sensor-drive path

- **[Proven-from-firmware]** The resolved mode-event route to the bulk writer is FUN_6394fc24 → FUN_6394f350 → FUN_638e4814. FUN_6394f350 calls the writer at 0x6394f44c; in the relevant branch the source block is param_1[2] + 0x160. FUN_638e4814 copies 0x144 bytes from that block to sgc1_param at 0x64326dc4. Evidence: CONSUMER_TRACE.md §1 (caller/callsite ev_c7761d411ed6ffc46501f24d7bd8fe4e83256de96b671f32aa1fec4b66e299b9; caller trace ev_4fed04297fe1c6ed3b97d4accb0c90bd7c3bbdf0f4db8f927a856e55e86d726b; source block ev_e5ef0d2a2b53f249fcfacff1fadb346fe89049f73decb46585010720c9b3eba); writer assembly ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41.
- **[Proven-from-firmware]** Vtable dispatch is present on the mode-event route: before the conditional sgc1_param copy, FUN_6394f350 calls FUN_63936584, which walks event listeners and invokes the virtual method at vtable offset +0x0c through the object at listener offset +0x1c. Separately, FUN_638e4870 passes a command record through FUN_637b23d4, which dispatches the record virtually after checking the sgc1_param address. Neither trace resolves its dynamic target as the rt_t14 row producer or a w27 reader. Evidence: STAGING_TRACE.md §1 (ev_8ea50bc69f27400668656707341a81a3722d2b9d140e18e3e8350b04ba79cb42, ev_aa87365f3646346f5953605f3cac2fb89e34226ee57152a752d39bb953b3fccd0, ev_fad3e22f87a56aa44207308b8af1de98d9b55d99bac402a56c66e7c6dd3172d0); CONSUMER_TRACE.md §1 (ev_77d3b81925ccbcf376242d178c02c4604c8acaa24d7ed038597ce51b670335dc, ev_d97580671452f6b43e0459f65f9bc54950bf8bac20e5d420ac178408565acb54).
- **[Proven-from-firmware]** The resolved row-shaped accessor at 0x637b4920 checks an index and forms index × 0x78 + *(object + 0x14) when its third argument is zero. It returns a row pointer and does not load a row field. Two exact Thumb function-pointer words at 0x646bb260 and 0x646bb3b0 point to this accessor; its caller/object are unresolved, so these vtable entries cannot be linked to e19. Evidence: STAGING_TRACE.md §2 (ev_d2c9fa27095a4dd7b836ca73d56657017c03fb30adccaf459a7a021ae7854c97, ev_c945516ab8429406ff3177a70fd159c79f880e58e352c0b130f51f318d0deee0, ev_222f88d8a901fe80508b22ec249cba98b9c0bd814dee333d4593d9ab7a2c67f7); raw little-endian word scan of the image above.
- **[Proven-from-firmware]** The exact Thumb-pointer scan found no static pointer words for FUN_6394fc24, FUN_6394f350, FUN_63936584, FUN_6394d76c, or FUN_638e4814 in the image. The accessor entries at 0x646bb260 and 0x646bb3b0 are outside 0x647xxxxx and identify only generic row access. Evidence: raw little-endian word scan of the image above; STAGING_TRACE.md §2. The task's seven pre-searched functions were not rescanned.
- **[Inferred]** Answer to the dispatch question: vtable calls exist in the surrounding mode-event/control path, and the generic row accessor has two static vtable entries, but no evidence links either to selecting or reading the e19 sensor row. No identified 0x647xxxxx vtable entry is proven to sit upstream of that row read. The dynamic callbacks are leads, not hook recommendations.

## 2. Trampoline assessment

- **[Inferred]** No function resolved so far is known to read e19's w27 field. Therefore the exact downstream w27 load site, and a trampoline on that row-reading function, cannot be named from this static trace. Three windows were assessed: a generic accessor diagnostic window, the writer prologue, and the writer's copy-call site.
- **[Proven-from-firmware]** Generic accessor window [0x637b4920, 0x637b4924): bytes 43 68 99 42; disassembly is:

      0x637b4920  43 68    ldr r3, [r0, #4]
      0x637b4922  99 42    cmp r1, r3

  At entry r0 is the object, r1 the requested row index, r2 the third argument, and r3 receives the bound. The compare flags feed the following bcs at 0x637b4924. The following cbnz r2 is at 0x637b4926. Evidence: accessor bytes and pseudocode above; decoded instructions at 0x637b4920–0x637b4926.
- **[Proven-from-firmware]** A whole-image direct-branch encoding scan found no direct immediate target inside [0x637b4920, 0x637b4924). It covered 9,224,892 halfword-aligned starts for T16 B/Bcond/CBZ/CBNZ and T32 direct B/Bcond/BL/BLX encodings, plus word-aligned ARM direct-branch encodings. However, the two known accessor vtable words at 0x646bb260 and 0x646bb3b0 target 0x637b4920|1, which is the start of and inside this displaced window. **[Inferred]** This window is disqualified by the task's in-window-target rule. Independently, it is not linked to e19, a replacement must preserve r0–r3 and compare flags, and the pack's 0x64864000 code address is 0x10af6e0 bytes away, outside Thumb B.W's ±0x1000000 range. Computed or runtime-created targets remain outside this scan.
- **[Proven-from-firmware]** Writer prologue window [0x638e4814, 0x638e4818) would displace bytes 38 b5 0d 46: push {r3,r4,r5,lr}; mov r5,r1. At entry r0–r3 are the incoming arguments; incoming r4, r5, and lr are preserved by the push, then r5 receives r1. A direct caller at 0x6394f44c has bytes 95 f7 e2 f9 and branches to 0x638e4814, inside the proposed displaced window. Evidence: writer assembly; call instruction inspection at 0x6394f44c; CONSUMER_TRACE.md §1. **[Inferred]** This entry window is disqualified by the in-window caller target and is not a trampoline candidate.
- **[Proven-from-firmware]** Writer copy-call window [0x638e482e, 0x638e4832) displaces exactly the four-byte instruction ee f1 14 e9, disassembled as blx 0x63ad2a58. The direct call returns to 0x638e4832. Immediately before it, r0 is sgc1_param (0x64326dc4), r1 is the source block, r2 is 0x144, and r3 also holds the source block. r4 holds the destination pointer, r5 preserves the wrapper's incoming second argument, and [sp] retains the incoming fifth argument. **[CORRECTED 2026-12-08 -- stage B, verified by Claude against av-cam.bin]** That last clause is WRONG and is kept here only so the mistake is on the record: the wrapper prologue at 0x638e4814 is `38 b5` = `push {r3,r4,r5,lr}`, so [sp]/[sp+4]/[sp+8]/[sp+0xc] hold saved r3/r4/r5/lr and [sp] is the saved entry r3 -- the FOURTH argument, not a fifth. A logger that saved the frame on the old reading would have mis-restored it. See SGC1_TRAMPOLINE_TRACE.md and STAGE_VERIFICATION.md. Evidence: writer assembly ev_37b8c215b3c820338ec5031e650c897593efb4ea4687066ca57231e0bcbc4d41; direct decode at 0x638e482e ev_8b726233b5c60f8ff75f053e5ff767985c752a975ee462514404834710ac9fc7; CONSUMER_TRACE.md §1 for destination and source mapping.
- **[Proven-from-firmware]** The same whole-image scan found no direct immediate branch target inside [0x638e482e, 0x638e4832), and an exact little-endian pointer scan found no image word equal to either halfword target with or without the Thumb bit. Ghidra recorded no incoming reference to the call instruction or its second halfword. The BLX itself targets 0x63ad2a58, outside the window. The LIRO code address 0x64864000 is 0x00f7f7d2 bytes from the window start (0x00f7f7ce from the branch PC), within Thumb B.W's ±0x1000000 reach. **[Inferred]** This is the best statically identified point to log the value being copied into sgc1_param, not a hook on the unresolved row-reading function. Any trampoline must preserve r4, r5, stack arguments, and the original call's behavior; it must reissue the BLX to its original ARM target rather than copy the BLX bytes unchanged to a new address. The direct-target and exact-pointer checks cannot rule out computed or runtime-created control flow, and reachability does not prove that the LIRO memory is free.
- **[Inferred]** The copy-call window is only a proposed transfer observation point. A build would be unsafe to recommend until Claude evaluates the logging experiment and the operator independently verifies usable RAM. This document does not implement or authorize a hook.

## 3. Where w27 can be observed

- **[Inferred]** Wave 57's 21 qualifying dump sessions show that sgc1_param + 0x30 through +0xa7 is byte-identical to rt_t14 row 19, uniquely among all 47 rows. In the three e19-V-raised sessions, the mapped w3/V field is 3620; the other sessions show 3300, confirming that this row image tracks the live row. This does not show a change to w27 itself. Evidence: scripts/wave57.py selftest, 17/17; Wave 56 and the supplied verified layout.
- **[Inferred]** With the verified addresses, e19 starts at 0x642008e8 and w27 at 0x64200954 (row +0x6c). Wave 57 maps that word to sgc1_param +0x9c = 0x64326e60; both contain 1154 in the stock sessions. e22 and e25 instead contain 1120 and 1109, so 1154 identifies e19 among these sibling rows. Evidence: scripts/wave57.py selftest and trace_rt_t14_selector.py selftest (33/33).
- **[Proven-from-firmware]** At the writer's call site, the source field can be sampled with a load from [r1, #0x9c]. After the 0x144-byte copy, its destination is [r4, #0x9c], absolute address 0x64326e60. The call-site register setup and full-block copy are in FUN_638e4814; source block provenance is CONSUMER_TRACE.md §1.
- **[Inferred]** A logger replacing the BLX at 0x638e482e could record [r1, #0x9c] immediately before calling the original copy helper. This would observe the value entering the final sgc1_param block on that invocation. Wave 57 establishes that the live block contains e19's w27 value in the observed dumps; static code alone does not prove that every execution of this call has e19 selected.
- **[Inferred]** This retires only the question of whether w27 is present in the copied sgc1_param row image. The traces examined here do not resolve a downstream instruction reading sgc1_param +0x9c, so this does not establish that the sensor readout logic consumes the field or uses it to program hardware. The exact hardware consumer register and its read instruction remain unknown. Evidence: CONSUMER_TRACE.md §1 and the resolved writer trace above.

## 4. RAM and dump coverage

- **[Proven-from-firmware]** The image ends at 0x6475e578, below the pack's claimed LIRO tail 0x6481b300–0x648c5ffc. This confirms the tail is outside the file-backed firmware image only; it says nothing about runtime use. Evidence: image SHA and 18,449,784-byte file length; HOOK_MECHANISM.md for the supplied tail addresses.
- **[Inferred]** The current windows/camera_private inventory has 1,097 addressed mem_*.bin ranges across 21 folders containing memory dumps. The highest covered range ends at 0x64745e40 (M3K2_20261207T165959Z_dump/mem_staging_0x64745700.bin). Zero ranges intersect 0x6481b300–0x648c5ffc; the region is not dumped.
- **[Inferred]** No camera-core RAM has been independently confirmed free by this work. The pack's claimed tail cannot be confirmed from the stock image or the available dumps; absence from both is not evidence that runtime RAM is unused.

## 5. Limits

- **[Inferred]** Static firmware and existing dumps cannot show whether the listener or command callbacks execute during the relevant recording-mode change, what runtime objects/vtables they use, or which exact function first reads e19's w27.
- **[Inferred]** The dump identity and writer trace show w27 entering the sgc1_param row image. They cannot show that hardware consumes w27, that a hook runs at the needed time, or that a logging trampoline preserves camera behavior.
- **[Inferred]** No hook code was built or run, no camera was accessed, no firmware was written, and no RAM window was validated as free.

## 6. Required host gate run

- **[Inferred]** The full §6 suite was rerun with the documented FW path, plus the already-present Wave 57 selftest. All 18 commands exited 0. These are host selftests over repository files and dumps, not camera runs.
- **[Inferred]** An earlier invocation omitted FW: wave40.py and wave45.py exited 1 with “set FW to av-cam.bin”, and wave48.py skipped its firmware checks. After setting the documented path, the complete suite was rerun successfully; no gate was changed.

| Gate | Result |
|---|---|
| **[Inferred]** wave40.py selftest | PASS — 47/47 |
| **[Inferred]** wave45.py selftest | PASS — 25/25 |
| **[Inferred]** wave47.py selftest | PASS — 16/16 |
| **[Inferred]** wave48.py selftest | PASS — 34/34 |
| **[Inferred]** wave49.py selftest | PASS — 34/34 |
| **[Inferred]** wave50.py selftest | PASS — 32/32 |
| **[Inferred]** wave51.py selftest | PASS — 22/22 |
| **[Inferred]** wave52.py selftest | PASS — 29/29 |
| **[Inferred]** wave53.py selftest | PASS — 15/15 |
| **[Inferred]** wave54.py selftest | PASS — 35/35 |
| **[Inferred]** wave55.py selftest | PASS — 21/21 |
| **[Inferred]** wave56.py selftest | PASS — 35/35 |
| **[Inferred]** wave57.py selftest | PASS — 17/17 |
| **[Inferred]** linux/rt_table.py --selftest | PASS |
| **[Inferred]** linux/diff_dump.py --selftest | PASS; nested rt_table gates 37/37 |
| **[Inferred]** linux/extract_result.py --selftest | PASS |
| **[Inferred]** windows/tools/camera_tests/K2_open_gate/m3og.py --selftest | PASS — 0 failed |
| **[Inferred]** scripts/trace_rt_t14_selector.py selftest | PASS — 33/33 |

