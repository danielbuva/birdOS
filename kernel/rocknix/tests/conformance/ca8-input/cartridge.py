# SPDX-License-Identifier: CC0-1.0
"""Original NGP/NGPC input diagnostic, reusing the bounded CA8a emitter."""
import struct
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ca8-ngp-video"))
from build import Program, LOAD, ENTRY, SIZE

# Tile 256 is the background state, 257 is the held-state square, 258 is
# transparent. Separate constant anchor square after the seven button cells.
def setup(color):
    yield 1, 0x8002, 0
    yield 1, 0x8003, 0
    yield 1, 0x8004, 160
    yield 1, 0x8005, 152
    yield 0, 0x8012, 0
    yield 1, 0x8020, 0
    yield 1, 0x8021, 0
    yield 0, 0x8030, 0
    for a in range(0x8032, 0x8036):
        yield 1, a, 0
    for a in range(0x8800, 0x8900):
        yield 1, a, 0
    if color:
        for i, v in enumerate((0, 0, 0xfff, 0)):
            yield 2, 0x8280 + 2*i, v
    else:
        for i,v in enumerate((1,7,1), 1):
            yield 1, 0x8108+i, v
    for tile, row in ((256, 0x5555), (257, 0xaaaa), (258, 0)):
        for y in range(8):
            yield 2, 0xa000 + 16*tile + 2*y, row
    for y in range(32):
        for x in range(32):
            offset = 2*(32*y+x)
            yield 2, 0x9000+offset, 257 if (x,y)==(14,6) else 256
            yield 2, 0x9800+offset, 258


def build(color):
    p=Program()
    for i,(size,addr,val) in enumerate(setup(color)):
        if i%32==0:
            p.wait_vblank()
        if size==0:
            p.bit7(addr,val)
        elif size==1:
            p.ld8(addr,val)
        else:
            p.ld16(addr,val)
    loop=len(p.code)
    p.wait_vblank()
    # Read each ordinary active-high bit of 6F82 and update its tile in
    # normal VBlank. LD A,(n16); AND A,imm; JR Z; immediate tile stores.
    for bit in range(7):
        address=0x9000+2*(6*32+5+bit)
        p.code += b"\xc1\x82\x6f\x21\xc9\xcc" + bytes((1<<bit,))
        p.code += bytes((0x66, 8))
        p.ld16(address,257)
        p.code += bytes((0x68,6))
        p.ld16(address,256)
    p.code += b"\x78"+struct.pack("<h",loop-(len(p.code)+3))  # JRL T
    header=bytearray(ENTRY)
    header[:28]=b' LICENSED BY SNK CORPORATION'
    struct.pack_into('<IHBB',header,0x1c,LOAD+ENTRY,0,0,0x10 if color else 0)
    header[0x24:0x30]=b'BIRD INPUT  '
    image=bytes(header)+p.code
    assert len(image)<SIZE
    return image+b"\xff"*(SIZE-len(image))
