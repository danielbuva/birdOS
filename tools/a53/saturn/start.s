! SPDX-License-Identifier: GPL-2.0-or-later
! Boot ROM for the graphics check. Reset copies the game into high work RAM.
	.text
	.long start, 0x060ff000, start, 0x060ff000
	.org 0x100
	.long vblank
	.org 0x200
start:
	mov.l	rom,r1
	mov.l	ram,r2
	mov.l	size,r3
copy:
	mov.l	@r1+,r0
	mov.l	r0,@r2
	add	#4,r2
	dt	r3
	bf	copy
	mov.l	entry,r4
	jmp	@r4
	nop
vblank:
	mov.l	r0,@-r15
	mov.l	r1,@-r15
	mov.l	tick,r1
	mov.l	@r1,r0
	add	#1,r0
	mov.l	r0,@r1
	mov.l	@r15+,r1
	mov.l	@r15+,r0
	rte
	nop
	.align 2
tick:	.long 0x0600100c
rom:	.long 0x4000
ram:	.long 0x06010000
size:	.long words
entry:	.long game
