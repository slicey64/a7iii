.syntax unified
.thumb
.section .text

@ Replay the exact 12-byte A7 III FW 4.04 SendAttachEvent prologue and resume.
.balign 4
.global mui_original_send
.hidden mui_original_send
.thumb_func
mui_original_send:
    push {r4, r5, r7, lr}
    sub sp, #16
    mov r5, r1
    add r7, sp, #16
    mov r4, r2
    ldr r1, [r1, #32]
    ldr.w pc, [pc, #0]
    .word 0x06b43c89

@ PRH1 may chain other callbacks after this one. Preserve the entire machine context.
.balign 2
.global gpu_post_render_callback
.hidden gpu_post_render_callback
.type gpu_post_render_callback,%function
.thumb_func
gpu_post_render_callback:
    push {r0-r7, lr}
    mrs r0, APSR
    push {r0}
    stmdb sp!, {r8-r12}
    sub sp, #4
    bl gpu_post_render_body
    add sp, #4
    ldmia sp!, {r8-r12}
    pop {r0}
    msr APSR_nzcvq, r0
    pop {r0-r7, lr}
    bx lr
.size gpu_post_render_callback, .-gpu_post_render_callback

.section .note.GNU-stack,"",%progbits
