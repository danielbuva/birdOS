# SPDX-License-Identifier: CC0-1.0
# Original WonderSwan timer/scanline witness; no firmware or save operations.
.code16
.section .text
.global start
.macro port address, value
 movb $\value,%al
 outb %al,$\address
.endm
.macro bits addr, field, count
 movw %es:\field,%bx
 movw $\addr,%di
 movw $\count,%cx
.Lword\@:
 xorw %ax,%ax
 shrw $1,%bx
 adcw $0,%ax
 stosw
 loop .Lword\@
.endm
start:
 cli
 cld
 xorw %ax,%ax
 movw %ax,%ss
 movw $0x1ff0,%sp
 movw %ax,%es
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
 port 0x16,158       # ordinary standard 159-line timing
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
 movw $1,%es:0x884   # persistent black anchor, tile (2,2)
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
 port 0xa2,0         # configure standard one-shot blank timers
 movw $0xffff,%ax
 outw %ax,$0xa4      # horizontal reload
 outw %ax,$0xa6      # vertical reload
 port 0xa2,5         # enable HBlank and VBlank countdown
 xorw %bp,%bp
measure:
 # Enter a fresh VBlank, then observe the next full frame without writing
 # display data. Counting transitions between two line-144 observations
 # includes every active and blank line, not just guest loop iterations.
active:
 inb $0x02,%al
 cmpb $144,%al
 jae active
blank:
 inb $0x02,%al
 cmpb $144,%al
 jb blank
 movb %al,%bl
 xorw %dx,%dx
nextline:
 inb $0x02,%al
 cmpb %bl,%al
 je nextline
 incw %dx
 movb %al,%bl
 cmpb $144,%al
 jne nextline
 # One sample per complete measured scan, drawn in the second VBlank.
 movw %dx,%es:0x1800
 inw $0xa8,%ax
 movw %ax,%es:0x1802
 inw $0xaa,%ax
 movw %ax,%es:0x1804
 incw %bp
 movw %bp,%es:0x1806
 xorw %ax,%ax
 inb $0x16,%al
 movw %ax,%es:0x1808 # standard vertical total register readback
 bits 0x908,0x1800,8
 bits 0x9c8,0x1802,16
 bits 0xa88,0x1804,16
 bits 0xb48,0x1806,8
 bits 0xc08,0x1808,8
 jmp measure
.org 65520
.byte 0xea,0,0,0,0xf0,0,0
.if MODE
.byte 1
.else
.byte 0
.endif
.byte 0,0,0,0,4,0,0,0
