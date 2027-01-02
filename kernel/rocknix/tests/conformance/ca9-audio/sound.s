# SPDX-License-Identifier: CC0-1.0
# Original 80186-compatible WonderSwan PSG diagnostic.
.code16
.section .text
.global start
.macro port address, value
 movb $\value,%al
 outb %al,$\address
.endm
start:
 cli
 cld
 xorw %ax,%ax
 movw %ax,%ss
 movw $0x1ff0,%sp
 movw %ax,%es
 pushw %cs
 popw %ds
 port 0x00,0
 port 0x14,0
 port 0xb2,0
.if COLOR
 port 0x60,0x80
.endif
 # Disable all sound while filling 64 bytes of internal waveform RAM.
 port 0x90,0
 port 0x91,8
 port 0x88,0
 port 0x89,0
 port 0x8a,0
 port 0x8b,0
 port 0x8c,0
 port 0x8d,0
 port 0x8e,0
 port 0x94,0
 port 0x8f,0xff
 movw $(waves-start),%si
 movw $0x3fc0,%di
 movw $32,%cx
 rep movsw
 # Set each channel frequency using independent explicit byte writes.
 port 0x80,0x80
 port 0x81,7
 port 0x82,0x40
 port 0x83,7
 port 0x84,0
 port 0x85,7
 port 0x86,0xc0
 port 0x87,6
.if CHANNEL == 4
 # Noise uses ch4's clock, 128 cycles/step.
 port 0x86,0x80
 port 0x87,7
 port 0x8e,(0x18+TAP)
 port 0x8e,(0x10+TAP)
 port 0x8b,VOLUME
 port 0x90,0x88
.elseif CHANNEL < 4
 port (0x88+CHANNEL),VOLUME
 port 0x90,(1<<CHANNEL)
.endif
stay:
 jmp stay
.balign 2
waves:
 # Four original 50% duty square waves; low sample then high sample.
.rept 4
 .fill 8,1,0x00
 .fill 8,1,0xff
.endr
.org 65520
.byte 0xea,0,0,0,0xf0,0,0,COLOR,0,0,0,0,4,0,0,0
