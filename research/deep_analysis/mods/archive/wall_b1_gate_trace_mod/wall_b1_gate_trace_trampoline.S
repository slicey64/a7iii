/* First .text hook trampoline: count and snapshot only, then replay the tail. */
.syntax unified
.cpu cortex-a5
.thumb

.section .rodata.wall_b1_gate_trampoline,"a",%progbits
.balign 4
.global wall_b1_gate_tramp_start
.hidden wall_b1_gate_tramp_start
wall_b1_gate_tramp_start:
    /* Preserve all caller-scratch registers; r4-r11 and the incoming SP stay untouched. */
    push.w  {r0-r3, r12, lr}
    sub     sp, #32
    str     r5, [sp, #4]
    str     r6, [sp, #8]
    str     r7, [sp, #12]
    str     r8, [sp, #16]
    ldr     r0, .Lstate_va
    ldr     r0, [r0]
    str     r0, [sp, #20]
    ldr     r0, .Lp0_va
    ldr     r0, [r0]
    str     r0, [sp, #24]
    ldr     r0, .Lp1_va
    ldr     r0, [r0]
    str     r0, [sp, #28]

    /* Atomically claim the monotonically increasing call index. */
    ldr     r0, .Lwindow_va
.Lclaim_call:
    ldrex   r1, [r0, #4]
    adds    r2, r1, #1
    strex   r3, r2, [r0, #4]
    cmp     r3, #0
    bne     .Lclaim_call
    str     r1, [sp, #0]

    /* Atomically increment the matching return-code bucket. */
    cmp     r5, #0
    beq     .Lbucket_code0
    cmp     r5, #2
    beq     .Lbucket_code2
    cmp     r5, #4
    beq     .Lbucket_code4
    movs    r1, #20
    b       .Lbucket_claim
.Lbucket_code0:
    movs    r1, #8
    b       .Lbucket_claim
.Lbucket_code2:
    movs    r1, #12
    b       .Lbucket_claim
.Lbucket_code4:
    movs    r1, #16
.Lbucket_claim:
    ldr     r0, .Lwindow_va
    adds    r0, r1
.Lbucket_retry:
    ldrex   r1, [r0]
    adds    r1, #1
    strex   r2, r1, [r0]
    cmp     r2, #0
    bne     .Lbucket_retry

    /* First three nonzero results are write-once latch rows. */
    cmp     r5, #0
    beq     .Lstalled_test
    ldr     r0, .Lwindow_va
    adds    r0, #24
.Lnonzero_claim:
    ldrex   r1, [r0]
    cmp     r1, #3
    bhs     .Lnonzero_full
    adds    r2, r1, #1
    strex   r3, r2, [r0]
    cmp     r3, #0
    bne     .Lnonzero_claim
    lsls    r1, r1, #5
    ldr     r0, .Lwindow_va
    adds    r0, r1
    adds    r0, #32
    bl      .Lcopy_tuple
    b       .Lstalled_test
.Lnonzero_full:
    clrex

    /* First three stalled code-0 results: state low halfword is zero. */
.Lstalled_test:
    cmp     r5, #0
    bne     .Lring
    ldr     r0, [sp, #20]
    uxth    r0, r0
    cbnz    r0, .Lring
    ldr     r0, .Lwindow_va
    adds    r0, #28
.Lstalled_claim:
    ldrex   r1, [r0]
    cmp     r1, #3
    bhs     .Lstalled_full
    adds    r2, r1, #1
    strex   r3, r2, [r0]
    cmp     r3, #0
    bne     .Lstalled_claim
    lsls    r1, r1, #5
    ldr     r0, .Lwindow_va
    adds    r0, r1
    adds    r0, #32 + 3 * 32
    bl      .Lcopy_tuple
    b       .Lring
.Lstalled_full:
    clrex

    /* Last-four rolling ring; low two index bits select the tuple. */
.Lring:
    ldr     r0, .Lwindow_va
    ldr     r1, [sp, #0]
    ands    r1, r1, #3
    lsls    r1, r1, #5
    adds    r1, #0xe0
    adds    r0, r1
    bl      .Lcopy_tuple

    /* Restore the saved register set, replay stock, then branch to the next instruction. */
    add     sp, #32
    pop.w   {r0-r3, r12, lr}
.balign 4
    mov     r0, r5
    add     sp, #0x10

.global wall_b1_gate_tramp_tail
.hidden wall_b1_gate_tramp_tail
wall_b1_gate_tramp_tail:
    /* Lifecycle code replaces this placeholder with B.W to 0x63777828. */
    .hword  0xf000, 0x9000

.Lcopy_tuple:
    mov     r1, sp
    ldmia   r1!, {r2-r3}
    stmia   r0!, {r2-r3}
    ldmia   r1!, {r2-r3}
    stmia   r0!, {r2-r3}
    ldmia   r1!, {r2-r3}
    stmia   r0!, {r2-r3}
    ldmia   r1!, {r2-r3}
    stmia   r0!, {r2-r3}
    bx      lr

.balign 4
.Lwindow_va:
    .word   0x64695f00
.Lstate_va:
    .word   0x64653a78
.Lp0_va:
    .word   0x641ef4f4
.Lp1_va:
    .word   0x641ef500

.global wall_b1_gate_tramp_end
.hidden wall_b1_gate_tramp_end
wall_b1_gate_tramp_end:
