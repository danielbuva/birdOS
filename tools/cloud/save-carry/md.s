	.text
	.org 0
	.long 0x00fffe00, start
	.rept 62
	.long stray
	.endr
	.org 0x200
| params at 0x200: base.l, end.l(exclusive), step.w, usereg.w ; eeprom: at 0x210 mode.w(0 none 7,8,16) size.w base.l outaddr.l clbit.w inbit.w outbit.w
P_base:	.long 0x200001
P_end:	.long 0x204001
P_step:	.word 2
P_reg:	.word 1
	.long 0
P_mode:	.word 0
P_size:	.word 128
P_wr:	.long 0x200000
P_rd:	.long 0x200000
P_cl:	.word 1
P_in:	.word 0
P_out:	.word 0
	.org 0x240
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
	tst.w P_reg
	beq.s 1f
	move.b #1, 0xa130f1
1:	| read header: 3 bytes at index 0..2
	moveq #0, %d7
	bsr get
	cmpi.b #0x35, %d0
	bne fresh
	moveq #1, %d7
	bsr get
	cmpi.b #0x3a, %d0
	bne fresh
	moveq #2, %d7
	bsr get
	move.b %d0, %d6		| gen
	move.b %d6, %d0
	bsr both
	move.w %d0, 2(%a5)
	moveq #4, %d7
2:	bsr get
	move.b %d0, %d5
	bsr pat
	cmp.b %d0, %d5
	bne.s bad
	addq.l #1, %d7
	bsr count
	cmp.l %d0, %d7
	blt.s 2b
	move.w #0xa5a5, (%a5)
	bra.s verd
bad:	move.w #0xeeee, (%a5)
	move.l %d7, 8(%a5)
verd:	addq.b #1, %d6
	andi.b #0x0f, %d6
	bra.s store
fresh:	move.w #0x5a5a, (%a5)
	moveq #1, %d6
store:	moveq #4, %d7
3:	bsr pat
	bsr put
	addq.l #1, %d7
	bsr count
	cmp.l %d0, %d7
	blt.s 3b
	moveq #0, %d7
	move.b #0x35, %d0
	bsr put
	moveq #1, %d7
	move.b #0x3a, %d0
	bsr put
	moveq #2, %d7
	move.b %d6, %d0
	bsr put
	move.w #0x7777, 4(%a5)
stop:	bra.s stop
both:	move.b %d0, %d1
	lsl.w #8, %d0
	move.b %d1, %d0
	rts
count:	| d0 = number of bytes
	tst.w P_mode
	bne.s 1f
	move.l P_end, %d0
	sub.l P_base, %d0
	cmpi.w #2, P_step
	bne.s 2f
	lsr.l #1, %d0
2:	rts
1:	moveq #0, %d0
	move.w P_size, %d0
	rts
pat:	| d0 = ((lo ^ hi) + gen), or ff for the last 16
	movem.l %d1-%d2, -(%sp)
	bsr count
	subi.l #16, %d0
	cmp.l %d0, %d7
	bge.s 1f
	move.l %d7, %d0
	move.l %d7, %d1
	lsr.l #8, %d1
	mulu #7, %d1
	eor.b %d1, %d0
	add.b %d6, %d0
	bra.s 2f
1:	moveq #-1, %d0
2:	movem.l (%sp)+, %d1-%d2
	rts
get:	tst.w P_mode
	bne eget
	bsr addr
	move.b (%a0), %d0
	rts
put:	tst.w P_mode
	bne eput
	bsr addr
	move.b %d0, (%a0)
	rts
addr:	move.l %d7, -(%sp)
	cmpi.w #2, P_step
	bne.s 1f
	add.l %d7, (%sp)
1:	movea.l P_base, %a0
	adda.l (%sp)+, %a0
	rts
