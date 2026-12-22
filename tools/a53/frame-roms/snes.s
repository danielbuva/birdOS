; birdOS test cartridge, SNES (LoROM, 8 KiB battery RAM). ca65 --cpu 65816.
; Vertical blank: scroll, palette, sprite DMA, pad, the pitch sent to the sound
; processor, a battery count on every pad change and every 16th picture. HDMA bends the
; picture mid-frame. The sound program plays two looped voices and noise with echo.
.segment "CODE"
.org $8000
start:	sei
	clc
	xce
	rep #$10
	sep #$20
.a8
.i16
	ldx #$1fff
	txs
	lda #$8f
	sta $2100
	ldx #$0000
regs:	stz $2101,x		; video registers, some take two writes
	stz $2101,x
	inx
	cpx #$0033
	bne regs
	ldx #$0000
ram:	stz $00,x
	inx
	cpx #$0400
	bne ram
	lda #$80
	sta $2115
	ldx #$0000
	stx $2116
fill:	txa			; video memory from one pattern
	sta $2118
	xba
	lda $00
	inc $00
	and #$1f
	sta $2119
	inx
	cpx #$8000
	bne fill
	stz $2121
	ldx #$0000
pal:	txa
	sta $2122
	eor #$5a
	and #$7f
	sta $2122
	inx
	cpx #$0100
	bne pal
	lda #$09
	sta $2105
	lda #$40
	sta $2107
	sta $2108
	sta $2109
	lda #$17
	sta $212c
	lda #$02		; HDMA channel 1: BG1 horizontal scroll
	sta $4310
	lda #$0d
	sta $4311
	ldx #$0040
	stx $4312
	stz $4314
	lda #$50
	sta $40
	sta $43
	lda #$40
	sta $46

	ldx #$bbaa		; the boot program's upload protocol
wait:	cpx $2140
	bne wait
	ldx #$0200
	stx $2142
	lda #$01
	sta $2141
	lda #$cc
	sta $2140
w2:	cmp $2140
	bne w2
	ldx #$0000
send:	lda f:sound,x
	sta $2141
	txa
	sta $2140
w3:	cmp $2140
	bne w3
	inx
	cpx #sound_end-sound
	bne send
	ldy #$0200
	sty $2142
	stz $2141
	inc a
	inc a
	sta $2140

	lda #$0f
	sta $2100
	lda #$81
	sta $4200
	cli
main:	inc $08			; work between interrupts
	bra main

nmi:	rep #$30
	pha
	phx
	phy
	sep #$20
	lda $4210
	inc $00
	lda $00
	sta $210e
	stz $210e
	sta $41			; the lines the HDMA table bends
	asl a
	sta $44
	stz $42
	stz $45
	stz $2121
	lda $00
	sta $2122
	lsr a
	sta $2122
	ldx #$0000		; sprites
	stx $2102
	stx $4300
	lda #$04
	sta $4301
	ldx #$0200
	stx $4302
	stz $4304
	ldx #$0220
	stx $4305
	lda #$01
	sta $420b
	lda #$02
	sta $420c
joy:	lda $4212
	and #$01
	bne joy
	lda $4219
	eor $4218
	sta $01
	cmp $02
	bne write
	lda $00
	and #$0f
	bne same
	lda $01
write:	sta $02
	lda f:$700000
	inc a
	sta f:$700000
	lda $01
	sta f:$700001
same:	lda $03
	clc
	adc $01
	sta $03
	sta $0200		; a sprite moves while a key is down
	lda #$60
	sta $0201
	lda $01
	sta $0202
	lda #$30
	sta $0203
	lda $00
	eor $01
	sta $2140
	lda $2141
	sta $04
	rep #$30
	ply
	plx
	pla
	rti
stray:	rti

; SPC700 at $0200: DSP registers from a table, then on every timer tick new pitches.
sound:	.byte $cd,$00, $f5,$34,$02, $68,$ff, $f0,$0b, $c4,$f2, $3d, $f5,$34,$02, $c4,$f3, $3d, $2f,$ee
	.byte $8f,$20,$fa, $8f,$01,$f1
	.byte $e4,$fd, $f0,$fc, $ab,$10, $8f,$02,$f2, $e4,$f4, $84,$10, $c4,$f3, $c4,$f5
	.byte $8f,$12,$f2, $e4,$10, $c4,$f3, $2f,$e6
	.byte $6c,$20, $0c,$60, $1c,$60, $2c,$30, $3c,$28, $0d,$40, $6d,$80, $7d,$02, $4d,$03, $5d,$03
	.byte $2d,$02, $3d,$04, $5c,$00
	.byte $0f,$60, $1f,$08, $2f,$10, $3f,$00, $4f,$04, $5f,$00, $6f,$00, $7f,$00
	.byte $00,$50, $01,$40, $02,$00, $03,$08, $04,$00, $05,$af, $06,$72
	.byte $10,$30, $11,$50, $12,$00, $13,$05, $14,$00, $15,$00, $17,$7f
	.byte $20,$18, $21,$18, $22,$00, $23,$10, $24,$00, $25,$8a, $26,$e0
	.byte $6c,$0d, $4c,$07, $ff
	.res $0100-(*-sound), $00
	.byte $10,$03,$10,$03
	.res $0110-(*-sound), $00
	.byte $b3,$77,$77,$75,$31,$88,$88,$8a,$ce
sound_end:

	.res $ffc0-*, $00
	.byte "BIRDFRAME            "
	.byte $20,$02,$05,$03,$01,$00,$00,$ff,$ff,$00,$00
	.word 0,0, stray, stray, stray, nmi, 0, stray
	.word 0,0, stray, 0, stray, stray, start, stray
