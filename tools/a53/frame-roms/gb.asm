; birdOS test cartridge, Game Boy (MBC1, 8 KiB battery RAM). z80asm syntax; the
; Game Boy's own instructions are written as bytes. No third-party data.
; Vblank: scroll, palette, sprite, pad, four sound channels, a battery count on every pad
; change and every 16th picture. Line interrupt: moves the picture sideways mid-frame.
	org 0
	defs 40h
	jp vblank
	defs 48h-$
	jp line
	defs 100h-$
	nop
	jp start
	defs 134h-$
	defb "BIRDFRAME",0,0,0,0,0,0,0,0,0,0
	defb 3,0,2,1,0,0,0		; type, ROM, RAM, region, maker, version, checksum
	defs 150h-$
start:	di
	ld sp,0dff0h
	ld a,0ah
	defb 0eah
	defw 0			; open battery RAM
off:	defb 0f0h,44h			; ldh a,(LY)
	cp 145
	jr c,off
	xor a
	defb 0e0h,40h			; LCDC off
	ld hl,8000h
tiles:	ld a,l
	xor h
	rrca
	ld (hl),a
	inc hl
	ld a,h
	cp 9ch
	jr nz,tiles
	ld hl,0fe00h
	xor a
oam:	ld (hl),a
	inc l
	ld a,l
	cp 0a0h
	ld a,0
	jr nz,oam
	ld hl,0c000h
	ld b,16
ram:	ld (hl),a
	inc l
	dec b
	jr nz,ram
	ld a,80h
	defb 0e0h,26h			; sound on
	ld a,77h
	defb 0e0h,24h
	ld a,0ffh
	defb 0e0h,25h
	ld hl,0ff30h
wave:	ld a,l
	add a,a
	add a,a
	add a,l
	ld (hl),a
	inc l
	ld a,l
	cp 40h
	jr nz,wave
	ld a,72
	defb 0e0h,45h			; LYC
	ld a,40h
	defb 0e0h,41h			; its interrupt
	ld a,3
	defb 0e0h,0ffh
	xor a
	defb 0e0h,0fh
	ld a,93h
	defb 0e0h,40h
	ei
idle:	halt
	nop
	ld hl,0c008h			; work between interrupts
	inc (hl)
	jr idle

line:	push af
	defb 0fah
	defw 0c000h
	defb 0e0h,43h			; SCX
	pop af
	defb 0d9h			; reti

vblank:	push af
	push bc
	push hl
	xor a
	defb 0e0h,43h
	ld hl,0c000h
	inc (hl)
	ld a,(hl)
	defb 0e0h,42h			; SCY
	and 3fh
	or 0c0h
	defb 0e0h,47h			; BGP
	ld a,0e4h
	defb 0e0h,48h
	ld a,20h			; directions
	defb 0e0h,0
	defb 0f0h,0
	defb 0f0h,0
	cpl
	and 0fh
	ld b,a
	ld a,10h			; buttons
	defb 0e0h,0
	defb 0f0h,0
	defb 0f0h,0
	defb 0f0h,0
	cpl
	and 0fh
	defb 0cbh,37h			; swap a
	or b
	ld b,a
	defb 0fah
	defw 0c001h
	cp b
	jr nz,write
	ld a,(hl)
	and 0fh
	jr nz,same
write:	ld a,b
	defb 0eah
	defw 0c001h
	ld hl,0a000h
	inc (hl)
	inc l
	ld (hl),a
same:	defb 0fah
	defw 0c002h			; the sprite moves while a key is down
	add a,b
	defb 0eah
	defw 0c002h
	ld hl,0fe00h
	ld (hl),50h
	inc l
	ld (hl),a
	inc l
	ld (hl),b
	defb 0fah
	defw 0c000h
	defb 0e0h,18h			; channel 2 pitch
	ld c,a
	and 0fh
	jr nz,quiet
	ld a,1dh
	defb 0e0h,10h			; channel 1 with a sweep
	ld a,80h
	defb 0e0h,11h
	ld a,0f3h
	defb 0e0h,12h
	ld a,c
	defb 0e0h,13h
	ld a,85h
	defb 0e0h,14h
	ld a,40h
	defb 0e0h,16h
	ld a,0a5h
	defb 0e0h,17h
	ld a,86h
	defb 0e0h,19h
	ld a,80h
	defb 0e0h,1ah			; channel 3
	ld a,20h
	defb 0e0h,1ch
	ld a,b
	defb 0e0h,1dh
	ld a,86h
	defb 0e0h,1eh
	ld a,0f1h
	defb 0e0h,21h			; channel 4
	ld a,c
	and 57h
	defb 0e0h,22h
	ld a,80h
	defb 0e0h,23h
quiet:	pop hl
	pop bc
	pop af
	defb 0d9h
