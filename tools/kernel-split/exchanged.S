/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * How to make a finished split kernel keep the reason of a start that ends itself, without moving a byte of it: these instructions
 * go in place of others, everything else stays where it was. A kernel built with BIRD_LATE_WHY says more, but its
 * functions lie elsewhere, and a fault that hangs on that may not come back. For trials from memory only.
 *
 * late_words goes over the last pr_emerg() of bird_late_restart(). cave goes over compat_cntvct_read_handler(), which only a
 * 32-bit program that reads the counter would call, and machine_restart()'s call of do_kernel_restart() goes there. All of
 * it runs only when Linux restarts. The words are the clock's at 0x07000130: who, from where, why, when.
 * wanted_page and the offsets are those of one build: read them from its vmlinux.
 */
	.text
	.globl late_words, cave
late_words:	/* in place of the 9 instructions of the last pr_emerg() in bird_late_restart(): x6 is WHY */
	mov	x1, #0xffffffffffff9118
	movk	x1, #0xff5f, lsl #16
	adrp	x2, wanted_page
	ldr	x2, [x2, #616]
	str	w6, [x1, #0x18]
	str	w2, [x1, #0x1c]
	mrs	x0, cntvct_el0
	str	w0, [x1, #0x20]
	dsb	sy
late_words_end:
	.section .cave, "ax"
cave:	/* machine_restart() calls it in place of do_kernel_restart(): x19 is its argument */
	mrs	x1, sp_el0
	ldr	x1, [x1, #32]		/* the task's stack, its registers lie at the end */
	mov	x9, #(16384 - 320)
	add	x1, x1, x9
	mov	x2, #0xffffffffffff9118
	movk	x2, #0xff5f, lsl #16
	ldr	x3, [x1, #64]		/* x8, the number of the system call */
	mov	w4, #0x42560000
	add	w4, w4, w3, uxth
	str	w4, [x2, #0x18]
	ldr	x5, [x1, #240]		/* who called */
	str	w5, [x2, #0x1c]
	mrs	x6, cntvct_el0
	str	w6, [x2, #0x24]
	str	wzr, [x2, #0x20]
	cmp	w3, #64			/* a write: /init with its b for sysrq. Its reason lies in its frame */
	b.ne	1f
	ldr	x7, [x1, #232]
	cbz	x7, 1f
	ldur	x7, [x7, #-16]
	str	w7, [x2, #0x20]
1:	dsb	sy
	mov	x0, x19
	b	do_kernel_restart
cave_end:
