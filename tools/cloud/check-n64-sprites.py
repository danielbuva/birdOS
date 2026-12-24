#!/usr/bin/env python3
"""The N64 renderers draw what the console's program for flat pictures draws.

    python3 tools/cloud/check-n64-sprites.py TREE CORE.so [--renderers gln64,...] [--pictures FOLDER]

Menus, letters and backgrounds of many games come from S2DEX, Nintendo's own program for
rectangles, turned and scaled pieces and whole backgrounds. Here a cartridge of our own uses
each of its commands in both versions, 1 and 2. What has to be on the screen follows from
Nintendo's description of the commands, so no renderer is the measure. No game is needed.

TREE and how to build it: tools/cloud/check-n64-microcodes.py.
"""
import argparse
import importlib.util
import os
import struct
import sys
import tempfile
from pathlib import Path

BACK = (0x20, 0x30, 0x40)
NAMES = {1: b"RSP Gfx ucode S2DEX  1.07 Yoshitaka Yasumoto Nintendo.",
         2: b"RSP Gfx ucode S2DEX       fifo 2.08  Yoshitaka Yasumoto Nintendo."}
COPY, ONE = 2 << 20, 0
WHOLE = 1 << 10                                             # a scale of 1


class List:
    """A list of commands, in the numbers of one version."""

    def __init__(self, version):
        self.version, self.words = version, []

    def raw(self, first, second=0):
        self.words += (first & 0xFFFFFFFF, second & 0xFFFFFFFF)

    def two(self, one, other, low=0, second=0):
        self.raw((one if self.version == 1 else other) << 24 | low, second)

    def background(self, at, copy): self.two(0x02 if copy else 0x01, 0x0A if copy else 0x09, 0x27, at)
    def rectangle(self, at): self.two(0x03, 0x01, 0x17, at)
    def matrix(self, at): self.two(0x05, 0xDC, 0x170000 if self.version == 1 else 0x170000, at)
    def place(self, at): self.two(0x05, 0xDC, 0x070002, at)
    def load(self, at): self.two(0xC1, 0x05, 0x17, at)
    def load_sprite(self, at): self.two(0xC2, 0x06, 0x2F, at)
    def load_rectangle(self, at): self.two(0xC3, 0x07, 0x2F, at)
    def load_rectangle_r(self, at): self.two(0xC4, 0x08, 0x2F, at)
    def end(self): self.two(0xB8, 0xDF)

    def status(self, sid, value):
        self.two(0xBC, 0xDB, sid << 8 | 8 if self.version == 1 else 8 << 16 | sid, value)

    def choose(self, at, sid, flag, mask):
        """Go through the other list unless the status says it was done."""
        self.raw(0xE4000000 | sid << 16 | at & 0xFFFF, flag)
        self.two(0xB0, 0x04, at >> 16, mask)

    def mode(self, cycle, palette=False):
        self.raw(0xE7000000)
        self.raw(0xEF000000 | cycle | (1 << 15 if palette else 0) | 6 << 9, 0x0F0A4000 if cycle == ONE else 0)
        self.raw(0xFCFFFFFF, 0xFFFCF279)                    # the texture and nothing else

    def bytes(self):
        return struct.pack(f">{len(self.words)}I", *self.words)


def texel(color):
    return (color[0] >> 3) << 11 | (color[1] >> 3) << 6 | (color[2] >> 3) << 1 | 1


def wide(color):
    return tuple((part >> 3) << 3 | part >> 5 for part in color)


