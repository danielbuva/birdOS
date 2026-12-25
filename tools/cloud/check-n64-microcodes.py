#!/usr/bin/env python3
"""glN64 draws what GLideN64 draws with the graphics programs a few games brought along.

    python3 tools/cloud/check-n64-microcodes.py TREE CORE.so [--pictures FOLDER]

Diddy Kong Racing, Jet Force Gemini, Perfect Dark, Wave Race 64 and Shadows of the Empire
run their own programs on the console's graphics processor, each with its own way to write
corners and triangles. A renderer knows them by a checksum. Here a cartridge of our own
carries four bytes that give that checksum and draws two cubes the way the game would. No
game is needed. Both renderers draw it, on the processor, and the pictures are compared.

TREE is ParaLLEl N64 with our patches (tools/system/cores.sh), with its paraLLEl RDP folder
put back, which GLideN64's build wants. Build there first:

    make -j4 platform=unix HAVE_PARALLEL=0 HAVE_PARALLEL_RSP=0 HAVE_THR_AL=0
    make lrhost_gl
"""
import argparse
import math
import os
import struct
import sys
import tempfile
import zlib
from pathlib import Path

PLACES = [(-50, -50, -50), (50, -50, -50), (50, 50, -50), (-50, 50, -50),
          (-50, -50, 50), (50, -50, 50), (50, 50, 50), (-50, 50, 50)]
COLORS = [(255, 255, 255, 255), (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255),
          (255, 255, 0, 255), (0, 255, 255, 255), (255, 0, 255, 255), (128, 128, 128, 255)]
SIDES = [(4, 5, 6, 7), (1, 0, 3, 2), (0, 4, 7, 3), (5, 1, 2, 6), (7, 6, 2, 3), (0, 1, 5, 4)]
IN_TEXTURE = [(0, 32), (32, 32), (32, 0), (0, 0)]
SUMS = {"diddy": 0x8D91244F, "jet": 0xBDE9D1FB, "dark": 0x1C4F7869, "wave": 0xD17906E2, "shadows": 0x94C4C833}


def program(wanted, begins=b""):
    """4 KB with this CRC-32, as the console's memory lies in the emulator: words turned round."""
    table = []
    for value in range(256):
        for _ in range(8):
            value = value >> 1 ^ (0xEDB88320 if value & 1 else 0)
        table.append(value)
    top = {value >> 24: at for at, value in enumerate(table)}
    data, state = begins.ljust(4092, b"\0"), wanted ^ 0xFFFFFFFF
    for _ in range(4):
        at = top[state >> 24]
        state = ((state ^ table[at]) << 8 | at) & 0xFFFFFFFF
    data += (state ^ zlib.crc32(data) ^ 0xFFFFFFFF).to_bytes(4, "little")
    assert zlib.crc32(data) == wanted
    return b"".join(data[at:at + 4][::-1] for at in range(0, len(data), 4))


