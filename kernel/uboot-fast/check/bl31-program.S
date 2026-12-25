// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU virt, secure reset at 0. BL31's own handler of standard calls, with its
// new branch, under translation and both caches as BL31 has them. bl31_program.py
// puts BL31 at 0x40000000 (BL31, in flash until here) and names the handler.
//
// The case: FID, ADDRESS, and the program in flash at PROGRAM, SIZE bytes. Its
// answer must be WANT, and everything else as it was.
.text
.global _start
_start:
	mrs	x0, CurrentEL
	cmp	x0, #12
	b.ne	fail
	adr	x0, vectors
	msr	vbar_el3, x0
	ldr	x0, =0x40100000
	mov	sp, x0
	ldr	x0, =BL31
	ldr	x1, =0x40000000
	ldr	x2, =BL31_SIZE
	bl	copy
	// One table of 1 GiB blocks: the first gigabyte is device, the second memory.
	ldr	x0, =0x40110000
	ldr	x1, =0x401		// device: AF, attribute 0
	str	x1, [x0]
	ldr	x1, =0x40000705		// memory: AF, inner shareable, attribute 1
	str	x1, [x0, #8]
	msr	ttbr0_el3, x0
	ldr	x1, =0xff04
	msr	mair_el3, x1
	ldr	x1, =0x80803519		// 39 bits, 4 KiB, write-back walks
	msr	tcr_el3, x1
	dsb	sy
	tlbi	alle3
	ic	iallu
	dsb	sy
	isb
	mrs	x1, sctlr_el3
	ldr	x2, =0x1005
	orr	x1, x1, x2
	msr	sctlr_el3, x1
	isb
	// The program, written back to memory as Linux has to.
	ldr	x0, =PROGRAM
	ldr	x1, =WHERE
	ldr	x2, =SIZE
	bl	copy
	// What must come back.
	ldr	x0, =0x1111
	add	x19, x0, #19
	add	x20, x0, #20
	add	x21, x0, #21
	add	x22, x0, #22
	add	x23, x0, #23
	add	x28, x0, #28
	msr	daifclr, #4		// BL31 takes SError
	mrs	x24, sctlr_el3
	mrs	x25, daif
	mov	x26, sp
	// BL31's own memory, changed and only in the cache: it must not get lost.
	ldr	x27, =0x4000a000
	ldr	x9, =0x5a5a5a5a
	str	x9, [x27, #64]
	ldr	x0, =FID
	ldr	x1, =ADDRESS
	mov	x2, #0x77
	mov	x3, #0x88
	mov	x5, #0
	ldr	x6, =0x40120000		// the caller's registers
	mov	x7, #1			// not from the secure world
	ldr	x10, =HANDLER
	blr	x10
	ldr	x6, =0x40120000
	cmp	x0, x6
	b.ne	fail
	ldr	x0, [x6]
	ldr	x1, =WANT
	cmp	x0, x1
	b.ne	fail
	mrs	x0, sctlr_el3
	cmp	x0, x24
	b.ne	fail
	mrs	x0, daif
	cmp	x0, x25
	b.ne	fail
	mov	x0, sp
	cmp	x0, x26
	b.ne	fail
	ldr	x0, =0x1111
	sub	x1, x19, x0
	cmp	x1, #19
	b.ne	fail
	sub	x1, x20, x0
	cmp	x1, #20
	b.ne	fail
	sub	x1, x21, x0
	cmp	x1, #21
	b.ne	fail
	sub	x1, x22, x0
	cmp	x1, #22
	b.ne	fail
	sub	x1, x23, x0
	cmp	x1, #23
	b.ne	fail
	sub	x1, x28, x0
	cmp	x1, #28
	b.ne	fail
	ldr	x9, =0x5a5a5a5a
	ldr	x0, [x27, #64]
	cmp	x0, x9
	b.ne	fail
	mov	x2, #0
	b	exit
copy:	// x0 from, x1 to, x2 bytes, and out of the cache
	cbz	x2, 2f
1:	ldrb	w3, [x0], #1
	strb	w3, [x1]
	dc	civac, x1
	add	x1, x1, #1
	subs	x2, x2, #1
	b.ne	1b
2:	dsb	sy
	ret
fail:
	mov	x2, #1
exit:
	ldr	x1, =0x40130000
	ldr	x0, =0x20026
	str	x0, [x1]
	str	x2, [x1, #8]
	mov	x0, #0x18
	hlt	#0xf000
	b	.
	.balign	2048
vectors:
	.rept	16
	b	fail
	.balign	128
	.endr
