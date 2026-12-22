@ birdOS test cartridge, Game Boy Advance (battery RAM). GNU as, ARM7TDMI.
@ Vblank interrupt: scroll, palette, sprite, pad, three PSG channels, a battery count on
@ every pad change and every 16th picture. Line DMA bends the picture. Direct Sound
@ plays a looped table.
	.arm
	.text
	.global _start
_start:	b start
	.space 0xa0 - 4
	.ascii "BIRDFRAME\0\0\0"
	.ascii "ABFE00"
	.byte 0x96
	.space 0xc0 - 0xb3
start:	ldr r0, =0x03007f00
	mov sp, r0
	mov r4, #0x04000000
	ldr r1, =0x03007ffc
	ldr r0, =irq
	str r0, [r1]
	mov r5, #0x03000000
	mov r0, #0
	mov r1, #64
1:	str r0, [r5], #4
	subs r1, r1, #1
	bne 1b
	mov r5, #0x03000000
	mov r0, #0x06000000		@ tiles and maps from one pattern
	mov r1, #0x8000
	mov r2, #0
1:	eor r3, r2, r2, lsr #5
	strh r3, [r0], #2
	add r2, r2, #0x11
	subs r1, r1, #1
	bne 1b
	ldr r0, =0x06010000
	mov r1, #0x400
1:	strh r1, [r0], #2
	subs r1, r1, #1
	bne 1b
	mov r0, #0x05000000
	mov r1, #0x200
1:	add r2, r1, r1, lsl #6
	strh r2, [r0], #2
	subs r1, r1, #1
	bne 1b
	mov r0, #0x07000000		@ hide the sprites
	mov r1, #128
	mov r2, #0x200
1:	str r2, [r0], #8
	subs r1, r1, #1
	bne 1b
	ldr r0, =0x4317
	ldr r1, =0x04000204
	strh r0, [r1]
	ldr r0, =0x1f00			@ BG0, map at 0xf800
	strh r0, [r4, #8]
	ldr r0, =0x1f04
	strh r0, [r4, #10]
	mov r0, #0x80
	str r0, [r4, #0x84]
	ldr r0, =0x0b06ff77
	str r0, [r4, #0x80]
	add r6, r4, #0xb0
	ldr r0, =0x02000000		@ DMA 0: horizontal scroll on every line
	str r0, [r6]
	add r0, r4, #0x10
	str r0, [r6, #4]
	ldr r0, =samples		@ DMA 1: Direct Sound
	str r0, [r6, #12]
	add r0, r4, #0xa0
	str r0, [r6, #16]
	ldr r0, =0xb6400004
	str r0, [r6, #20]
	add r6, r4, #0x100
	ldr r0, =0x0080fc00
	str r0, [r6]
	mov r0, #8
	strh r0, [r4, #4]
	add r6, r4, #0x200
	mov r0, #1
	strh r0, [r6]
	strh r0, [r6, #8]
	ldr r0, =0x1340
	strh r0, [r4]
	ldr r0, =idle+1
	bx r0
	.pool
	.thumb
idle:	ldr r1, =0x03000020		@ work between interrupts
1:	ldr r0, [r1]
	add r0, #1
	str r0, [r1]
	mul r0, r0
	b 1b
	.pool
	.arm
irq:	push {r4-r9, lr}
	mov r4, #0x04000000
	mov r5, #0x03000000
	add r6, r4, #0x200
	ldrh r0, [r6, #2]
	strh r0, [r6, #2]
	ldr r1, =0x03007ff8
	strh r0, [r1]
	ldr r0, [r5]
	add r0, r0, #1
	str r0, [r5]
	strh r0, [r4, #0x12]
	mov r1, #0x05000000
	strh r0, [r1]
	mov r1, #0x02000000		@ the scroll table for the lines
	mov r2, #160
1:	add r3, r0, r2, lsr #3
	strh r3, [r1], #2
	subs r2, r2, #1
	bne 1b
	add r6, r4, #0xb0
	strh r2, [r6, #10]
	ldr r3, =0xa2400001
	mov r1, #0x02000000
	str r1, [r6]
	str r3, [r6, #8]
	add r6, r4, #0x100		@ restart the table every 64 pictures
	tst r0, #63
	bne 2f
	add r7, r4, #0xb0
	strh r2, [r7, #22]
	ldr r1, =samples
	str r1, [r7, #12]
	ldr r1, =0xb6400004
	str r1, [r7, #20]
2:	ldrh r1, [r6, #0x30]
	mvn r1, r1
	and r1, r1, #0xff
	ldr r2, [r5, #4]
	cmp r1, r2
	bne 5f
	tst r0, #15
	bne 3f
5:	str r1, [r5, #4]
	mov r2, #0x0e000000
	ldrb r3, [r2]
	add r3, r3, #1
	strb r3, [r2]
	strb r1, [r2, #1]
3:	ldr r2, [r5, #8]		@ a sprite moves while a key is down
	add r2, r2, r1
	str r2, [r5, #8]
	mov r3, #0x07000000
	mov r7, #0x50
	strh r7, [r3]
	and r7, r2, #0xff
	orr r7, r7, #0x4000
	strh r7, [r3, #2]
	strh r1, [r3, #4]
	add r7, r0, r1
	and r7, r7, #0xff
	orr r7, r7, #0x500
	strh r7, [r4, #0x6c]		@ channel 2 pitch
	tst r0, #15
	bne 4f
	mov r7, #0x1d
	strh r7, [r4, #0x60]
	ldr r7, =0xf380
	strh r7, [r4, #0x62]
	add r7, r0, #0x8500
	strh r7, [r4, #0x64]
	ldr r7, =0xa540
	strh r7, [r4, #0x68]
	ldr r7, =0x8600
	strh r7, [r4, #0x6c]
	ldr r7, =0xf100
	strh r7, [r4, #0x78]
	and r7, r0, #0x57
	orr r7, r7, #0x8000
	strh r7, [r4, #0x7c]
4:	pop {r4-r9, lr}
	bx lr
	.pool
	.ascii "SRAM_V113\0\0\0"
	.balign 4
samples:
	.set i, 0
	.rept 18000
	.byte ((i * 7) ^ (i >> 4)) & 0x7f
	.set i, i + 1
	.endr
