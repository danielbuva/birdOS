; birdOS test cartridge, Master System (Sega mapper, battery RAM). z80asm syntax.
; Vblank: scroll, palette, sprites, pad, three tones and noise, a battery count on every
; pad change and every 16th picture. Line interrupt: changes the scroll mid-frame.
	org 0
	di
	im 1
	ld sp,0dff0h
	jp start
	defs 38h-$
	push af
	in a,(0bfh)
	rlca
	jr c,vblank
	ld a,(0c000h)			; line interrupt
	out (0bfh),a
	ld a,88h
	out (0bfh),a
	pop af
	ei
	reti
	defs 66h-$
	retn
vblank:	push bc
	push hl
	xor a				; no horizontal scroll at the top
	out (0bfh),a
	ld a,88h
	out (0bfh),a
	ld hl,0c000h
	inc (hl)
	ld a,(hl)
	and 7fh
	out (0bfh),a
	ld a,89h			; vertical scroll
	out (0bfh),a
	ld a,1
	out (0bfh),a
	ld a,0c0h
	out (0bfh),a
	ld a,(hl)
	and 3fh
	out (0beh),a			; one color
	in a,(0dch)
	cpl
	ld b,a
	ld a,(0c001h)
	cp b
	jr nz,write
	ld a,(hl)
	and 0fh
	jr nz,same
write:	ld a,b
	ld (0c001h),a
	ld a,8
	ld (0fffch),a			; battery RAM at 8000
	ld hl,8000h
	inc (hl)
	inc l
	ld (hl),b
	xor a
	ld (0fffch),a
same:	ld a,(0c002h)
	add a,b
	ld (0c002h),a
	ld c,a
	xor a				; sprite table at 3F00: y, then x and tile
	out (0bfh),a
	ld a,7fh
	out (0bfh),a
	ld a,60h
	out (0beh),a
	ld a,80h
	out (0bfh),a
	ld a,7fh
	out (0bfh),a
	ld a,c
	out (0beh),a
	ld a,b
	out (0beh),a
	ld a,(0c000h)			; tones follow the frame count and the pad
	and 0fh
	or 80h
	out (7fh),a
	ld a,b
	and 3fh
	or 4
	out (7fh),a
	ld a,(0c000h)
	rrca
	rrca
	and 0fh
	or 90h
	out (7fh),a
	ld a,(0c000h)
	and 0fh
	or 0a0h
	out (7fh),a
	ld a,9
	out (7fh),a
	ld a,0b4h
	out (7fh),a
	ld a,(0c000h)
	and 7
	or 0e0h
	out (7fh),a
	ld a,0f6h
	out (7fh),a
	pop hl
	pop bc
	pop af
	ei
	reti
start:	xor a
	ld (0fffch),a
	ld hl,0c000h
	ld b,16
ram:	ld (hl),a
	inc l
	djnz ram
	ld hl,regs
	ld b,22
	ld c,0bfh
	otir
	xor a
	out (0bfh),a
	ld a,40h
	out (0bfh),a
	ld hl,3800h			; tiles
fill:	ld a,l
	xor h
	out (0beh),a
	dec hl
	ld a,h
	or l
	jr nz,fill
	ld hl,700h			; map
map:	ld a,l
	out (0beh),a
	xor a
	nop
	dec hl
	ld a,h
	or l
	jr nz,map
	ld a,0				; palette
	out (0bfh),a
	ld a,0c0h
	out (0bfh),a
	ld b,32
pal:	ld a,b
	add a,a
	xor b
	and 3fh
	out (0beh),a
	djnz pal
	ei
idle:	halt
	ld hl,0c008h
	inc (hl)
	jr idle
regs:	defb 16h,80h,0e0h,81h,0ffh,82h,0ffh,83h,0ffh,84h,0ffh,85h,0fbh,86h
	defb 0,87h,0,88h,0,89h,50h,8ah
	defs 7ff0h-$
	defb "TMR SEGA",0,0,0,0,0,0,0,4ch
