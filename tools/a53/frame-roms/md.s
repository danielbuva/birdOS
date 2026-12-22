| birdOS test cartridge, Mega Drive (battery RAM). GNU as, m68000.
| Vertical blank: scroll, palette, sprite, pad, FM pitch, a battery count on every pad
| change and every 16th picture. Line interrupt: changes a color mid-frame. The Z80
| plays the PSG alone.
	.text
	.org 0
	.long 0x00fffe00, start
	.rept 26
	.long stray
	.endr
	.long line, stray, vblank, stray
	.rept 30
	.long stray
	.endr
	.org 0x100
	.ascii "SEGA MEGA DRIVE "
	.ascii "(C)BIRD 2026.DEC"
	.ascii "BIRDFRAME                                       "
	.ascii "BIRDFRAME                                       "
	.ascii "GM 00000000-00"
	.word 0
	.ascii "J               "
	.long 0, 0x3fff, 0xff0000, 0xffffff
	.ascii "RA"
	.byte 0xf8, 0x20
	.long 0x200001, 0x203fff
	.org 0x1f0
	.ascii "JUE             "
start:	move.w #0x2700, %sr
	move.b 0xa10001, %d0
	andi.b #0x0f, %d0
	beq.s 1f
	move.l #0x53454741, 0xa14000
1:	lea 0xff0000, %a0
	moveq #31, %d0
1:	clr.l (%a0)+
	dbra %d0, 1b
	lea 0xc00004, %a1
	lea 0xc00000, %a2
	lea regs(%pc), %a0
	move.w #0x8000, %d1
	moveq #18, %d0
1:	move.b (%a0)+, %d1
	move.w %d1, (%a1)
	addi.w #0x100, %d1
	dbra %d0, 1b
	move.l #0x40000000, (%a1)	| video memory from one pattern
	move.w #0x7fff, %d0
1:	move.w %d0, %d1
	lsr.w #3, %d1
	eor.w %d0, %d1
	andi.w #0x37ff, %d1
	move.w %d1, (%a2)
	dbra %d0, 1b
	move.l #0xc0000000, (%a1)
	moveq #63, %d0
1:	move.w %d0, %d1
	mulu #0x0126, %d1
	move.w %d1, (%a2)
	dbra %d0, 1b
	move.b #0x40, 0xa10009
	move.b #0x40, 0xa10003
	move.w #0x100, 0xa11100		| the Z80 program
	move.w #0x100, 0xa11200
1:	btst #0, 0xa11100
	bne.s 1b
	lea z80(%pc), %a0
	lea 0xa00000, %a3
	move.w #z80_end-z80-1, %d0
1:	move.b (%a0)+, (%a3)+
	dbra %d0, 1b
	lea fm(%pc), %a0		| one FM voice
	lea 0xa04000, %a3
	moveq #(fm_end-fm)/2-1, %d0
1:	bsr ready
	move.b (%a0)+, (%a3)
	bsr ready
	move.b (%a0)+, 1(%a3)
	dbra %d0, 1b
	move.w #0, 0xa11200
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	nop
	move.w #0, 0xa11100
	move.w #0x100, 0xa11200
	move.w #0x2000, %sr
main:	addq.l #1, 0xff0010		| work between interrupts
	bra.s main
ready:	btst #7, (%a3)
	bne.s ready
	rts
stray:	rte
line:	move.w %d0, -(%sp)
	move.l #0xc0000000, 0xc00004
	move.w 0xff0000, %d0
	add.w 0xc00008, %d0
	andi.w #0x0eee, %d0
	move.w %d0, 0xc00000
	move.w (%sp)+, %d0
	rte
