# SPDX-License-Identifier: GPL-2.0-or-later
"""Extra Game Boy and Game Boy Advance programs using the Frame sources."""


def _once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Expected one copy of {old!r} in the Frame source")
    return source.replace(old, new)


def _stereo(source):
    # Run the wave channel at its two shortest periods. Change the noise
    # register width on each group of eight frames and restart every four.
    source = _once(source, "and 0fh\n\tjr nz,quiet", "and 3\n\tjr nz,quiet")
    source = _once(source, "ld a,b\n\tdefb 0e0h,1dh\n\tld a,86h", """ld a,c
	and 4
	rrca
	rrca
	cpl
	defb 0e0h,1dh
	ld a,87h""")
    source = _once(source, "and 57h", "and 8")
    # Exchange left and right halfway down the picture. Include both
    # one-sided and completely silent stretches between bursts.
    source = _once(source, "line:\tpush af", """line:	push af
	defb 0f0h,25h
	defb 0cbh,37h
	defb 0e0h,25h""")
    source = _once(source, "quiet:\tpop hl", """quiet:	ld a,c
	rrca
	rrca
	rrca
	and 7
	ld c,a
	ld b,0
	ld hl,routes
	add hl,bc
	ld a,(hl)
	defb 0e0h,25h
	pop hl""")
    return source + "\nroutes:\tdefb 0ffh,4bh,0b4h,0fh,0f0h,0,55h,0aah\n"


def _switch(source):
    # Keep the interrupts and both DMA channels running. Use scratch space
    # above the frame counters and beyond the line scroll table. Show the
    # last completed arithmetic result as a palette entry on each frame.
    source = _once(source, "mov r1, #0x05000000\n\tstrh r0, [r1]", """mov r1, #0x05000000
	strh r0, [r1]
	ldr r7, [r5, #0x28]
	strh r7, [r1, #2]""")
    return _once(source, """1:	ldr r0, [r1]
	add r0, #1
	str r0, [r1]
	mul r0, r0
	b 1b""", """	ldr r6, =0x02000400
	ldr r0, [r1]
	add r0, #1
	str r0, [r1]
	mov r3, #3
	and r3, r0
	ldr r2, [r1, r3]
	mov r4, #31
	and r4, r0
	ror r2, r4
	mul r2, r0
	str r2, [r1, #4]
	strh r2, [r6, #2]
	strb r2, [r6, #1]
	ldrh r5, [r6, #2]
	ldrb r3, [r6, #1]
	eor r3, r5
	asr r2, r2, #7
	cmp r3, r2
	adc r5, r2
	sbc r2, r5
	bcs 1f
	mvn r2, r2
1:	stmia r6!, {r0, r2, r3, r5}
	mov r8, r5
	ldr r7, =arm_work
	bx r7
	.pool
	.arm
arm_work:
	ldmdb r6!, {r0, r2, r3, r5}
	ldrsh r7, [r1, #5]
	mla r2, r3, r7, r2
	tst r0, #1
	eorne r2, r2, r8, ror r4
	str r2, [r1, #8]
	ldr r7, =idle+1
	bx r7""")


