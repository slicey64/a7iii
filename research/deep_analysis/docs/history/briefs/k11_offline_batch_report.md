# k11 Offline Disassembly Batch Report

## Scope, inputs, and role boundary

[Proven-from-firmware] Before analysis, both requested files matched the supplied size and SHA-256: av-cam.bin is 18,449,784 bytes with SHA-256 e1b0f84e8323005a34b43de6dd0083fca712d2c654f0d9716512e0a54631bbe7; libmpr.so is 12,516,292 bytes with SHA-256 16b0260a33748838ba05fdb79e11392e7562052f79ed072123b1bf991bab966d.

[Proven-from-firmware] Ghidra 12.2 analyzed av-cam.bin as ARM little-endian v7 at base VA 0x635c6000; offsets below follow file_offset = VA - 0x635c6000. The requested functions.json extents were used for function lengths and recorded caller/callee edges. libmpr.so was hash-checked; this batch did not re-disassemble it.

[Inferred] Per HANDOFF.md §7a, Claude owns experiment design, evidence judgement, and verification; Codex performed the hash checks and offline REA/Ghidra disassembly/decompilation. The status words below report the static evidence available to this batch. They are not camera-confirmed results.

[Inferred] This was read-only analysis. No C was written, no module was built, no camera was accessed, no firmware was written or flashed, and the HANDOFF §6 gates were not run, as the task scope explicitly prohibits them.

## Item 1 — Record-context safety of the st3 hooks

**UNRESOLVED — [Inferred] no context-and-stack safety pass is supported by this image-only trace.**

### Handler and thunk paths

[Proven-from-firmware] The two command handlers have 428-byte extents in functions.json. Their entry prologues are:

    0x639e757c: push {r4,r5,r6,r7,r8,r9,lr}
    0x639e7580: sub sp, #0x9c
    0x639e7c3c: push {r4,r5,r6,r7,r8,r9,lr}
    0x639e7c40: sub sp, #0x9c

[Proven-from-firmware] Each handler therefore reserves 0xb8 bytes (7 saved words plus 0x9c local bytes) before its callback call: create_ch calls through r7 at 0x639e76ae; proc_vsync calls through r7 at 0x639e7d6e. The epilogues restore that frame at 0x639e7722 and 0x639e7de2.

