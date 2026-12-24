.syntax unified
.thumb
.text
.balign 4
.global wall_b1_spica_isr_tramp_start
.global wall_b1_spica_isr_tramp_end
.type wall_b1_spica_isr_tramp_start, %function
.thumb_func
wall_b1_spica_isr_tramp_start:
    /* Preserve entry state; the stock epilogue below restores the caller frame. */
    /* r0 is overwritten by the stock MOV, so use its saved slot for APSR. */
    mrs     r0, APSR
    push.w  {r0-r12, lr}
    sub     sp, #32
    mov     r11, sp

    /* Scratch header at 0x64695f00. Reserve this call's ordinal atomically. */
    movw    r9, #0x5f00
    movt    r9, #0x6469
.Ltotal_retry:
    ldrex   r0, [r9, #4]
    adds    r1, r0, #1
    strex   r2, r1, [r9, #4]
    cmp     r2, #0
    bne     .Ltotal_retry
    str     r0, [r11]

    /* Tuple is zero-filled before the guarded struct reads. */
    movs    r0, #0
    str     r0, [r11, #4]
    str     r5, [r11, #8]
    str     r0, [r11, #12]
    str     r0, [r11, #16]
    str     r0, [r11, #20]
    str     r0, [r11, #24]
    str     r0, [r11, #28]

    /* r4 must be a non-null, aligned pointer wholly inside the DRAM window. */
    tst     r4, #3
    bne     .Linvalid_struct
    lsrs    r0, r4, #24
    cmp     r0, #0x60
    blo     .Linvalid_struct
    cmp     r0, #0x64
    bhi     .Linvalid_struct
    addw    r0, r4, #0x52
    movw    r1, #0
    movt    r1, #0x6480
    cmp     r0, r1
    bhi     .Linvalid_struct

    /* Read only fields from [r4]. The MMIO pointer value is never dereferenced. */
    ldr     r0, [r4, #0x2c]
    lsrs    r0, r0, #16
    lsls    r0, r0, #16
    ldrb    r1, [r4, #0x48]
    orrs    r0, r1
    str     r0, [r11, #4]

    ldrb    r0, [r4, #0x47]
    lsls    r0, r0, #24
    ldrb    r1, [r4, #0x46]
    lsls    r1, r1, #16
    orrs    r0, r1
    ldrh    r1, [r4, #0x24]
    orrs    r0, r1
    str     r0, [r11, #12]

    ldrh    r0, [r4, #0x4c]
    lsls    r0, r0, #16
    ldrh    r1, [r4, #0x50]
    orrs    r0, r1
    str     r0, [r11, #28]
    movs    r0, #1
    str     r0, [r11, #16]

    /* Count only the two documented channels and distinguish status -1. */
    ldrb    r0, [r4, #0x48]
    cmp     r0, #0
    beq     .Lchannel_zero
    cmp     r0, #1
    beq     .Lchannel_one
    b       .Llatch
.Lchannel_zero:
    cmn     r5, #1
    beq     .Lchannel_zero_error
    movs    r8, #8
    b       .Lcounter
.Lchannel_zero_error:
    movs    r8, #12
    b       .Lcounter
.Lchannel_one:
    cmn     r5, #1
    beq     .Lchannel_one_error
    movs    r8, #16
    b       .Lcounter
.Lchannel_one_error:
    movs    r8, #20
.Lcounter:
    add     r10, r9, r8
.Lcounter_retry:
    ldrex   r0, [r10]
    adds    r0, #1
    strex   r1, r0, [r10]
    cmp     r1, #0
    bne     .Lcounter_retry

.Llatch:
    /* First four calls are write-once, regardless of channel/status. */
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
    stmia.w r12!, {r0-r7}

.Lring_retry:
    /* Rolling ring holds the last four calls; ring_seq is the total advances. */
    ldrex   r8, [r9, #28]
    adds    r0, r8, #1
    strex   r1, r0, [r9, #28]
    cmp     r1, #0
    bne     .Lring_retry
    and     r8, r8, #3
    add.w   r12, r9, #0xa0
    add.w   r12, r12, r8, lsl #5
    ldmia.w r11, {r0-r7}
    stmia.w r12!, {r0-r7}
    b       .Lreturn_stock_epilogue

.Linvalid_struct:
    /* The pre-zeroed tuple records r5 but no untrusted struct value. */
    b       .Llatch

.Lreturn_stock_epilogue:
    /* The original MOV/POP epilogue leaves APSR unchanged. */
    add     sp, #32
    pop.w   {r0-r12, lr}
    msr     APSR_nzcvq, r0
    nop     /* Align the replayed stock MOV to a word boundary. */
    mov     r0, r5
    pop     {r3, r4, r5, pc}
.global wall_b1_spica_isr_tramp_end
wall_b1_spica_isr_tramp_end:
.size wall_b1_spica_isr_tramp_start, wall_b1_spica_isr_tramp_end-wall_b1_spica_isr_tramp_start