def times(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def placed(angle, x, z):
    c, s = math.cos(angle), math.sin(angle)
    return [[c, 0, -s, 0], [0, 1, 0, 0], [s, 0, c, 0], [x, 0, -z, 1]]


def scene(game, at):
    """What to put in the console's memory: the list of commands and all it points to."""
    words = []

    def cmd(first, second=0):
        words.extend((first & 0xFFFFFFFF, second & 0xFFFFFFFF))

    image = 0xFF000000 | 2 << 19 | 319
    cmd(image, at.FB + 0x80000)
    cmd(image, at.FB)
    cmd(0xED000000, 1280 << 12 | 960)                       # the whole screen
    cmd(0xE7000000)
    cmd(0xEF000000 | 1 << 19 | 6 << 9, 0x0F0A4000)
    cmd(0xFCFFFFFF, 0xFFFDF6FB)                             # one colour behind it all
    cmd(0xFA000000, 0x203040FF)
    cmd(0xF6000000 | 1280 << 12 | 960)
    cmd(0xE7000000)
    cmd(0xFC000000 | 0x121824, 0xFF33FFFF)                  # texture times the corners' colours
    cmd(0xFD000000 | 2 << 19, at.TEX)                       # 32x32, 16 bits
    cmd(0xF5000000 | 2 << 19, 7 << 24)
    cmd(0xE6000000)
    cmd(0xF3000000, 7 << 24 | 1023 << 12 | 256)
    cmd(0xE7000000)
    cmd(0xF5000000 | 2 << 19 | 8 << 9, 5 << 14 | 5 << 4)
    cmd(0xF2000000, 124 << 12 | 124)
    cmd(0x03800010, at.VP)
    cmd(0xB6000000, 0xFFFFFFFF)
    cmd(0xBB000001, 0xFFFFFFFF)

    far, near = 2000.0, 10.0
    lens = 1 / math.tan(math.radians(30))
    camera = [[lens * 3 / 4, 0, 0, 0], [0, lens, 0, 0],
              [0, 0, (near + far) / (near - far), -1], [0, 0, 2 * near * far / (near - far), 0]]
    cubes = [placed(.5, -60, 260), placed(-.8, 60, 200)]
    own = {at.UCODE: program(SUMS[game])}

    if game in ("diddy", "jet"):
        # Corners without a place in the texture, which each triangle brings.
        # Each matrix is the whole way to the screen.
        cmd(0xB7000000, 0x204)
        cmd(0xBF000000)
        for k in range(2):
            slot = k << 22 if game == "diddy" else (k + 1) << 16
            cmd(0x01000040 | slot, at.MTX + 64 * k)
            count = 7 if game == "diddy" else 8
            cmd(0x04000000 | count << 19 | 80, at.VTX)
            cmd(0x05000000 | 0xB1 << 16 | 12 * 16, at.VTX + 0x400)
        own[at.MTX] = b"".join(at.matrix(times(cube, camera)) for cube in cubes)
        own[at.VTX] = b"".join(struct.pack(">hhhBBBB", *place, *color) for place, color in zip(PLACES, COLORS))
        own[at.VTX + 0x400] = b"".join(
            struct.pack(">BBBB", 0x40 if side == 4 else 0, *(corners[o] for o in half))
            + b"".join(struct.pack(">hh", IN_TEXTURE[o][0] << 5, IN_TEXTURE[o][1] << 5) for o in half)
            for side, corners in enumerate(SIDES) for half in ((0, 1, 2), (0, 2, 3)))
    else:
        cmd(0xB7000000, 0x2204)
        cmd(0x01030040, at.MTX)
        if game == "dark":
            cmd(0x07000000, at.VTX + 0x600)                 # the list of colours
        for k in range(2):
            cmd(0x01020040, at.MTX + 64 * (k + 1))
            for side in range(6):
                if game == "dark":
                    # Four corners of 12 bytes, then up to four triangles in one command.
                    cmd(0x04000000 | 3 << 20 | 4 * 12, at.VTX + 48 * side)
                    cmd(0xB1000032, 0x2010)
                else:
                    # Behind four others, so that the first number counts too.
                    cmd(0x04000000 | (4 * 5) << 16 | 4 << 9 | (4 * 16 - 1), at.VTX + 64 * side)
                    corner = [(4 + o) * 5 for o in range(4)]
                    cmd(0xB1000000 | corner[0] << 16 | corner[1] << 8 | corner[2],
                        corner[0] << 16 | corner[2] << 8 | corner[3])
        own[at.MTX] = at.matrix(camera) + b"".join(at.matrix(cube) for cube in cubes)
        rows = [(v, *IN_TEXTURE[o]) for corners in SIDES for o, v in enumerate(corners)]
        if game == "dark":
            own[at.VTX] = b"".join(struct.pack(">hhhHhh", *PLACES[v], v * 4, s << 5, t << 5) for v, s, t in rows)
            own[at.VTX + 0x600] = b"".join(struct.pack("BBBB", *color) for color in COLORS)
        else:
            own[at.VTX] = b"".join(struct.pack(">hhhHhhBBBB", *PLACES[v], 0, s << 5, t << 5, *COLORS[v]) for v, s, t in rows)
    cmd(0xE9000000)
    cmd(0xB8000000)
    own[at.DL] = struct.pack(f">{len(words)}I", *words)
    return own


def save(frame, path):
    rows = b"".join(b"\0" + b"".join(frame[at:at + 3][::-1] for at in range(y * 2560, y * 2560 + 2560, 4)) for y in range(480))
    out = b"\x89PNG\r\n\x1a\n"
    for name, data in ((b"IHDR", struct.pack(">IIBBBBB", 640, 480, 8, 2, 0, 0, 0)), (b"IDAT", zlib.compress(rows)), (b"IEND", b"")):
        out += struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    path.write_bytes(out)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at

    host, core = str((word.tree / "lrhost_gl").resolve()), str(word.core.resolve())
    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        os.mkdir(f"{temporary}/sys")
        for game in SUMS:
            cartridge = f"{temporary}/{game}.z64"
            at.cartridge(cartridge, False, f"BIRD {game.upper()}", areas=scene(game, at))
            frames = [at.run(host, core, cartridge, temporary, "opengl", renderer) for renderer in ("gliden64", "gln64")]
            if word.pictures:
                for frame, renderer in zip(frames, ("gliden64", "gln64")):
                    save(frame, word.pictures / f"{game}-{renderer}.png")
            back = frames[0][:3]
            drawn = far = 0
            for pixel in range(0, len(frames[0]), 4):
                a, b = (frame[pixel:pixel + 3] for frame in frames)
                drawn += a != back
                far += max(abs(x - y) for x, y in zip(a, b)) > 24
            # The edges of shapes and texels fall a pixel apart between the two.
            good = drawn > 20000 and far < drawn * .1
            wrong += not good
            print(f"{'same' if good else 'DIFFERENT'} {game}: {drawn} pixels drawn, {far} of them far from GLideN64's")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
