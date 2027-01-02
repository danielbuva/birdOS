#!/usr/bin/env python3
# SPDX-License-Identifier: CC0-1.0
"""Original Mega Drive Mode V graphics fixtures and independent pixel oracle."""
import hashlib
import struct
from pathlib import Path

HEIGHT = 224
PALETTE = ((0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255),
           (255, 255, 0), (0, 255, 255), (255, 0, 255), (255, 255, 255))
# Color extremes avoid implementation-specific intermediate DAC/gamma values.
COLORS = tuple(PALETTE[(n + 2*p) % 8] for p in range(4) for n in range(16))
SCENES = (("h32-full", 256, 0, False), ("h40-full", 320, 0, False),
          ("h32-cell", 256, 2, False), ("h40-line", 320, 3, False),
          ("h32-columns", 256, 0, True), ("h40-columns", 320, 0, True))


def pattern(tile, x, y):
    if tile == 0:
        return 0
    if tile == 1:
        return 1 + ((x // 4) ^ (y // 4))
    if tile == 2:
        return (x + 2*y) % 4
    if tile == 3:
        return 3 + (x // 4)
    if tile == 4:
        return 0 if (x+y) % 4 == 0 else 5
    return 1 + ((tile + x + 3*y) % 6)


def plane_entry(layer, col, row):
    if layer == 'A':
        return (2 if (col+row) % 3 else 0, 1, bool(col & 1), bool(row & 1), bool(col & 2))
    if layer == 'B':
        return (1, 0, bool(row & 1), bool(col & 1), bool(row & 2))
    return (3, 2, bool(col & 1), False, True)


def sprites():
    # All 16 valid 1..4 cell width × height combinations; nonoverlapping.
    return [(8+60*(i % 4), 40+44*(i // 4), 1+i % 4, 1+i // 4,
             5+16*i, 3, bool(i & 1), bool(i & 2), bool(i & 4)) for i in range(16)]


def hshift(mode, columns, y, plane):
    if columns:
        return 0  # no fractional horizontal shift in column V-scroll case
    group = y if mode == 3 else y//8 if mode == 2 else 0
    return (group % 9) + (3 if plane == 'A' else 1)


def vshift(columns, x, plane):
    group = x//16 if columns else 0
    return (group*3 + (1 if plane == 'A' else 6)) % 16


def attribute(entry):
    tile, pal, hf, vf, priority = entry
    return tile | (hf << 11) | (vf << 12) | (pal << 13) | (priority << 15)


class Cartridge:
    def __init__(self):
        self.code = bytearray()

    def op(self, fmt, *values):
        self.code.extend(struct.pack('>'+fmt, *values))

    def move_w(self, value, address):
        self.op('HHI', 0x33fc, value, address)

    def move_l(self, value, address):
        self.op('HII', 0x23fc, value, address)

    def reg(self, reg, value):
        self.move_w(0x8000 | reg << 8 | value, 0xc00004)

    def data(self, kind, address, words):
        cmd = ((address & 0x3fff) << 16) | (address >> 14) | ((kind & 3) << 30) | ((kind & 0x3c) << 2)
        self.move_l(cmd, 0xc00004)
        for value in words:
            self.move_w(value, 0xc00000)

    def finish(self):
        self.op('H', 0x60fe)  # bra.s to itself; static frame
        rom = bytearray(131072)
        struct.pack_into('>II', rom, 0, 0xfffffc, 0x200)
        for i in range(2, 64):
            struct.pack_into('>I', rom, i*4, 0x200 + len(self.code) - 2)
        def field(off, size, s):
            rom[off:off+size] = s.encode('ascii').ljust(size, b' ')
        field(0x100, 16, 'SEGA MEGA DRIVE')
        field(0x110, 16, '(C)BIRDOS 2027')
        field(0x120, 48, 'ORIGINAL VDP WITNESS')
        field(0x150, 48, 'ORIGINAL VDP WITNESS')
        field(0x180, 14, 'GM 00000000-00')
        field(0x190, 16, 'J')
        struct.pack_into('>IIII', rom, 0x1a0, 0, len(rom)-1, 0xff0000, 0xffffff)
        field(0x1f0, 16, 'JUE')
        assert 0x200+len(self.code) < len(rom)
        rom[0x200:0x200+len(self.code)] = self.code
        struct.pack_into('>H', rom, 0x18e, sum(v[0] for v in struct.iter_unpack('>H', rom[0x200:])) & 0xffff)
        return bytes(rom)


def build(scene):
    _, width, mode, columns = scene
    c = Cartridge()
    c.op('HH', 0x46fc, 0x2700) # MOVE.W #$2700,SR; interrupt-free static fixture
    # The console's normal cartridge initialization is version-dependent.
    c.op('HIHHH', 0x1039, 0xa10001, 0x0200, 0x000f, 0x670a)
    c.move_l(0x53454741, 0xa14000) # documented console VDP initialization marker
    c.op('HI', 0x3039, 0xc00004) # MOVE.W VDP status,D0 resets command latch
    regs = [4, 4, 0x30, 0x2c, 7, 0x68, 0, 0, 0, 0, 0xff,
            mode | (4 if columns else 0), 0x81 if width == 320 else 0,
            0x3c, 0, 2, 1, 0, 4, 0, 0, 0, 0, 0]
    for n,v in enumerate(regs):
        c.reg(n, v)
    c.data(3, 0, [((b//255)*14 << 8) | ((g//255)*14 << 4) | ((r//255)*14) for r,g,b in COLORS])
    tiles = []
    for tile in range(261):
        for y in range(8):
            for x in (0, 4):
                tiles.append(sum(pattern(tile,x+i,y) << (12-i*4) for i in range(4)))
    c.data(1, 0, tiles)
    for layer,address in [('A',0xc000), ('B',0xe000)]:
        c.data(1,address,[attribute(plane_entry(layer,col,row)) for row in range(32) for col in range(64)])
    c.data(1,0xb000,[attribute(plane_entry('W',col,row)) for row in range(32) for col in range(64 if width==320 else 32)])
    # H-scroll table has one A/B word pair per scanline; cell mode reads row*8.
    c.data(1,0xf000,[hshift(mode,columns,y,p) for y in range(256) for p in ('A','B')])
    c.data(5,0,[vshift(columns,x*16,p) for x in range(20) for p in ('A','B')])
    sat = []
    for i,(x,y,w,h,t,p,hf,vf,pr) in enumerate(sprites()):
        sat.extend([y+128, (w-1)<<10 | (h-1)<<8 | (i+1 if i<15 else 0), attribute((t,p,hf,vf,pr)), x+128])
    c.data(1,0xd000,sat)
    c.reg(1,0x44) # enable display only after initialization
    return c.finish()


def oracle(scene):
    """Coordinate-space rendering; never reads generated instructions/VRAM."""
    _,width,mode,columns = scene
    out=bytearray()
    # Priority ordering, increasing: backdrop, B low, A low, S low, B high, A high, S high.
    for y in range(HEIGHT):
        for x in range(width):
            rank,color=0,COLORS[0]
            for layer in ('B','A'):
                window=layer=='A' and y<32
                sx=x if window else (x-hshift(mode,columns,y,layer))%512
                sy=y if window else (y+vshift(columns,x,layer))%256
                t,p,hf,vf,pr=plane_entry('W' if window else layer,sx//8,sy//8)
                tx,ty=sx%8,sy%8
                value=pattern(t,7-tx if hf else tx,7-ty if vf else ty)
                r=(4 if pr else 1)+(layer=='A')
                if value and r>rank:
                    rank,color=r,COLORS[16*p+value]
            for ox,oy,w,h,t,p,hf,vf,pr in sprites():
                dx,dy=x-ox,y-oy
                if not (0<=dx<w*8 and 0<=dy<h*8):
                    continue
                dx=8*w-1-dx if hf else dx
                dy=8*h-1-dy if vf else dy
                v=pattern(t+(dx//8)*h+dy//8,dx%8,dy%8)
                if v:
                    if (6 if pr else 3)>rank:
                        color=COLORS[p*16+v]
                    break
            out.extend(color)
    return f'P6\n{width} {HEIGHT}\n255\n'.encode()+out


def check_header(rom):
    assert len(rom)==131072 and rom[0x100:0x104]==b'SEGA'
    assert struct.unpack_from('>II',rom,0)==(0xfffffc,0x200)
    assert struct.unpack_from('>H',rom,0x18e)[0]==sum(x[0] for x in struct.iter_unpack('>H',rom[0x200:]))&0xffff


def digest(data):
    return hashlib.sha256(data).hexdigest()
