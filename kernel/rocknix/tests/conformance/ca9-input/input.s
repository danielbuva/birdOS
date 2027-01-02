# SPDX-License-Identifier: CC0-1.0
# Original 80186-compatible WonderSwan keypad matrix witness.
.code16
.section .text
.global start
.macro port address, value
 movb $\value,%al
 outb %al,$\address
.endm
.macro scan selector, address
 movb $\selector,%al
 outb %al,$0xb5
 nop
 nop
 nop
 nop
 inb $0xb5,%al
 movb %al,%bl
 movw $\address,%di
 movw $4,%cx
.Lscan\@:
 xorw %ax,%ax
 shrb $1,%bl
 adcw $0,%ax
 stosw
 loop .Lscan\@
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
.if MODE
 port 0x60,MODE
.endif
 port 0x07,0x21
 port 0x10,0
 port 0x11,0
 port 0x01,0
 xorw %ax,%ax
 movw $0x800,%di
 movw $1024,%cx
 rep stosw
 movw $0x2000,%di
 movw $8,%cx
 rep stosw
 movw $0xffff,%ax
 movw $8,%cx
 rep stosw
 # Persistent visible anchor: tile column 2, row 2.
 movw $1,%es:0x884
.if MODE
 movw $0xfff,%es:0xfe00
 movw $0,%es:0xfe06
.else
 port 0x1c,0x50
 port 0x1d,0xfa
 port 0x1e,0
 port 0x1f,0
 movw $0x3210,%ax
 outw %ax,$0x20
.endif
 port 0x00,1
 port 0x14,1
scan:
 # Observe one complete scan per frame, update during vertical blank.
active:
 inb $0x02,%al
 cmpb $144,%al
 jae active
blank:
 inb $0x02,%al
 cmpb $144,%al
 jb blank
 # Rows 4, 7, 10; consecutive tiles at columns 4..7.
 scan 0x10,0x908
 scan 0x20,0x9c8
 scan 0x40,0xa88
 port 0xb5,0
 jmp scan
.org 65520
.byte 0xea,0,0,0,0xf0,0,0
.if MODE
.byte 1
.else
.byte 0
.endif
.byte 0,0,0,0,4,0,0,0
