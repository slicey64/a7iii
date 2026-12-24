/* Runtime Thumb-2 hook image, copied to VA 0x64696280. */
.syntax unified
.cpu cortex-a5
.thumb

.section .rodata.route_f_stage3b2_trampoline,"a",%progbits
.balign 4
.global route_f_stage3b2_tramp_start
.hidden route_f_stage3b2_tramp_start
route_f_stage3b2_tramp_start:
    push    {r0-r6, lr}
    ldr     r4, .Lscratch
    ldr     r5, [r4, #0x04]
    adds    r5, #1
    str     r5, [r4, #0x04]
    str     r0, [r4, #0x08]
    mov     r5, r0
    cmp     r5, #0
    beq     .Lno_sm_ptr
    ldr     r5, [r5]
.Lno_sm_ptr:
    str     r5, [r4, #0x0c]
    cmp     r5, #0
    beq     .Lno_open_dim
    ldr.w   r6, [r5, #0x6fc]
    str     r6, [r4, #0x30]
.Lno_open_dim:
    str     r1, [r4, #0x10]
    cmp     r1, #0
    beq     .Lno_event
    ldr     r5, [r1, #0x2c]
    str     r5, [r4, #0x14]
    ldr     r5, [r1, #0x30]
    str     r5, [r4, #0x18]
    ldr     r6, [r1, #0x34]
    str     r6, [r4, #0x1c]
    ldr     r5, [r1, #0x38]
    str     r5, [r4, #0x34]
    ldr     r5, .Lpatch_before
    cmp     r6, r5
    bne     .Lno_patch
    ldr     r5, .Lpatch_after
    str     r5, [r1, #0x34]
    mov     r6, r5
    ldr     r5, [r4, #0x24]
    adds    r5, #1
    str     r5, [r4, #0x24]
.Lno_patch:
    str     r6, [r4, #0x20]
.Lno_event:
    ldmia.w sp, {r0-r3}
    ldr     r5, .Lstock
    blx     r5
    str     r0, [r4, #0x28]
    ldr     r5, .Ldone
    str     r5, [r4, #0x2c]
    add     sp, #16
    pop     {r4-r6, pc}

.global route_f_stage3b2_tramp_code_end
.hidden route_f_stage3b2_tramp_code_end
route_f_stage3b2_tramp_code_end:
.balign 4
.Lscratch:
    .word   0x64696200
.Lpatch_before:
    .word   0x08700f00
.Lpatch_after:
    .word   0x09000f00
.Lstock:
    .word   0x63d5ea6d
.Ldone:
    .word   0x1337d002

.global route_f_stage3b2_tramp_end
.hidden route_f_stage3b2_tramp_end
route_f_stage3b2_tramp_end:
