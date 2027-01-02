# SPDX-License-Identifier: CC0-1.0
"""Original cartridge source-local TLCS-900/H encoder (no external assets)."""
import struct

LOAD = 0x200000
ENTRY = 0x40
SIZE = 512 * 1024
TILES = (256, 257, 258, 259)


def tile_pixels(n, x, y):
    if n == 256:
        return 0
    if n == 257:
        return 1 + (x + 2 * y) % 3
    if n == 258:
        return 0 if x < 4 else 2 + y % 2
    return 1 if x == y else 3 if 2 <= x < 6 else 0


def word(x):
    return struct.pack('<H', x)


class Program:
    def __init__(self):
        self.code = bytearray()

    def ld8(self, a, v):
        # F1 = direct 16-bit destination; 00 = byte immediate.
        self.code += b'\xf1' + word(a) + bytes((0, v))

    def ld16(self, a, v):
        self.code += b'\xf1' + word(a) + b'\x02' + word(v)

    def bit7(self, a, set_bit):
        self.code += b'\xf1' + word(a) + bytes((0xbf if set_bit else 0xb7,))

    def wait_vblank(self):
        # Wait for old VBlank to end, then next VBlank to begin. C1 =
        # direct byte source, 21 = LD A,(nn); C9 CC = AND A,imm.
        for cond in (0x6e, 0x66):   # JR NZ / JR Z
            start = len(self.code)
            self.code += b'\xc1\x10\x80\x21\xc9\xcc\x40'
            self.code += bytes((cond, (start - (len(self.code) + 2)) & 255))
        # normal watchdog service, not disabling it
        self.code += b'\x08\x6f\x4e'

    def finish(self):
        # Polling loop uses no flash or BIOS interrupt-table writes.
        self.code += b'\x08\x6f\x4e\x68\xfb'  # JR T to watchdog service


def writes(color, front):
    yield (1, 0x8002, 0)
    yield (1, 0x8003, 0)
    yield (1, 0x8004, 160)
    yield (1, 0x8005, 152)
    yield (0, 0x8012, 0)  # clear inversion only
    yield (1, 0x8020, 0)
    yield (1, 0x8021, 0)
    yield (0, 0x8030, front == 2)
    for address, value in ((0x8032,253),(0x8033,251),(0x8034,13),(0x8035,9)):
        yield (1,address,value)
    # Clear every sprite's position and priority instead of relying on boot RAM.
    for i in range(64):
        for j in range(4):
            yield (1,0x8800+4*i+j,0)
    if color:
        for start, colors in ((0x8280,(0,0x00f,0x0f0,0xf00)),
                              (0x8300,(0,0xff0,0xf0f,0x0ff)),
                              (0x8200,(0,0xfff,0x888,0x800))):
            for i, value in enumerate(colors):
                yield (2,start+2*i,value)
        for i in range(64):
            yield (1,0x8c00+i,0)
    else:
        # The monochrome chip has two lookup tables per plane, three visible
        # entries; use palette 0 only. Never access the color-only palette RAM.
        for start, values in ((0x8108,(1,3,5)),(0x8110,(2,4,6)),(0x8100,(7,2,4))):
            for i,value in enumerate(values,1):
                yield (1,start+i,value)
    for tile in TILES:
        for y in range(8):
            pattern = 0
            for x in range(8):
                pattern = (pattern << 2) | tile_pixels(tile,x,y)
            yield (2, 0xa000+tile*16+2*y, pattern)
    for y in range(32):
        for x in range(32):
            address = 2*(32*y+x)
            yield (2,0x9000+address,257 | (x%2)*0x8000 | (y%2)*0x4000)
            yield (2,0x9800+address,258 if (x+y)%3==0 else 256)
    # One sprite in front, one between the planes and one behind both.
    for i,(x,y,flags) in enumerate(((45,47,0x98),(80,84,0x50),(120,110,0x08))):
        for j,v in enumerate((3, flags|1,x,y)):
            yield (1,0x8800+4*i+j,v)


def cartridge(color,front):
    p=Program()
    for i,(size,addr,val) in enumerate(writes(color,front)):
        if i%32==0:
            p.wait_vblank()
        if size==0:
            p.bit7(addr,val)
        elif size==1:
            p.ld8(addr,val)
        else:
            p.ld16(addr,val)
    p.finish()
    header=bytearray(64)
    # Historical file-format identification string, not a claim of endorsement
    # or licensing of this original diagnostic by SNK.
    header[:28]=b' LICENSED BY SNK CORPORATION'
    struct.pack_into('<IHBB',header,0x1c,LOAD+ENTRY,0,0,0x10 if color else 0)
    header[0x24:0x30]=f'BIRD CA8 {front}'.ljust(12).encode('ascii')
    image=bytes(header)+p.code
    assert len(image)<SIZE
    return image+b'\xff'*(SIZE-len(image))
