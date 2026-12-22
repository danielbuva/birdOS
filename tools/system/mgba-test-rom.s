@ birdOS mGBA comparison ROM. Generated for this test; no third-party code.
@ Plays two PSG channels and Direct Sound A from a ROM table, renders to VRAM
@ from a Thumb loop in ROM with prefetch on, and stores the loop count of
@ every frame to EWRAM 0x02000000 + 4*frame.
    .syntax unified
    .arm
    .section .text
    .global _start
_start:
    b start
    .space 0xBC - 4          @ header (logo, title, etc. left zero)
    .byte 0x96               @ fixed value at 0xB2 handled below
    .balign 4
config:                      @ at 0xC0: SOUNDBIAS resolution (0..3), patched per build
    .word 0
start:
    ldr r0, =0x04000000
    ldr r1, =0x4317          @ WAITCNT as most games set it, prefetch on
    ldr r2, =0x04000204
    strh r1, [r2]
    ldr r1, =0x0403          @ mode 3, BG2
    strh r1, [r0]
    mov r1, #0x80            @ SOUNDCNT_X master enable
    strh r1, [r0, #0x84]
    ldr r1, =0xFF77
    strh r1, [r0, #0x80]     @ SOUNDCNT_L
    ldr r1, =0x0B06
    strh r1, [r0, #0x82]     @ SOUNDCNT_H: PSG 100%, DSA 100% L+R, timer 0, reset
    ldr r3, =config
    ldr r3, [r3]
    lsl r3, r3, #14
    orr r3, r3, #0x200
    strh r3, [r0, #0x88]     @ SOUNDBIAS
    ldr r1, =0xF780
    strh r1, [r0, #0x62]     @ SOUND1CNT_H
    ldr r1, =0x86D6
    strh r1, [r0, #0x64]     @ SOUND1CNT_X
    ldr r1, =0xF700
    strh r1, [r0, #0x78]     @ SOUND4CNT_L
    ldr r1, =0x8052
    strh r1, [r0, #0x7C]     @ SOUND4CNT_H
    ldr r2, =0x040000BC
    ldr r1, =samples
    str r1, [r2]             @ DMA1SAD
    ldr r1, =0x040000A0
    str r1, [r2, #4]         @ DMA1DAD = FIFO_A
    ldr r1, =0xB640
    strh r1, [r2, #10]       @ DMA1CNT_H: enable, FIFO timing, 32-bit, repeat, dest fixed
    ldr r2, =0x04000100
    ldr r1, =0xFC00          @ timer 0 at 16384 Hz
    strh r1, [r2]
    mov r1, #0x80
    strh r1, [r2, #2]
    ldr r0, =loop
    bx r0
    .ltorg

    .thumb
    .thumb_func
loop:
    ldr r4, =0x04000006      @ VCOUNT
    ldr r5, =0x02000000      @ per-frame counts
    movs r6, #0              @ frame index
    movs r7, #0              @ loop count this frame
    ldr r1, =0x06000000      @ VRAM pointer
    movs r2, #0
    movs r3, #0              @ last VCOUNT
1:
    strh r2, [r1]
    adds r1, #2
    adds r2, #3
    ldr r0, =0x06012C00
    cmp r1, r0
    blt 2f
    ldr r1, =0x06000000
2:
    adds r7, #1
    ldrh r0, [r4]
    cmp r0, #160
    bne 3f
    cmp r3, #160
    beq 3f
    lsls r0, r6, #2
    str r7, [r5, r0]
    adds r6, #1
    movs r7, #0
    movs r0, #160
3:
    adds r3, r0, #0
    b 1b
    .ltorg

    .balign 4
samples:                     @ 1 MiB generated below by the build script
