@ clang --target=armv4t-none-eabi -c gba.s, text at $080000C0. The battery memory takes bytes only.
        .arm
start:  mov     r0, #0x04000000
        mov     r1, #0x0400
        orr     r1, r1, #3              @ mode 3, background 2
        strh    r1, [r0]
        mov     r4, #0x0E000000
        add     r5, r4, #0x1000
        ldr     r1, =0x44524942         @ "BIRD"
        mov     r0, #0
        bl      read
        cmp     r2, r1
        beq     known
        mov     r2, #0
        mov     r3, #0x8000
clear:  subs    r3, r3, #1
        strb    r2, [r4, r3]
        bne     clear
        mov     r2, r1
        mov     r0, #0
        bl      write
known:  mov     r0, #4
        bl      read
        add     r2, r2, #1
        bl      write
        mov     r0, #8
        bl      read
        mov     r7, r2
picture:
        mov     r8, #0x04000000
p0:     ldrh    r0, [r8, #6]
        cmp     r0, #160
        beq     p0
p1:     ldrh    r0, [r8, #6]
        cmp     r0, #160
        bne     p1
        add     r7, r7, #1
        mov     r2, r7
        mov     r0, #8
        bl      write
        and     r0, r7, #255
        add     r3, r5, r0, lsl #4
        eor     r2, r7, r7, lsr #8
        mov     r1, #16
fill:   strb    r2, [r3], #1
        subs    r1, r1, #1
        bne     fill
        mov     r2, r7
        mov     r0, #12
        bl      write
        mov     r0, #0x06000000
        mov     r1, #0x100              @ a stripe of the picture changes, so no two are the same
colour: strh    r7, [r0], #2
        subs    r1, r1, #1
        bne     colour
        b       picture
read:   add     r6, r4, r0
        ldrb    r2, [r6]
        ldrb    r3, [r6, #1]
        orr     r2, r2, r3, lsl #8
        ldrb    r3, [r6, #2]
        orr     r2, r2, r3, lsl #16
        ldrb    r3, [r6, #3]
        orr     r2, r2, r3, lsl #24
        bx      lr
write:  add     r6, r4, r0
        strb    r2, [r6]
        mov     r3, r2, lsr #8
        strb    r3, [r6, #1]
        mov     r3, r2, lsr #16
        strb    r3, [r6, #2]
        mov     r3, r2, lsr #24
        strb    r3, [r6, #3]
        bx      lr
        .pool
        .ascii  "SRAM_V113\0\0\0"
