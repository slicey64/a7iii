.syntax unified
.thumb
.text
.balign 4
.global wall_b1_port6_status_tramp_start
.global wall_b1_port6_status_tramp_tail_continue
.global wall_b1_port6_status_tramp_tail_preflight0
.global wall_b1_port6_status_tramp_literals
.global wall_b1_port6_status_tramp_end
.type wall_b1_port6_status_tramp_start, %function
.thumb_func
wall_b1_port6_status_tramp_start:
    /* Preserve the complete interrupted context, including stock CMP flags. */
    push.w  {r0-r12, lr}
    mrs     r12, APSR
    sub     sp, #8
    str     r12, [sp]
    movw    r9, #0x5f00
    movt    r9, #0x6469

.Linflight_inc:
    ldrex   r0, [r9, #4]
    adds    r0, #1
    strex   r1, r0, [r9, #4]
    cmp     r1, #0
    bne     .Linflight_inc
.Ltotal_inc:
    ldrex   r0, [r9, #8]
    adds    r0, #1
    strex   r1, r0, [r9, #8]
    cmp     r1, #0
    bne     .Ltotal_inc

    /* Saved frame is sp+8: r0=preflight, r4=port, r5=slot. */
    add.w   r8, sp, #8
    ldr     r10, [r8, #0]
    ldr     r11, [r8, #16]
    ldr     r6, [r8, #20]
    movw    r0, #0x1d88
    movt    r0, #0x6416
    cmp     r11, r0
    bne     .Lcount_done

.Lp6_entries_inc:
    ldrex   r0, [r9, #12]
    adds    r0, #1
    strex   r1, r0, [r9, #12]
    cmp     r1, #0
    bne     .Lp6_entries_inc

    cmp     r10, #0
    beq     .Lpreflight0
    cmp     r6, #0
    beq     .Lnull_slot

    /* Guard all port reads, including the four-byte tail at +0x124. */
    tst     r11, #3
    bne     .Lpass
    movw    r0, #0
    movt    r0, #0x6000
    cmp     r11, r0
    blo     .Lpass
    movw    r0, #0xfed8
    movt    r0, #0x67ff
    cmp     r11, r0
    bhi     .Lpass
    ldr     r0, [r11, #0x20]
    cmp     r0, #1
    bne     .Lpass

    /* Guard slot reads through +0x174 before testing [slot+0x13c]. */
    tst     r6, #3
    bne     .Lpass
    movw    r0, #0
    movt    r0, #0x6000
    cmp     r6, r0
    blo     .Lpass
    movw    r0, #0xfe88
    movt    r0, #0x67ff
    cmp     r6, r0
    bhi     .Lpass
    ldr     r0, [r6, #0x13c]
    cmp     r0, #0
    beq     .Lzero_13c

.Lpass:
.Lp6_pass_inc:
    ldrex   r0, [r9, #28]
    adds    r0, #1
    strex   r1, r0, [r9, #28]
    cmp     r1, #0
    bne     .Lp6_pass_inc
    b       .Lcount_done

.Lpreflight0:
.Lp6_preflight0_inc:
    ldrex   r0, [r9, #16]
    adds    r0, #1
    strex   r1, r0, [r9, #16]
    cmp     r1, #0
    bne     .Lp6_preflight0_inc
    movs    r7, #1
    b       .Llatch_claim

.Lnull_slot:
.Lp6_null_slot_inc:
    ldrex   r0, [r9, #20]
    adds    r0, #1
    strex   r1, r0, [r9, #20]
    cmp     r1, #0
    bne     .Lp6_null_slot_inc
    movs    r7, #2
    b       .Llatch_claim

.Lzero_13c:
.Lp6_zero_13c_inc:
    ldrex   r0, [r9, #24]
    adds    r0, #1
    strex   r1, r0, [r9, #24]
    cmp     r1, #0
    bne     .Lp6_zero_13c_inc
    movs    r7, #3

.Llatch_claim:
    ldrex   r0, [r9, #32]
    cmp     r0, #0
    bne     .Llatch_busy
    movs    r1, #1
    strex   r2, r1, [r9, #32]
    cmp     r2, #0
    bne     .Llatch_claim
    b       .Llatch_snapshot
.Llatch_busy:
    clrex
    b       .Lcount_done

.Llatch_snapshot:
    /* Default every payload word to 0xffffffff before guarded reads. */
    add.w   r8, r9, #0x24
    mvn     r0, #0
    movs    r1, #12
.Lsentinel_fill:
    str     r0, [r8], #4
    subs    r1, #1
    bne     .Lsentinel_fill

    add.w   r8, r9, #0x24
    str     r7, [r8, #0]             /* reason */
    str     r10, [r8, #4]            /* preflight_ret */
    str     r11, [r8, #8]            /* port_ptr */
    str     r6, [r8, #12]            /* slot_ptr */

    /* Port fields: alignment and complete-offset address bounds first. */
    tst     r11, #3
    bne     .Lslot_snapshot
    movw    r0, #0
    movt    r0, #0x6000
    cmp     r11, r0
    blo     .Lslot_snapshot
    movw    r0, #0xfed8
    movt    r0, #0x67ff
    cmp     r11, r0
    bhi     .Lslot_snapshot
    ldr     r0, [r11, #0x20]
    str     r0, [r8, #16]
    ldr     r0, [r11, #0x11c]
    str     r0, [r8, #28]
    ldr     r0, [r11, #0x8c]
    str     r0, [r8, #32]
    ldr     r0, [r11, #0x120]
    str     r0, [r8, #36]
    ldr     r0, [r11, #0x124]
    str     r0, [r8, #40]
    ldr     r0, [r11, #0x78]
    uxth    r0, r0
    lsls    r0, r0, #16
    ldr     r1, [r11, #0x80]
    uxth    r1, r1
    orrs    r0, r1
    str     r0, [r8, #44]

.Lslot_snapshot:
    /* Slot fields: aligned base and room through raw slot +0x174. */
    tst     r6, #3
    bne     .Llatch_publish
    movw    r0, #0
    movt    r0, #0x6000
    cmp     r6, r0
    blo     .Llatch_publish
    movw    r0, #0xfe88
    movt    r0, #0x67ff
    cmp     r6, r0
    bhi     .Llatch_publish
    ldr     r0, [r6, #0x13c]
    str     r0, [r8, #20]
    ldr     r0, [r6, #0x174]
    str     r0, [r8, #24]

.Llatch_publish:
    dmb     sy
    movs    r0, #2
    str     r0, [r9, #32]

.Lcount_done:
    dmb     sy
.Linflight_dec:
    ldrex   r0, [r9, #4]
    cmp     r0, #0
    beq     .Lrestore
    subs    r0, #1
    strex   r1, r0, [r9, #4]
    cmp     r1, #0
    bne     .Linflight_dec

.Lrestore:
    ldr     r12, [sp]
    msr     APSR_nzcvqg, r12
    add     sp, #8
    pop.w   {r0-r12, lr}

    /* Replay the original CMP r0,#0 and its exact BEQ.W decision. */
    cmp     r0, #0
    beq     .Ltail_preflight0
.balign 4
wall_b1_port6_status_tramp_tail_continue:
    .word   0                       /* patched to B.W 0x63a374dc */
.Ltail_preflight0:
.balign 4
wall_b1_port6_status_tramp_tail_preflight0:
    .word   0                       /* patched to B.W 0x63a37796 */
.balign 4
wall_b1_port6_status_tramp_literals:
    .ltorg
wall_b1_port6_status_tramp_end:
.size wall_b1_port6_status_tramp_start, wall_b1_port6_status_tramp_end-wall_b1_port6_status_tramp_start
