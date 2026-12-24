#!/usr/bin/env python3
"""Roost's shapes, bird sprites and tables, made at build time.

Every shape and bird is drawn here from plain lines: they are birdOS's own.
Writes launcher/roost/flock-assets.generated.h; --check fails if it is stale."""
import argparse
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/roost/flock-assets.generated.h"
FONT_OUT = OUT.parent / "font.generated.h"
FONT = HERE.parent / "xmbird/MPLUS1p-Regular.ttf"  # M PLUS 1p, SIL OFL 1.1
FONT_SIZES = (("BIG", 27), ("SMALL", 19))
CODES = list(range(32, 127)) + list(range(160, 256))
SIDE = 64
SPRITE_W, SPRITE_H = 8, 7
HEADINGS, POSES = 16, 3


class Pen:
    """A 512 grid, shrunk to the 64x64 mask."""

    def __init__(self):
        self.image = Image.new("L", (512, 512), 0)
        self.draw = ImageDraw.Draw(self.image)

    def disc(self, x, y, r, fill=255):
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def ring(self, x, y, r, width):
        self.disc(x, y, r)
        self.disc(x, y, r - width, 0)

    def rect(self, x0, y0, x1, y1, radius=0, fill=255):
        self.draw.rounded_rectangle((x0, y0, x1, y1), radius, fill=fill)

    def poly(self, *points, fill=255):
        self.draw.polygon(points, fill=fill)

    def line(self, *points, width=48, fill=255):
        self.draw.line(points, fill=fill, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            self.disc(x, y, width / 2, fill)


def bird(p):
    # A starling in flight, seen from below, for Home and anything unnamed.
    p.poly((256, 150), (290, 200), (300, 250), (490, 150), (420, 290), (310, 320),
           (300, 370), (350, 470), (256, 430), (162, 470), (212, 370), (202, 320),
           (92, 290), (22, 150), (212, 250), (222, 200))
    p.disc(256, 170, 42)
    p.poly((236, 140), (256, 80), (276, 140))


def play(p):
    p.rect(24, 116, 488, 404, 130)
    p.rect(88, 228, 236, 292, fill=0)
    p.rect(130, 186, 194, 334, fill=0)
    p.disc(400, 220, 44, 0)
    p.disc(328, 304, 44, 0)


def listen(p):
    p.disc(140, 390, 78)
    p.disc(372, 346, 78)
    p.rect(172, 96, 220, 390)
    p.rect(404, 52, 452, 346)
    p.poly((172, 96), (452, 52), (452, 150), (172, 194))


def read(p):
    p.poly((30, 100), (240, 144), (240, 434), (30, 386))
    p.poly((482, 100), (272, 144), (272, 434), (482, 386))


def watch(p):
    p.rect(40, 90, 472, 370, 40)
    p.rect(92, 140, 420, 320, fill=0)
    p.poly((214, 160), (214, 300), (338, 230))
    p.rect(170, 400, 342, 436, 14)


def create(p):
    p.line((150, 362), (380, 132), width=96)
    p.poly((76, 436), (102, 336), (176, 410))
    p.disc(400, 112, 58)


def tools(p):
    p.ring(152, 152, 110, 62)
    p.poly((152, 152), (10, 80), (80, 10), fill=0)
    p.line((204, 204), (420, 420), width=92)


def clock(p):
    p.ring(256, 256, 224, 58)
    p.line((256, 256), (256, 130), width=46)
    p.line((256, 256), (350, 300), width=46)


def sliders(p):
    for y, x in ((110, 340), (256, 160), (402, 290)):
        p.line((60, y), (452, y), width=34)
        p.disc(x, y, 62)


def power(p):
    p.ring(256, 280, 196, 64)
    p.poly((168, 40), (344, 40), (344, 250), (168, 250), fill=0)
    p.line((256, 60), (256, 250), width=64)


def star(p):
    pts = []
    for i in range(10):
        r = 240 if i % 2 == 0 else 100
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((256 + r * math.cos(a), 272 + r * math.sin(a)))
    p.poly(*pts)


def folder(p):
    p.poly((48, 110), (206, 110), (250, 160), (464, 160), (464, 420), (48, 420))


def search(p):
    p.ring(210, 210, 160, 62)
    p.line((324, 324), (446, 446), width=78)


def moon(p):
    p.disc(256, 256, 214)
    p.disc(346, 178, 178, 0)


def wifi(p):
    for r in (240, 156):
        p.ring(256, 390, r, 46)
    p.poly((256, 390), (-100, 40), (-100, 512), (612, 512), (612, 40), fill=0)
    p.disc(256, 384, 52)


def bluetooth(p):
    p.line((150, 150), (362, 362), (256, 462), (256, 50), (362, 150), (150, 362), width=44)


def battery(p):
    p.rect(40, 150, 440, 360, 30)
    p.rect(88, 196, 392, 314, fill=0)
    p.rect(108, 214, 300, 296)
    p.rect(440, 212, 482, 300, 8)


def globe(p):
    p.ring(256, 256, 224, 40)
    p.draw.ellipse((150, 32, 362, 480), outline=255, width=36)
    p.line((40, 256), (472, 256), width=36)


def card(p):
    p.poly((110, 40), (330, 40), (412, 130), (412, 472), (110, 472))
    for x in (150, 214, 278):
        p.rect(x, 80, x + 34, 164, fill=0)


def screen(p):
    p.rect(40, 80, 472, 370, 36)
    p.rect(96, 134, 416, 316, fill=0)
    p.rect(216, 370, 296, 430)
    p.rect(150, 418, 362, 450, 12)


def palette(p):
    p.disc(256, 256, 220)
    for x, y in ((150, 190), (240, 126), (350, 154), (392, 260)):
        p.disc(x, y, 34, 0)
    p.disc(300, 392, 72, 0)


def info(p):
    p.disc(256, 110, 56)
    p.rect(206, 200, 306, 450, 30)


def lock(p):
    p.ring(256, 190, 140, 56)
    p.rect(96, 220, 416, 460, 34)
    p.disc(256, 320, 40, 0)
    p.rect(238, 320, 274, 400, fill=0)


def users(p):
    for x, y, s in ((170, 180, 1.0), (366, 210, 0.82)):
        p.disc(x, y, 78 * s)
        p.draw.pieslice((x - 140 * s, y + 80 * s, x + 140 * s, y + 360 * s), 180, 360, fill=255)


def download(p):
    p.rect(214, 40, 298, 260)
    p.poly((118, 220), (394, 220), (256, 372))
    p.line((70, 380), (70, 456), (442, 456), (442, 380), width=52)


def restart(p):
    p.ring(256, 268, 190, 62)
    p.poly((256, 268), (512, 20), (512, 268), fill=0)
    p.poly((318, 140), (480, 80), (466, 260))


def game(p):
    p.rect(96, 40, 416, 472, 34)
    p.rect(146, 92, 366, 262, fill=0)
    p.rect(150, 330, 236, 364, fill=0)
    p.rect(176, 304, 210, 390, fill=0)
    p.disc(342, 330, 28, 0)
    p.disc(296, 372, 28, 0)


def page(p):
    p.poly((112, 40), (316, 40), (400, 128), (400, 472), (112, 472))
    for y in (190, 262, 334):
        p.rect(160, y, 352, y + 30, fill=0)


def app(p):
    for x in (60, 280):
        for y in (60, 280):
            p.rect(x, y, x + 172, y + 172, 36)


def stack(p):
    for i, y in enumerate((300, 200, 100)):
        p.poly((256, y - 20), (476, y + 68), (256, y + 156), (36, y + 68))
        if i < 2:
            p.line((60, y + 20), (256, y + 100), (452, y + 20), width=30, fill=0)


SHAPES = (bird, play, listen, read, watch, create, tools, clock, sliders, power, star, folder,
          search, moon, wifi, bluetooth, battery, globe, card, screen, palette, info, lock, users,
          download, restart, game, page, app, stack)


def shape(draw):
    p = Pen()
    draw(p)
    small = p.image.resize((SIDE, SIDE), Image.LANCZOS)
    out = bytearray()
    for y in range(SIDE):
        for x in range(0, SIDE, 8):
            byte = 0
            for i in range(8):
                byte = byte << 1 | (small.getpixel((x + i, y)) > 127)
            out.append(byte)
    return out


def sprite(heading, pose):
    """A starling from below, 8x7: body along its way, wings across it."""
    scale = 12
    image = Image.new("L", (SPRITE_W * scale, SPRITE_H * scale), 0)
    d = ImageDraw.Draw(image)
    cx, cy = 3.5 * scale, 3.5 * scale
    a = heading * 2 * math.pi / HEADINGS
    fx, fy = math.cos(a), math.sin(a)

    def at(along, across):
        return (cx + (fx * along - fy * across) * scale, cy + (fy * along + fx * across) * scale)

    half, sweep, chord = ((2.6, 1.3, 1.2), (3.1, 0.5, 1.3), (3.4, 0.2, 2.1))[pose]
    d.polygon([at(chord * 0.7, 0), at(-sweep, half), at(-sweep - 0.4, half * 0.6),
               at(-chord * 0.3, 0), at(-sweep - 0.4, -half * 0.6), at(-sweep, -half)], fill=255)
    d.line([at(1.9, 0), at(-2.0, 0)], fill=255, width=int(scale * 1.1))
    small = image.resize((SPRITE_W, SPRITE_H), Image.BOX)
    return [min(255, int(small.getpixel((x, y)) * 1.25)) for y in range(SPRITE_H) for x in range(SPRITE_W)]


def build():
    lines = ["/* Made by tools/roost/generate.py. Do not edit. */",
             f"#define FLOCK_HEADINGS {HEADINGS}U", f"#define FLOCK_POSES {POSES}U", "", "enum {"]
    lines += [f"    FLOCK_SHAPE_{d.__name__.upper()}," for d in SHAPES]
    lines += ["    FLOCK_SHAPES", "};", "", "static const u8 flock_shape[FLOCK_SHAPES][512] = {"]
    for draw in SHAPES:
        data = shape(draw)
        lines.append("    { /* %s */" % draw.__name__)
        lines += ["        " + ",".join(str(b) for b in data[i:i + 32]) + "," for i in range(0, 512, 32)]
        lines.append("    },")
    lines += ["};", "", "static const u8 flock_sprite[FLOCK_HEADINGS * FLOCK_POSES][7][8] = {"]
    for heading in range(HEADINGS):
        for pose in range(POSES):
            data = sprite(heading, pose)
            rows = ["{" + ",".join(str(v) for v in data[y * 8:y * 8 + 8]) + "}" for y in range(SPRITE_H)]
            lines.append("    {" + ",".join(rows) + "},")
    lines += ["};", "", "/* A circle of radius 192, for the shimmer. */",
              "static const short flock_circle[256] = {"]
    circle = [round(192 * math.sin(i * 2 * math.pi / 256)) for i in range(256)]
    lines += ["    " + ",".join(str(v) for v in circle[i:i + 16]) + "," for i in range(0, 256, 16)]
    lines += ["};", ""]
    return "\n".join(lines)


def font():
    out = ["/* Made by tools/roost/generate.py. Do not edit. Letters: M PLUS 1p, SIL OFL 1.1. */",
           "struct roost_glyph { unsigned short at_low; u8 at_high, width, height, advance; "
           "signed char left, top; };"]
    for name, size in FONT_SIZES:
        face = ImageFont.truetype(str(FONT), size)
        glyphs, bits = [], []
        for code in CODES:
            char = chr(code)
            box = face.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            data = b""
            if width and height:
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-box[0], -box[1]), char, font=face, fill=255)
                data = image.tobytes()
            at = len(bits)
            glyphs.append("{%d,%d,%d,%d,%d,%d,%d}" % (at & 0xffff, at >> 16, width, height,
                                                      round(face.getlength(char)), box[0], box[1]))
            bits += data
        out.append(f"#define ROOST_{name}_ASCENT {face.getmetrics()[0]}")
        out.append(f"static const u8 roost_{name.lower()}_bits[{len(bits)}] = {{")
        out += ["    " + ",".join(map(str, bits[i:i + 32])) + "," for i in range(0, len(bits), 32)]
        out.append("};")
        out.append(f"static const struct roost_glyph roost_{name.lower()}_glyphs[{len(glyphs)}] = {{")
        out += ["    " + ",".join(glyphs[i:i + 6]) + "," for i in range(0, len(glyphs), 6)]
        out.append("};")
    out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for path, text in ((OUT, build()), (FONT_OUT, font())):
        if args.check:
            if not path.exists() or path.read_text() != text:
                sys.exit(f"{path} is stale: run tools/roost/generate.py")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)


if __name__ == "__main__":
    main()
