#!/usr/bin/env python3
"""The N64 renderers draw what a game hands the drawing chip by itself, and say when it is done.

    python3 tools/cloud/check-n64-direct.py TREE CORE.so [--renderers gln64,...] [--pictures FOLDER]

Most games give their lists to the signal processor, whose program passes them on to the
drawing chip. A few write a list's place into the chip's own registers, then sleep until its
signal comes. A renderer that skips such a list shows nothing, and a core that keeps the
signal back leaves the game waiting. Here a cartridge of our own draws one shape a list and
gives the next only after the signal of the one before, so the first shape that is missing
names the fault. The signal has to reach the processor: nobody asks the chip for it.

TREE and how to build it: tools/cloud/check-n64-microcodes.py. No game is needed. What has to be
on the screen was asked of Angrylion, which works the chip out bit by bit ("--renderers angrylion",
with a core built as tools/cloud/check-n64-drawing.py says).
"""
import argparse
import importlib.util
import struct
import sys
import tempfile
from pathlib import Path


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


sprites, microcodes, drawing = beside("sprites"), beside("microcodes"), beside("drawing")
RED, GREEN, BLUE, YELLOW, PINK = sprites.RED, sprites.GREEN, sprites.BLUE, sprites.YELLOW, sprites.PINK
BACK, texel = sprites.BACK, sprites.texel
LISTS, TEXTURE, SIGNALS, INSIDE = 0x200000, 0x210000, 0x300000, 0xE00  # INSIDE: the signal processor's memory
FILL, ONE = 3 << 20, 6 << 9                                  # ONE: a pixel a step, textures as they are
T0, T1, T2, T3, K0, K1 = 8, 9, 10, 11, 26, 27
DONE = (0xE9000000, 0)


def whole(cycle, low=0):
    return 0xEF000000 | cycle, low


def filled(x, y, w, h, color):
    """A rectangle of one colour."""
    return [0xE7000000, 0, *whole(FILL), 0xF7000000, texel(color) << 16 | texel(color),
            0xF6000000 | (x + w - 1) * 4 << 12 | (y + h - 1) * 4, x * 4 << 12 | y * 4]


def textured(x, y, w, h):
    """A rectangle with a texture: a command of four words."""
    return [0xE7000000, 0, *whole(ONE, 0x0F0A4000), 0xFC000000 | 0xFFFFFF, 0xFFFCF279,
            0xFD000000 | 2 << 19 | 15, TEXTURE, 0xF5000000 | 2 << 19 | 4 << 9, 7 << 24, 0xE6000000, 0,
            0xF4000000, 7 << 24 | 15 * 4 << 12 | 15 * 4, 0xE7000000, 0,
            0xF5000000 | 2 << 19 | 4 << 9, 0, 0xF2000000, 15 * 4 << 12 | 15 * 4,
            0xE4000000 | (x + w) * 4 << 12 | (y + h) * 4, x * 4 << 12 | y * 4, 0, 1024 << 16 | 1024]


def triangle(x, y, w, h, color, kind=0, more=(), left=True):
    """The left half below a slope, or the right one, as the chip takes it: rows and edges, not corners.
    A bit tells it on which side the long edge lies."""
    plain = 0xFFFFFF, 0xFFFDF6FB                                # the colour PRIMITIVE
    shaded = 0xFFFFFF, 0xFFFE793C                               # the one in the triangle
    first, second = shaded if kind & 4 else plain
    step = (w << 16) // h * (1 if left else -1) & 0xFFFFFFFF
    x += 0 if left else w
    return [0xE7000000, 0, *whole(ONE, 0x0F0A4000), 0xFC000000 | first, second,
            0xFA000000, int.from_bytes(bytes((*color, 255)), "big"),
            (8 | kind) << 24 | left << 23 | (y + h) * 4, (y + h) * 4 << 16 | y * 4,
            x << 16, 0, x << 16, 0, x << 16, step, *more]


def shade(color):
    """The same colour all over a triangle."""
    red, green, blue = color
    return red << 16 | green, blue << 16 | 255, 0, 0, *(0,) * 12


