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


def variants(name, source):
    """Return z80asm or GNU as source for each named variant."""
    if name == "gb":
        return {"stereo": _stereo(source)}
    if name == "gba":
        return {"switch": _switch(source), "tiles": _tiles(source),
                "waits": _arm(source, False), "work": _arm(source, True)}
    raise ValueError(f"Unknown system {name!r}")
