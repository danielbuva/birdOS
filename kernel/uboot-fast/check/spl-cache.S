// SPDX-License-Identifier: GPL-2.0-or-later
// QEMU virt, secure reset at 0. Exercise the actual EL3 instructions of
// spl_mmc_load_image. Only its callee is replaced here. The register
// replay runs the entire driver separately. The symbols are offsets in spl.
.text
.global _start
_start:
	mrs	x0, CurrentEL
	cmp	x0, #12
	b.ne	fail
	mov	x0, #0x40100000
	mov	sp, x0
	mrs	x26, sctlr_el3
	mov	x1, #0x1005
	tst	x26, x1
	b.ne	fail
	mov	x27, #0
	mov	x28, #0
	bl	wrapper
	cbnz	x0, fail
	mrs	x1, sctlr_el3
	cmp	x1, x26
	b.ne	fail
	mov	x28, #-5
	bl	wrapper
	cmp	x0, x28
	b.ne	fail
	mrs	x1, sctlr_el3
	cmp	x1, x26
	b.ne	fail
	cmp	x27, #2
	b.ne	fail
	mov	x2, #0
	b	exit
probe:
	mrs	x1, sctlr_el3
	eor	x1, x1, x26
	cmp	x1, #1, lsl #12
	b.ne	fail
	add	x27, x27, #1
	mov	x0, x28
	ret
fail:
	mov	x2, #1
exit:
	ldr	x1, =0x20026
	stp	x1, x2, [sp, #-16]!
	mov	x1, sp
	mov	w0, #0x20	// SYS_EXIT_EXTENDED
	hlt	#0xf000
	b	.
	.ltorg
	.org	0x20000
	.incbin "spl", 0, CALLEE
	b	probe
	.incbin "spl", CALLEE + 4, WRAPPER - CALLEE - 4
wrapper:
	.incbin "spl", WRAPPER
