/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * Run into code that may not be mapped yet, with every interrupt off and an
 * exception table of our own, so that a miss never reaches Linux. x9 to x15
 * and x17 belong to the caller of a function, and the code run into uses only w0.
 */
#include <linux/linkage.h>
#include <asm/assembler.h>

#define EC_FETCH	0x21		/* instruction abort, same level */
#define EC_DATA		0x25		/* data abort, same level */

/* u64 bird_probe(code, store, deadline, u64 *misses)
 * With code: call it, return its w0, or ~0 on any other fault or no arrival.
 * With store: write one word there, return 1 if that was refused, else 0. */
SYM_FUNC_START(bird_probe)
	stp	x29, x30, [sp, #-16]!
	mov	x29, sp
	mov	x15, x2
	mov	x17, x3
	mov	x10, #0
	mrs	x13, vbar_el1
	adr_l	x9, bird_vectors
	msr	vbar_el1, x9
	isb
	cbnz	x1, 2f
	mov	x9, x0
	blr	x9
	mov	w0, w0
	b	3f
2:	str	wzr, [x1]
	mov	x0, x10
3:	msr	vbar_el1, x13
	isb
	cbz	x17, 4f
	str	x10, [x17]
4:	ldp	x29, x30, [sp], #16
	ret
SYM_FUNC_END(bird_probe)

SYM_CODE_START_LOCAL(bird_miss)
	mrs	x9, esr_el1
	ubfx	x11, x9, #26, #6
	and	x9, x9, #0x3c
	cmp	x11, #EC_DATA
	b.eq	2f
	cmp	x11, #EC_FETCH
	b.ne	3f
	cmp	x9, #4				/* translation, any level */
	b.ne	3f
	mrs	x9, cntvct_el0
	cmp	x9, x15
	b.hi	3f
	add	x10, x10, #1
	eret					/* the same instruction again */
2:	cmp	x9, #0xc			/* permission, any level */
	b.ne	3f
	mrs	x9, elr_el1
	add	x9, x9, #4
	msr	elr_el1, x9
	mov	x10, #1
	eret
3:	adr	x9, bird_give_up
	msr	elr_el1, x9
	eret
SYM_CODE_END(bird_miss)

SYM_CODE_START_LOCAL(bird_give_up)
	mov	x0, #-1
	msr	vbar_el1, x13
	isb
	mov	sp, x29
	ldp	x29, x30, [sp], #16
	ret
SYM_CODE_END(bird_give_up)

	.balign	2048
SYM_CODE_START_LOCAL(bird_vectors)
	.rept	16
	.balign	128
	b	bird_miss
	.endr
SYM_CODE_END(bird_vectors)
