| birdOS Saturn sound test, 68000 side. Loaded at sound RAM 0 by the SH-2.
| Every timer moves the sound, every loop leaves a trace that depends on the
| exact cycle, and commands come through a mailbox at 0x800.
	.text
	.long	0xa000, start
	.org	0x64
	.long	timer, timer, timer, timer, timer, timer, timer
	.org	0x100
start:	lea	0x100400,%a0
	lea	0x800,%a1
	move.w	#0x2000,%sr
	moveq	#0,%d7
	move.l	#0x1d872b41,%d6
loop:	addq.l	#1,%d7
	move.l	%d7,16(%a1)		| loop count
	move.w	8(%a0),20(%a1)		| CA/SGC/EG
	move.l	%d6,%d0			| xorshift
	lsl.l	#7,%d0
	eor.l	%d0,%d6
	move.l	%d6,%d0
	lsr.l	#8,%d0
	lsr.l	#1,%d0
	eor.l	%d0,%d6
	move.l	%d6,%d0
	lsl.l	#8,%d0
	eor.l	%d0,%d6
	move.w	%d7,%d0
	and.w	#0x1ffe,%d0
	lea	0x40000,%a2
	move.w	%d6,(%a2,%d0.w)		| a sample some slot is playing
	move.l	(%a1),%d0		| command: sequence, register, value
	cmp.l	4(%a1),%d0
	beq	loop
	move.w	10(%a1),%d1
	and.l	#0xffe,%d1
	lea	0x100000,%a2
	move.w	12(%a1),(%a2,%d1.l)
	add.w	%d7,14(%a1)
	move.l	%d0,4(%a1)		| done
	bra	loop
timer:	movem.l	%d0-%d2/%a2,-(%sp)
	move.w	0x20(%a0),%d0		| SCIPD
	move.w	%d0,0x22(%a0)		| SCIRE
	addq.l	#1,24(%a1)
	btst	#6,%d0
	beq	1f
	move.w	28(%a1),0x18(%a0)	| timer A again
1:	btst	#7,%d0
	beq	2f
	move.w	30(%a1),0x1a(%a0)	| timer B
	move.w	%d6,%d1			| a new pitch for slot 1
	and.w	#0x03ff,%d1
	move.w	%d1,0x100030
2:	move.l	24(%a1),%d1
	and.w	32(%a1),%d1
	bne	3f
	move.w	#0x20,0x2c(%a0)		| call the SH-2
3:	move.l	24(%a1),%d1		| log when each came
	and.w	#0xff,%d1
	lsl.w	#2,%d1
	lea	0xb000,%a2
	move.w	%d0,(%a2,%d1.w)
	move.w	%d7,2(%a2,%d1.w)
	movem.l	(%sp)+,%d0-%d2/%a2
	rte
