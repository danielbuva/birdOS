; generation-counting battery test, Game Boy. Params patched at 0x150..
	org 0
	defs 100h
	nop
	jp start
	defs 150h-$
nb:	defb 1		; 150 banks
sizeh:	defb 20h	; 151 bytes of a bank / 256
mask:	defb 0ffh	; 152
mode1:	defb 0		; 153 MBC1 mode
rtc:	defb 0		; 154
start:	di
	ld sp,0dff0h
	ld hl,0c000h
	xor a
clr:	ld (hl),a
	inc l
	jr nz,clr
	ld hl,0
	ld (hl),0ah
	ld a,(hl)		; dummy
	ld hl,mode1
	ld a,(hl)
	or a
	jr z,nomode
	ld hl,6000h
	ld (hl),1
nomode:	ld b,0
	call bank
	ld hl,mask
	ld c,(hl)
	ld hl,0a000h
	ld a,(hl)
	and c
	ld d,a
	ld a,35h
	and c
	cp d
	jp nz,fresh
	inc l
	ld a,(hl)
	and c
	ld d,a
	ld a,3ah
	and c
	cp d
	jp nz,fresh
	inc l
	ld a,(hl)
	and 0fh
	ld e,a			; e = generation
	ld hl,0c001h
	ld (hl),e
	ld b,0
vbank:	call bank
	ld hl,0a004h
vloop:	call pat		; a = pattern masked
	ld d,a
	ld a,(hl)
	and c
	cp d
	jr nz,bad
	inc hl
	call atend
	jr nz,vloop
	inc b
	ld hl,nb
	ld a,(hl)
	cp b
	jr nz,vbank
	ld a,0a5h
	jr verdict
bad:	ld d,h
	ld a,l
	ld hl,0c003h
	ld (hl),a
	inc l
	ld (hl),d
	inc l
	ld (hl),b
	ld a,0eeh
verdict: ld hl,0c000h
	ld (hl),a
	inc e
	ld a,e
	and 0fh
	ld e,a
	jr store
fresh:	ld hl,0c000h
	ld (hl),5ah
	ld e,1
	ld hl,rtc
	ld a,(hl)
	or a
	jr z,store
	ld hl,6000h		; games latch before they set
	ld (hl),0
	ld (hl),1
	ld b,0ch		; halt, set day 5 10:20:30, go on
	ld a,40h
	call setr
	ld b,8
	ld a,30
	call setr
	ld b,9
	ld a,20
	call setr
	ld b,0ah
	ld a,10
	call setr
	ld b,0bh
	ld a,5
	call setr
	ld b,0ch
	xor a
	call setr
store:	ld b,0
sbank:	call bank
	ld hl,0a004h
sloop:	call pat
	ld (hl),a
	inc hl
	call atend
	jr nz,sloop
	inc b
	ld hl,nb
	ld a,(hl)
	cp b
	jr nz,sbank
	ld b,0
	call bank
	ld hl,0a000h
	ld (hl),35h
	inc l
	ld (hl),3ah
	inc l
	ld (hl),e
	ld hl,rtc
	ld a,(hl)
	or a
	jr z,done
	ld hl,6000h
	ld (hl),0
	ld (hl),1
	ld b,8
	ld de,0c010h
rr:	call bank
	ld hl,0a000h
	ld a,(hl)
	ld (de),a
	inc e
	inc b
	ld a,b
	cp 0dh
	jr nz,rr
done:	ld hl,0c002h
	ld (hl),77h
	ld hl,0
	ld (hl),0
stop:	jr stop
setr:	call bank
	ld hl,0a000h
	ld (hl),a
	ret
bank:	push af
	ld hl,4000h
	ld (hl),b
	pop af
	ret
pat:	ld a,b			; ((l^h) + 17*b + g) & mask
	add a,a
	add a,a
	add a,a
	add a,a
	add a,b
	add a,e
	ld d,a
	ld a,l
	xor h
	add a,d
	and c
	ret
atend:	push de			; z when hl = a000 + size
	push hl
	ld a,h
	sub 0a0h
	ld d,a
	ld hl,sizeh
	ld a,(hl)
	cp d
	pop hl
	pop de
	ret
	defs 8000h-$
