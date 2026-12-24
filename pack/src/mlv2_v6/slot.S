.syntax unified
.thumb
.section .text.slotfn,"ax",%progbits
.thumb_func
.global mlv2_get_slot_addr
.type mlv2_get_slot_addr,%function
mlv2_get_slot_addr:
    adr.w r0, mlv2_slot
    bx lr
.size mlv2_get_slot_addr, .-mlv2_get_slot_addr
