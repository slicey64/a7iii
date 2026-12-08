/*
 * Position-independent Thumb-2 interposer for context vtable A slot 6.
 *
 * The vtable dispatch calls this as (context, row_index, selector). It calls
 * the original Thumb accessor at 0x637b4920, records the inputs, caller LR,
 * and returned row, then returns the accessor's exact output state. Code is copied to
 * 0x648672e0; the table word at 0x646bb260 is changed only after code and SHM
 * read-back verification.
 * Pipeline: Claude does the thinking; Codex does the doing.
 */
	.syntax unified
	.cpu cortex-a5
	.thumb
	.section .hook_trampoline,"ax",%progbits
	.balign 4
	.global hook_trampoline_start
	.global hook_trampoline_end
hook_trampoline_start:
	/* Preserve every entry register and flags. 56+8 bytes keeps SP aligned. */
	stmdb.w sp!, {r0-r12, lr}
	sub.w sp, sp, #8
	mrs r12, APSR
	str.w r12, [sp]

	/* Reissue the original Thumb function through its absolute function pointer. */
	ldr.w r0, [sp, #8]
	ldr.w r1, [sp, #12]
	ldr.w r2, [sp, #16]
	ldr.w r12, =0x637b4921
	blx r12

	/* Hold the original function's caller-visible result while logging. */
	sub.w sp, sp, #24
	str.w r0, [sp, #0]
	str.w r1, [sp, #4]
	str.w r2, [sp, #8]
	str.w r3, [sp, #12]
	ldr.w r0, [sp, #80]      /* entry r12; the accessor leaves r12 untouched */
	str.w r0, [sp, #16]
	mrs r0, APSR
	str.w r0, [sp, #20]

	/* The row's w27 is sampled only when the real accessor returned the
	 * requested in-range rt_t14 row. Other results receive 0xffffffff. */
	ldr.w r4, [sp, #32]      /* entry r0: context */
	ldr.w r5, [sp, #36]      /* entry r1: row index */
	ldr.w r6, [sp, #40]      /* entry r2: selector */
	ldr.w r7, [sp, #0]       /* original accessor result */
	ldr.w r8, =0xffffffff
	cmp r6, #0
	bne 7f
	ldr.w r9, [r4, #4]
	cmp r5, r9
	bhs 7f
	ldr.w r9, [r4, #0x14]
	mov.w r10, #0x78
	mla r10, r10, r5, r9
	cmp r7, r10
	bne 7f
	ldr.w r8, [r7, #0x6c]
7:
	/* Monotonic sequence reservation: one exclusive attempt, never spin. */
	ldr.w r9, =0x64860008
	ldrex r10, [r9]
	tst.w r10, #0x80000000
	bne 8f
	adds r10, r10, #1
	bmi 8f
	strex r11, r10, [r9]
	cmp r11, #0
	bne 8f

	/* Claim the 28-byte ring slot with its high bit set, then publish seq last. */
	sub.w r11, r10, #1
	ands r11, r11, #63
	lsls r12, r11, #4
	add.w r12, r12, r11, lsl #3
	add.w r12, r12, r11, lsl #2
	ldr.w r9, =0x64860010
	add.w r9, r9, r12
	ldrex r12, [r9]
	tst.w r12, #0x80000000
	bne 8f
	ldr.w r12, =0x80000000
	orrs.w r12, r12, r10
	strex r11, r12, [r9]
	cmp r11, #0
	bne 8f
	dmb ish
	str.w r4, [r9, #4]
	str.w r5, [r9, #8]
	str.w r6, [r9, #12]
	str.w r7, [r9, #16]
	str.w r8, [r9, #20]
	ldr.w r12, [sp, #84]      /* raw entry LR identifies the vtable caller */
	str.w r12, [r9, #24]
	dmb ish
	str.w r10, [r9]

	/* Count ring overwrites; a race marks the count unknown. */
	cmp r10, #64
	bls 2f
	ldr.w r11, =0x6486000c
	ldrex r12, [r11]
	cmn r12, #1
	beq 2f
	adds r12, r12, #1
	strex r0, r12, [r11]
	cmp r0, #0
	beq 2f
	ldr.w r12, =0xffffffff
	str.w r12, [r11]
	 b 2f

8:
	clrex
	ldr.w r9, =0x6486000c
	ldr.w r10, =0xffffffff
	str.w r10, [r9]
2:
	/* Restore the accessor result/volatile state and the entry callee-saves. */
	ldr.w r12, [sp, #20]
	msr APSR_nzcvq, r12
	ldr.w r0, [sp, #0]
	ldr.w r1, [sp, #4]
	ldr.w r2, [sp, #8]
	ldr.w r3, [sp, #12]
	ldr.w r12, [sp, #16]
	add.w sp, sp, #24
	ldr.w r4, [sp, #24]
	ldr.w r5, [sp, #28]
	ldr.w r6, [sp, #32]
	ldr.w r7, [sp, #36]
	ldr.w r8, [sp, #40]
	ldr.w r9, [sp, #44]
	ldr.w r10, [sp, #48]
	ldr.w r11, [sp, #52]
	ldr.w lr, [sp, #60]
	add.w sp, sp, #64
	bx lr
	.balign 4
	.ltorg
hook_trampoline_end:
	.size hook_trampoline_start, hook_trampoline_end-hook_trampoline_start
