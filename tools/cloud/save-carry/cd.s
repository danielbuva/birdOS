	.text
	.org 0
	.long 0x00fffe00, start
	.rept 62
	.long stray
	.endr
	.org 0x200
start:	move.w #0x2700, %sr
	lea 0xfffe00, %sp
	move.b 0xa10001, %d0
	andi.b #0x0f, %d0
	beq.s 1f
	move.l #0x53454741, 0xa14000
1:	lea 0xff0000, %a5
	clr.l (%a5)
	clr.l 4(%a5)
	clr.l 8(%a5)
	move.w #0xff00, 0xa12002	| no write protection, bank 0
	move.b #3, 0xa12001
	move.w #2000, %d0
0:	dbra %d0, 0b
	move.b #2, 0xa12001	| bus request, reset
	move.w #2000, %d0
0:	dbra %d0, 0b
	move.b #0, 0xa12002
	move.b #0, 0xa12003
	lea sub(%pc), %a0
	lea 0x20000, %a1
	move.w #(subend-sub)/2, %d0
2:	move.w (%a0)+, (%a1)+
	dbra %d0, 2b
	move.b #0, 0xa1200e
	move.b #1, 0xa12001
3:	move.w 0xa12020, (%a5)
	move.w 0xa12022, 2(%a5)
	move.w 0xa12026, 6(%a5)
	move.w 0xa12028, 8(%a5)
	move.w 0xa12024, 4(%a5)
	bra 3b
stray:	rte
	.balign 4
sub:	.long 0x00010000, 0x100
	.rept 62
	.long 0x1f0
	.endr
	| sub program at 0x100
	move.w #0x2700, %sr
	lea 0xff8020, %a5
	clr.l (%a5)
	clr.l 4(%a5)
	lea 0xfe0001, %a0
	cmpi.b #0x35, (%a0)
	bne.s fresh
	cmpi.b #0x3a, 2(%a0)
	bne.s fresh
	move.b 4(%a0), %d6
	move.w %d6, 2(%a5)
	moveq #4, %d7
1:	bsr.s pat
	bsr.s addr
	cmp.b (%a1), %d0
	bne.s bad
	addq.l #1, %d7
	cmpi.w #0x1fc0, %d7
	bne.s 1b
	move.w #0xa5a5, %d5
	bra.s gen
bad:	move.w %d7, 6(%a5)
	move.b (%a1), 8(%a5)
	move.w #0xeeee, %d5
gen:	addq.b #1, %d6
	bra.s store
fresh:	move.w #0x5a5a, %d5
	moveq #1, %d6
store:	move.w %d5, (%a5)
	moveq #4, %d7
2:	bsr.s pat
	bsr.s addr
	move.b %d0, (%a1)
	addq.l #1, %d7
	cmpi.w #0x1fc0, %d7
	bne.s 2b
	moveq #1, %d0		| one file, as the BIOS counts them
	move.b %d0, 0x3fb2(%a0)
	move.b #0x35, (%a0)
	move.b #0x3a, 2(%a0)
	move.b %d6, 4(%a0)
	move.w #0x7777, 4(%a5)
halt:	bra.s halt
addr:	move.l %d7, %d1
	add.l %d1, %d1
	lea (%a0,%d1.l), %a1
	rts
pat:	moveq #-1, %d0
	cmpi.w #0x1fb0, %d7
	bge.s 9f
	move.w %d7, %d0
	lsr.w #8, %d0
	mulu #7, %d0
	eor.b %d7, %d0
	add.b %d6, %d0
9:	rts
	.org sub+0x1f0
	rte
subend:
