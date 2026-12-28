#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Make four free courses for the Saturn check. All graphics and effects start here."""
from pathlib import Path
import random
import runpy
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sound = runpy.run_path(str(HERE / "../../system/check-saturn.py"))
REG = sound["REG"]


def build(*options, source="game.c"):
    with tempfile.TemporaryDirectory() as work:
        def run(*args):
            return subprocess.check_output(args, cwd=work)

        run("sh-elf-gcc", "-mb", "-m2", "-Os", "-ffreestanding", "-fno-builtin", "-nostdlib",
            *options, "-Wl,-Ttext=0x06010000,-e,_game", HERE / source, "-lgcc", "-o", "play")
        entry, = [s.split()[0] for s in run("sh-elf-nm", "play").decode().splitlines() if s.endswith(" _game")]
        run("sh-elf-objcopy", "-R", ".stack", "-O", "binary", "play", "game")
        game = Path(work, "game").read_bytes()
        if len(game) > 0x4000:
            raise ValueError("game overlaps setup code")
        run("sh-elf-as", "--big", "--isa=sh2", "--defsym", f"words={(len(game)+3)//4}",
            "--defsym", "game=0x" + entry, HERE / "start.s", "-o", "boot.o")
        run("sh-elf-ld", "-EB", "-Ttext=0", "-e", "0x200", "boot.o", "-o", "boot")
        run("sh-elf-objcopy", "-R", ".stack", "-O", "binary", "boot", "start")
        return Path(work, "start").read_bytes(), game


def word(n):
    return struct.pack(">H", n)


# The first bank holds the glider, seeds and score. The next banks
# hold the sky, trees and water. Sprites use all three pixel formats.
def color(r, g, b):
    return 0x8000 | r | g << 5 | b << 10


