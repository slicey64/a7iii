.syntax unified
.thumb
.section .text
.balign 4
.global gpu_obj_api
.hidden gpu_obj_api
.type gpu_obj_api,%object
$d.1:
gpu_obj_api:
    /* ILCE-7M3 FW 4.04 libObj.so, reference base 0x062c0000.
     * [0] GraphicsEngine::sys_getInstance (fingerprinted before call)
     * [1] GraphicsEngine::postRender (fingerprint guard only)
     * [2] ux_get_canvas
     * [3] ux_begin_scene
     * [4] ux_end_scene
     * [5] GraphicsContext3DOGL::fillRect
     */
    .word 0x068a1079
    .word 0x068a1427
    .word 0x068cdfb1
    .word 0x068d20e9
    .word 0x068d211f
    .word 0x06ad2345
.size gpu_obj_api, .-gpu_obj_api
$t.1:

.section .note.GNU-stack,"",%progbits
