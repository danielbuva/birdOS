/* SPDX-License-Identifier: GPL-2.0-or-later */
.syntax unified
.arm
.section .gba_header,"ax",%progbits
.global _start
_start:
    b entry
    /* No proprietary bootstrap logo or BIOS bytes are included. */
    .space 156, 0
    .ascii "BIRDAUDTEST "
    .ascii "BRDA"
    .ascii "00"
    .byte 0x96, 0, 0
    .space 7, 0
    .byte 0, 0
    .space 2, 0
.section .text.entry,"ax",%progbits
entry:
    mov r0,#0xd3
    msr cpsr_c,r0
    ldr sp,=0x03007f00
    bl gba_main
1:  b 1b
