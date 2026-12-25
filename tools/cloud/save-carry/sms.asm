; params 0x100: nb, size/256, base hi, mode(0 sega ram, 1 93c46)
	org 0
	di
	im 1
	jp start
	defs 38h-$
	ei
	reti
	defs 66h-$
	retn
	defs 100h-$
nb:	defb 1
sizeh:	defb 20h
baseh:	defb 80h
mode:	defb 0
start:	ld sp,0dff0h
	ld hl,0c000h
	ld bc,400h
clr:	ld (hl),0
	inc hl
	dec bc
	ld a,b
	or c
	jr nz,clr
	ld a,(mode)
	or a
	call nz,eload
	ld b,0
	call bank
	call first
	ld a,(hl)
	cp 35h
	jp nz,fresh
	inc l
	ld a,(hl)
	cp 3ah
	jp nz,fresh
	inc l
	ld e,(hl)
	ld b,0
vbank:	call bank
	call first
	ld l,4
vloop:	call pat
	cp (hl)
	jr nz,bad
	inc hl
	call atend
	jr nz,vloop
	inc b
	ld a,(nb)
	cp b
	jr nz,vbank
	ld a,0a5h
	jr verdict
bad:	ld (0c004h),a
	ld a,(hl)
	ld (0c005h),a
	ld (0c006h),hl
	ld a,0eeh
verdict:	ld (0c000h),a
	inc e
	ld a,e
	and 0fh
	ld e,a
	jr store
fresh:	ld a,5ah
	ld (0c000h),a
	ld e,1
store:	ld b,0
sbank:	call bank
	call first
	ld l,4
sloop:	call pat
	ld (hl),a
	inc hl
	call atend
	jr nz,sloop
	inc b
	ld a,(nb)
	cp b
	jr nz,sbank
	ld b,0
	call bank
	call first
	ld (hl),35h
	inc l
	ld (hl),3ah
	inc l
	ld (hl),e
	ld a,(mode)
	or a
	call nz,estore
	xor a
	ld (0fffch),a
	ld a,e
	ld (0c001h),a
	ld a,77h
	ld (0c002h),a
stop:	jr stop
first:	ld a,(baseh)
	ld h,a
	ld l,0
	ret
atend:	push bc		; z when hl at end of the bank
	ld a,(baseh)
	ld b,a
	ld a,(sizeh)
	or a
	jr nz,ae1
	ld a,l		; 128 bytes
	cp 80h
	pop bc
	ret
ae1:	add a,b
	cp h
	pop bc
	ret
pat:	push hl		; (l xor h*7)+gen+bank*3 ; the last 16 of a page run ff
	ld a,l
	and 70h
	cp 70h
	jr nz,p1
	ld a,0ffh
	pop hl
	ret
p1:	ld a,h
	add a,a
	add a,h
	add a,b
	add a,b
	add a,b
	xor l
	add a,e
	pop hl
	ret
bank:	ld a,(mode)
	or a
	ret nz
	ld a,b
	add a,a
	add a,a
	or 8
	ld (0fffch),a
	ret
; --- 93c46
line:	ld (8000h),a
	ret
bit1:	; send carry
	push af
	ld a,4
	adc a,0
	push af
	call line
	pop af
	or 2
	call line
	and 0fdh
	call line
	pop af
	ret
sel:	xor a
	call line
	ld a,4
	call line
	ret
send8:	ld c,8		; a = opcode+address after a start bit
s8a:	rlca
	call bit1
	dec c
	jr nz,s8a
	ret
eon:	ld a,8
	ld (0fffch),a
	ret
eload:	call eon
	ld hl,0c100h
	ld d,0
el1:	call sel
	scf
	call bit1
	ld a,80h
	or d
	call send8
	ld b,16
el2:	ld a,6
	call line
	ld a,4
	call line
	ld a,(8000h)
	rrca		; bit 0 to carry
	push hl
	ld hl,(0c300h)
	rl l
	rl h
	ld (0c300h),hl
	pop hl
	djnz el2
	ld a,(0c300h)
	ld (hl),a
	inc hl
	ld a,(0c301h)
	ld (hl),a
	inc hl
	inc d
	ld a,d
	cp 64
	jr nz,el1
	xor a
	call line
	ret
estore:	call eon
	call sel
	scf
	call bit1
	ld a,30h
	call send8
	ld hl,0c100h
	ld d,0
es1:	call sel
	scf
	call bit1
	ld a,40h
	or d
	call send8
	inc hl
	ld a,(hl)
	call send8
	dec hl
	ld a,(hl)
	call send8
	inc hl
	inc hl
	inc d
	ld a,d
	cp 64
	jr nz,es1
	xor a
	call line
	ret
