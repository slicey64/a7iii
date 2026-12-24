.syntax unified
.thumb
.text
.balign 4
.global wall_b1_spica_param_dump_tramp_start
.global wall_b1_spica_param_dump_tramp_end
.global wall_b1_spica_param_dump_resume_patch
.type wall_b1_spica_param_dump_tramp_start, %function
.thumb_func
wall_b1_spica_param_dump_tramp_start:
    /* The stock MOVS overwrites r0, so save APSR in its stack slot. */
    mrs     r0, APSR
    push.w  {r0-r12, lr}

    /* Scratch header lives at 0x64695f00; count every entry atomically. */
    movw    r12, #0x5f00
    movt    r12, #0x6469
.Ltotal_retry:
    ldrex   r0, [r12, #4]
    adds    r0, #1
    strex   r1, r0, [r12, #4]
    cmp     r1, #0
    bne     .Ltotal_retry
    movw    r1, #0
    movt    r1, #0x6480

    /* Validate r5 as RAM before reading its RAM-resident MMIO pointer field. */
    tst     r5, #3
    bne     .Ldone
    lsrs    r0, r5, #24
    cmp     r0, #0x60
    blo     .Ldone
    add.w   r0, r5, #0x34
    cmp     r0, r1
    bhi     .Ldone
    ldr     r8, [r5, #0x30]      /* Read pointer value only; never dereference MMIO. */

    ubfx    r2, r8, #20, #1
    bic     r0, r8, #0x00100000
    movw    r3, #0x7000
    movt    r3, #0xf381
    cmp     r0, r3
    bne     .Ldone
    mov     r5, r8
    add.w   r0, r12, #8
    add.w   r0, r0, r2, lsl #2
    ldr     r3, [r0]
    adds    r3, #1
    str     r3, [r0]

.Lcheck_r4:
    /* r4 must cover every read through r4+0x18f. */
    tst     r4, #3
    bne     .Ldone
    lsrs    r0, r4, #24
    cmp     r0, #0x60
    blo     .Ldone
    add.w   r0, r4, #0x190
    cmp     r0, r1
    bhi     .Ldone

    ldr     r6, [r4, #0x58]      /* width: u32 */
    ldr     r7, [r4, #0x5c]      /* height: u32 */
    movw    r0, #0x800
    cmp     r7, r0
    beq     .Lcount_h800
    adds    r0, #0x70
    cmp     r7, r0
    bne     .Lheight_other
    movs    r3, #0
    ldr     r0, [r12, #16]
    adds    r0, #1
    str     r0, [r12, #16]
    b       .Ltry_latch
.Lcount_h800:
    movs    r3, #1
    ldr     r0, [r12, #20]
    adds    r0, #1
    str     r0, [r12, #20]
    b       .Ltry_latch
.Lheight_other:
    movs    r3, #2

.Ltry_latch:
    /* Only channel 0 at width 0x7c0 can claim either write-once slot. */
    cbnz    r2, .Ldone
    movw    r0, #0x07c0
    cmp     r6, r0
    bne     .Ldone
    cmp     r3, #0
    beq     .Lselect_stock
    cmp     r3, #1
    bne     .Ldone
    add.w   r10, r12, #0x1c     /* latched_2048 */
    add.w   r9, r12, #0xc0      /* slot B */
    b       .Lclaim
.Lselect_stock:
    add.w   r10, r12, #0x18     /* latched_stock */
    add.w   r9, r12, #0x20      /* slot A */
.Lclaim:
.Lclaim_retry:
    ldrex   r0, [r10]
    cbnz    r0, .Ldone
    movs    r1, #1
    strex   r2, r1, [r10]
    cmp     r2, #0
    bne     .Lclaim_retry

    stmia.w r9!, {r5-r7}
    add.w   r11, r4, #0xfc
    movs    r0, #37
.Lcopy_words:
    ldr     r1, [r11], #4
    str     r1, [r9], #4
    subs    r0, #1
    bne     .Lcopy_words

.Ldone:
    /* Restore registers and incoming C/V, then replay the exact stock epilogue. */
    pop.w   {r0-r12, lr}
    msr     APSR_nzcvq, r0
    movs    r0, #0
    add     sp, #0x10
wall_b1_spica_param_dump_resume_patch:
    .word   0
.balign 4
wall_b1_spica_param_dump_tramp_end:
.size wall_b1_spica_param_dump_tramp_start, wall_b1_spica_param_dump_tramp_end-wall_b1_spica_param_dump_tramp_start
