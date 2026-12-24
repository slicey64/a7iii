.syntax unified
.thumb
.section .text.wall_b1_mask_trace_trampoline,"ax",%progbits
.balign 4
.global wall_b1_mask_tramp_start
.global wall_b1_mask_tramp_tail_cc
.global wall_b1_mask_tramp_tail_1d8
.global wall_b1_mask_tramp_end

/* Atomic increment [r5], retaining the old value in r6. */
.macro ATOMIC_INC
.Latomic_retry\@:
    ldrex   r6, [r5]
    adds    r7, r6, #1
    strex   r3, r7, [r5]
    cmp     r3, #0
    bne     .Latomic_retry\@
.endm

/* Copy one 8-word tuple from the 32-byte temporary frame to r0. */
.macro COPY_TUPLE
    mov     r1, sp
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
.endm

/*
 * The hook replaces cbz r0 / cbnz r6. Save every incoming GPR, collect
 * telemetry only for selectors 0x14/0x15, then replay the two decisions.
 */
wall_b1_mask_tramp_start:
    push.w  {r0-r12, lr}
    mov     r11, sp
    sub     sp, #32
    ldr     r9, =0x64695f00

    /* total_calls is incremented for every invocation; preserve old count. */
    add     r5, r9, #4
    ATOMIC_INC
    str     r6, [sp, #0]

    /* Unsigned (r4 - 0x14) > 1 excludes every selector except 14 and 15. */
    ldr     r4, [r11, #16]
    subs    r2, r4, #0x14
    cmp     r2, #1
    bhi     .Lrestore

    /* Skip iff r0 != 0 && r6 == 0; all other cases enter. */
    ldr     r0, [r11, #0]
    cmp     r0, #0
    beq     .Lenter
    ldr     r6, [r11, #24]
    cmp     r6, #0
    bne     .Lenter

.Lskip:
    movs    r0, #0
    b       .Lcounter_setup
.Lenter:
    movs    r0, #1
.Lcounter_setup:
    add     r5, r9, #8
    add.w   r5, r5, r2, lsl #3
    cbz     r0, .Lcounter
    adds    r5, #4
.Lcounter:
    ATOMIC_INC
    cbz     r0, .Lskip_no_latch

    /* First four enter calls claim slots once; skips never touch this latch. */
    add     r5, r9, #24
.Llatch_retry:
    ldrex   r6, [r5]
    cmp     r6, #4
    bhs     .Llatch_full
    adds    r7, r6, #1
    strex   r3, r7, [r5]
    cmp     r3, #0
    bne     .Llatch_retry
    mov     r10, r6
    b       .Lprepare_tuple
.Llatch_full:
    clrex
.Lskip_no_latch:
    movs    r10, #4

.Lprepare_tuple:
    /* Word 1: 0 | selector[7:0] | r0[7:0] | r6[7:0]. */
    ldr     r0, [r11, #16]
    uxtb    r0, r0
    lsls    r0, r0, #16
    ldr     r1, [r11, #0]
    uxtb    r1, r1
    lsls    r1, r1, #8
    orrs    r0, r1
    ldr     r1, [r11, #24]
    uxtb    r1, r1
    orrs    r0, r1
    str     r0, [sp, #4]

    /* Words 2-3: runtime mask words. */
    ldr     r0, =0x640dc0f0
    ldr     r1, [r0]
    str     r1, [sp, #8]
    ldr     r1, [r0, #4]
    str     r1, [sp, #12]

    /* Word 4: FUN_6393018c saved LR: sp_entry + 0x454. */
    ldr     r0, [r11, #0x48c]  /* 56-byte save + 0x454 */
    str     r0, [sp, #16]

    /* Word 5: state at 0x64653a78. */
    ldr     r0, =0x64653a78
    ldr     r0, [r0]
    str     r0, [sp, #20]

    /* Word 6: sel1 at 0x641f0830. */
    ldr     r0, =0x641f0830
    ldr     r0, [r0]
    str     r0, [sp, #24]

    /* Word 7: (p0 low16 << 16) | p1 low16. */
    ldr     r0, =0x641ef4f4
    ldr     r1, [r0]
    uxth    r1, r1
    lsls    r1, r1, #16
    ldr     r2, [r0, #12]
    uxth    r2, r2
    orrs    r1, r2
    str     r1, [sp, #28]

    /* Saturated latch count means no more first-enter writes. */
    cmp     r10, #4
    bhs     .Lring
    add.w   r0, r9, #0x20
    add.w   r0, r0, r10, lsl #5
    COPY_TUPLE

.Lring:
    /* Ring old sequence chooses slot; sequence then advances atomically. */
    add     r5, r9, #28
.Lring_retry:
    ldrex   r6, [r5]
    adds    r7, r6, #1
    strex   r3, r7, [r5]
    cmp     r3, #0
    bne     .Lring_retry
    and     r6, r6, #3
    lsls    r6, r6, #5
    add.w   r0, r9, #0xa0
    add     r0, r0, r6
    COPY_TUPLE

.Lrestore:
    add     sp, #32
    pop.w   {r0-r12, lr}

    /* Recreate the stock control flow using PC-relative tail branches. */
    cbz     r0, .Ltake_1d8
    cbnz    r6, .Ltake_1d8
    .balign 4
wall_b1_mask_tramp_tail_cc:
    .word   0   /* builder encodes B.W 0x639301cc */
.Ltake_1d8:
wall_b1_mask_tramp_tail_1d8:
    .word   0   /* builder encodes B.W 0x639301d8 */
    .ltorg
wall_b1_mask_tramp_end:
.size wall_b1_mask_tramp_start, wall_b1_mask_tramp_end-wall_b1_mask_tramp_start
