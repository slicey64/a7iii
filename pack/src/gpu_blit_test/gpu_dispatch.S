.syntax unified
.thumb
.section .text
.balign 4

.global prh_dispatcher_copy
.hidden prh_dispatcher_copy
.type prh_dispatcher_copy,%function
.thumb_func
prh_dispatcher_copy:
    push {r4, lr}
    mov r4, r0
    adr r1, prh_dispatcher_blob_start
    ldr r2, .Ldispatcher_size
.Lcopy_loop:
    ldrh r3, [r1]
    strh r3, [r4]
    adds r1, #2
    adds r4, #2
    subs r2, #2
    bne .Lcopy_loop
    ldr r0, .Ldispatcher_size
    pop {r4, pc}

.balign 4
.Ldispatcher_size:
    .word prh_dispatcher_blob_end - prh_dispatcher_blob_start

/* Copied to permanent hub page +0x40. The walk is prev_cb followed by
 * slots[0..7], exactly nine 32-bit callback words. No external branches or
 * data references exist in this copied range. */
.balign 2
.global prh_dispatcher_blob_start
.hidden prh_dispatcher_blob_start
prh_dispatcher_blob_start:
    push {r0-r7, lr}
    mrs r0, APSR
    push {r0}
    stmdb sp!, {r8-r12}
    sub sp, #4
    mov r4, pc
    lsrs r4, r4, #12
    lsls r4, r4, #12
    adds r5, r4, #4
    movs r6, #9
.Ldispatch_loop:
    ldr r3, [r5]
    adds r5, #4
    cmp r3, #0
    beq .Ldispatch_skip
    blx r3
.Ldispatch_skip:
    subs r6, #1
    bne .Ldispatch_loop
    add sp, #4
    ldmia sp!, {r8-r12}
    pop {r0}
    msr APSR_nzcvq, r0
    pop {r0-r7, lr}
    bx lr
.global prh_dispatcher_blob_end
.hidden prh_dispatcher_blob_end
prh_dispatcher_blob_end:

.size prh_dispatcher_copy, .-prh_dispatcher_copy

.balign 2
.global gpu_post_render_callback
.hidden gpu_post_render_callback
.type gpu_post_render_callback,%function
.thumb_func
gpu_post_render_callback:
    /* The Sony dispatcher chains several callbacks in one call. Preserve the
     * full machine context, including caller-saved registers and APSR, around
     * our C body so the next chained callback sees the same incoming state. */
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
