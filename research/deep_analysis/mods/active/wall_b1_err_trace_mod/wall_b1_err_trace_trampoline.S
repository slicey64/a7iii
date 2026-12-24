.syntax unified
.thumb
.text
.balign 4
.global wall_b1_err_tramp_start
.global wall_b1_err_tramp_tail_return
.global wall_b1_err_tramp_end
.type wall_b1_err_tramp_start, %function
.thumb_func
wall_b1_err_tramp_start:
    /* Save every incoming register, then reserve the 8-word tuple. */
    push.w  {r0-r12, lr}
    sub     sp, #32
    mov     r11, sp
    ldr     r9, =0x64695f00

    /* call_idx is the old total_calls value. */
.Ltotal_retry:
    ldrex   r0, [r9, #4]
    adds    r1, r0, #1
    strex   r2, r1, [r9, #4]
    cmp     r2, #0
    bne     .Ltotal_retry
    str     r0, [sp, #0]

    /* Preserve the original LR verbatim and classify its even address. */
    ldr     r1, [r11, #84]
    str     r1, [sp, #4]
    bic     r2, r1, #1
    movs    r0, #0
    str     r0, [sp, #16]
    str     r0, [sp, #20]
    movs    r8, #20
    ldr     r3, =0x6393964c
    cmp     r2, r3
    beq     .Lrcv
    ldr     r3, =0x63958ae0
    cmp     r2, r3
    beq     .Lexpand
    ldr     r3, =0x63958ca2
    cmp     r2, r3
    beq     .Lexecute
    b       .Lcount

.Lrcv:
    movs    r8, #8
    ldr     r0, [r11, #0x70]
    str     r0, [sp, #16]
    b       .Lcount

.Lexpand:
    movs    r8, #12
    b       .Lspica_dims
.Lexecute:
    movs    r8, #16
.Lspica_dims:
    ldr     r6, [r11, #56]
    ldrh.w  r0, [r6, #0x14e]
    lsls    r0, r0, #16
    ldrh.w  r1, [r6, #0x150]
    orrs    r0, r1
    str     r0, [sp, #16]
    cmp     r8, #12
    bne     .Lexecute_ctx
    ldr     r0, [r11, #0x21c]
    str     r0, [sp, #20]
    b       .Lcount

.Lexecute_ctx:
    ldr     r0, [r11, #0x8c]
    uxth    r0, r0
    lsls    r0, r0, #16
    ldr     r1, [r11, #0x90]
    uxth    r1, r1
    orrs    r0, r1
    str     r0, [sp, #20]

.Lcount:
    add     r3, r9, r8
.Lcounter_retry:
    ldrex   r0, [r3]
    adds    r0, #1
    strex   r1, r0, [r3]
    cmp     r1, #0
    bne     .Lcounter_retry

    /* Tuple words 2 and 3 are the saved entry r4 and r5 values. */
    ldr     r0, [r11, #48]
    str     r0, [sp, #8]
    ldr     r0, [r11, #52]
    str     r0, [sp, #12]

    /* Globals captured alongside the caller-specific words. */
    ldr     r0, =0x64653a78
    ldr     r0, [r0]
    str     r0, [sp, #24]
    ldr     r0, =0x641ef4f4
    ldr     r1, [r0]
    uxth    r1, r1
    lsls    r1, r1, #16
    ldr     r2, [r0, #12]
    uxth    r2, r2
    orrs    r1, r2
    str     r1, [sp, #28]

    /* Claim one first-4 latch slot, if available, and copy the tuple. */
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

    /* Advance the rolling sequence and overwrite slot 4 + (idx & 3). */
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

    /* r2 and r3 are dead at the stock tail; recreate the PC-relative result. */
    add     sp, #32
    pop.w   {r0-r12, lr}
.balign 4
    ldr     r3, =0x00d5070c
    movs    r2, #1
.global wall_b1_err_tramp_tail_return
wall_b1_err_tramp_tail_return:
    .word   0                       /* patched to B.W 0x639383a8 */
.balign 4
.global wall_b1_err_tramp_literals
wall_b1_err_tramp_literals:
    .ltorg
.global wall_b1_err_tramp_end
wall_b1_err_tramp_end:
.size wall_b1_err_tramp_start, wall_b1_err_tramp_end-wall_b1_err_tramp_start