[Proven-from-firmware] The direct command-handler bridges are distinct from the four requested st3 thunk pointers. The create_ch bridge path includes 0x63d55570: ldr r0,[r0,#0x0]; b.w 0x63d572ec, then 0x63d572ec: push {r4,lr}; mov r4,r1; ldr r0,[r0,#0x0]; bl 0x63d567ae; mov r1,r4; bl 0x639e757c. The proc_vsync bridge is 0x63d55588: ldr r0,[r0,#0x0]; b.w 0x63d5743e, then 0x63d5743e: push {r4,lr}; mov r4,r1; ldr r0,[r0,#0x0]; bl 0x63d567ae; mov r1,r4; bl 0x639e7c3c.

[Proven-from-firmware] The four supplied Thumb pointers are table entries at 0x647177ac in functions.json. Their decoded routes are:

    0x63d56f21 -> 0x63d56f20: b.w 0x63d56f1c
                 -> 0x63d56f1c: b.w 0x63d567d8
                 -> 0x63d567d8: ldr r0,[r0,#0x0]
                 -> 0x63d567da: b.w 0x63d56376
                 -> 0x63d56376: b.w 0x639e6158

    0x63d56f3d -> 0x63d56f3c: b.w 0x63d56f38
                 -> 0x63d56f38: b.w 0x63d567d8
                 -> 0x63d567d8: ldr r0,[r0,#0x0]
                 -> 0x63d567da: b.w 0x63d56376
                 -> 0x63d56376: b.w 0x639e6158

    0x63d5702d -> 0x63d5702c: b.w 0x63d57028
                 -> 0x63d57028: b.w 0x63d567f0
                 -> 0x63d567f0: ldr r0,[r0,#0x0]
                 -> 0x63d567f2: b.w 0x63d56372
                 -> 0x63d56372: b.w 0x639e6158

    0x63d57049 -> 0x63d57048: b.w 0x63d57044
                 -> 0x63d57044: b.w 0x63d567f6
                 -> 0x63d567f6: ldr r0,[r0,#0x0]
                 -> 0x63d567f8: b.w 0x63d5636e
                 -> 0x63d5636e: b.w 0x639e6158

[Proven-from-firmware] Thus those four addresses tail-route to 0x639e6158, the alloc_mem_done path identified in the brief history; they do not directly route to 0x639e757c or 0x639e7c3c. The four stubs themselves have no push, stack adjustment, lock, or interrupt-mask instruction.

### Context, concurrency, register preservation, and stack

[Proven-from-firmware] The recorded create_ch caller chain is 0x639e757c <- 0x63d572ec <- 0x63d55570 <- 0x639e58ec <- 0x63d5457e <- 0x63a0bef4 <- 0x63a0c1d4. The recorded proc_vsync routes are 0x639e7c3c <- 0x63d5743e <- 0x63d55588 <- 0x639db6d4 or 0x639dbc8c; functions.json records 0x639db6d4 callers 0x639ea3b8 and 0x639f45c4, and 0x639dbc8c caller 0x639ea1e4.

[Proven-from-firmware] The listed code at 0x63d5457e has stack operations sub sp,#0x10; push {r4,r5,r6,r7,lr}; sub sp,#0x4c, totaling 0x70 bytes. The 0x639e58ec prologue is sub sp,#0x10; push {r4,r5,r6,r7,r8,r9,lr}; sub sp,#0x1bc, totaling 0x1e8 bytes. Together with the 0x8-byte 0x63d572ec bridge and 0xb8-byte handler frame, the known nested use at the create_ch callback is 0x318 bytes below 0x63d5457e's entry SP, before a trampoline. A proposed eight-word push adds 0x20 bytes.

[Proven-from-firmware] The proc_vsync path through 0x639db6d4 has a 0x70-byte frame, followed by the 0x8-byte 0x63d5743e bridge and 0xb8-byte handler frame, or 0x130 bytes below 0x639db6d4's entry SP. The alternative 0x639dbc8c path has push {r4,r5,lr}; sub sp,#0x34 (0x40 bytes), plus the same bridge and handler, or 0x100 bytes below 0x639dbc8c's entry SP. The four listed alloc_mem_done thunks themselves have no stack frame; a trampoline push would consume 0x20 bytes on their caller's stack.

[Proven-from-firmware] functions.json places the create_ch chain under code with string references to task_resource_enc_video.cpp at 0x63f5e6a3 and [TSKVIDENC]DATAFLOW_INFRA_ERR_XXX at 0x63f5fe75. Ghidra has no listing for 0x63a0bef4 or 0x63a0c1d4, so their instructions and the RTOS task/ISR registration could not be inspected.

[Inferred] The TSKVIDENC references suggest an encoder-task path for create_ch, but do not prove task priority, ISR exclusion, or the task's stack allocation. The proc_vsync path is a separate synchronous command path. No recursive call is shown in the recorded paths, but the missing owner/registration code means concurrent or re-entrant entry cannot be ruled out for either handler or for the four alloc_mem_done thunks.

[Inferred] For a normal AAPCS-conforming C helper, r5-r11 are callee-saved, so the proposed save of r0-r4, r12, lr plus APSR can preserve the integer caller-visible state if the trampoline itself also obeys AAPCS. A hand-written stub that clobbers r5-r11 would need to save them. No VFP/SIMD instruction appears in the four thunk routes or the two handler bodies inspected; the untraced caller/task context prevents a claim about live VFP state in a high-priority context. A push of eight words preserves 8-byte alignment only if the incoming SP is already 8-byte aligned; the listed handler frames and bridges are multiples of eight, but the task/ISR entry alignment and spare stack budget are not established.

[Proven-from-firmware] No lock or critical-section instruction appears in the four thunk routes. The command bridges call 0x63d567ae before the handler, but its role was not resolved here; this evidence does not establish that the wider caller path has no locking.

**Impact:** [Proven-from-firmware] The four listed thunk addresses map to alloc_mem_done, not to the create_ch/proc_vsync command-handler entries. [Inferred] The candidate-to-handler mapping in the Stage 3B-0 hook set therefore needs Claude's evidence judgement before any build; this static batch cannot clear the four as safe record-context hooks.

## Item 2 — ARM-side gates between ImolaCreateCh and IPC

**PASS — [Proven-from-firmware] no ARM-side raster-geometry gate was found in the inspected send paths.**

[Proven-from-firmware] In the 468-byte 0x639dc0fc ImolaCreateCh extent, the request is packed and sent at 0x639dc4a8: bl 0x639fb9cc. The only nearby result test is 0x639dc4ac: cmp r0,#0xff; 0x639dc4b0: bne 0x639dc4d0. This is the send result/error path, not a comparison against height, width, stride, or geometry.

[Proven-from-firmware] The 0x639fb9cc packet builder copies scalar arguments into its message using strb at 0x639fba06/0x639fba0a and STM stores at 0x639fba16/0x639fba20/0x639fba2c, then calls 0x639fcaa4 at 0x639fba3c. Its branches concern the mailbox response code.

[Proven-from-firmware] The 0x639fcaa4 mailbox routine begins with dsb at 0x639fcaa8, checks only the mailbox selector with cmp r0,#3 at 0x639fcaac, and dispatches with tbb at 0x639fcab0. Its four arms write 0x80000000 to the selected mailbox register at 0x639fcac2, 0x639fcad0, 0x639fcade, or 0x639fcaec. These are channel/doorbell operations, not raster checks.

[Proven-from-firmware] In ImolaEncStart at 0x639e09b0, four calls at 0x639e0a08, 0x639e0a90, 0x639e0b04, and 0x639e0b7a enter 0x639e4498 to copy fixed-size payloads. The copy helper's only bounds comparison is 0x639e44c0: cmp r9,r7; 0x639e44c2: bls 0x639e44f6, comparing requested copy length with destination capacity. It is a payload-buffer bound, not a height/width or macroblock gate.

[Proven-from-firmware] The ImolaEncStart send reaches 0x639fbfb0 at 0x639e3066; 0x639fbfb0 calls 0x639fcaa4 at 0x639fc0be. The fields at start_ipc offsets +0x18 and +0x1c are loaded at 0x639e0ed6 (ldrb.w r3,[r8,#0x18]) and 0x639e0f7e (ldr.w r3,[r8,#0x1c]); the inspected path logs/packs them but does not compare them to 2160, to each other, or to an alignment mask.

[Proven-from-firmware] Across the inspected ARM extents, no H <= 2160 clamp, macroblock-count computation/check, elem+0x0c Size comparison against W×H or Hstride×Vstride, or stride/alignment bitmask on CanvasSizeX/W was found. The generic copy-capacity check above is the only identified size bound. No check of start_ipc+0x18 (ValidSizeY) or start_ipc+0x1c (CanvasSizeX) appears on these paths.

**Item 2.6 — non-mod-16 ValidSizeX: UNRESOLVED.** [Proven-from-firmware] No ARM-side crop/rounding operation was found in the inspected path before mailbox submission. [Inferred] Whether VCD or another downstream consumer crops, rejects, or misaligns a non-mod-16 width cannot be established from this ARM image and remains outside the Stage 3B-0/3B-1 gate.

## Item 3 — elem+0x0c DMM Size writer

**UNRESOLVED — [Inferred] the requested Size writer was not found in action_open_command.**

[Proven-from-firmware] Ghidra's on-the-fly decompilation covering action_open_command at 0x639f45c4 shows the entry's explicit field initialization as param_1[0x3a5c] = 0, which is r4_enc+0xe970. It then builds a 16-byte stack payload and reaches 0x639f484e: bl 0x63d5895c, followed by 0x639f4860: bl 0x639db6d4 with the element base r4_enc+0xe974. No store to r4_enc+0xe97c (elem+0x08, Adr) or r4_enc+0xe980 (elem+0x0c, Size) appears in that decompiled extent before the call.

[Proven-from-firmware] The helper at 0x63d5895c is:

    0x63d5895c: push {r3,lr}
    0x63d5895e: adds r0,#0x10
    0x63d58960: movs r2,#0x10
    0x63d58962: blx 0x63ad2a58
    0x63d58966: pop {r3,pc}

[Inferred] With the call's destination r0 = r4_enc+0xe974, the helper advances the destination by 0x10 and copies 0x10 bytes to r4_enc+0xe984..0xe993. That payload copy does not write elem+0x08 or elem+0x0c.

[Proven-from-firmware] The helper FUN_639f44ec writes W and H into the first two halfwords of the stack payload: its decomp has *param_4 = 0xf00 and sVar4 = 0x870 for the default 3840x2160 case, then param_4[1] = sVar4; table cases similarly load W at row+0x18 and H at row+0x1a. The remaining writes are codec metadata bytes. This function does not multiply W×H or Hstride×Vstride.

[Inferred] Using the locked Stage 3B-2 values, W=Hstride=3456 (0xD80) and H=Vstride=2304 (0x900), either W×H or Hstride×Vstride would produce 0x798000 bytes (7,962,624), 96% of the stock 0x7E9000-byte 3840×2160 value. A separate 3840×2160 work-buffer formula would instead request 0x7E9000 bytes. The inspected code does not identify which formula, if any, writes elem+0x0c.

[Inferred] Ghidra has no defined function boundary at 0x639f45c4; its on-the-fly decompilation follows control flow from 0x63d5e9fc and explicitly reports that the entry/extent is not an analyzed function boundary. The action_open writer may be outside this extent or in prior object initialization; that writer was not found in this batch.

**Impact:** [Inferred] The locked Stage 3B-2 W/Hstride/Vstride values do not change, but the 96%-of-stock requested allocation footprint is not established until the actual elem+0x0c writer is found.

## Item 4 — DMM consumer field offsets

**PASS — [Inferred] in the named row consumers, +0x08 is carried as stride, not used as active width.**

[Proven-from-firmware] The supplied addresses 0x63737e3a, 0x6373c990, and 0x6373df22 are not themselves all field loads. Their exact instructions and the nearby DMM row loads are:

| Named site | Instruction at that site | DMM row loads and use |
|---|---|---|
| 0x63737e3a | [Proven-from-firmware] bl 0x63caf9a2 (row selector call) | [Proven-from-firmware] After row addressing at 0x63737e46, the immediate row read is 0x63737e4e: ldr r0,[r3,#0x14] (pool). No W/H/stride field is loaded at this site. |
| 0x6373c990 | [Proven-from-firmware] ldr r3,[r7,#0xc] (input-object field, before selector at 0x6373c9ae) | [Proven-from-firmware] Row field loads are 0x6373c9c0: ldrh r2,[r3,r2] (+0x00 W); 0x6373c9c2: ldrh r3,[r1,#0x4] (+0x04 H); 0x6373c9c4: ldrh r0,[r1,#0x8] (+0x08 Hstride); 0x6373c9d8: ldrh r0,[r1,#0xc] (+0x0c Vstride); 0x6373c9de: ldrb r3,[r1,#0x10] (flag). |
| 0x6373df22 | [Proven-from-firmware] add r3,pc (forming the table base; selector call is at 0x6373df18) | [Proven-from-firmware] Row field loads are 0x6373df2c: ldrh.w r11,[r3,r2] (+0x00 W); 0x6373df30: ldrh.w r1,[r8,#0x8] (+0x08 Hstride); 0x6373df34: ldrh.w r3,[r8,#0x4] (+0x04 H); 0x6373df40: ldrh.w r1,[r8,#0xc] (+0x0c Vstride); 0x6373df90: ldrb.w r3,[r8,#0x10] (flag). |
| 0x63cb030a | [Proven-from-firmware] Coordinate-scaling helper; it has no DMM-table load. | [Proven-from-firmware] The helper multiplies its r0 input by r2 at 0x63cb030e, divides via 0x635e01b8, and returns the 16-bit result. Its caller 0x6373dec4 passes DMM W (+0x00) or H (+0x04) as scale operands at 0x6373df5c..0x6373df8c; it stores Hstride/Vstride separately at output offsets +0x18/+0x1a. |

[Proven-from-firmware] In 0x6373c838, +0x00 W is copied to destination +0x88 and +0x90, +0x04 H to +0x8a and +0x92, +0x08 Hstride to +0x80, and +0x0c Vstride to +0x82. In 0x6373dec4, +0x00 W becomes r11 and is copied to destination +0x20, +0x04 H is copied to +0x22, +0x08 Hstride to +0x18, and +0x0c Vstride to +0x1a. The actual scaling calls use W/H fields, not the Hstride load.

[Inferred] This confirms the named consumers preserve Hstride separately from active W. The result is bounded to these consumers and their observed row dataflow; it is not a global proof about every possible reader of the DMM tables.

## Item 5 — DMM index RAM reachability and propagation

**UNRESOLVED — [Inferred] the row index is computed in code from runtime fields; mutability and global non-propagation are not fully established.**

[Proven-from-firmware] The 0x63caf9a2 selector computes its return value in Thumb code. It starts with cmp r1,#0x6 at 0x63caf9a2, loads the fifth argument (height) with ldr r0,[sp] at 0x63caf9a4, and returns row values 0..6 using comparisons of r2 and W/H against 0x780 at 0x63caf9a8..0x63caf9f4. For example, when r1 is not 6 it returns 0 at 0x63caf9e6; when r1 is 6 and r2 is 0 or 1, the subsequent branches choose rows based on width and height.

[Proven-from-firmware] Each caller loads W/H from its runtime object at +0x20/+0x22 and r2 from its byte at +0x2e: 0x63737e2c/0x63737e32/0x63737e2e; 0x6373c9a0/0x6373c9a6/0x6373c9a2; and 0x6373df0a/0x6373df0c/0x6373df0e. It also obtains r1 through a virtual call and dereference: 0x63737e24/0x63737e28/0x63737e38; 0x6373c998/0x6373c99c/0x6373c9ac; and 0x6373defe/0x6373df06/0x6373df16. The selected numeric row is therefore computed in .text from runtime inputs, not loaded as a raw DMM-index word. The +0x2e selector byte is RAM-sourced; this batch did not trace a store to that field or prove that its storage is writable.

[Proven-from-firmware] functions.json records exactly three direct callers of 0x63caf9a2: 0x63737c24, 0x6373c838, and 0x6373dec4; the first two are tagged VDF. The 0x63737c24 references VdfInputCmdUpdateYuv.cpp at 0x63ee4935. The 0x6373c838 references VdfInputRcDrvCall.cpp at 0x63ee4c28 and rc_resize_prm_gen at 0x63eeb141. The binary also contains the method-name string VDF::VdfInputCmdUpdateYuv::Execute at 0x63eea7fc. The selected row feeds pool selection at +0x14 in 0x63737c24 and VDF geometry/stride fields in 0x6373c838 and 0x6373dec4.

[Inferred] The direct selector consumers support a VDF input/display/playback-buffer role. The ImolaEncStart send path inspected in Item 2 does not call 0x63caf9a2 or pass its selected row. The recorded direct-caller list contains only the three VDF-side addresses above; this points away from a direct recording-preset input. The ImageParam_Sync and SyncYCOut REC P+0x9c dataflow was not traced in this batch, so the global propagation question remains open.

[Inferred] The most supportable current answer is that the row number is computed in .text from a RAM-sourced selector/type byte and W/H; it is not itself a raw writable index. Whether changing the +0x2e field can alter the row depends on its untraced writer. The observed consumers favor display/playback geometry, but this batch cannot prove that the selection stops before every recording-side path.

**Impact:** [Inferred] No Stage 3B-2 Option A geometry value changes from this evidence. The selector should not be treated as a recording preset control without Claude's verification of the VDF-to-REC dataflow.

## What this batch cannot show

[Proven-from-firmware] This report is static evidence from the ARM av-cam.bin image and the supplied caller extents. It does not establish whether VCD/IMOLA firmware accepts or rejects H=2304, whether another processor crops non-mod-16 width, or whether any live camera hook is safe.

[Inferred] The image does not settle task/ISR registration, task stack limits/high-water marks, live re-entrancy, runtime writability of the +0x2e selector byte, the missing elem+0x0c Size writer, or global propagation through indirect/shared state. Those are the remaining evidence gaps for Claude to adjudicate.

[Inferred] No build, flash, camera action, commit, or section 6 gate run was performed.
