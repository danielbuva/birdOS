# SPDX-License-Identifier: CC0-1.0
"""Generate original test assets and assemble a standalone cartridge."""
import pathlib
import struct
import subprocess

MODES = {"mono2": 0, "color2": 0x80, "color4-planar": 0xC0, "color4-packed": 0xE0}
HERE = pathlib.Path(__file__).resolve().parent

def pixels(tile, n):
    for y in range(8):
        for x in range(8):
            if tile == 0:
                c = 0
            elif tile == 1:
                c = (x + 3*y) % n
            elif tile == 2:
                c = 0 if x == y or (x+y == 7) else (1+(2*x+y)%(n-1))
            else:
                c = 0 if (x+y)%4 == 0 else 1+(x+2*y)%(n-1)
            yield c

def tiles(mode):
    n = 16 if mode >= 0xC0 else 4
    result = bytearray()
    for tile in range(4):
        p = list(pixels(tile, n))
        for y in range(8):
            row = p[y*8:y*8+8]
            if mode == 0xE0:
                result.extend((row[x]<<4)|row[x+1] for x in range(0, 8, 2))
            else:
                for bit in range(4 if n==16 else 2):
                    result.append(sum(((c>>bit)&1) << (7-x) for x,c in enumerate(row)))
    return bytes(result)

def maps():
    a, b = [], []
    for y in range(32):
        for x in range(32):
            flip = ((x % 2)<<14)|((y % 2)<<15)
            a.append((1 if (x+y)%3 else 2)|flip)
            b.append((2|flip if 8<=x<=12 and 4<=y<=7 else 0)|(4<<9))
    return struct.pack("<1024H", *a), struct.pack("<1024H", *b)

def sprites():
    # low-priority sprite inside foreground; high-priority with both flips;
    # high-priority sprite outside foreground, all use transparent palette 12.
    return b"".join(struct.pack("<HBB", attr, y, x) for attr,y,x in (
        (3|(4<<9),41,72),
        (3|(4<<9)|0x2000|0xc000,49,84),
        (3|(4<<9)|0x2000,20,20),
    ))

def colors():
    return struct.pack("<256H", *((i%4*5)<<8 | (i//4*5)<<4 | (p%16)
        for p in range(16) for i in range(16)))

def build(mode, folder, assembler, objcopy):
    folder.mkdir()
    a,b = maps()
    for f, data in {"map1.bin":a,"map2.bin":b,"sprites.bin":sprites(),
                    "tiles.bin":tiles(mode),"colors.bin":colors()}.items():
        (folder/f).write_bytes(data)
    subprocess.run([assembler,"--32","--defsym",f"MODE={mode}",str(HERE/"video.s"),"-o","video.o"],
                   cwd=folder,check=True)
    subprocess.run([objcopy,"-O","binary","-j",".text","video.o","video.bin"],cwd=folder,check=True)
    bank=(folder/"video.bin").read_bytes()
    assert len(bank)==65536 and bank[-16:-11]==bytes.fromhex("ea000000f0")
    rom=bytearray(bytes(65536)+bank)
    rom[-2:] = struct.pack("<H",sum(rom[:-2]) & 0xffff)
    return bytes(rom)
