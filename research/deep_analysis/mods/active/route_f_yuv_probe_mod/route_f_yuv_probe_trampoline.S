/* Read-only RTOS wrapper for the command-table encode_picture_loop entry. */
.syntax unified
.cpu cortex-a5
.thumb

.section .rodata.route_f_yuv_probe_trampoline,"a",%progbits
.balign 4
.global route_f_yuv_probe_tramp_start
.hidden route_f_yuv_probe_tramp_start
route_f_yuv_probe_tramp_start:
    push    {r0-r6, lr}
    ldr     r4, .Lscratch
.Lclaim:
    ldrex   r6, [r4, #0x04]
    cbnz    r6, .Lcount
    movs    r5, #1
    strex   r6, r5, [r4, #0x04]
    cbnz    r6, .Lcount
    cbz     r0, .Lcount
    ldr     r5, [r0]
    cbz     r5, .Lcount
    str     r5, [r4, #0x18]
    /* The loop's [enc_state + 0x778] is [object + 0x788]. */
    ldr.w   r3, [r5, #0x788]
    str     r3, [r4, #0x24]
.Lcount:
    /* Atomic total-call ordinal; r5 is preserved by the stock callback. */
    ldrex   r5, [r4, #0x08]
    adds    r5, #1
    strex   r3, r5, [r4, #0x08]
    cmp     r3, #0
    bne     .Lcount
    ldr     r3, [sp, #0x0c]
    /* Absolute Thumb BL encoded for runtime site 0x64696444. */
    .hword  0xf6c8, 0xddf4
    /* Preserve the callback's r6 result while latching call 0x20 once. */
    cmp     r5, #0x20
    bne     .Lafter_midrec
    ldr     r6, [r4, #0x38]
    cbnz    r6, .Lafter_midrec
    add.w   r2, r4, #0xa0
    movs    r1, #29
.Lmidrec_copy:
    /* ON seeded this area with addresses; replace each address in place. */
    ldr     r3, [r2]
    ldr     r3, [r3]
    str     r3, [r2]
    adds    r2, #4
    subs    r1, #1
    bne     .Lmidrec_copy
    dmb     sy
    str     r5, [r4, #0x38]
.Lafter_midrec:
    cbnz    r6, .Lreturn
    str     r5, [r4, #0x0c]
    /* enc_obj+0xe970 names the ImolaEncAPicture owner for this loop. */
    ldr     r5, [r4, #0x18]
    cbz     r5, .Lretry
    movw    r6, #0xe970
    ldr     r5, [r5, r6]
    cbz     r5, .Lretry
    movw    r6, #0x4bc8
    add     r5, r5, r6
    /* Publish the source before checking whether this call has populated it. */
    str     r5, [r4, #0x34]
    /* Construction clears the packet; any payload word marks first use. */
    ldmia   r5!, {r1-r3}
    ldmia   r5!, {r2-r3, r6}
    orrs    r1, r2
    orrs    r1, r3
    orrs    r1, r6
    cbz     r1, .Lretry
    ldr     r5, [r4, #0x34]
    adds    r6, r4, #0x40
    movs    r3, #12
.Lcopy_packet:
    ldmia   r5!, {r1-r2}
    stmia   r6!, {r1-r2}
    subs    r3, #1
    bne     .Lcopy_packet
    dmb     sy
.Lpacket_done:
    movs    r5, #1
    str     r5, [r4, #0x30]
.Lreturn:
    add     sp, #16
    pop     {r4-r6, pc}
.Lretry:
    /* Keep the latch word boolean even after r6 held the packet offset. */
    movs    r6, #0
    str     r6, [r4, #0x04]
    b       .Lreturn

.global route_f_yuv_probe_tramp_code_end
.hidden route_f_yuv_probe_tramp_code_end
route_f_yuv_probe_tramp_code_end:
.balign 4
.Lscratch:
    .word   0x64696300

.global route_f_yuv_probe_tramp_end
.hidden route_f_yuv_probe_tramp_end
route_f_yuv_probe_tramp_end:
