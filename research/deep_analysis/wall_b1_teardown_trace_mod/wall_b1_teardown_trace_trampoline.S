.syntax unified
.thumb
.section .text.wall_b1_teardown_trace_trampoline,"ax",%progbits
.balign 4
.global wall_b1_teardown_tramp_start
.global wall_b1_teardown_tramp_tail
.global wall_b1_teardown_tramp_end

/* Atomic increment [r5], preserving the old value in r6. */
.macro ATOMIC_INC
.Latomic_retry\@:
    ldrex   r6, [r5]
    adds    r7, r6, #1
    strex   r3, r7, [r5]
    cmp     r3, #0
    bne     .Latomic_retry\@
.endm

/* Copy one 8-word tuple from the temporary frame to r0. */
.macro COPY_TUPLE
    mov     r1, sp
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
.endm

/*
 * Hook at FUN_6393018c. Preserve every incoming GPR and LR, record telemetry,
 * replay the displaced push.w, then branch to the original continuation.
 * The 56-byte save area and 32-byte tuple frame stay below sp_entry.
 */
wall_b1_teardown_tramp_start:
    push.w  {r0-r12, lr}
    mov     r11, sp
    sub     sp, #32
    ldr     r4, =0x64695f00

    /* Every call receives one shared ordinal; retain its pre-increment value. */
    add     r5, r4, #4
    ATOMIC_INC
    str     r6, [sp, #0]

    subs    r2, r0, #0x14
    cmp     r2, #1
    bhi     .Lcounter_other
    adds    r5, #4
    lsls    r2, r2, #2
    add     r5, r2
    b       .Lcount
.Lcounter_other:
    /* Keep larger non-14/15 selectors out of the tuple branch below. */
    movs    r2, #8
    adds    r5, #12
.Lcount:
    ATOMIC_INC
    cmp     r2, #4
    bls     .Lprepare_tuple

    /* Fast path: other selector. No tuple storage is touched. */
    /* Atomically replace last_other_sel while preserving the latch count. */
    adds    r5, #4
.Lother_header_retry:
    ldrex   r6, [r5]
    uxth    r7, r6
    ldr     r8, [r11, #0]
    bfi     r6, r8, #16, #16
    strex   r7, r6, [r5]
    cmp     r7, #0
    bne     .Lother_header_retry

    /* Publish the matching entry LR with an exclusive store. */
    adds    r5, #4
    ldr     r8, [r11, #52]
.Lother_lr_retry:
    ldrex   r6, [r5]
    strex   r7, r8, [r5]
    cmp     r7, #0
    bne     .Lother_lr_retry
    b       .Lrestore

.Lprepare_tuple:
    /* Tuple words 0..3: ordinal, selector, entry LR, packed r1/r2. */
    ldr     r0, [r11, #0]
    str     r0, [sp, #4]
    ldr     r0, [r11, #52]
    str     r0, [sp, #8]
    ldr     r0, [r11, #4]
    uxth    r0, r0
    lsls    r0, r0, #16
    ldr     r1, [r11, #8]
    uxth    r1, r1
    orrs    r0, r1
    str     r0, [sp, #12]

    /* Claim a first-call latch from word 5's low half, preserving its high half. */
    add     r5, r4, #20
.Llatch_retry:
    ldrex   r6, [r5]
    uxth    r7, r6
    cmp     r7, #4
    bhs     .Llatch_full
    adds    r8, r6, #1
    strex   r0, r8, [r5]
    cmp     r0, #0
    bne     .Llatch_retry
    mov     r10, r7
    b       .Lcaller_context
.Llatch_full:
    clrex
    movs    r10, #4

.Lcaller_context:
    /* Tuple word 4: entry r6 in the high half, last_other_sel in the low. */
    ldr     r0, [r11, #24]
    uxth    r0, r0
    lsls    r0, r0, #16
    ubfx    r1, r6, #16, #16
    orrs    r0, r1
    str     r0, [sp, #16]

    /* Tuple words 5..7: requested live state and pointer values. */
    ldr     r0, =0x64653a78
    ldr     r0, [r0]
    str     r0, [sp, #20]
    ldr     r0, =0x641f0830
    ldr     r0, [r0]
    str     r0, [sp, #24]
    ldr     r0, =0x641ef4f4
    ldr     r1, [r0]
    uxth    r1, r1
    lsls    r1, r1, #16
    ldr     r0, [r0, #12]
    uxth    r0, r0
    orrs    r1, r0
    str     r1, [sp, #28]

    /* A claimed latch is written once. */
    cmp     r10, #4
    bhs     .Lring
    add.w   r0, r4, #0x20
    add.w   r0, r0, r10, lsl #5
    COPY_TUPLE

.Lring:
    /* Old ring sequence selects ring[old_seq & 3]; then advance it atomically. */
    add     r5, r4, #28
.Lring_retry:
    ldrex   r6, [r5]
    adds    r7, r6, #1
    strex   r8, r7, [r5]
    cmp     r8, #0
    bne     .Lring_retry
    and     r6, r6, #3
    lsls    r6, r6, #5
    add.w   r0, r4, #0xa0
    add     r0, r0, r6
    COPY_TUPLE

.Lrestore:
    add     sp, #32
    pop.w   {r0-r12, lr}
    push.w  {r4, r5, r6, r7, r8, lr}
wall_b1_teardown_tramp_tail:
    /* The builder replaces this word with B.W 0x63930190. */
    .word   0
    .ltorg
wall_b1_teardown_tramp_end:
.size wall_b1_teardown_tramp_start, wall_b1_teardown_tramp_end-wall_b1_teardown_tramp_start