class Cartridge:
    """Its program takes the signals and gives the lists, one after the other."""

    def __init__(self, at):
        self.at, self.code, self.given, self.wanted = at, [], b"", []
        op = at.mips
        self.lui = lambda register, value: op(0x0F, 0, register, value)
        self.ori = lambda register, value, other=0: op(0x0D, other, register, value)
        self.sw = lambda register, off, base: op(0x2B, base, register, off)
        self.lw = lambda register, off, base: op(0x23, base, register, off)
        self.add = lambda register, value: op(0x09, register, register, value)
        self.unlike = lambda one, other, off: op(0x05, one, other, off)
        self.like = lambda one, other, off: op(0x04, one, other, off)

    def word(self, register, value):
        self.code += [self.lui(register, value >> 16), self.ori(register, value & 0xFFFF, register)]

    def store(self, place, *values):
        self.word(T0, 0xA0000000 | place)
        for index, value in enumerate(values):
            self.word(T1, value & 0xFFFFFFFF)
            self.code.append(self.sw(T1, 4 * index, T0))

    def begin(self, size):
        self.store(0x04600000, LISTS, 0x10000000 + self.at.PAYLOAD)
        self.store(0x0460000C, size - 1)
        self.word(T0, 0xA4600000)
        self.code += [self.lw(T1, 0x10, T0), op_and(T1, T1, 3), self.unlike(T1, 0, -3), 0]
        self.store(0x04400000, 0x3002, self.at.FB, self.at.WIDTH, 2, 0, 0x03E52239, 0x20D, 0xC15, 0x0C150C15,
                   0x006C02EC, 0x002501FF, 0x000E0204, 0x200, 0x400)
        # on the chip's signal: take it back, count it, go on
        self.store(0x180, self.lui(K0, 0xA430), self.ori(K1, 0x800), self.sw(K1, 0, K0),
                   self.lui(K0, 0xA000 | SIGNALS >> 16), self.lw(K1, 0, K0), self.add(K1, 1), self.sw(K1, 0, K0),
                   0x42000018, 0)
        self.store(0x0430000C, 0x800)                           # let that signal through
        self.word(T1, 0x401)
        self.code += [0x40800000 | T1 << 16 | 12 << 11, 0, 0, 0]
        self.loop = len(self.code)
        self.word(T0, 0xA4400000)
        self.code += [self.lw(T1, 0x10, T0), self.ori(T3, 0x200), self.unlike(T1, T3, -3), 0]
        self.store(SIGNALS, 0)
        self.waits = 0

    def give(self, words, cuts=(), inside=False, more=False):
        """One list, whole or in pieces. @more: the end is moved on, the start is not told again."""
        data = struct.pack(f">{len(words)}I", *words)
        if inside:
            start = 0x04000000 | INSIDE
            self.store(start, *words)
            self.store(0x0410000C, 2)
        else:
            start = LISTS + len(self.given)
            self.given += data
            self.store(0x0410000C, 1)
        if not more:
            self.store(0x04100000, INSIDE if inside else start)
        for end in (*cuts, len(data)):
            self.store(0x04100004, (INSIDE if inside else start) + end)
        self.waits += 1
        self.word(T0, 0xA0000000 | SIGNALS)
        self.code += [self.ori(T3, self.waits), self.lw(T1, 0, T0), self.unlike(T1, T3, -2), 0]

    def write(self, path, name=b"BIRD DIRECT"):
        self.code += [self.like(0, 0, self.loop - len(self.code) - 1), 0]
        assert 0x40 + 4 * len(self.code) <= INSIDE
        image = bytearray(0x100000)
        image[:4], image[8:12] = bytes.fromhex("80371240"), bytes.fromhex("80000400")
        image[0x20:0x34] = name.ljust(20)
        image[0x40:0x40 + 4 * len(self.code)] = struct.pack(f">{len(self.code)}I", *(w & 0xFFFFFFFF for w in self.code))
        payload = self.given.ljust(TEXTURE - LISTS, b"\0") + struct.pack(">H", texel(GREEN)) * 256
        image[self.at.PAYLOAD:self.at.PAYLOAD + len(payload)] = payload
        Path(path).write_bytes(image)


def op_and(target, source, value):
    return 0x0C << 26 | source << 21 | target << 16 | value


def scene(at):
    cartridge = Cartridge(at)
    cartridge.begin(TEXTURE - LISTS + 512)
    image = 0xFF000000 | 2 << 19 | at.WIDTH - 1
    places = [(16 + 76 * (index % 4), 24 + 64 * (index // 4)) for index in range(12)]

    def want(place, color, what, w=40, h=40):
        cartridge.wanted.append((*place, w, h, sprites.wide(color), what))

    cartridge.give([image, at.FB + 0x80000, image, at.FB, 0xED000000, 1280 << 12 | 960,
                    *filled(0, 0, 320, 240, BACK), *filled(*places[0], 40, 40, RED), *DONE])
    want(places[0], RED, "the first list")
    cartridge.give([*filled(*places[1], 40, 40, BLUE), *DONE])
    want(places[1], BLUE, "a list after the first signal")
    cartridge.give([*textured(*places[2], 40, 40), *DONE])
    want(places[2], GREEN, "a texture")
    words = [*textured(*places[3], 40, 40), *DONE]
    cartridge.give(words, cuts=(4 * len(words) - 16,))
    want(places[3], GREEN, "a list cut inside a command")
    cartridge.give([*filled(*places[4], 40, 40, YELLOW), *DONE], more=True)
    want(places[4], YELLOW, "a list that goes on where the last one ended")
    cartridge.give([*filled(*places[5], 40, 40, PINK), *DONE], inside=True)
    want(places[5], PINK, "a list in the signal processor's memory")
    cartridge.give([*triangle(*places[6], 60, 60, RED), *DONE])
    want((places[6][0], places[6][1] + 30), RED, "a triangle", 28, 28)
    cartridge.give([*triangle(*places[7], 60, 60, GREEN, 4, shade(BLUE)), *DONE])
    want((places[7][0], places[7][1] + 30), BLUE, "a triangle with a colour of its own", 28, 28)
    cartridge.give([*triangle(*places[9], 60, 60, YELLOW, left=False), *DONE])
    want((places[9][0] + 32, places[9][1] + 30), YELLOW, "a triangle with its long side at the right", 28, 28)
    cartridge.give([*filled(*places[8], 40, 40, GREEN), *DONE])
    want(places[8], GREEN, "the last list")
    return cartridge


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderers", default="gln64")
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at

    host, core = str((word.tree / "lrhost_gl").resolve()), str(word.core.resolve())
    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        Path(temporary, "sys").mkdir()
        cartridge = scene(at)
        cartridge.write(f"{temporary}/direct.z64")
        for renderer in word.renderers.split(","):
            frame = at.run(host, core, f"{temporary}/direct.z64", temporary, "opengl", renderer,
                           options=["parallel-n64-angrylion-vioverlay=Unfiltered"])
            if renderer == "angrylion":
                frame = drawing.doubled(frame)
            if word.pictures:
                microcodes.save(frame, word.pictures / f"{renderer}-direct.png")
            for wanted in cartridge.wanted:
                bad = sprites.compare(frame, [wanted])
                wrong += bool(bad)
                print(f"{'WRONG' if bad else 'ok   '} {renderer}, {bad[0] if bad else wanted[-1]}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
