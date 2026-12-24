.syntax unified
.thumb
.section .text

@ Replays the 12-byte prologue of InfraInput::SendAttachEvent (libObj.so + 0x883c7c,
@ reference VA 0x06b43c7c) that the hook overwrites, then continues at +12 (Thumb).
@ Original: push {r4,r5,r7,lr}; sub sp,#16; mov r5,r1; add r7,sp,#16; mov r4,r2; ldr r1,[r1,#32]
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

.section .note.GNU-stack,"",%progbits