def palette():
    pal = [color(*c) for c in [
        (0, 0, 0), (31, 31, 26), (29, 17, 3), (30, 5, 4), (0, 4, 11), (16, 31, 23),
        (31, 27, 8), (31, 14, 9), (22, 6, 2), (6, 22, 24), (2, 11, 16), (6, 26, 17),
        (17, 30, 25), (5, 7, 16), (13, 13, 22), (12, 13, 16)]]
    for i in range(16, 256):
        k = i % 16
        pal.append(color(2 + k, min(31, 7 + k + (i >> 4)), 24 - k // 2))
    return pal + pal


def packed(dots):
    return bytes((a << 4) | b for a, b in zip(dots[::2], dots[1::2]))


def sprite(index, pal, draw=None):
    def dot(x, y):
        if index == 0:
            if abs(y - 7) <= x // 3 and x < 14:
                return 1 if y < 8 else 9
            return 7 if x >= 11 and 4 <= y <= 10 else 0
        dx, dy = x - 7, y - 7
        if index == 2:
            return 6 if abs(dx) + abs(dy) < 5 else 0
        radius = 4 + ((index >> 2) & 3)
        if dx * dx + dy * dy > radius * radius:
            return 11 if dy < -2 and dx == -dy else 0
        if dx * dx + (dy + 2) ** 2 <= 3:
            return 1
        if index & 1:
            return 8 if dx > 2 or dy > 2 else 3
        return 2 if dx > 2 or dy > 2 else 6

    pixels = []
    mode = index & 3
    for y in range(16):
        row = [draw(index, x, y) if draw else dot(x, y) for x in range(16)]
        end = next((x + 1 for x in reversed(range(16)) if row[x]), 0)
        if end <= 14:
            row[end:end + 2] = [15, 15]
        pixels += row
    if mode == 0:
        data = b"".join(word(0 if not x else 0x7fff if x == 15 else pal[x]) for x in pixels)
    elif mode == 1:
        data = bytes(255 if x == 15 else x for x in pixels)
    else:
        data = packed(pixels)
    return data.ljust(512, b"\0")


def background(sea, rng):
    if sea:
        return bytes(32 + ((8 + y // 4 + ((x + y // 4) % 53 < 7) * 4) % 16)
                     for y in range(256) for x in range(512))
    # Two 64 by 64 maps followed by 8 by 8, four-bit tiles.
    sky = [word(0x1200 + (y // 2) * 4 + rng.randrange(4)) for y in range(64) for x in range(64)]
    trees = [word(0x3280 + rng.randrange(1, 8) if x < 5 or x > 58 else 0x3280)
             for y in range(64) for x in range(64)]
    tiles = [packed([min(15, i // 12 + (rng.randrange(9) == 0)) for p in range(64)]) for i in range(128)]
    tiles += [bytes(32)] + [packed([rng.randrange(3, 14) if rng.randrange(3) else 0 for p in range(64)])
                             for _ in range(7)]
    return b"".join(sky + trees + tiles)


def effects(rng, sea):
    # The existing 68000 test program streams noise and changes the pitch
    # from its timers. Keep the wind audible after loading a position.
    ops = []
    for op in sound["setup"](rng, False):
        if op[1] == REG + 2:
            break
        ops.append(op)

    def write(offset, value):
        ops.append((2, REG + offset, value & 0xffff, 1))

    def step(pc, a, b, c, d):
        for i, data in enumerate((a, b, c, d)):
            write(0x800 + pc * 8 + i * 2, data)

    for voice in range(6 if sea else 3):
        base = 0x20 * voice
        write(base + 4, voice * 31)
        write(base + 6, 4096 - voice * 211)
        write(base + 8, 0x3f)
        write(base + 10, 0x3c00)
        write(base + 12, 18 + voice * 5)
        write(base + 16, 0x7000 + voice * 23)
        write(base + 20, 7)
        write(base + 22, 0x8400 if voice & 1 else 0x9400)
        write(base, 0x1824)

    # A tapped delay. Use the 8192-word ring at sound RAM byte 0x70000.
    write(0x402, 0x38)
    write(0x700, 0x4000)
    step(0, 0, 0xa800, 2, 0)  # Half of MIX0
    step(1, 0, 0, 0x5002, 0x8000)  # Write it and send the dry effect
    step(2, 0, 0, 2, 0)
    for tap in range(1, 12 if sea else 3):
        # Each echo goes to the other side of the picture.
        write(0x20 * tap + 0x16, 0xe0 | (0x13 if tap & 1 else 3))
        gain = (0x4000 // tap) & ~7
        write(0x700 + 2 * tap, -gain if tap & 2 else gain)
        write(0x780 + 2 * tap, tap * 431 + tap * tap * 3)
        pc = 3 + (tap - 1) * (8 if sea else 5)
        step(pc, 0, 0, 0x2002, 0x8000 | (tap << 2))  # Read
        step(pc + 1, 0, 0, 2, 0)  # Wait
        step(pc + 2, 0, 0x20 | tap, 2, 0)  # Copy to MEMS
        step(pc + 3, 0, 0xa000 | (tap << 6), 2, tap << 9)  # Multiply
        step(pc + 4, 0, 0, 0x1002 | (tap << 8), 0)  # Send
    return ops + sound["smpc"](6)


def course(start, game, sea, seed, river=None):
    rng = random.Random(seed)
    rom = bytearray(0x80000)

    def put(addr, data):
        rom[addr:addr + len(data)] = data

    put(0, start)
    put(0x3ff8, struct.pack(">II", seed, sea))
    put(0x4000, game)
    pal = palette()
    ops = []
    if river:
        pal[16:48] = [color(*c) for c in river.COLORS]
        water, banks = river.tables()
        uploads = [(0xc000, 0x25c04000, b"".join(sprite(i, pal, river.sprite) for i in range(8))),
                   (0x18000, 0x25e00000, river.maps(rng, packed)),
                   (0x20000, 0x25e08000, water),
                   (0x21000, 0x06020000, banks)]
    else:
        uploads = [(0xc000, 0x25c04000, b"".join(sprite(i, pal) for i in range(68))),
                   (0x18000, 0x25e00000, background(sea, rng))]
    colors = (0xa000, 0x25f00000, b"".join(map(word, pal)))
    for pos, dest, data in [colors, *uploads]:
        put(pos, data)
        ops.append((9, dest, pos, len(data) // 4))
    ops.extend(effects(rng, sea))
    if len(ops) >= (0xa000 - 0x8000) // 16:
        raise ValueError("setup overlaps colors")
    put(0x8000, b"".join(struct.pack(">IIII", *op) for op in ops))
    put(sound["SOUND"], sound["M68K"])
    put(sound["NOISE"], river.rapids(rng) if river else rng.randbytes(0x40000))
    return rom


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir()
    start, game = build()
    for sea, name in enumerate(["forest", "sea"]):
        (dest / name).write_bytes(course(start, game, sea, 7827 + sea))
    start, game = build("-DSWARM")
    (dest / "swarm").write_bytes(course(start, game, 0, 7829))
    import river
    start, game = build("-DRIVER")
    (dest / "river").write_bytes(course(start, game, 0, 7830, river))
