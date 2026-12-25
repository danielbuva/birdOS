/* SPDX-License-Identifier: GPL-2.0-or-later */
.syntax unified
.arm
.section .start,"ax"
.global _start
_start:
    msr cpsr_c, #0xd2
    ldr sp, =0x0380ff80
    msr cpsr_c, #0xdf
    ldr sp, =0x0380f000
    ldr r0, =__bss_start
    ldr r1, =__bss_end
    mov r2, #0
1:  cmp r0, r1
    strlo r2, [r0], #4
    blo 1b
    bl arm7_main
2:  b 2b
