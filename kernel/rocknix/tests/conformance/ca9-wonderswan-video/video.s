# SPDX-License-Identifier: CC0-1.0
# Original 80186-compatible WonderSwan cartridge scene.
.code16
.section .text
.global start
.macro port address, value
 movb $\value, %al
 outb %al, $\address
.endm
.macro copy first, last, target
 movw $(\first-start), %si
 movw $\target, %di
 movw $((\last-\first)/2), %cx
 rep movsw
.endm
start:
 cli
 cld
 xorw %ax, %ax
 movw %ax, %ss
 movw $0x1ff0, %sp
 movw %ax, %es
 pushw %cs
 popw %ds
 # Display disabled while scene data is copied.
 port 0x00,0
 port 0x14,0
 port 0xb2,0
.if MODE
 port 0x60,MODE
.endif
 port 0x07,0x21
 port 0x04,0x0c
 port 0x05,0
 port 0x06,3
 port 0x10,37
 port 0x11,139
 port 0x12,0
 port 0x13,0
 port 0x08,67
 port 0x09,35
 port 0x0a,99
 port 0x0b,60
 port 0x01,0
 copy map1,map1end,0x800
 copy map2,map2end,0x1000
 copy sprites,spritesend,0x1800
.if MODE == 0xC0 || MODE == 0xE0
 copy tiles,tilesend,0x4000
.else
 copy tiles,tilesend,0x2000
.endif
.if MODE
 copy colors,colorsend,0xfe00
.else
 # LUT shades 0,5,10,15 (0 bright), remaining values unused.
 port 0x1c,0x50
 port 0x1d,0xfa
 port 0x1e,0
 port 0x1f,0
 movw $0x3210,%ax
 outw %ax,$0x20
 movw $0x1320,%ax
 outw %ax,$0x28
 movw $0x2130,%ax
 outw %ax,$0x38
.endif
 port 0x15,4
 # Screen 1, Screen 2, sprites; 2's inside-window mode.
 port 0x00,0x27
 port 0x14,1
stay:
 jmp stay
.balign 2
map1:
.incbin "map1.bin"
map1end:
map2:
.incbin "map2.bin"
map2end:
sprites:
.incbin "sprites.bin"
spritesend:
tiles:
.incbin "tiles.bin"
tilesend:
colors:
.incbin "colors.bin"
colorsend:
.org 65520
 # Final 16-byte footer: reset far jump to F000:0000; no SRAM, no RTC.
.byte 0xea,0,0,0,0xf0,0,0
.if MODE
.byte 1
.else
.byte 0
.endif
.byte 0,0,0,0,4,0,0,0