| I2C. d3 = scl, d4 = sda
lines:	movem.l %d0-%d2, -(%sp)
	moveq #0, %d0
	move.w %d3, %d1
	move.w P_cl, %d2
	lsl.w %d2, %d1
	or.w %d1, %d0
	move.w %d4, %d1
	move.w P_in, %d2
	lsl.w %d2, %d1
	or.w %d1, %d0
	movea.l P_wr, %a0
	move.w %d0, (%a0)
	movem.l (%sp)+, %d0-%d2
	rts
sstart:	moveq #1, %d4
	moveq #0, %d3
	bsr lines
	moveq #1, %d3
	bsr lines
	moveq #0, %d4
	bsr lines
	moveq #0, %d3
	bra lines
sstop:	moveq #0, %d3
	moveq #0, %d4
	bsr lines
	moveq #1, %d3
	bsr lines
	moveq #1, %d4
	bra lines
sendb:	| d0 byte; msb first, then ack clock
	movem.l %d1-%d2, -(%sp)
	moveq #7, %d1
1:	moveq #0, %d4
	btst %d1, %d0
	beq.s 2f
	moveq #1, %d4
2:	moveq #0, %d3
	bsr lines
	moveq #1, %d3
	bsr lines
	moveq #0, %d3
	bsr lines
	dbra %d1, 1b
	moveq #1, %d4
	bsr lines
	moveq #1, %d3
	bsr lines
	moveq #0, %d3
	bsr lines
	movem.l (%sp)+, %d1-%d2
	rts
recvb:	movem.l %d1-%d2, -(%sp)
	moveq #0, %d0
	moveq #7, %d1
	moveq #1, %d4
1:	moveq #0, %d3
	bsr lines
	moveq #1, %d3
	bsr lines
	movea.l P_rd, %a0
	move.w (%a0), %d2
	move.l %d3, -(%sp)
	move.w P_out, %d3
	btst %d3, %d2
	beq.s 2f
	bset %d1, %d0
2:	move.l (%sp)+, %d3
	moveq #0, %d3
	bsr lines
	dbra %d1, 1b
	moveq #1, %d4		| no ack
	bsr lines
	moveq #1, %d3
	bsr lines
	moveq #0, %d3
	bsr lines
	movem.l (%sp)+, %d1-%d2
	rts
saddr:	| start and address for writing (d0.b = 0) ; for 7 bit mode includes rw d0
	movem.l %d0-%d1, -(%sp)
	bsr sstart
	cmpi.w #7, P_mode
	bne.s 1f
	move.b %d7, %d1
	add.b %d1, %d1
	or.b %d1, %d0
	bsr sendb
	bra.s 3f
1:	cmpi.w #8, P_mode
	bne.s 2f
	move.l %d7, %d0
	lsr.l #7, %d0
	andi.b #0x0e, %d0
	ori.b #0xa0, %d0
	bsr sendb
	move.b %d7, %d0
	bsr sendb
	bra.s 3f
2:	move.b #0xa0, %d0
	bsr sendb
	move.l %d7, %d0
	lsr.l #8, %d0
	bsr sendb
	move.b %d7, %d0
	bsr sendb
3:	movem.l (%sp)+, %d0-%d1
	rts
eget:	moveq #1, %d0
	bsr saddr
	cmpi.w #7, P_mode
	beq.s 1f
	bsr sstart
	move.b #0xa1, %d0
	cmpi.w #8, P_mode
	bne.s 2f
	move.l %d7, %d0
	lsr.l #7, %d0
	andi.b #0x0e, %d0
	ori.b #0xa1, %d0
2:	bsr sendb
1:	bsr recvb
	move.l %d0, -(%sp)
	bsr sstop
	move.l (%sp)+, %d0
	rts
eput:	move.l %d0, -(%sp)
	moveq #0, %d0
	bsr saddr
	move.l (%sp), %d0
	bsr sendb
	bsr sstop
	move.l (%sp)+, %d0
	rts
stray:	rte
	.org 0x20000
