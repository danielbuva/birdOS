/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Entered at EL2 from the hyp stub, MMU and caches off.
 * x0 = source (phys), x1 = destination, x2 = bytes (multiple of 16).
 * Position independent: copied to its own page before use.
 *
 * Linux leaves its own dirty and clean lines in L1 and L2.  A cold boot
 * reaches U-Boot proper without such lines, and a payload that enables a
 * cache (or the I-cache with the MMU off) before invalidating could hit
 * them.  Clean and invalidate every data/unified level by set/way first,
 * so the payload starts from cache state equivalent to the card chain.
 */
	.text
	.globl	birdjump_tramp, birdjump_tramp_end
	.balign	16
birdjump_tramp:
	mov	x5, x1
	mrs	x6, clidr_el1
	ubfx	x7, x6, #24, #3		/* LoC */
	lsl	x7, x7, #1		/* LoC * 2 */
	mov	x8, xzr			/* level * 2 */
3:	cmp	x8, x7
	b.ge	7f
	add	x9, x8, x8, lsr #1	/* level * 3 */
	lsr	x9, x6, x9
	and	x9, x9, #7		/* cache type at this level */
	cmp	x9, #2
	b.lt	6f			/* no data cache */
	msr	csselr_el1, x8
	isb
	mrs	x9, ccsidr_el1
	and	x10, x9, #7
	add	x10, x10, #4		/* log2(line bytes) */
	ubfx	x11, x9, #3, #10	/* max way */
	clz	w12, w11		/* way shift */
	ubfx	x13, x9, #13, #15	/* max set */
4:	mov	x14, x11		/* way */
5:	lsl	x15, x14, x12
	lsl	x16, x13, x10
	orr	x15, x15, x16
	orr	x15, x15, x8
	dc	cisw, x15
	subs	x14, x14, #1
	b.ge	5b
	subs	x13, x13, #1
	b.ge	4b
6:	add	x8, x8, #2
	b	3b
7:	dsb	sy
	msr	csselr_el1, xzr
	isb
1:	cbz	x2, 2f
	ldp	x6, x7, [x0], #16
	stp	x6, x7, [x1], #16
	sub	x2, x2, #16
	b	1b
2:	dsb	sy
	ic	iallu
	dsb	sy
	isb
	mov	x0, xzr
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	br	x5
birdjump_tramp_end:
