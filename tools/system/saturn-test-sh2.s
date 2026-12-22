! birdOS Saturn sound test, SH-2 side: a boot ROM of our own, no Sega code.
! Runs a table of {op, address, value, count} from ROM 0x4000 and writes
! everything it reads, and where each interrupt found it, to a log in work RAM.
	.section .text
	.org 0
	.long start, 0x06002000, start, 0x06002000
	.org 0x100			! 0x40 VBlank-IN
	.long vblank
	.org 0x118			! 0x46 sound request
	.long request
	.org 0x200
start:	mov.l	log,r13
	mov.l	table,r14
	mov	#0,r12
	mov	#0,r0
	ldc	r0,sr			! take interrupts
next:	mov.l	@r14+,r0
	mov.l	@r14+,r1		! address
	mov.l	@r14+,r2		! value
	mov.l	@r14+,r3		! count
	add	#1,r12
	shll2	r0
	mov.l	jumps,r4
	mov.l	@(r0,r4),r4
	jmp	@r4
	nop
	.align 2
log:	.long 0x06010000
table:	.long 0x4000
jumps:	.long ops

again:	mov	r1,r14			! 0: go on at address
	bra	next
	nop
w8:	mov.b	r2,@r1			! 1, 2, 3: write value count times
	dt	r3
	bf	w8
	bra	next
	nop
w16:	mov.w	r2,@r1
	dt	r3
	bf	w16
	bra	next
	nop
w32:	mov.l	r2,@r1
	dt	r3
	bf	w32
	bra	next
	nop
r8:	mov.b	@r1,r0			! 4, 5, 6: read count times, log each
	bsr	note
	nop
	dt	r3
	bf	r8
	bra	next
	nop
r16:	mov.w	@r1,r0
	bsr	note
	nop
	dt	r3
	bf	r16
	bra	next
	nop
r32:	mov.l	@r1,r0
	bsr	note
	nop
	dt	r3
	bf	r32
	bra	next
	nop
wait:	dt	r3			! 7: spin
	bf	wait
	bra	next
	nop
poll:	mov.w	@r1,r0			! 8: until a bit of value shows, count at most
	tst	r2,r0
	bf	seen
	dt	r3
	bf	poll
seen:	bsr	note
	nop
	bsr	note
	mov	r3,r0
	bra	next
	nop
copy:	mov.l	@r2+,r0			! 9: count longs from value to address
	mov.l	r0,@r1
	add	#4,r1
	dt	r3
	bf	copy
	bra	next
	nop
copy16:	mov.w	@r2+,r0			! 10: count words, reading each back
	mov.w	r0,@r1
	mov.w	@r1,r0
	bsr	note
	add	#2,r1
	dt	r3
	bf	copy16
	bra	next
	nop
	.align 2
ops:	.long again, w8, w16, w32, r8, r16, r32, wait, poll, copy, copy16

note:	mov.l	r0,@r13			! keeps r0
	add	#4,r13
	mov.l	r1,@-r15
	mov	r13,r1
	shlr16	r1
	mov.l	r0,@-r15
	mov	r1,r0
	and	#1,r0
	cmp/eq	#1,r0
	bt	1f
	mov.l	log2,r13		! wrap after 64 KiB
1:	mov.l	@r15+,r0
	mov.l	@r15+,r1
	rts
	nop

vblank:	mov.l	r0,@-r15
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	vlog,r1
	mov.l	@r1,r2			! frames
	add	#1,r2
	mov.l	r2,@r1
	mov.l	monitor,r0
	mov.w	@r0,r2			! CA/SGC/EG of the watched slot
	mov.l	r2,@(4,r1)
	mov.l	mailbox,r0
	mov.l	@(4,r0),r2
	mov.l	r2,@(8,r1)
	mov.l	r12,@(12,r1)		! which op it interrupted
	mov.l	r3,@(16,r1)		! and how far into it
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	mov.l	@r15+,r0
	rte
	nop
request:
	mov.l	r0,@-r15
	mov.l	r1,@-r15
	mov.l	r2,@-r15
	mov.l	rlog,r1
	mov.l	@r1,r2
	add	#1,r2
	mov.l	r2,@r1
	mov	#63,r0
	and	r0,r2
	shll2	r2
	shll2	r2
	add	r2,r1
	mov.l	pending,r0
	mov.w	@r0,r2			! MCIPD
	mov.l	r2,@(16,r1)
	mov.l	r12,@(20,r1)
	mov.l	r3,@(24,r1)
	add	#2,r0
	mov.w	r2,@r0			! clear them: MCIRE
	mov.l	@r15+,r2
	mov.l	@r15+,r1
	mov.l	@r15+,r0
	rte
	nop
	.align 2
log2:	.long 0x06010000
vlog:	.long 0x06003000
rlog:	.long 0x06004000
monitor: .long 0x25b00408
mailbox: .long 0x25a00800
pending: .long 0x25b0042c
