// SPDX-License-Identifier: GPL-2.0-or-later
// Enter secure AArch32 on QEMU virt. Run the actual eGON branch,
// dual-ISA branch and FEL register save, relocated together into RAM.
// Replace the SoC-specific RVBAR write sequence with checks and exit.
#ifdef SHIM
.text
.global _start
_start:
	mrs	x0, scr_el3
	bic	x0, x0, #0x400
	bic	x0, x0, #1
	msr	scr_el3, x0
	mov	x0, #0x1d3
	msr	spsr_el3, x0
	adr	x0, next
	msr	elr_el3, x0
	eret
next:
#else
.syntax unified
.arm
.text
.global _start
_start:
	.incbin "shim"
	ldr	sp, =0x40300000
	ldr	lr, =0x12345678
	mrs	r4, cpsr
	mrrc	p15, 0, r6, r7, c14
	b	spl
done:
	mrrc	p15, 0, r8, r9, c14
	ldr	r0, =spl + 0x68
	ldm	r0, {r1, r2}
	orrs	r3, r1, r2
	beq	fail
	subs	r3, r1, r6
	sbcs	r3, r2, r7
	blo	fail
	subs	r3, r8, r1
	sbcs	r3, r9, r2
	blo	fail
	ldr	r0, =spl + STASH
	ldm	r0, {r1, r2, r3}
	cmp	r1, sp
	bne	fail
	ldr	r1, =0x12345678
	cmp	r2, r1
	bne	fail
	cmp	r3, r4
	bne	fail
	ldr	r0, =spl + 0x68
	ldr	r1, =0x09000000		// guest PL011
	mov	r2, #8
send:
	ldrb	r3, [r0], #1
	str	r3, [r1]
	subs	r2, r2, #1
	bne	send
	b	exit
fail:
	mov	r2, #1
exit:
	ldr	r1, =0x20026
	push	{r1, r2}
	mov	r1, sp
	mov	r0, #0x20
	svc	#0x123456
	b	.
	.ltorg
	.org	0x1000
spl:
	.incbin "spl", 0, 0x124
	b	done
	.incbin "spl", 0x128
#endif
