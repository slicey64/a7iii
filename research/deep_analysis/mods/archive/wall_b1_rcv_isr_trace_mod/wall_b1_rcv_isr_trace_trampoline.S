.syntax unified
.thumb
.text
.balign 4
.global wall_b1_rcv_isr_tramp_start
.global wall_b1_rcv_isr_tramp_end
.global wall_b1_rcv_fallthrough_branch
.global wall_b1_rcv_take_branch
.type wall_b1_rcv_isr_tramp_start, %function
.thumb_func
wall_b1_rcv_isr_tramp_start:
    /* Save every entry register and APSR before collecting telemetry. */
    push.w  {r0-r12, lr}
    mrs     r8, APSR
    subw    r9, pc, #0x12c

    /* Reserve a ring slot independently from the total-call ordinal. */
.Lring_retry:
    ldrex   r0, [r9, #28]
    adds    r1, r0, #1
    strex   r2, r1, [r9, #28]
    cmp     r2, #0
    bne     .Lring_retry
    and     r0, r0, #3
    addw    r12, r9, #0xa0
    add.w   r12, r12, r0, lsl #5

    addw    r10, r9, #4
    bl      .Latomic_inc
    subs    r0, #1
    mov     r10, r0

    /* r4 outputs default to zero; only the fully guarded object is read. */
    movs    r1, #0
    movs    r2, #0
    movs    r3, #0
    mov     r11, r1
    lsls    r0, r4, #30
    bne     .Lr4_done
    lsrs    r0, r4, #24
    subs    r0, #0x63
    cmp     r0, #5
    bhs     .Lr4_done
    adds    r0, r4, #0x120
    lsrs    r0, r0, #24
    cmp     r0, #0x68
    bhs     .Lr4_done

    ldrh    r1, [r4, #0x80]
    ldrb    r0, [r4, #0x8c]
    bfi     r1, r0, #16, #8
    ldrb    r0, [r4, #0x88]
    bfi     r1, r0, #24, #8

    ldr     r2, [r4, #0x20]
    subw    r11, r2, #1
    bic.w   r2, r2, #0x80000000
    ldr     r3, [r4, #0x11c]
    lsrs    r0, r3, #16
    orrs    r11, r0
.Lr4_done:
    ldr     r0, [sp]
    cbz     r0, .Lr0_marker_done
    orr.w   r2, r2, #0x80000000
.Lr0_marker_done:

    /* Raw r5 is retained even when the descriptor range fails validation. */
    mov     r4, r5
    movs    r5, #0
    lsls    r0, r4, #30
    bne     .Lr5_done
    lsrs    r0, r4, #24
    subs    r0, #0x63
    cmp     r0, #5
    bhs     .Lr5_done
    adds    r0, r4, #0x178
    lsrs    r0, r0, #24
    cmp     r0, #0x68
    bhs     .Lr5_done
    ldrh    r5, [r4, #0x174]
    lsls    r5, r5, #16
    ldrh    r0, [r4, #0x13c]
    orrs    r5, r0
.Lr5_done:
    /* r4 now holds raw entry r5; r5 holds guarded descriptor info. */

    movw    r0, #0x3a78
    movt    r0, #0x6465
    ldr     r6, [r0]
    movw    r0, #0xf4f4
    movt    r0, #0x641e
    ldrh    r7, [r0]
    lsls    r7, r7, #16
    ldrh    r0, [r0, #12]
    orrs    r7, r0
    mov     r0, r10

    /* One multi-register store publishes the complete rolling tuple. */
    stmia.w r12, {r0-r7}

    /* Atomic r0, r5, and error/not-1 counters. */
    addw    r10, r9, #8
    ldr     r0, [sp]
    cmp     r0, #0
    it      ne
    addne.w r10, r10, #4
    bl      .Latomic_inc
    ldr     r0, [sp]
    cbz     r0, .Lcount_error
    cmp     r4, #0
    bne     .Lcount_error
    addw    r10, r9, #16
    bl      .Latomic_inc
.Lcount_error:
    mov     r0, r11
    cbz     r0, .Llatch_gate
    addw    r10, r9, #20
    bl      .Latomic_inc

    /* Latch the first four records only once p0 low16 is at least three. */
.Llatch_gate:
    lsrs    r0, r7, #16
    cmp     r0, #3
    blo     .Lrestore_entry
.Llatch_retry:
    ldrex   r0, [r9, #24]
    cmp     r0, #4
    bhs     .Lrestore_entry
    adds    r1, r0, #1
    strex   r2, r1, [r9, #24]
    cmp     r2, #0
    bne     .Llatch_retry
    addw    r10, r9, #0x20
    add.w   r10, r10, r0, lsl #5
    ldmia.w r12, {r0-r7}
    stmia.w r10!, {r0-r7}

.Lrestore_entry:
    msr     APSR_nzcvq, r8
    pop.w   {r0-r12, lr}
    /* Replay the replaced BEQ from the saved entry r0, then branch to stock. */
    cmp     r0, #0
    beq     .Ltake_7796
.global wall_b1_rcv_fallthrough_branch
wall_b1_rcv_fallthrough_branch:
    nop.w
.Ltake_7796:
.global wall_b1_rcv_take_branch
wall_b1_rcv_take_branch:
    nop.w

    /* Shared atomic helper is unreachable on normal trampoline fallthrough. */
.Latomic_inc:
.Latomic_retry:
    ldrex   r0, [r10]
    adds    r0, #1
    strex   r1, r0, [r10]
    cmp     r1, #0
    bne     .Latomic_retry
    bx      lr
.global wall_b1_rcv_isr_tramp_end
wall_b1_rcv_isr_tramp_end:
.size wall_b1_rcv_isr_tramp_start, wall_b1_rcv_isr_tramp_end-wall_b1_rcv_isr_tramp_start
