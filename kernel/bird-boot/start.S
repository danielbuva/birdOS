/* SPDX-License-Identifier: GPL-2.0-or-later */
/*
 * bird-boot's first and last instructions. BL31 enters at EL2 with the MMU and
 * the data cache off. Linux and U-Boot are entered the same way.
 */
#include "agreement.h"

	.section .start, "ax"
	.globl	_start
_start:
#ifdef START_FILE
/* A build's own part of two. build.sh fills in the checksum. */
	.long	START_MAGIC, 0, START_NEEDS, image_bytes
	.quad	enter
	.long	START_FLAGS
	.fill	9, 4, 0

/* A function (agreement.h), but on a stack of its own. */
enter:
	stp	x29, x30, [sp, #-32]!
	str	x19, [sp, #16]
	mov	x19, sp
	ldr	x1, =stack_end
	mov	sp, x1
	ldr	x1, =bss_start
	ldr	x2, =bss_end
0:	stp	xzr, xzr, [x1], #16
	cmp	x1, x2
	b.lo	0b
	bl	start_linux
	mov	sp, x19
	ldr	x19, [sp, #16]
	ldp	x29, x30, [sp], #32
	ret
#else
	b	begin
	.balign	8
	/* BL31 looks for these two words and finds the device tree behind the image. */
	.quad	BASE
	.quad	image_bytes

begin:
	msr	daifset, #0xf
	adr	x0, vectors
	msr	vbar_el2, x0
	mrs	x20, cntpct_el0

	/*
	 * Lines from before this program was read. First those up to swept, so
	 * that the instruction cache can be on for the other two thousand. What it
	 * fetched too early beyond them goes again before it runs.
	 */
	ldr	x1, =image_end
	mrs	x2, sctlr_el2
	orr	x2, x2, #(1 << 12)
	adr	x0, _start
	adr	x3, swept + 63
0:	dc	civac, x0
	add	x0, x0, #64
	cmp	x0, x3
	b.lo	0b
	dsb	sy
	ic	iallu
	dsb	sy
	isb
	msr	sctlr_el2, x2
	isb
1:	dc	civac, x0
	add	x0, x0, #64
	cmp	x0, x1
	b.lo	1b
	dsb	sy
	ic	iallu
	tlbi	alle2
	dsb	sy
	isb
swept:

	/* 1 GiB of devices, then 2 GiB of RAM, mapped where they are. */
	ldr	x0, =0xff00			/* 0: device nGnRnE, 1: write-back */
	msr	mair_el2, x0
	ldr	x0, =0x80813520			/* 32 bits, 4 KiB, write-back walks, 36 bits out */
	msr	tcr_el2, x0
	adr	x0, map
	msr	ttbr0_el2, x0
	isb
	ldr	x0, =0x30c51835			/* RES1 bits, MMU, both caches */
	msr	sctlr_el2, x0
	isb

	ldr	x0, =stack_end
	mov	sp, x0
	ldr	x0, =image_end
	ldr	w21, [x0]			/* the tree BL31 read, before it goes */
	ldr	x0, =bss_start
	ldr	x1, =bss_end
2:	stp	xzr, xzr, [x0], #16
	cmp	x0, x1
	b.lo	2b
	mov	x0, x20
	mov	w1, w21
	bl	boot
	b	.
#endif

#ifdef PAIR
/*
 * The second core, from BL31 as Linux would get it: EL2, MMU and data cache
 * off. It shares the page table and does its half of the kernel. leave() then
 * writes its caches back and enters the pen.
 */
	.globl	second
second:
	msr	daifset, #0xf
#ifdef FOUR_CORES
	mov	x19, x0				/* its page, PEN or one behind it */
#else
	ldr	x0, =0x4bff1000			/* PEN */
#endif
	ldr	x2, [x0, #144]			/* MAP: the other core's, in two parts the locked part's */
	adr	x0, vectors
	msr	vbar_el2, x0
	ic	iallu
	tlbi	alle2
	dsb	sy
	isb
	ldr	x0, =0xff00
	msr	mair_el2, x0
	ldr	x0, =0x80813520
	msr	tcr_el2, x0
	msr	ttbr0_el2, x2
	isb
	ldr	x0, =0x30c51835
	msr	sctlr_el2, x0
	isb
	ldr	x0, =second_stack_end
#ifdef FOUR_CORES
	mrs	x1, mpidr_el1
	and	x1, x1, #3
	cmp	x1, #1
	b.eq	1f
	ldr	x0, =other_stacks		/* the second's is as it always was */
	sub	x2, x1, #1
	add	x0, x0, x2, lsl #15
1:	mov	sp, x0
	mov	x0, x1
#else
	mov	sp, x0
#endif
	bl	pair_second
#ifdef MIDDLE
	cbnz	w0, near
#endif
#ifdef FOUR_CORES
	mov	x1, x19
#else
	ldr	x1, =0x4bff1000			/* PEN */
#endif
	add	x0, x1, #192 + (pen - arrive)	/* PEN_CODE, the copy of pen */
	mov	x4, xzr
	mov	x5, xzr				/* the other core still writes what Linux runs */
	b	leave

#ifdef MIDDLE
/* This core's own cache goes back, every line of it, to the L2 that both share. Uses x0 to x8. */
	.macro	write_near
	dsb	sy
	msr	csselr_el1, xzr
	isb
	mrs	x1, ccsidr_el1
	and	x2, x1, #7
	add	x2, x2, #4			/* log2 of the line */
	ubfx	x4, x1, #3, #10			/* ways - 1 */
	clz	w5, w4
	ubfx	x7, x1, #13, #15		/* sets - 1 */
1:	mov	x8, x4
2:	lsl	x6, x8, x5
	lsl	x3, x7, x2
	orr	x6, x6, x3
	dc	cisw, x6
	subs	x8, x8, #1
	b.ge	2b
	subs	x7, x7, #1
	b.ge	1b
	dsb	sy
	.endm

	.globl	near_write
near_write:
	write_near
	ret

/* Linux runs, so the L2 stays as it is. The rest is as in leave(). */
near:
	mrs	x0, sctlr_el2
	bic	x0, x0, #(1 << 0)		/* MMU */
	bic	x0, x0, #(1 << 2)		/* data cache */
	msr	sctlr_el2, x0
	isb
	write_near
	tlbi	alle2
	dsb	sy
	isb
	mrs	x0, sctlr_el2
	bic	x0, x0, #(1 << 12)		/* instruction cache */
	msr	sctlr_el2, x0
	isb
	ic	iallu
	dsb	sy
	isb
#ifdef FOUR_CORES
	mov	x0, x19
#else
	ldr	x0, =0x4bff1000			/* PEN */
#endif
	add	x1, x0, #192 + (pen - arrive)
	br	x1
#endif

/*
 * Copied to the page the second core waits in, x0 = PEN. BL31 enters at
 * arrive, so a core that comes at any time finds this code, even under Linux.
 * It says that it is here, then looks whether the first core has taken its
 * half. The first core writes and looks in the other order (take_over()), so
 * never do both unpack it. Memory is uncached here: each access is done in turn.
 */
	.balign	64
	.globl	arrive, pen_end
arrive:
	mov	w1, #1
	str	w1, [x0, #4]			/* HERE */
	dsb	sy
	ldr	w1, [x0, #128]			/* TAKEN */
	cbnz	w1, pen
	ldr	x1, [x0, #136]			/* SECOND */
	br	x1
/* Linux writes where to go and sends an event. */
pen:
	mov	w1, #1
	str	w1, [x0]			/* PARKED */
	dsb	sy
	sev
#ifdef MIDDLE
	ldr	x1, [x0, #64]			/* Linux may have asked before this core came here */
	cbnz	x1, 2f
#endif
1:	wfe
	ldr	x1, [x0, #64]			/* RELEASE */
	cbz	x1, 1b
2:
	mov	x0, xzr
	br	x1
	.balign	64
pen_end:
	.ltorg
#endif

	/*
	 * Any exception is a fault: restart now. Not if the watchdog is off, which
	 * means that no clock chip counts the starts, and it could go on for ever.
	 */
	.balign	2048
vectors:
	.rept	16
	.balign	128
	b	fault
	.endr
fault:
	ldr	x0, =0x030090a0
	ldr	w1, [x0, #0x18]
	tbz	w1, #0, 1f
	mov	w1, #1
	str	w1, [x0, #0x14]
	str	w1, [x0, #0x18]
	mov	w1, #0x14af
	str	w1, [x0, #0x10]
1:	b	1b

/*
 * leave(entry, tree, to, from, bytes, icache): write the caches back, switch
 * them and the MMU off, move bytes and enter. It is copied to LEAVE and runs
 * there, so it may overwrite the program that called it. No stack, no literals.
 *
 * The instruction cache stays on for the loop over every line, which would
 * else fetch each instruction from RAM. With icache it stays on for the next
 * program too, emptied: Linux allows both (booting.rst) and runs its first
 * 30,000 instructions with the MMU off. With bytes to move it goes off first:
 * a fetch would leave lines in the L2 of the memory that is overwritten here.
 */
	.balign	64
	.globl	leave, leave_end
leave:
	mov	x20, x0
	mov	x21, x1
	mov	x22, x2
	mov	x23, x3
	mov	x24, x4
	mov	x25, x5
	mrs	x0, sctlr_el2
	bic	x0, x0, #(1 << 0)		/* MMU */
	bic	x0, x0, #(1 << 2)		/* data cache */
	cbz	x24, 0f
	bic	x0, x0, #(1 << 12)		/* instruction cache */
0:	msr	sctlr_el2, x0
	isb
	/* Every line of every level, as the architecture manual does it. */
	dsb	sy
	mrs	x0, clidr_el1
	ubfx	x3, x0, #24, #3			/* levels to the point of coherency */
	lsl	x3, x3, #1
	mov	x10, #0				/* level * 2 */
1:	cmp	x10, x3
	b.hs	5f
	add	x2, x10, x10, lsr #1
	lsr	x1, x0, x2
	and	x1, x1, #7
	cmp	x1, #2
	b.lo	4f
	msr	csselr_el1, x10
	isb
	mrs	x1, ccsidr_el1
	and	x2, x1, #7
	add	x2, x2, #4			/* log2 of the line */
	ubfx	x4, x1, #3, #10			/* ways - 1 */
	clz	w5, w4
	ubfx	x7, x1, #13, #15		/* sets - 1 */
2:	mov	x9, x4
3:	lsl	x6, x9, x5
	orr	x11, x10, x6
	lsl	x6, x7, x2
	orr	x11, x11, x6
	dc	cisw, x11
	subs	x9, x9, #1
	b.ge	3b
	subs	x7, x7, #1
	b.ge	2b
4:	add	x10, x10, #2
	b	1b
5:	msr	csselr_el1, xzr
	dsb	sy
	tlbi	alle2
	dsb	sy
	isb
	cbz	x24, 7f
6:	ldp	x0, x1, [x23], #16
	stp	x0, x1, [x22], #16
	subs	x24, x24, #16
	b.gt	6b
	dsb	sy
7:	cbnz	x25, 8f
	mrs	x0, sctlr_el2
	bic	x0, x0, #(1 << 12)		/* instruction cache */
	msr	sctlr_el2, x0
	isb
8:	ic	iallu
	dsb	sy
	isb
	mov	x0, x21
	mov	x1, xzr
	mov	x2, xzr
	mov	x3, xzr
	br	x20
	.balign	64
leave_end:

#ifndef START_FILE
	.section .rodata.map, "a"
	.balign	4096
map:
	.quad	0x0040000000000000 | 0x441	/* devices: never executed */
	.quad	0x40000000 | 0x745		/* RAM: write-back, inner shareable */
	.quad	0x80000000 | 0x745
	.fill	509, 8, 0
#endif
