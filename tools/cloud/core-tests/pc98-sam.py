#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate original PC-98 D88 and SAM Coupe MGT diagnostic disks.

No ROM, firmware, OS, graphics or music is bundled: only authored machine
instructions and empty sectors. The draw loop and tone are deliberately small.
Usage: python3 pc98-sam.py OUTPUT_DIRECTORY
See pc98-sam.md for exact source evidence and remaining execution gates.
"""
import argparse
import struct
from pathlib import Path


class Program:
    """Small checked relative-branch builder; emit readable instruction groups."""
    def __init__(self):
        self.data = bytearray()
        self.labels = {}
        self.branches = []

    def emit(self, *values):
        self.data.extend(values)

    def label(self, name):
        if name in self.labels:
            raise ValueError(f"duplicate label: {name}")
        self.labels[name] = len(self.data)

    def jump(self, op, label):
        self.emit(op, 0)
        self.branches.append((len(self.data) - 1, label))

    def finish(self):
        for off, label in self.branches:
            delta = self.labels[label] - off - 1
            if not -128 <= delta <= 127:
                raise ValueError(f"branch out of range: {label}")
            self.data[off] = delta & 255
        return bytes(self.data)


def pc98_code():
    p = Program()
    e = p.emit

    def mov16(op, value):
        e(op, value & 255, value >> 8)

    def ym(reg, val):
        mov16(0xba, 0x188)  # mov dx,0188h, YM address
        e(0xb0, reg, 0xee, 0x42, 0x42)  # mov al,reg; out dx,al; inc dx twice
        e(0xb0, val, 0xee)  # mov al,val; out dx,al

    e(0xfa, 0x0e, 0x1f)  # cli; push cs; pop ds
    e(0x31, 0xc0, 0x8e, 0xd0)  # xor ax,ax; mov ss,ax
    mov16(0xbc, 0x7c00)  # mov sp,7c00h (not in boot code)
    e(0xfb, 0xfc)  # sti; cld
    e(0xb4, 0x0c, 0xcd, 0x18)  # BIOS text display on
    # 80x25 text positions, original alternating characters by row.
    mov16(0xb8, 0xa000)
    e(0x8e, 0xc0, 0x31, 0xff)  # mov es,ax; xor di,di
    for row in range(25):
        mov16(0xb9, 80)
        mov16(0xb8, ord('+' if row % 2 == 0 else '.'))
        e(0xf3, 0xab)  # rep stosw
    ym(0, 0x80)  # SSG tone period 384
    ym(1, 1)
    ym(7, 0x3e)  # channel A tone, no noise
    ym(8, 8)  # deliberately moderate amplitude
    ym(15, 0)  # joystick 1
    ym(14, 0)  # select joystick read register below (writes are immaterial)
    e(0xb7, 0xff)  # previous input state BH
    p.label('poll')
    mov16(0xba, 0x188)
    e(0xb0, 14, 0xee, 0x42, 0x42, 0xec, 0x24, 0x10)  # IN AL,DX; A bit (active low)
    e(0x38, 0xf8)  # cmp al,bh
    p.jump(0x74, 'wait')
    e(0x88, 0xc7)  # mov bh,al
    e(0x08, 0xc0)  # or al,al
    p.jump(0x74, 'pressed')
    # White/blue? Attribute bits 5..7 select color; bit 0 makes it visible.
    ym(0, 0x80)
    e(0xb3, 0x61)  # mov bl,61h
    p.jump(0xeb, 'paint')
    p.label('pressed')
    ym(0, 0x20)
    e(0xb3, 0xc1)  # mov bl,c1h
    p.label('paint')
    mov16(0xb8, 0xa200)
    e(0x8e, 0xc0, 0x31, 0xff, 0x31, 0xc0, 0x88, 0xd8)  # ES=A200; DI=0; AX=BL
    mov16(0xb9, 2000)
    e(0xf3, 0xab)  # rep stosw: color changes only on input transition
    p.label('wait')
    e(0xf4)  # hlt until BIOS interrupt; interrupts remain enabled
    p.jump(0xeb, 'poll')
    return p.finish()


def pc98_disk():
    code = pc98_code()
    assert len(code) <= 1024
    # A full conventional 77-cylinder, 2-head, 8x1024 byte 2HD disk.
    # D88 0x2b0 byte header and 16 byte descriptors per sector.
    image = bytearray(0x2b0)
    image[:8] = b'BIRDTEST'
    image[0x1a] = 0x10  # write protect
    image[0x1b] = 0x20  # 2HD
    for cyl in range(77):
        for head in range(2):
            track = cyl * 2 + head
            struct.pack_into('<I', image, 0x20 + track * 4, len(image))
            for sector in range(1, 9):
                # C,H,R,N=3; sector count; MFM, deleted/status/reserved/rpm=0.
                image.extend(struct.pack('<BBBBH8xH', cyl, head, sector, 3, 8, 1024))
                payload = code if track == 0 and sector == 1 else b''
                image.extend(payload.ljust(1024, b'\0'))
    struct.pack_into('<I', image, 0x1c, len(image))
    return bytes(image)


def sam_code():
    p = Program()
    e = p.emit

    def mov16(op, value):
        e(op, value & 255, value >> 8)

    def saa(reg, val):
        mov16(0x01, 0x01ff)  # ld bc,511: SAA1099 address port
        e(0x3e, reg, 0xed, 0x79, 0x05)  # ld a,reg; out (c),a; dec b -> 255
        e(0x3e, val, 0xed, 0x79)  # ld a,val; out (c),a

    e(0xf3)  # di: no dependence on ROM interrupt or stack
    e(0xdb, 0xfb, 0xe6, 0x1f, 0xfe, 2)  # in a,(HMPR); and 31; cp 2
    p.jump(0x28, 'use4')  # jr z
    e(0xfe, 3)
    p.jump(0x28, 'use4')
    e(0x3e, 2)
    p.jump(0x18, 'screen')
    p.label('use4')
    e(0x3e, 4)
    p.label('screen')
    # A/B low memory maps screen pages, leave the high code page alone.
    e(0x5f, 0xf6, 0x20, 0xd3, 0xfa)  # ld e,a; or 32; out (LMPR),a (ROM0 off)
    e(0x7b, 0xf6, 0x60, 0xd3, 0xfc)  # ld a,e; or mode4; out (VMPR),a
    e(0xaf, 0xd3, 0xfe)  # xor a; out border,a (screen on)
    mov16(0x01, 0x00f8)  # LD BC,CLUT index0
    p.label('clut')
    e(0x78, 0x87, 0x87, 0x87, 0xf6, 7, 0xed, 0x79)  # a=b*8|7; out(c),a
    e(0x04, 0x78, 0xfe, 16)  # inc b; ld a,b; cp16
    p.jump(0x20, 'clut')
    mov16(0x21, 0)  # HL screen start
    mov16(0x01, 0x6000)  # 24576 bytes / 128 per row
    p.label('fill')
    e(0x7c, 0xad, 0x77, 0x23, 0x0b, 0x78, 0xb1)  # a=h^l; (hl)=a; hl++; bc--; a=b|c
    p.jump(0x20, 'fill')
    # Moderate channel 0 amplitude; set frequency/octave, tone enable, global enable.
    saa(0, 0x55)
    saa(8, 0x70)
    saa(0x10, 4)
    saa(0x14, 1)
    saa(0x15, 0)
    saa(0x1c, 1)
    e(0x16, 0xff)  # previous state D
    p.label('poll')
    mov16(0x01, 0xeffe)  # joystick 1 (row4) RIGHT -> bit3 (active-low)
    e(0xed, 0x78, 0xe6, 8)
    p.jump(0x28, 'active')
    mov16(0x01, 0xfdfe)  # keyboard A (row1 bit0), alternative real input
    e(0xed, 0x78, 0xe6, 1)
    p.jump(0x28, 'active')
    e(0x3e, 0)
    p.jump(0x18, 'compare')
    p.label('active')
    e(0x3e, 1)
    p.label('compare')
    e(0xba)  # cp d
    p.jump(0x28, 'poll')
    e(0x57, 0xb7)  # ld d,a; or a
    p.jump(0x28, 'idle')
    # Bright contrasting palette slot, border and note when pressed.
    mov16(0x01, 0x07f8)
    e(0x3e, 0x7f, 0xed, 0x79, 0x3e, 7, 0xd3, 0xfe)
    saa(8, 0xa0)
    p.jump(0x18, 'poll')
    p.label('idle')
    mov16(0x01, 0x07f8)
    e(0x3e, 0x3f, 0xed, 0x79, 0xaf, 0xd3, 0xfe)
    saa(8, 0x70)
    p.jump(0x18, 'poll')
    code = p.finish()
    assert len(code) <= 247  # BOOT magic at byte 256, first nine bytes are file header
    return code


def sam_disk():
    # SimCoupe's recognized MGT is 80 cylinders by 2 interleaved sides,
    # 10 sectors of 512 bytes. The ROM reads track 4, side 0, sector 1.
    code = sam_code()
    disk = bytearray(80 * 2 * 10 * 512)
    data = bytearray(512)
    # SAM code file header (type 19), 501 code bytes including harmless padding.
    length = 501
    data[:9] = bytes((19, length & 255, length >> 8, 0, 0x80, 0xff, 0xff, 0, 1))
    data[9:9 + len(code)] = code
    data[256:260] = b'BOOT'
    offset = 4 * 2 * 10 * 512
    disk[offset:offset+512] = data  # final two bytes = end of file (0,0)
    # First directory record, one allocated sector at track 4 sector 1.
    disk[0] = 19
    disk[1:11] = b'BIRDTEST  '
    disk[11:16] = bytes((0, 1, 4, 1, 1))
    disk[236:242] = bytes((1, 0, 0x80, 0, length & 255, length >> 8))
    disk[242:245] = b'\xff\xff\xff'
    return bytes(disk)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, disk in [('pc98.d88', pc98_disk()), ('sam.mgt', sam_disk())]:
        path = args.output_dir / name
        with path.open('xb') as f:
            f.write(disk)
        print(f'{path}: {len(disk)} bytes')


if __name__ == '__main__':
    main()
