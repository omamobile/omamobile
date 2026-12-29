/* SPDX-License-Identifier: MIT */
/* The executable's end marker for the no-NDK build (Makefile), as bionic's
 * arch-common/bionic/crtend.S has it for arm64: a non-executable stack note
 * and the zero terminator of .eh_frame. */
	.section .note.GNU-stack, "", %progbits
	.section .eh_frame, "a", @progbits
	.balign 4
	.type __FRAME_END__, @object
	.size __FRAME_END__, 4
__FRAME_END__:
	.zero 4