vblank:	movem.l %d0-%d2/%a0-%a3, -(%sp)
	lea 0xff0000, %a0
	lea 0xc00004, %a1
	lea 0xc00000, %a2
	addq.w #1, (%a0)
	move.w (%a0), %d0
	move.l #0x40000010, (%a1)	| vertical scroll
	move.w %d0, (%a2)
	neg.w %d0
	move.w %d0, (%a2)
	move.l #0x7c000003, (%a1)	| horizontal scroll at FC00
	move.w %d0, (%a2)
	move.w (%a0), (%a2)
	move.b #0x40, 0xa10003
	nop
	nop
	move.b 0xa10003, %d1
	move.b #0, 0xa10003
	nop
	nop
	move.b 0xa10003, %d2
	move.b #0x40, 0xa10003
	andi.w #0x3f, %d1
	andi.w #0x30, %d2
	lsl.w #2, %d2
	or.w %d2, %d1
	eori.b #0xff, %d1
	cmp.b 2(%a0), %d1
	bne.s 2f
	move.w (%a0), %d0
	andi.w #15, %d0
	bne.s 1f
2:	move.b %d1, 2(%a0)
	move.b #1, 0xa130f1
	addq.b #1, 0x200001
	move.b %d1, 0x200003
	move.b #0, 0xa130f1
1:	add.w %d1, 4(%a0)		| a sprite moves while a key is down
	move.w 4(%a0), %d2
	andi.w #0xff, %d2
	addi.w #0x90, %d2
	move.l #0x78000003, (%a1)
	move.w #0x00e0, (%a2)
	move.w #0x0500, (%a2)
	move.w %d1, (%a2)
	move.w %d2, (%a2)
	move.w #0x100, 0xa11100
1:	btst #0, 0xa11100
	bne.s 1b
	lea 0xa04000, %a3
	bsr ready
	move.b #0xa4, (%a3)
	bsr ready
	move.b #0x22, 1(%a3)
	bsr ready
	move.b #0xa0, (%a3)
	bsr ready
	move.b 1(%a0), 1(%a3)
	move.w (%a0), %d0
	andi.w #0x1f, %d0
	bne.s 1f
	bsr ready
	move.b #0x28, (%a3)
	bsr ready
	move.b #0x00, 1(%a3)
	bsr ready
	move.b #0xf0, 1(%a3)
1:	move.w #0, 0xa11100
	movem.l (%sp)+, %d0-%d2/%a0-%a3
	rte
regs:	.byte 0x14,0x74,0x30,0x34,0x07,0x7c,0x00,0x05,0x00,0x00,0x17,0x00,0x81,0x3f,0x00,0x02,0x01,0x00,0x00
	.even
fm:	.byte 0x22,0x0b, 0x27,0x00, 0x28,0x00, 0x2b,0x00
	.byte 0x30,0x71, 0x34,0x0d, 0x38,0x33, 0x3c,0x01, 0x40,0x23, 0x44,0x2d, 0x48,0x26, 0x4c,0x00
	.byte 0x50,0x5f, 0x54,0x99, 0x58,0x5f, 0x5c,0x94, 0x60,0x05, 0x64,0x05, 0x68,0x05, 0x6c,0x87
	.byte 0x70,0x02, 0x74,0x02, 0x78,0x02, 0x7c,0x02, 0x80,0x11, 0x84,0x11, 0x88,0x11, 0x8c,0xa6
	.byte 0x90,0x00, 0x94,0x00, 0x98,0x00, 0x9c,0x00, 0xb0,0x32, 0xb4,0xe3, 0xa4,0x22, 0xa0,0x69, 0x28,0xf0
fm_end:
| Z80: di / ld sp,1ff0 / ld hl,7f11 / loop: inc c / ld a,c / and 0f / or 80 / ld (hl),a /
| ld a,c / rrca / rrca / and 3f / ld (hl),a / ld (hl),92 / ld (hl),e5 / ld a,c / and 0f /
| or f0 / ld (hl),a / ld b,0 / wait: djnz wait x4 / jr loop
z80:	.byte 0xf3,0x31,0xf0,0x1f,0x21,0x11,0x7f
	.byte 0x0c,0x79,0xe6,0x0f,0xf6,0x80,0x77,0x79,0x0f,0x0f,0xe6,0x3f,0x77,0x36,0x92,0x36,0xe5
	.byte 0x79,0xe6,0x0f,0xf6,0xf0,0x77,0x06,0x00,0x10,0xfe,0x10,0xfe,0x10,0xfe,0x10,0xfe,0x18,0xdd
z80_end:
	.org 0x4000
