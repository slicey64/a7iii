.syntax unified
.thumb
.text
.balign 4
.global wall_b1_apl_dma_isr_tramp_start
.global wall_b1_apl_dma_isr_tramp_end
.type wall_b1_apl_dma_isr_tramp_start, %function
.thumb_func
wall_b1_apl_dma_isr_tramp_start:
    /* Preserve all original registers; the stock path compares r1 with 1. */
    push.w  {r0-r12, lr}
    sub     sp, #32
    mov     r11, sp

    /* Header is at 0x64695f00; call_idx is the pre-increment total. */
    movw    r9, #0x5f00
    movt    r9, #0x6469
.Ltotal_retry:
    ldrex   r2, [r9, #4]
    adds    r3, r2, #1
    strex   r12, r3, [r9, #4]
    cmp     r12, #0
    bne     .Ltotal_retry
    str     r2, [r11]

    /* Count documented core IDs and status error bits (bits 24..27). */
    cmp     r1, #0
    beq     .Lcore0
    cmp     r1, #1
    beq     .Lcore1
    b       .Lglobals
.Lcore0:
    add     r10, r9, #8
.Lcore0_retry:
    ldrex   r2, [r10]
    adds    r2, #1
    strex   r3, r2, [r10]
    cmp     r3, #0
    bne     .Lcore0_retry
    tst     r0, #0x0f000000
    beq     .Lglobals
    add     r10, r9, #16
    b       .Lerror_retry
.Lcore1:
    add     r10, r9, #12
.Lcore1_retry:
    ldrex   r2, [r10]
    adds    r2, #1
    strex   r3, r2, [r10]
    cmp     r3, #0
    bne     .Lcore1_retry
    tst     r0, #0x0f000000
    beq     .Lglobals
    add     r10, r9, #20
.Lerror_retry:
    ldrex   r2, [r10]
    adds    r2, #1
    strex   r3, r2, [r10]
    cmp     r3, #0
    bne     .Lerror_retry

.Lglobals:
    /* tuple: call_idx, r1, r0, state, descriptor_count, selectors, changed ring words, p0/p1 */
    str     r1, [r11, #4]
    str     r0, [r11, #8]

    movw    r8, #0x3a78
    movt    r8, #0x6465
    ldr     r2, [r8]
    str     r2, [r11, #12]
    movw    r8, #0x3b18
    movt    r8, #0x6465
    ldr     r2, [r8]
    str     r2, [r11, #16]
    movw    r8, #0x082c
    movt    r8, #0x641f
    ldrh    r2, [r8]
    lsls    r2, r2, #16
    ldrh    r3, [r8, #4]
    orrs    r2, r3
    str     r2, [r11, #20]
    ldrh    r2, [r8, #0x5c]
    lsls    r2, r2, #16
    ldrh    r3, [r8, #0x1c]
    orrs    r2, r3
    str     r2, [r11, #24]
    movw    r8, #0xf4f4
    movt    r8, #0x641e
    ldrh    r2, [r8]
    lsls    r2, r2, #16
    ldrh    r3, [r8, #12]
    orrs    r2, r3
    str     r2, [r11, #28]

    /* Write-once latch is gated by p0 >= 3. */
    ldrh    r2, [r8]
    cmp     r2, #3
    blo     .Lring
.Llatch_retry:
    ldrex   r2, [r9, #24]
    cmp     r2, #4
    bhs     .Lring
    adds    r3, r2, #1
    strex   r12, r3, [r9, #24]
    cmp     r12, #0
    bne     .Llatch_retry
    add.w   r12, r9, #0x20
    add.w   r12, r12, r2, lsl #5
    ldmia.w r11, {r0-r7}
    stmia.w r12!, {r0-r7}

.Lring:
    ldrex   r2, [r9, #28]
    adds    r3, r2, #1
    strex   r12, r3, [r9, #28]
    cmp     r12, #0
    bne     .Lring
    and     r2, r2, #3
    add.w   r12, r9, #0xa0
    add.w   r12, r12, r2, lsl #5
    ldmia.w r11, {r0-r7}
    stmia.w r12!, {r0-r7}

    /* Restore every entry register. Recreate CMP flags before stock branches. */
    add     sp, #32
    pop.w   {r0-r12, lr}
    cmp     r1, #1
    beq     .Lcore1_replay
    .global apl_replay_core0
apl_replay_core0:
    .word   0
.Lcore1_replay:
    .global apl_replay_core1
apl_replay_core1:
    .word   0
.global wall_b1_apl_dma_isr_tramp_end
wall_b1_apl_dma_isr_tramp_end:
.size wall_b1_apl_dma_isr_tramp_start, wall_b1_apl_dma_isr_tramp_end-wall_b1_apl_dma_isr_tramp_start
