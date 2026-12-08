/* Embed the position-independent raw Thumb trampoline in hook helper levels.
 * Pipeline: Claude does the thinking; Codex does the doing. Claude verifies the evidence and results. */
	.section .hook_blob,"ax",%progbits
	.balign 4
	.global hook_trampoline_start
	.global hook_trampoline_end
	.type hook_trampoline_start,%object
hook_trampoline_start:
	.incbin "hook_trampoline.bin"
hook_trampoline_end:
	.size hook_trampoline_start, hook_trampoline_end-hook_trampoline_start
