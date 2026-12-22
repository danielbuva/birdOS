; birdOS test cartridge, PC Engine (8 KiB, battery RAM). ca65 --cpu huc6280.
; Vertical blank: scroll, palette, sprite with table DMA, pad, six channels with noise,
; a battery count on every pad change and every 16th picture. Raster interrupt: moves
; the picture mid-frame.
.segment "CODE"
.org $e000
.macro vdc reg, val
	st0 #reg
	st1 #<(val)
	st2 #>(val)
.endmacro
start:	sei
	csh
	cld
	lda #$ff		; I/O at 0000, work RAM at 2000, battery RAM at 4000
	tam #$01
	lda #$f8
	tam #$02
	lda #$f7
	tam #$04
	ldx #$ff
	txs
	stz $2000
	tii $2000, $2001, $1000
	lda #$05
	sta $1402		; timer and IRQ2 off
	stz $0c01
	vdc $05, $0000
	vdc $09, $0010
	vdc $0a, $0202
	vdc $0b, $031f
	vdc $0c, $0f02
	vdc $0d, $00ef
	vdc $0e, $0004
	vdc $0f, $0010
	vdc $07, $0000
	vdc $08, $0000
	stz $0400
	vdc $00, $0000
	st0 #$02		; map and tiles from one pattern
	ldy #$40
	ldx #$00
fill:	stx a:$0002
	tya
	and #$03
	ora #$01
	sta a:$0003
	inx
	bne fill
	dey
	bne fill
	stz $0402
	stz $0403
	ldx #$00
pal:	txa
	asl a
	sta $0404
	stz $0405
	inx
	bne pal
	stz $0402		; the sprites' colors too
	lda #$01
	sta $0403
pal2:	txa
	sta $0404
	stz $0405
	inx
	bne pal2
	lda #$ff
	sta $0801
	ldx #$05		; six channels, a wave each
chan:	stx $0800
	stz $0804
	ldy #$20
wave:	tya
	stx $200f
	eor $200f
	and #$1f
	sta $0806
	dey
	bne wave
	lda #$ff
	sta $0805
	lda #$98
	sta $0804
	dex
	bpl chan
	stz $0808
	stz $0809
	st0 #$00
	stz $2000
	vdc $13, $7f00
	vdc $06, $0090		; raster interrupt
	vdc $05, $00cc
	cli
main:	inc $2008
	bra main

irq:	pha
	phx
	phy
	lda a:$0000
	sta $2007
	and #$04
	beq noline
	st0 #$07
	lda $2000
	sta a:$0002
	stz a:$0003
noline:	lda $2007
	and #$20
	bne vbl
	jmp done
vbl:	inc $2000
	vdc $07, $0000
	st0 #$08
	lda $2000
	sta a:$0002
	stz a:$0003
	stz $0402
	stz $0403
	lda $2000
	sta $0404
	stz $0405
	lda #$01		; pad: directions, then buttons
	sta $1000
	lda #$03
	sta $1000
	lda #$01
	sta $1000
	pha
	pla
	lda $1000
	asl a
	asl a
	asl a
	asl a
	sta $2001
	stz $1000
	pha
	pla
	lda $1000
	and #$0f
	ora $2001
	eor #$ff
	sta $2001
	cmp $2002
	bne write
	lda $2000
	and #$0f
	bne same
	lda $2001
write:	sta $2002
	lda #$80
	sta $1807		; open battery RAM
	inc $4010
	lda $2001
	sta $4011
same:	clc
	lda $2003
	adc $2001
	sta $2003
	vdc $00, $7f00		; one sprite, moved by the pad, copied by the table DMA
	st0 #$02
	st1 #$90
	st2 #$00
	lda $2003
	sta a:$0002
	stz a:$0003
	st1 #$20
	st2 #$00
	st1 #$80
	st2 #$11
	vdc $13, $7f00
	stz $0800
	lda $2000
	sta $0802
	stz $0803
	lda #$01
	sta $0800
	lda $2001
	sta $0802
	lda #$01
	sta $0803
	lda #$04		; noise
	sta $0800
	lda $2000
	and #$1f
	ora #$80
	sta $0807
done:	ply
	plx
	pla
	rti
stray:	rti
	.res $fff6-*, $ff
	.word stray, irq, stray, stray, start
