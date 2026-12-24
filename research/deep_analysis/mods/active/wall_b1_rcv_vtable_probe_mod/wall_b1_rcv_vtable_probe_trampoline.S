.syntax unified
.thumb
.text
.balign 4
.global wall_b1_rcv_vtable_probe_tramp_start
.global wall_b1_rcv_vtable_probe_tramp_tail_return
.global wall_b1_rcv_vtable_probe_tramp_literals
.global wall_b1_rcv_vtable_probe_tramp_end
.type wall_b1_rcv_vtable_probe_tramp_start, %function
.thumb_func
wall_b1_rcv_vtable_probe_tramp_start:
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

    /* Restore the exact call-site state before replaying the stock BLX. */
    ldr     r12, [sp]
    msr     APSR_nzcvqg, r12
    add     sp, #8
    pop.w   {r0-r12, lr}
    blx     r3

    /* The original r6 is callee-saved and remains the port object pointer. */
    push.w  {r0-r12, lr}
    mrs     r12, APSR
    sub     sp, #8
    str     r12, [sp]
    movw    r9, #0x5f00
    movt    r9, #0x6469
    ldr     r6, [sp, #8]       /* stock return value: saved r0 */
    ldr     r10, [sp, #32]     /* saved r6 / port object */

.Ltotal_inc:
    ldrex   r0, [r9, #8]
    adds    r0, #1
    strex   r1, r0, [r9, #8]
    cmp     r1, #0
    bne     .Ltotal_inc

    movs    r11, #0
    mvn     r11, r11
    ldr     r0, =0x60000000
    ldr     r1, =0x67ffff74
    tst     r10, #3
    bne     .Lport_count_done
    cmp     r10, r0
    blo     .Lport_count_done
    cmp     r10, r1
    bhi     .Lport_count_done
    ldr     r11, [r10, #0x88]
    cmp     r11, #6
    beq     .Lcount_p6
    cmp     r11, #9
    bne     .Lport_count_done
    add.w   r0, r9, #16
    b       .Lcount_port
.Lcount_p6:
    add.w   r0, r9, #12
.Lcount_port:
.Lcount_port_retry:
    ldrex   r1, [r0]
    adds    r1, #1
    strex   r2, r1, [r0]
    cmp     r2, #0
    bne     .Lcount_port_retry
.Lport_count_done:
    cmp     r6, #0
    bne     .Linflight_dec

.Lret0_inc:
    ldrex   r0, [r9, #20]
    adds    r0, #1
    strex   r1, r0, [r9, #20]
    cmp     r1, #0
    bne     .Lret0_inc

    /* Only the first ret==0 caller claims and publishes the snapshot slot. */
.Llatch_claim:
    ldrex   r0, [r9, #24]
    cmp     r0, #0
    bne     .Llatch_busy
    movs    r1, #1
    strex   r2, r1, [r9, #24]
    cmp     r2, #0
    bne     .Llatch_claim
    b       .Llatch_snapshot
.Llatch_busy:
    clrex
    b       .Linflight_dec

.Llatch_snapshot:
    add.w   r8, r9, #0x20
    movs    r0, #0
    mvn     r0, r0
    movs    r1, #10
.Lfill_sentinel:
    str     r0, [r8], #4
    subs    r1, #1
    bne     .Lfill_sentinel
    add.w   r8, r9, #0x20
    str     r10, [r8, #4]

    /* Every port and slot dereference is aligned and range checked first. */
    ldr     r0, =0x60000000
    ldr     r1, =0x67ffff74
    tst     r10, #3
    bne     .Llatch_publish
    cmp     r10, r0
    blo     .Llatch_publish
    cmp     r10, r1
    bhi     .Llatch_publish
    ldr     r11, [r10, #0x88]
    str     r11, [r8]
    ldr     r2, [r10, #0x78]
    str     r2, [r8, #8]
    ldr     r2, [r10, #0x80]
    str     r2, [r8, #12]
    add.w   r2, r10, #0x60
    add.w   r3, r8, #0x10
    movs    r4, #6
    ldr     r6, =0x60000000
    ldr     r7, =0x67ffff74
.Lslot_state_loop:
    ldr     r5, [r2], #4
    tst     r5, #3
    bne     .Lslot_invalid
    cmp     r5, r6
    blo     .Lslot_invalid
    cmp     r5, r7
    bhi     .Lslot_invalid
    ldr     r0, [r5, #0x174]
    str     r0, [r3], #4
    b       .Lslot_next
.Lslot_invalid:
    movs    r0, #0
    mvn     r0, r0
    str     r0, [r3], #4
.Lslot_next:
    subs    r4, #1
    bne     .Lslot_state_loop

.Llatch_publish:
    dmb     sy
    movs    r0, #2
    str     r0, [r9, #24]

.Linflight_dec:
    dmb     sy
    ldrex   r0, [r9, #4]
    cmp     r0, #0
    beq     .Lrestore_post
    subs    r0, #1
    strex   r1, r0, [r9, #4]
    cmp     r1, #0
    bne     .Linflight_dec
.Lrestore_post:
    ldr     r12, [sp]
    msr     APSR_nzcvqg, r12
    add     sp, #8
    pop.w   {r0-r12, lr}

    /* Replay the stock mov r7,r0 and return to the exact next VA. */
    movw    lr, #0x4e0b
    movt    lr, #0x63a3
    mov     r7, r0
.balign 4
wall_b1_rcv_vtable_probe_tramp_tail_return:
    .word   0
.balign 4
wall_b1_rcv_vtable_probe_tramp_literals:
    .ltorg
wall_b1_rcv_vtable_probe_tramp_end:
.size wall_b1_rcv_vtable_probe_tramp_start, wall_b1_rcv_vtable_probe_tramp_end-wall_b1_rcv_vtable_probe_tramp_start
