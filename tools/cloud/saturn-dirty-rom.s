! Original SH-2 ordinary high-work-RAM invalidation diagnostic. No Sega ROM.
! Run a four-opcode high RAM subroutine, change ordinary and delay-slot
! opcodes via byte/word writes, check each returned result before continuing.
! The code and witness are outside the existing sound fixture's log range.
	.align 2
dirty_probe:
	sts.l pr,@-r15
	mov.l r0,@-r15
	mov.l r8,@-r15
	mov.l r9,@-r15
	mov.l dirty_code,r8
	mov.l dirty_words,r9
	mov.l @r9+,r0
	mov.l r0,@r8
	mov.l @r9,r0
	mov.l r0,@(4,r8)
	jsr @r8
	nop
	cmp/eq #3,r0
	bf dirty_fail
	mov #2,r0
	mov.b r0,@(3,r8)
	jsr @r8
	nop
	cmp/eq #4,r0
	bf dirty_fail
	mov.l dirty_alias,r9
	mov.w dirty_add3,r0
	mov.w r0,@(6,r9)
	jsr @r8
	nop
	cmp/eq #6,r0
	bf dirty_fail
	mov.l dirty_witness,r8
	mov.l dirty_ok,r0
	mov.l r0,@r8
	mov.l @(4,r8),r0
	add #1,r0
	mov.l r0,@(4,r8)
	mov.l @r15+,r9
	mov.l @r15+,r8
	mov.l @r15+,r0
	lds.l @r15+,pr
	rts
	nop
dirty_fail:
	mov.l dirty_witness,r8
	mov #-1,r0
	mov.l r0,@r8
	bra dirty_fail
	nop
	.align 2
dirty_code: .long 0x06030000
dirty_alias: .long 0x26030000
dirty_witness: .long 0x06031000
dirty_ok: .long 0x12345678
dirty_words: .long dirty_data
dirty_data: .word 0xe001,0x7001,0x000b,0x7001
dirty_add3: .word 0x7003