def _tiles(source):
    # Overlap 32x32 sprites with both flips and all four priorities.
    # The original interrupt still moves sprite zero with the pad.
    source = _once(source, "ldr r0, =0x4317", """mov r0, #0x07000000
	ldr r1, =grid
	mov r6, #96
1:	ldmia r1!, {r2, r3}
	stmia r0!, {r2, r3}
	subs r6, r6, #1
	bne 1b
	ldr r0, =0x4317""")
    source = _once(source, "strh r0, [r4, #0x12]", """strh r0, [r4, #0x12]
	mov r7, #0x1f00
	tst r0, #8
	orrne r7, r7, #0x80		@ alternate 16 and 256 colors
	strh r7, [r4, #8]""")
    source += "\n\t.balign 4\ngrid:\n"
    for i in range(96):
        y = (28 * (i // 16) - 6) & 255
        x = (16 * (i % 16) - 8) & 511
        position = 0x8000 | ((i >> 1 & 3) << 12) | x
        tile = ((i >> 2 & 3) << 4) | ((i & 3) << 10) | ((i & 15) << 12)
        source += f"\t.hword {y}, {position}, {tile}, 0\n"
    return source


def _arm(source, ram):
    # One ARM loop with two placements. Use the ordinary frame interrupt,
    # line DMA and sound. Put the last result in the background palette.
    source = _once(source, "mov r1, #0x05000000\n\tstrh r0, [r1]", """mov r1, #0x05000000
	strh r0, [r1]
	ldr r7, [r5, #0x28]
	strh r7, [r1, #2]""")
    start = source.index("\tldr r0, =idle+1")
    end = source.index("irq:\tpush", start)
    loop = """	ldr r1, =0x03000020
	ldr r2, =0x02000800
	mov r10, #0x01000000
	bx r8
	.pool
work:	ldr r0, [r1]
	adds r0, r0, #1
	str r0, [r1]
	and r3, r0, #3
	ldr r4, [r1, r3]
	eor r4, r4, r0, ror r3
	str r4, [r2, r3]
	ldr r5, [r2, r3]
	cmp r4, r5
	adcne r4, r4, r5
	rsbeq r4, r4, r0
	tst r0, #255
	ldreq r4, [r10]
	str r4, [r1, #8]
"""
    if ram:
        # Copy this position-independent loop into both work RAMs. Switch
        # between them each time through. All literals stay outside the loop.
        setup = """	ldr r8, =0x03000400
	mov r5, r8
	eor r6, r5, #0x01000000
	adr r7, work
	mov r0, #(work_end-work)/4
copy:	ldr r3, [r7], #4
	str r3, [r5], #4
	str r3, [r6], #4
	subs r0, r0, #1
	bne copy
"""
        loop += """	eor r8, r8, #0x01000000
	bx r8
work_end:
"""
    else:
        # Visit all three cartridge wait regions. Change the sequential
        # waits and prefetch enable bit in the interrupt on every frame.
        setup = """	ldr r8, =work
	mov r9, r8
"""
        loop += """	tst r0, #31
	bne work
	add r8, r8, #0x02000000
	cmp r8, #0x0e000000
	movhs r8, r9
	bx r8
"""
        source = _once(source, "\tstr r0, [r5]\n\tstrh r0, [r4, #0x12]", """	str r0, [r5]
	mov r7, r0, lsl #2
	bic r7, r7, #0x8000
	tst r0, #1
	orrne r7, r7, #0x4000
	strh r7, [r6, #4]
	strh r0, [r4, #0x12]""")
    return source[:start] + setup + loop + source[end:]


def _game(source):
    # What a game's own code looks like: small Thumb functions in the cartridge that
    # save registers and call each other, objects in the large work RAM, a sound mixer
    # and a block copy in ARM code in the small one, divisions by the BIOS, and a rest
    # until the next picture. Every 16th picture unpacks data byte by byte: the slowest.
    start = source.index("\tldr r0, =idle+1")
    end = source.index("irq:\tpush", start)
    program = """	ldr r0, =0x03000800		@ the ARM part goes to the small work RAM
	adr r1, fast
	mov r2, #(fast_end-fast)/4
1:	ldr r3, [r1], #4
	str r3, [r0], #4
	subs r2, r2, #1
	bne 1b
	ldr r0, =game+1
	bx r0
	.pool
fast:	push {r4-r11, lr}		@ mix four voices of 176 samples: r0 voices, r1 out
	mov r2, #0
voice:	ldmia r0!, {r3, r4, r5, r6}	@ start, position, step, volume
	mov r7, r1
	mov r8, #176
1:	add lr, r3, r4, lsr #8
	ldrsb r9, [lr]
	add r4, r4, r5
	bic r4, r4, #0x00200000
	cmp r2, #0
	ldrneh r10, [r7]
	moveq r10, #0
	mla r11, r9, r6, r10
	movs r9, r11, asr #6
	mvnmi r9, r9
	strh r11, [r7], #2
	subs r8, r8, #1
	bne 1b
	str r4, [r0, #-12]
	add r2, r2, #1
	cmp r2, #4
	bne voice
	mov r8, #16			@ then copy 512 bytes in the large work RAM
	ldr r0, copy_from
	add r1, r0, #0x1000
2:	ldmia r0!, {r2-r7, r9, r10}
	stmia r1!, {r2-r7, r9, r10}
	subs r8, r8, #1
	bne 2b
	pop {r4-r11, lr}
	bx lr
copy_from:	.word 0x02004000
fast_end:
	.thumb
game:	ldr r7, =0x02008000		@ 40 objects of 16 bytes
	mov r6, #0
1:	lsl r0, r6, #4
	add r0, r0, r7
	mov r1, r6
	mul r1, r6
	strh r1, [r0]
	strh r6, [r0, #2]
	mov r1, #3
	and r1, r6
	sub r1, #1
	strh r1, [r0, #4]
	strb r6, [r0, #6]
	str r7, [r0, #8]
	add r6, #1
	cmp r6, #40
	bne 1b
	ldr r0, =0x03001000		@ the voices
	ldr r1, =samples
	mov r2, #0
2:	str r1, [r0]
	lsl r3, r2, #9
	str r3, [r0, #4]
	mov r3, #200
	add r3, r3, r2
	str r3, [r0, #8]
	str r2, [r0, #12]
	add r0, #16
	add r2, #1
	cmp r2, #4
	bne 2b
picture:	ldr r4, =0x03001080	@ one round for each picture
	ldr r0, [r4]
	add r0, #1
	str r0, [r4]
	mov r5, #0
	ldr r6, =0x02008000
3:	mov r0, r6
	mov r1, r5
	bl object
	add r6, #16
	add r5, #1
	cmp r5, #40
	bne 3b
	ldr r0, =0x03001000
	ldr r1, =0x03001100
	ldr r2, =0x03000800
	bl call_r2
	mov r5, #6
4:	ldr r0, [r4]
	lsl r0, r0, #7
	add r0, r5
	mov r1, r5
	add r1, #3
	swi 6
	ldr r2, [r4, #4]
	eor r2, r0
	add r2, r1
	str r2, [r4, #4]
	sub r5, #1
	bne 4b
	ldr r0, [r4]
	lsl r0, r0, #28
	bne 5f
	bl unpack
5:	ldr r0, [r4, #4]
	ldr r1, =0x05000002
	strh r0, [r1]
	swi 5
	b picture
call_r2:	bx r2
object:	push {r4-r7, lr}		@ move one object and write its sprite
	mov r7, r8
	push {r7}
	mov r4, r0
	mov r8, r1
	ldrh r5, [r4]
	mov r0, #4
	ldrsh r6, [r4, r0]
	add r5, r5, r6
	mov r0, r5
	ldr r1, =0x000001ff
	bl limit
	strh r0, [r4]
	cmp r0, r5
	beq 6f
	neg r6, r6
	strh r6, [r4, #4]
6:	ldrb r0, [r4, #6]
	add r0, #1
	cmp r0, #48
	blo 7f
	mov r0, #0
	ldrh r1, [r4, #2]
	add r1, #7
	strh r1, [r4, #2]
7:	strb r0, [r4, #6]
	lsr r0, r0, #4
	lsl r0, r0, #2
	ldrh r2, [r4, #2]
	mov r1, #0x7f
	and r2, r1
	mov r7, r8
	lsl r7, r7, #3
	ldr r1, =0x03001600
	add r1, r1, r7
	strh r2, [r1]
	strh r5, [r1, #2]
	strh r0, [r1, #4]
	ldr r2, [r4, #8]
	ror r2, r0
	adc r2, r5
	str r2, [r4, #8]
	pop {r3}
	mov r8, r3
	pop {r4-r7, pc}
limit:	cmp r0, r1
	bls 8f
	mov r0, r1
8:	cmp r0, #0
	bge 9f
	mov r0, #0
9:	bx lr
	.pool
unpack:	push {r4-r6, lr}		@ 6,000 bytes from the cartridge, some repeated
	ldr r0, =samples
	ldr r1, =0x02010000
	ldr r2, =6000
	mov r4, #0
10:	ldrb r3, [r0]
	add r0, #1
	lsr r5, r3, #6
	bcs 11f
	strb r3, [r1]
	add r1, #1
	add r4, r4, r3
	b 12f
11:	sub r6, r1, #3
	ldrb r6, [r6]
	eor r6, r3
	strb r6, [r1]
	add r1, #1
12:	sub r2, #1
	bne 10b
	ldr r0, =0x03001084
	ldr r1, [r0]
	add r1, r1, r4
	str r1, [r0]
	pop {r4-r6, pc}
	.pool
	.arm
"""
    return source[:start] + program + source[end:]


def variants(name, source):
    """Return z80asm or GNU as source for each named variant."""
    if name == "gb":
        return {"stereo": _stereo(source)}
    if name == "gba":
        return {"switch": _switch(source), "tiles": _tiles(source),
                "waits": _arm(source, False), "work": _arm(source, True), "game": _game(source)}
    raise ValueError(f"Unknown system {name!r}")
