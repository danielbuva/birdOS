# SPDX-License-Identifier: GPL-2.0-or-later
"""Emit original LoROM controller witness, with a full-height bar per button."""
import struct


def le16(n):
    return struct.pack("<H", n)


def build():
    code=bytearray()
    rom=bytearray([255])*32768
    data_position=0x1000
    def emit(*b): code.extend(b)
    def write(a,v): emit(0xa9,v,0x8d,*le16(a))
    def put(data):
        nonlocal data_position
        pos=data_position;data_position+=len(data)
        assert data_position<0x7fc0
        rom[pos:data_position]=data
        return pos+0x8000
    def dma(data,dest,mode=0):
        a=put(data)
        for r,v in ((0x4300,mode),(0x4301,dest),(0x4302,a&255),(0x4303,a>>8),(0x4304,0),(0x4305,len(data)&255),(0x4306,len(data)>>8),(0x420b,1)):write(r,v)
    def vram(address,data):
        write(0x2116,address&255);write(0x2117,address>>8);dma(data,0x18,1)
    emit(0x78,0xd8,0x18,0xfb,0xc2,0x10,0xe2,0x20,0xa2,0xff,0x1f,0x9a,0x4b,0xab)
    write(0x2100,0x8f)
    # Manual serial reads, no interrupts. Only BG1 in mode 3, 8-bit pixels.
    for a in (0x4200,0x420c,0x420d,0x2106,0x210b,0x2123,0x2124,0x2125,0x212a,0x212b,0x212d,0x212e,0x212f,0x2130,0x2131,0x2133):write(a,0)
    write(0x2105,3);write(0x2107,0x40)
    for a in (0x210d,0x210e):
        write(a,0);write(a,0)
    write(0x2115,0x80)
    # Fourteen uniform 8bpp tiles, indices 0–13. Each plane byte is 00/ff.
    tiles=bytearray()
    for t in range(14):
        for p in range(0,8,2):
            for y in range(8):
                tiles.extend(255 if (t>>bit)&1 else 0 for bit in (p,p+1))
    vram(0,tiles)
    row=[1+x//2 if x<24 else 13 if x in (26,27) else 0 for x in range(32)]
    vram(0x4000,b"".join(le16(t) for t in row*32))
    write(0x2121,0)
    dma(b"".join(le16(0 if i==13 else 0x7fff) for i in range(14)),0x22)
    write(0x212c,1)
    write(0x2100,0x0f)

    # Wait for fresh VBlank. Read the twelve standard joypad bits after
    # strobing 4016 (1 then 0), using only bit zero of each serial word.
    # Set CGRAM index 1, then write black (pressed) or white per bit.
    loop=0x8000+len(code)
    emit(0x2c,0x12,0x42,0x30,0xfb,0x2c,0x12,0x42,0x10,0xfb)
    write(0x4016,1);write(0x4016,0);write(0x2121,1)
    emit(0xa2,12,0) # LDX #12
    read=0x8000+len(code)
    emit(0xad,0x16,0x40,0x29,1)
    emit(0xf0,10) # BEQ unpressed (skip black LDA/STA/STA and BRA)
    # black: both bytes zero. Must load zero, not retain the pressed bit
    emit(0xa9,0,0x8d,0x22,0x21,0x8d,0x22,0x21,0x80,10)
    # white: low byte ff, high 7f
    emit(0xa9,0xff,0x8d,0x22,0x21,0xa9,0x7f,0x8d,0x22,0x21)
    emit(0xca)
    rel=read-(0x8000+len(code)+2)
    assert -128<=rel<=127
    emit(0xd0,rel&255)
    emit(0x4c,*le16(loop))
    assert len(code)<0x1000
    rom[:len(code)]=code
    rom[0x7fc0:0x7fd5]=b"CA4 JOYPAD WITNESS   "
    rom[0x7fd5:0x7fdc]=bytes((0x20,0,5,0,1,0,0))
    for o in range(0x7fe0,0x8000,2):rom[o:o+2]=le16(loop)
    rom[0x7ffc:0x7ffe]=le16(0x8000)
    rom[0x7fdc:0x7fe0]=bytes(4)
    total=(sum(rom)+510)&65535
    rom[0x7fdc:0x7fe0]=le16(total^65535)+le16(total)
    assert len(rom)==32768 and sum(rom)&65535==total
    return bytes(rom)