def piece(image, sid, flag, x, y, size=16, scale=WHOLE):
    """A texture of 16x16 and where to draw it: uObjTxtr and uObjSprite."""
    return struct.pack(">IIHHHHII", 0x1033, image, 0, 16 * 16 // 4 - 1, 2048 // 4, sid, flag, 0xFFFFFFFF) + \
        struct.pack(">hHHHhHHHHHBBBB", x * 4, scale, size << 5, 0, y * 4, scale, size << 5, 0, 4, 0, 0, 2, 0, 0)


def background(image, kind, width, height, x, y, w, h, from_x=0, from_y=0, scale=None):
    fmt, siz = {"colour": (0, 2), "palette": (2, 1)}[kind]
    head = struct.pack(">HHhHHHhHIHBBHH", from_x << 5, width * 4, x * 4, w * 4, from_y << 5, height * 4, y * 4, h * 4,
                       image, 0x33, fmt, siz, 0, 0)
    if scale:
        return head + struct.pack(">HHi4x", scale, scale, 0)
    line = width * (1 << siz) // 2 // 8
    rows = (512 if kind == "colour" else 256) // line
    return head + struct.pack(">HHHHHH", line, rows * 4, line * rows * 4 // 2 // 2 - 1, (2048 + line - 1) // line, line * 2,
                              line * 2 * rows)


class Scene:
    def __init__(self, at, version):
        self.at, self.list, self.memory, self.free = at, List(version), {}, 0x210000
        self.version, self.wanted = version, []
        image = 0xFF000000 | 2 << 19 | 319
        for line in ((image, at.FB + 0x80000), (image, at.FB), (0xED000000, 1280 << 12 | 960), (0xE7000000, 0),
                     (0xEF000000 | 3 << 20, 0), (0xF7000000, texel(BACK) << 16 | texel(BACK)),
                     (0xF6000000 | 1276 << 12 | 956, 0)):
            self.list.raw(*line)

    def keep(self, data):
        place, self.free = self.free, self.free + (len(data) + 15 & ~15)
        self.memory[place] = data
        return place

    def flat(self, color):
        return self.keep(struct.pack(">H", texel(color)) * 256)

    def want(self, x, y, w, h, color, what):
        """The middle of a rectangle, clear of its edges."""
        self.wanted.append((x, y, w, h, wide(color), what))

    def finish(self):
        self.list.raw(0xE9000000)
        self.list.end()
        self.memory[self.at.DL] = self.list.bytes()
        # Glide64 tells the program by the sum of its words. It knows none of version 2.
        self.memory[self.at.UCODE] = struct.pack(">I", 0x1EA9E30F if self.version == 1 else 0).ljust(0x1000, b"\0")
        self.memory[self.at.UDATA] = (b"\0" * 0x40 + NAMES[self.version] + b"\0").ljust(0x800, b"\0")
        return self.memory


RED, GREEN, BLUE, YELLOW, PINK, GREY = ((248, 0, 0), (0, 248, 0), (64, 64, 248), (248, 248, 0), (248, 0, 248), (160, 160, 160))


def plain(scene):
    """The console starts with a matrix that changes nothing."""
    line = scene.list
    line.mode(ONE)
    line.load_rectangle(scene.keep(piece(scene.flat(RED), 0, 1, 16, 16)))
    scene.want(16, 16, 16, 16, RED, "a rectangle")
    line.load_rectangle_r(scene.keep(piece(scene.flat(GREEN), 0, 2, 48, 16)))
    scene.want(48, 16, 16, 16, GREEN, "a placed rectangle")
    line.load_sprite(scene.keep(piece(scene.flat(BLUE), 0, 3, 80, 16)))
    scene.want(80, 16, 16, 16, BLUE, "a piece")
    line.load_rectangle(scene.keep(piece(patches(scene, 16, 16, 2, 2, [RED, GREEN, BLUE, YELLOW], "colour"), 0, 4, 16, 64, scale=WHOLE // 4)))
    for field, color in enumerate((RED, GREEN, BLUE, YELLOW)):
        scene.want(16 + field % 2 * 32, 64 + field // 2 * 32, 32, 32, color, f"field {field + 1} of a rectangle at four times its size")


def pieces(scene):
    line = scene.list
    line.mode(ONE)
    line.matrix(scene.keep(struct.pack(">iiiihhHH", 2 << 16, 0, 0, 2 << 16, 80 * 4, 16 * 4, WHOLE, WHOLE)))
    line.load_sprite(scene.keep(piece(scene.flat(BLUE), 0, 3, 0, 0)))
    scene.want(80, 16, 32, 32, BLUE, "a piece at twice its size")
    line.place(scene.keep(struct.pack(">hhHH", 128 * 4, 16 * 4, WHOLE, WHOLE)))
    line.load_rectangle_r(scene.keep(piece(scene.flat(YELLOW), 0, 4, 0, 0)))
    scene.want(128, 16, 16, 16, YELLOW, "a placed rectangle")
    line.load_rectangle(scene.keep(piece(scene.flat(PINK), 0, 5, 160, 16)))
    scene.want(160, 16, 16, 16, PINK, "a rectangle with a matrix set, which it ignores")


def chosen(scene):
    line = scene.list
    line.mode(ONE)

    def other(color, x):
        part = List(scene.version)
        part.load_rectangle(scene.keep(piece(scene.flat(color), 8, x, x, 16)))
        part.end()
        return scene.keep(part.bytes())

    line.choose(other(RED, 16), 4, 1, 1)
    scene.want(16, 16, 16, 16, RED, "a list chosen by the status")
    line.choose(other(GREEN, 48), 4, 1, 1)
    scene.want(48, 16, 16, 16, BACK, "a list that was done already, left out")
    line.status(4, 0)
    line.choose(other(BLUE, 80), 4, 1, 1)
    scene.want(80, 16, 16, 16, BLUE, "the status set back, the list drawn again")
    line.raw(0xE7000000)

    # Two textures take turns in one place. Loaded, overwritten, and asked for again.
    first, second = scene.flat(YELLOW), scene.flat(GREY)
    line.load_rectangle(scene.keep(piece(first, 0, 1, 16, 64)))
    scene.want(16, 64, 16, 16, YELLOW, "a texture")
    line.load_rectangle(scene.keep(piece(second, 4, 9, 48, 64)))
    scene.want(48, 64, 16, 16, GREY, "another in its place")
    line.status(0, 0)
    line.load_rectangle(scene.keep(piece(first, 0, 1, 80, 64)))
    scene.want(80, 64, 16, 16, YELLOW, "the first again after the status was set back")


def patches(scene, width, height, across, down, colors, kind):
    """A picture of flat fields."""
    if kind == "palette":
        data = bytes((x * across // width + y * down // height * across) % len(colors) for y in range(height) for x in range(width))
        return scene.keep(data)
    return scene.keep(b"".join(struct.pack(">H", texel(colors[(x * across // width + y * down // height * across) % len(colors)]))
                               for y in range(height) for x in range(width)))


FIELDS = [RED, GREEN, BLUE, YELLOW, PINK, GREY, (0, 160, 160), (248, 128, 0)]


def full(kind, copy, from_x=0):
    """A background over the whole screen, moved sideways: what leaves on the left returns on the right."""
    def draw(scene):
        line = scene.list
        line.mode(COPY if copy else ONE, kind == "palette")
        if kind == "palette":
            colors = scene.keep(b"".join(struct.pack(">H", texel(color)) for color in FIELDS).ljust(512, b"\0"))
            line.load(scene.keep(struct.pack(">IIHHHHII", 0x30, colors, 256, 255, 0, 0, 1, 0xFFFFFFFF)))
        image = patches(scene, 320, 240, 4, 2, FIELDS, kind)
        line.background(scene.keep(background(image, kind, 320, 240, 0, 0, 320, 240, from_x, 0, None if copy else WHOLE)), copy)
        for field, color in enumerate(FIELDS):
            left = (field % 4 * 80 - from_x) % 320
            scene.want(left, field // 4 * 120, min(80, 320 - left), 120, color, f"field {field + 1}")
    return draw


def half(scene):
    """A picture of 160x120 over the whole screen."""
    scene.list.mode(ONE)
    image = patches(scene, 160, 120, 4, 2, FIELDS, "colour")
    scene.list.background(scene.keep(background(image, "colour", 160, 120, 0, 0, 320, 240, scale=WHOLE // 2)), False)
    for field, color in enumerate(FIELDS):
        scene.want(field % 4 * 80, field // 4 * 120, 80, 120, color, f"field {field + 1}")


def video(scene):
    """Ogre Battle 64 lays its film out in blocks of 16x16. For it a renderer puts them into the
    console's picture as well, and nowhere else: what lies behind that picture is the game's."""
    line = scene.list
    line.mode(ONE)
    picture = scene.keep(bytes(320 * 200 * 4) + struct.pack(">H", texel(GREEN)) * 256)
    block = scene.keep(struct.pack(">I", 0x80508050) * 128)
    line.raw(0xE7000000)
    line.raw(0xFF000000 | 2 << 19 | 319, picture)
    for x in range(0, 128, 16):
        blocks = bytearray(piece(block, 0, x // 16 + 1, x, 200))
        blocks[44] = 1                                      # not colours, brightness and tint
        line.load_rectangle_r(scene.keep(bytes(blocks)))
    line.raw(0xE7000000)
    line.raw(0xFF000000 | 2 << 19 | 319, scene.at.FB)
    line.load_rectangle(scene.keep(piece(picture + 320 * 200 * 4, 0, 9, 16, 16)))
    scene.want(16, 16, 16, 16, GREEN, "a texture that lies behind the picture")


def second_picture(scene):
    """Yoshi's Story copies pieces into a second picture, a byte for each point, and shows that.
    Its other rectangles are drawn like any."""
    line, raw = scene.list, scene.list.raw
    halves = (0xB4000000, 0xB3000000) if scene.version == 1 else (0xE1000000, 0xF1000000)

    def rectangle(x, y, right, bottom, step):
        raw(0xE4000000 | right << 14 | bottom << 2, x << 14 | y << 2)
        raw(halves[0], 0)
        raw(halves[1], step << 26 | 1 << 10)

    def load(image, kind, across, high, line_words):
        raw(0xE7000000)
        raw(0xFD000000 | kind | across - 1, image)
        raw(0xF5000000 | kind | line_words << 9, 7 << 24)
        raw(0xE6000000)
        raw(0xF4000000, 7 << 24 | 15 * 4 << 12 | (high - 1) * 4)
        raw(0xE7000000)
        raw(0xF5000000 | kind | line_words << 9, 0)
        raw(0xF2000000, 15 * 4 << 12 | (high - 1) * 4)

    colour, second = 2 << 19, scene.keep(bytes(320 * 32))
    line.mode(ONE)
    load(scene.flat(PINK), colour, 16, 16, 4)
    rectangle(16, 16, 32, 32, 1)
    scene.want(16, 16, 16, 16, PINK, "a rectangle of the usual kind")

    # 16 bytes a row, so eight points of the picture it is shown as
    line.mode(COPY)
    load(scene.flat(YELLOW), 4 << 21 | 1 << 19, 16, 16, 2)
    raw(0xFF000000 | 4 << 21 | 1 << 19 | 319, second)
    rectangle(0, 0, 15, 15, 4)
    raw(0xE7000000)
    raw(0xFF000000 | colour | 319, scene.at.FB)
    line.mode(ONE)
    load(second, colour, 160, 16, 4)
    rectangle(48, 16, 56, 32, 1)
    scene.want(48, 16, 8, 16, YELLOW, "what was copied into the second picture")


# By what the cartridge calls itself renderers know a few games.
CALLED = {"blocks of a film": "OgreBattle64", "a second picture": "YOSHI STORY"}
SCENES = {"plain pieces": plain, "pieces with a matrix": pieces, "chosen lists": chosen,
          "background, copied": full("colour", True), "background, drawn": full("colour", False),
          "background with a palette, copied": full("palette", True), "background with a palette, drawn": full("palette", False),
          "background moved, copied": full("palette", True, 40), "background moved, drawn": full("colour", False, 40),
          "background twice as large": half, "blocks of a film": video, "a second picture": second_picture}


def compare(frame, wanted):
    """What isn't where it has to be."""
    bad = []
    for x, y, w, h, color, what in wanted:
        # Two pixels of the console at each side may belong to the neighbour.
        seen = [frame[(row * 640 + column) * 4:(row * 640 + column) * 4 + 3][::-1]
                for row in range((y + 2) * 2, (y + h - 2) * 2, 3) for column in range((x + 2) * 2, (x + w - 2) * 2, 3)]
        off = sum(max(abs(a - b) for a, b in zip(pixel, color)) > 12 for pixel in seen)
        if off > len(seen) * .02:
            bad.append(f"{what} ({off * 100 // len(seen)} % wrong)")
    return bad


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderers", default="gln64")
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    at.UCODE, at.UDATA = 0x280000, 0x281000
    beside = importlib.util.spec_from_file_location("microcodes", Path(__file__).with_name("check-n64-microcodes.py"))
    microcodes = importlib.util.module_from_spec(beside)
    beside.loader.exec_module(microcodes)

    host, core = str((word.tree / "lrhost_gl").resolve()), str(word.core.resolve())
    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        os.mkdir(f"{temporary}/sys")
        for renderer in word.renderers.split(","):
            for version in NAMES:
                for name, draw in SCENES.items():
                    scene = Scene(at, version)
                    draw(scene)
                    cartridge = f"{temporary}/scene.z64"
                    at.cartridge(cartridge, False, CALLED.get(name, "BIRD SPRITES"), areas=scene.finish())
                    frame = at.run(host, core, cartridge, temporary, "opengl", renderer)
                    if word.pictures:
                        microcodes.save(frame, word.pictures / f"{renderer}-{version}-{name.replace(' ', '-').replace(',', '')}.png")
                    bad = compare(frame, scene.wanted)
                    wrong += bool(bad)
                    print(f"{'WRONG' if bad else 'ok   '} {renderer}, S2DEX {version}, {name}" + (": " + "; ".join(bad) if bad else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
