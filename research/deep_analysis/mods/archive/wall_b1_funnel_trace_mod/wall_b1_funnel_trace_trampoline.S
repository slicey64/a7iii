.syntax unified
.thumb
.section .text.wall_b1_funnel_trace_trampoline,"ax",%progbits
.balign 4
.global wall_b1_funnel_tramp_start
.global wall_b1_funnel_tramp_tail
.global wall_b1_funnel_tramp_end

/* Atomic increment [r5], preserving its old value in r6. */
.macro ATOMIC_INC
.Latomic_retry\@:
    ldrex   r6, [r5]
    adds    r7, r6, #1
    strex   r8, r7, [r5]
    cmp     r8, #0
    bne     .Latomic_retry\@
.endm

/*
 * Entry at FUN_63930bc4. Save every GPR and LR before using working
 * registers. The 56-byte save area and 32-byte tuple scratch stay below
 * sp_entry. Restore both before replaying the exact displaced push.w.
 */
wall_b1_funnel_tramp_start:
    push.w  {r0-r12, lr}
    mov     r11, sp
    sub     sp, #32
    ldr     r4, =0x64695f00

    /* All calls share one atomic ordinal and one counter-increment path. */
    add     r5, r4, #4
    ATOMIC_INC
    str     r6, [sp, #0]
    ldr     r0, [r11, #0]
    cmp     r0, #0x14
    beq     .Lcount_sel14
    cmp     r0, #0x15
    beq     .Lcount_sel15
    cmp     r0, #0x1a
    beq     .Lcount_sel1a
    movs    r5, #20
    b       .Lcount
.Lcount_sel14:
    movs    r5, #8
    b       .Lcount
.Lcount_sel15:
    movs    r5, #12
    b       .Lcount
.Lcount_sel1a:
    movs    r5, #16
.Lcount:
    add     r5, r4, r5
    ATOMIC_INC

    ldr     r0, [r11, #0]
    cmp     r0, #0x14
    beq     .Ltuple
    cmp     r0, #0x15
    bne     .Lrestore

.Ltuple:
    ldr     r0, [r11, #0]
    str     r0, [sp, #4]
    ldr     r1, [r11, #52]
    str     r1, [sp, #8]

    /* Only the two approved wrapper LRs carry caller/r8/r7 context. */
    ldr     r2, =0x638e61c3
    cmp     r1, r2
    beq     .Lwrapper_context
    ldr     r2, =0x638e626f
    cmp     r1, r2
    bne     .Lno_wrapper_context
.Lwrapper_context:
    ldr     r0, [r11, #0x84]  /* sp_entry + 0x4c */
    str     r0, [sp, #12]
    ldr     r0, [r11, #32]    /* entry r8 */
    uxth    r0, r0
    lsls    r0, r0, #16
    ldr     r1, [r11, #28]    /* entry r7 */
    uxth    r1, r1
    orrs    r0, r1
    str     r0, [sp, #16]
    b       .Lsample_globals
.Lno_wrapper_context:
    movs    r0, #0
    str     r0, [sp, #12]
    str     r0, [sp, #16]

.Lsample_globals:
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

    /* Latch counter at +24: claim 0..5, CLREX and skip once full. */
    add     r5, r4, #24
.Llatch_retry:
    ldrex   r6, [r5]
    cmp     r6, #4
    bhs     .Llatch_full
    adds    r7, r6, #1
    strex   r8, r7, [r5]
    cmp     r8, #0
    bne     .Llatch_retry
    add     r0, r4, #32
    add.w   r0, r0, r6, lsl #5
    mov     r1, sp
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
    b       .Lring
.Llatch_full:
    clrex

.Lring:
    /* Ring sequence at +28; old sequence chooses old_seq & 3 at +0xe0. */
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
    mov     r1, sp
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}
    ldmia   r1!, {r2, r3, r6, r7}
    stmia   r0!, {r2, r3, r6, r7}

.Lrestore:
    add     sp, #32
    pop.w   {r0-r12, lr}
    push.w  {r4, r5, r6, r7, r8, sb, sl, fp, lr}
wall_b1_funnel_tramp_tail:
    /* The builder replaces this word with B.W 0x63930bc8. */
    .word   0
    .ltorg
wall_b1_funnel_tramp_end:
.size wall_b1_funnel_tramp_start, wall_b1_funnel_tramp_end-wall_b1_funnel_tramp_start
