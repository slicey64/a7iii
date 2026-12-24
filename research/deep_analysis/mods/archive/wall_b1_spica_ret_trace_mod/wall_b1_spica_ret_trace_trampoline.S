.syntax unified
.thumb
.text
.balign 4
.global wall_b1_spica_ret_tramp_start
.global wall_b1_spica_ret_tramp_tail_return
.global wall_b1_spica_ret_tramp_end
.type wall_b1_spica_ret_tramp_start, %function
.thumb_func
wall_b1_spica_ret_tramp_start:
    /* Preserve the complete entry state and reserve one nonzero-call tuple. */
    push.w  {r0-r12, lr}
    sub     sp, #32
    mov     r11, sp
    ldr     r9, =0x64695f00
    mov     r8, r2

    /* All calls increment once; r7 preserves entry r2 across STREX. */
    mov     r7, r2
.Ltotal_retry:
    ldrex   r0, [r9, #4]
    adds    r1, r0, #1
    strex   r2, r1, [r9, #4]
    cmp     r2, #0
    bne     .Ltotal_retry

    /* A successful SpicaApi* return does no more work than total_calls. */
    cbnz    r7, .Lnonzero
    b       .Lreturn_tail
.Lnonzero:
    /* call_idx is the pre-increment total_calls value. */
    str     r0, [r11, #0]

    /* Classify the entry r1 tag and atomically update one error counter. */
    ldr     r1, [r11, #36]
    ldr     r3, =0x0207ff00
    cmp     r1, r3
    beq     .Lcount_set_tane
    ldr     r3, =0x0203ff00
    cmp     r1, r3
    beq     .Lcount_expand
    ldr     r3, =0x0204ff00
    cmp     r1, r3
    beq     .Lcount_exec
    movs    r8, #20
    b       .Lcount_error
.Lcount_set_tane:
    movs    r8, #8
    b       .Lcount_error
.Lcount_expand:
    movs    r8, #12
    b       .Lcount_error
.Lcount_exec:
    movs    r8, #16
.Lcount_error:
    add     r10, r9, r8
.Lcounter_retry:
    ldrex   r0, [r10]
    adds    r0, #1
    strex   r1, r0, [r10]
    cmp     r1, #0
    bne     .Lcounter_retry

    /* The tuple records raw entry registers; r3 is only copied, never used as an address. */
    ldr     r0, [r11, #84]
    str     r0, [r11, #4]
    ldr     r0, [r11, #36]
    str     r0, [r11, #8]
    ldr     r0, [r11, #40]
    str     r0, [r11, #12]
    ldr     r0, [r11, #44]
    str     r0, [r11, #16]

    /* Read only verified static Spica manager bytes, never the integer r3 handle. */
    ldr     r0, =0x64391090
    ldrb    r1, [r0, #0xa9]
    lsls    r1, r1, #16
    ldrb    r2, [r0, #0x94]
    lsls    r2, r2, #24
    orrs    r1, r2
    ldrb    r2, [r0, #0xa8]
    lsls    r2, r2, #8
    orrs    r1, r2
    ldr     r2, [r0, #8]
    and     r2, r2, #0xff
    orrs    r1, r2
    str     r1, [r11, #20]

    ldr     r0, =0x64653a78
    ldr     r0, [r0]
    str     r0, [r11, #24]
    ldr     r0, =0x641ef4f4
    ldrh    r1, [r0]
    lsls    r1, r1, #16
    ldrh    r2, [r0, #12]
    orrs    r1, r2
    str     r1, [r11, #28]

    /* Latch the first four nonzero-r2 tuples once. */
.Llatch_retry:
    ldrex   r8, [r9, #24]
    cmp     r8, #4
    bhs     .Lring_retry
    adds    r0, r8, #1
    strex   r1, r0, [r9, #24]
    cmp     r1, #0
    bne     .Llatch_retry
    add.w   r12, r9, #0x20
    add.w   r12, r12, r8, lsl #5
    ldmia.w r11, {r0-r7}
    stmia.w r12, {r0-r7}

    /* Keep the last four nonzero-r2 tuples in a rolling ring. */
.Lring_retry:
    ldrex   r8, [r9, #28]
    adds    r0, r8, #1
    strex   r1, r0, [r9, #28]
    cmp     r1, #0
    bne     .Lring_retry
    and     r8, r8, #3
    add.w   r12, r9, #0xa0
    add.w   r12, r12, r8, lsl #5
    ldmia.w r11, {r0-r7}
    stmia.w r12, {r0-r7}

.Lreturn_tail:
    add     sp, #32
    pop.w   {r0-r12, lr}
.balign 4
    /* Replay the displaced push/ldr, then enter the untouched stock tail. */
    push    {r0-r6, lr}
    ldr     r4, =0x00c45672
.global wall_b1_spica_ret_tramp_tail_return
wall_b1_spica_ret_tramp_tail_return:
    .word   0                       /* patched to B.W 0x63a45854 */
.balign 4
.global wall_b1_spica_ret_tramp_literals
wall_b1_spica_ret_tramp_literals:
    .ltorg
.global wall_b1_spica_ret_tramp_end
wall_b1_spica_ret_tramp_end:
.size wall_b1_spica_ret_tramp_start, wall_b1_spica_ret_tramp_end-wall_b1_spica_ret_tramp_start
