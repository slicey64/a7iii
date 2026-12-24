.syntax unified
.thumb
.text
.balign 4
.global wall_b1_spica_expand_dump_tramp_start
.global wall_b1_spica_expand_dump_tramp_end
.global wall_b1_spica_expand_dump_resume_patch
.type wall_b1_spica_expand_dump_tramp_start, %function
.thumb_func
wall_b1_spica_expand_dump_tramp_start:
    /* Save every incoming register before using r0 for APSR. */
    push.w  {r0-r12, lr}
    mrs     r0, APSR
    push    {r0}

    movw    r12, #0x5f00
    movt    r12, #0x6469
.Ltotal_retry:
    ldrex   r0, [r12, #4]
    adds    r0, #1
    strex   r1, r0, [r12, #4]
    cmp     r1, #0
    bne     .Ltotal_retry
    movw    r11, #0
    movt    r11, #0x6480
    ldr     r0, [sp, #4]
    ldr     r1, [sp, #8]

    /* r0 is context+0x3c; validate RAM before reading its channel pointer. */
    tst     r0, #3
    bne     .Ldone
    lsrs    r2, r0, #29
    cmp     r2, #3
    bne     .Ldone
    subs.w  r2, r11, r0
    bcc     .Ldone
    cmp     r2, #0x30
    blo     .Ldone
    ldr     r9, [r0, #0x2c]

    /* The RAM-resident pointer value identifies f381/f391; never dereference it. */
    ubfx    r7, r9, #20, #1
    bic     r2, r9, #0x00100000
    movs    r3, #0
    movt    r3, #0xf381
    cmp     r2, r3
    bne     .Ldone

    /* r1 is the parameter block copied into the write-once slot. */
    tst     r1, #3
    bne     .Ldone
    lsrs    r2, r1, #29
    cmp     r2, #3
    bne     .Ldone
    subs.w  r2, r11, r1
    bcc     .Ldone
    cmp     r2, #0x80
    blo     .Ldone

    /* Count channel and the RAM mode selector 0x6433a384. */
    add.w   r2, r12, #8
    add.w   r2, r2, r7, lsl #2
    ldr     r3, [r2]
    adds    r3, #1
    str     r3, [r2]
    movw    r2, #0xa384
    movt    r2, #0x6433
    ldr     r8, [r2]
    cmp.w   r8, #0x870
    beq     .Lstock
    cmp     r8, #0x0800
    bne     .Ldone
    ldr     r3, [r12, #20]
    adds    r3, #1
    str     r3, [r12, #20]
    cbnz    r7, .Ldone
    add.w   r6, r12, #0x1c
    add.w   r7, r12, #0xc0
    b       .Lclaim
.Lstock:
    ldr     r3, [r12, #16]
    adds    r3, #1
    str     r3, [r12, #16]
    cbnz    r7, .Ldone
    add.w   r6, r12, #0x18
    add.w   r7, r12, #0x20
.Lclaim:
.Lclaim_retry:
    ldrex   r0, [r6]
    cbnz    r0, .Ldone
    movs    r2, #1
    strex   r3, r2, [r6]
    cmp     r3, #0
    bne     .Lclaim_retry

    /* Slot words 0..7 preserve entry registers and resolved selector values. */
    add     r6, sp, #4
    ldmia   r6, {r0-r3}
    stmia   r7!, {r0-r3}
    mov     r4, r9
    mov     r5, r8
    stmia   r7!, {r4-r5}
    ldr     r4, [sp, #20]
    ldr     r5, [sp, #24]
    stmia   r7!, {r4-r5}
    ldr     r1, [sp, #8]
    movs    r0, #8
.Lcopy_quad:
    ldmia   r1!, {r2-r5}
    stmia   r7!, {r2-r5}
    subs    r0, #1
    bne     .Lcopy_quad

.Ldone:
    /* Restore incoming APSR and all registers, replay the stock push, then resume. */
    pop     {r0}
    msr     APSR_nzcvq, r0
    pop.w   {r0-r12, lr}
    push.w  {r3-r8, r9-r11, lr}
wall_b1_spica_expand_dump_resume_patch:
    .word   0
.balign 4
wall_b1_spica_expand_dump_tramp_end:
.size wall_b1_spica_expand_dump_tramp_start, wall_b1_spica_expand_dump_tramp_end-wall_b1_spica_expand_dump_tramp_start
