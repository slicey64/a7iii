.syntax unified
.thumb
.section .text.wall_b1_wrapper_trace_trampoline,"ax",%progbits
.balign 4
.global wall_b1_wrapper_tramp_start
.global wall_b1_wrapper_tramp_tail_c4
.global wall_b1_wrapper_tramp_literals
.global wall_b1_wrapper_tramp_end

/* The copied RTOS image is entirely self-contained at 0x64696020. */
wall_b1_wrapper_tramp_start:
    push.w  {r0-r12, lr}
    mov     r11, sp
    ldr     r9, =0x64695f00
    movs    r3, #4
    mov     r8, r3
    mov     r10, r3

.Ltotal_calls:
    ldrex   r3, [r9, #4]
    adds    r4, r3, #1
    strex   r5, r4, [r9, #4]
    cmp     r5, #0
    bne     .Ltotal_calls
    mov     r12, r3
    mov     r6, r9

    .macro INC_WORD offset
    ldr     r3, [r6, #\offset]
    adds    r3, #1
    str     r3, [r6, #\offset]
    .endm

    cmp     r1, #9
    bne     .Lnot_r1_9
    ldr     r4, =0x64347569
    cmp     r0, #2
    beq     .Lactive_row15
    cmp     r0, #1
    bhi     .Lburst_begin
    ldrb    r5, [r4]
    cbz     r5, .Lburst_begin
    b       .Lactive_count
.Lactive_row15:
    ldrb    r5, [r4, #0x34]
    cbz     r5, .Lburst_begin
.Lactive_count:
    adds    r6, #8
    cmp     r0, #2
    bne     .Lactive_count_ready
    adds    r6, #4
.Lactive_count_ready:
    ldr     r3, [r6]
    adds    r3, #1
    str     r3, [r6]
.Lclaim_active:
.Lclaim_active_retry:
    ldrex   r3, [r9, #24]
    cmp     r3, #4
    bhs     .Lclaim_active_full
    adds    r4, r3, #1
    strex   r5, r4, [r9, #24]
    cmp     r5, #0
    bne     .Lclaim_active_retry
    mov     r8, r3
    b       .Lburst_begin
.Lclaim_active_full:
    clrex
.Lnot_r1_9:
    cmp     r1, #0x1d
    bne     .Lburst_begin
    INC_WORD 16

.Lburst_begin:
    ldrex   r3, [r9, #28]
    cmp     r3, #4
    bhs     .Lburst_reject
    cbnz    r3, .Lburst_claim
    ldr     r4, =0x64653a78
    ldrh    r5, [r4]
    movw    r6, #0x101
    cmp     r5, r6
    bne     .Lburst_reject
    ldr     r4, =0x641ef4f4
    ldrh    r5, [r4]
    cmp     r5, #3
    blo     .Lburst_reject
.Lburst_claim:
    adds    r4, r3, #1
    strex   r5, r4, [r9, #28]
    cmp     r5, #0
    bne     .Lburst_begin
    mov     r10, r3
    b       .Lslots_ready
.Lburst_reject:
    clrex
.Lslots_ready:
    cmp     r8, #4
    blo     .Ltuple
    cmp     r10, #4
    bhs     .Lrestore

.Ltuple:
    ubfx    r3, r0, #0, #13
    lsls    r3, r3, #16
    bfi     r3, r1, #8, #8
    bfi     r3, r2, #0, #8
    mov     r0, r12
    mov     r1, r3

    movs    r4, #0
    movs    r7, #0
    mov     r5, r11
    bic     r6, lr, #1
    ldr     r2, =0x63d44026
    subs    r3, r6, r2
    cmp     r3, #0xc4
    bhi     .Lcheck_recursion
    ldr     r4, [r5, #0x4c]
    bic     r6, r4, #1
    adds    r2, #0xec
    cmp     r6, r2
    bne     .Lstack_done
    ldr     r7, [r5, #0x5c]
    b       .Lstack_done
.Lcheck_recursion:
    ldr     r2, =0x638e6352
    cmp     r6, r2
    bne     .Lstack_done
    ldr     r4, [r5, #0x54]
.Lstack_done:
    mov     r2, lr
    mov     r12, r7

    ldr     r3, =0x64347569
    ldrb    r5, [r3]
    ldrb    r7, [r3, #0x34]
    lsls    r5, r5, #8
    orrs    r5, r7
    ldr     r3, =0x641ef4f4
    ldrh    r6, [r3]
    ldrh    r7, [r3, #12]
    lsls    r6, r6, #16
    orrs    r7, r6
    ldr     r3, =0x64653a78
    ldr     r6, [r3]
    mov     r3, r4
    mov     r4, r12

    cmp     r8, #4
    bhs     .Lcopy_burst
    add.w   r12, r9, #0x20
    add.w   r12, r12, r8, lsl #5
    stmia.w r12, {r0-r7}
.Lcopy_burst:
    cmp     r10, #4
    bhs     .Lrestore
    add.w   r12, r9, #0xa0
    add.w   r12, r12, r10, lsl #5
    stmia.w r12, {r0-r7}

.Lrestore:
    pop.w   {r0-r12, lr}
    push.w  {r3, r4, r5, r6, r7, r8, sb, lr}
.balign 4
wall_b1_wrapper_tramp_tail_c4:
    .word   0   /* builder encodes B.W 0x638e62c4 */
.balign 4
wall_b1_wrapper_tramp_literals:
    .ltorg
wall_b1_wrapper_tramp_end:
.size wall_b1_wrapper_tramp_start, wall_b1_wrapper_tramp_end-wall_b1_wrapper_tramp_start
