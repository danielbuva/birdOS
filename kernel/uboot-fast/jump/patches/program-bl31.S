/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * bird_program: a build runs its own program in EL3, for deep sleep. The loader
 * holds none. program-bl31.py puts this into a hole that BL31 has in front of its
 * exception vectors, and enters it for each standard call that isn't PSCI.
 *
 *   smc 0xc4004257, x1 the program's address, x2 and x3 for the program.
 *   x0 comes back: the program's answer, -2 if it was refused, -1 from a loader
 *   without this. x1 = 0 only asks.
 *
 * Every sleep hands it over anew, so nothing needs to be locked after a first one.
 * PSCI doesn't know of it: Linux never lists "deep" because of this loader.
 *
 * The program: whole 16 bytes, 48 to 24576 of them, at a multiple of 64 above
 * BL31's 256 KiB. "BSP1", the number of bytes, 8 bytes of its own, code from
 * byte 16, and at the end the CRC-32 of all before it, taken over the copy that will run.
 *
 * The caller runs on the only core that is on, and has written the program back
 * to RAM. Entered with interrupts and SError masked, translation and data cache
 * off but not written back, at its own copy in on-chip memory (x0), so that RAM
 * may sleep. x1 and x2 are the caller's x2 and x3. sp still points to RAM: it has
 * to bring its own stack, and may use 0x20000 to 0x28000. It returns with x19 to
 * x30, sp and the EL3 system registers as they were.
 *
 * Nothing between the two writes of SCTLR_EL3 touches BL31's own memory.
 */
#define CALL		0xc4004257
#define MAGIC		0x31505342	/* BSP1 */
#ifndef PLACE
#define PLACE		0x20000
#endif

	.arch	armv8-a+crc
	.text
bird_program:
	movz	w9, #(CALL & 0xffff)
	movk	w9, #(CALL >> 16), lsl #16
	cmp	w0, w9
	b.eq	1f
	movz	w1, #0xff01		/* the instruction that the branch to here replaced */
	b	bird_program + BACK

1:	mov	x0, #-2
	tst	x1, #63
	b.ne	9f
	lsr	x9, x1, #18
	cmp	x9, #(0x40000000 >> 18)
	b.ls	9f

	stp	x29, x30, [sp, #-48]!
	mov	x29, sp
	stp	x19, x20, [sp, #16]
	stp	x21, x22, [sp, #32]
	mov	x21, x6			/* the caller's registers */
	mrs	x20, daif
	msr	daifset, #0xf
	mrs	x19, sctlr_el3
	bic	x9, x19, #1		/* translation */
	bic	x9, x9, #4		/* data cache */
	dsb	sy
	msr	sctlr_el3, x9
	isb

	ldp	w9, w10, [x1]
	movz	w11, #(MAGIC & 0xffff)
	movk	w11, #(MAGIC >> 16), lsl #16
	cmp	w9, w11
	b.ne	8f
	tst	w10, #15
	b.ne	8f
	sub	w11, w10, #48
	mov	w12, #(24576 - 48)
	cmp	w11, w12
	b.hi	8f
	movz	x12, #(PLACE >> 16), lsl #16
	mov	w13, #-1
2:	ldr	w9, [x1], #4
	subs	w10, w10, #4
	b.eq	3f
	str	w9, [x12]
	ldr	w9, [x12], #4		/* the sum is over the copy */
	crc32w	w13, w13, w9
	b	2b
3:	mvn	w13, w13
	cmp	w13, w9
	b.ne	8f

	dsb	sy
	ic	iallu
	dsb	sy
	isb
	movz	x0, #(PLACE >> 16), lsl #16
	mov	x1, x2
	mov	x2, x3
	add	x9, x0, #16
	blr	x9

8:	dsb	sy
	tlbi	alle3
	ic	iallu
	dsb	sy
	isb
	msr	sctlr_el3, x19
	isb
	msr	daif, x20
	mov	x6, x21
	ldp	x21, x22, [sp, #32]
	ldp	x19, x20, [sp, #16]
	ldp	x29, x30, [sp], #48
9:	str	x0, [x6]
	mov	x0, x6
	ret
