; birdOS test cartridge, NES (NROM, battery RAM, character RAM). ca65 syntax.
; NMI: palette, sprites by DMA, pad, two swept squares, triangle, noise and looped
; samples, a battery count on every pad change and every 16th picture. Sprite 0 splits
; the scroll mid-frame.
.segment "CODE"
.org $8000
start:	sei
	cld
	ldx #$ff
	txs
	inx
	stx $2000
	stx $2001
	stx $4010
	txa
clear:	sta $00,x
	sta $0300,x
	inx
	bne clear
	lda #$f8
hide:	sta $0200,x
	inx
	bne hide
w1:	bit $2002
	bpl w1
w2:	bit $2002
	bpl w2
	lda #$00		; character RAM and both name tables from one pattern
	sta $2006
	sta $2006
	ldy #$30
	ldx #$00
fill:	txa
	sty $08
	eor $08
	sta $2007
	inx
	bne fill
	dey
	bne fill
	lda #$3f
	sta $2006
	lda #$00
	sta $2006
	ldx #$20
pal:	txa
	asl a
	and #$3f
	sta $2007
	dex
	bne pal
	lda #$40		; sprite 0 for the split
	sta $0200
	lda #$01
	sta $0201
	lda #$80
	sta $0203
	lda #$4f
	sta $4010		; looped samples
	lda #$40
	sta $4011
	lda #$00
	sta $4012
	lda #$04
	sta $4013
	lda #$1f
	sta $4015
	lda #$90
	sta $2000
	lda #$1e
	sta $2001
main:	inc $07			; work between interrupts
	bit $2002		; wait for sprite 0, then scroll the rest sideways
	bvc main
	lda $00
	sta $2005
	sta $2005
hold:	inc $07
	bit $2002
	bvs hold
	jmp main

nmi:	pha
	txa
	pha
	tya
	pha
	inc $00
	lda #$02
	sta $4014
	lda #$3f
	sta $2006
	lda #$00
	sta $2006
	lda $00
	and #$3f
	sta $2007
	lda #$00
	sta $2006
	sta $2006
	sta $2005
	sta $2005
	lda #$01
	sta $4016
	lda #$00
	sta $4016
	ldx #$08
pad:	lda $4016
	lsr a
	rol $01
	dex
	bne pad
	lda $01
	cmp $02
	bne write
	lda $00
	and #$0f
	bne same
	lda $01
write:	sta $02
	inc $6000
	sta $6001
	sta $4011		; a step in the sample channel
same:	lda $03
	clc
	adc $01
	sta $03
	sta $0207		; sprite 1 moves while a key is down
	lda #$70
	sta $0204
	lda $01
	sta $0205
	lda $00
	sta $4002
	and #$0f
	bne quiet
	lda #$b8
	sta $4000
	lda #$9b		; sweep
	sta $4001
	lda #$49
	sta $4003
	lda #$76
	sta $4004
	lda $01
	ora #$20
	sta $4006
	lda #$11
	sta $4007
	lda #$81
	sta $4008
	lda $00
	sta $400a
	lda #$10
	sta $400b
	lda #$05
	sta $400c
	lda $00
	lsr a
	and #$8f
	sta $400e
	lda #$20
	sta $400f
	lda #$1f
	sta $4015
quiet:	pla
	tay
	pla
	tax
	pla
	rti
irq:	rti
	.res $bffa-*, $ea
	.word nmi, start, irq
