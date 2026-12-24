.syntax unified
.thumb
.section .text

/* ILCE-7M3 FW 4.04 reference addresses; library pointers are relocated by RLC1. */
.balign 4
.global qm_original_event_push
.hidden qm_original_event_push
.thumb_func
qm_original_event_push:
    push.w {r4, r5, r6, r7, r8, lr}
    sub sp, #16
    mov r4, r0
    add r7, sp, #8
    mov r0, r1
    ldr.w pc, [pc, #0]
    .word 0x06b23f95

.balign 4
.global qm_original_touch_release
.hidden qm_original_touch_release
.thumb_func
qm_original_touch_release:
    push.w {r4,r5,r6,r7,r8,r9,r10,lr}
    sub sp, #0x20
    mov.w r8, #0x14
    movs r2, #1
    ldr.w pc, [pc, #0]
    .word 0x068a6de5

.balign 4
.global qm_original_touch_press
.hidden qm_original_touch_press
.thumb_func
qm_original_touch_press:
    push.w {r4,r5,r6,r7,r8,r9,r10,lr}
    sub sp, #0x20
    mov.w r9, #0x14
    movs r2, #1
    ldr.w pc, [pc, #0]
    .word 0x068a6ef1

/* libObj.so base 0x062c0000; viewUnified2.so base 0x1436c000. */
.balign 4
.global qm_api
.hidden qm_api
qm_api:
    .word 0x144c467c /* _Znwj */
    .word 0x144c9230 /* ParamList::ParamList(int) */
    .word 0x144c87b8 /* ParamList::add */
    .word 0x144c6a58 /* CmnViewModelIfWrapper::requestModelExecute */
    .word 0x144cd7cd /* ParamInt::ParamInt(int), Thumb */
    .word 0x144cd951 /* getModelSingleton(), Thumb */
    .word 0x149abc55 /* "@M00B" */
    .word 0x068a60a9 /* System::getTouchPosition, Thumb */

.balign 4
.global qm_trampoline_end
.hidden qm_trampoline_end
.thumb_func
qm_trampoline_end:
    bx lr
    .balign 4

/* clone(CLONE_VM|FS|FILES|SIGHAND|THREAD|SYSVSEM) and exit only the worker thread. */
.balign 4
.global qm_spawn_thread
.hidden qm_spawn_thread
.thumb_func
qm_spawn_thread:
    push {r4, r7, lr}
    mov r4, r0
    movw r0, #0x0f00
    movt r0, #0x0005
    movs r2, #0
    movs r3, #0
    movs r7, #120
    svc #0
    cmp r0, #0
    bne 1f
    blx r4
    movs r0, #0
    movs r7, #1
    svc #0
1:  pop {r4, r7, pc}
    .balign 4

.section .note.GNU-stack,"",%progbits
