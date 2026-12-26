#!/usr/bin/env python3
"""Puffin's little objects, one for each part of the menu, built here out of
blocks, cylinders and balls seen from above at a corner, lit from the top left,
drawn at four times their size and brought down, into
launcher/puffin/parts.generated.h as premultiplied ARGB, in two sizes. The point
where an object stands on the floor is its picture's middle across, PF_FOOT down.
usage: parts.py [--check] [--sheet OUT.png]"""
import math
import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/puffin/parts.generated.h"
UNIT = 100                     # the drawing's own square
SIZES = {"big": 108, "small": 80}
K = 4
INK = (61, 43, 86)


class Model:
    def __init__(self, size):
        self.size = size
        self.s = size / UNIT * K
        self.image = Image.new("RGBA", (size * K, size * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.image)

    def at(self, x, y, z):
        """x runs down to the right, y down to the left, z up."""
        return ((50 + (x - y)) * self.s, (74 + (x + y) / 2 - z) * self.s)

    def face(self, points, colour, edge=True):
        pts = [self.at(*p) for p in points]
        self.d.polygon(pts, fill=colour)
        if edge:
            self.d.line(pts + [pts[0]], fill=tone(colour, 0.72), width=max(1, int(self.s * 0.7)), joint="curve")

    def box(self, x, y, z, dx, dy, dz, colour):
        """Centred on (x,y), standing at z."""
        x0, x1, y0, y1, z1 = x - dx / 2, x + dx / 2, y - dy / 2, y + dy / 2, z + dz
        self.face([(x0, y1, z), (x1, y1, z), (x1, y1, z1), (x0, y1, z1)], tone(colour, 0.86))
        self.face([(x1, y0, z), (x1, y1, z), (x1, y1, z1), (x1, y0, z1)], tone(colour, 0.68))
        self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], tone(colour, 1.12))

    def flat(self, x, y, z, r, colour, edge=True):
        """A round lying level."""
        self.face([(x + r * math.cos(a), y + r * math.sin(a), z) for a in
                   (i * math.tau / 40 for i in range(40))], colour, edge)

    def can(self, x, y, z, r, h, colour, top=None):
        steps = 40
        for i in range(steps):          # the half that faces us
            a, b = -math.pi / 4 + i * math.pi / steps, -math.pi / 4 + (i + 1) * math.pi / steps
            p = [(x + r * math.cos(a), y + r * math.sin(a)), (x + r * math.cos(b), y + r * math.sin(b))]
            light = 1.02 - 0.42 * (1 - i / steps)
            self.face([(*p[0], z), (*p[1], z), (*p[1], z + h), (*p[0], z + h)], tone(colour, light), False)
        self.flat(x, y, z + h, r, top or tone(colour, 1.14))

    def ball(self, x, y, z, r, colour):
        cx, cy = self.at(x, y, z)
        r *= self.s
        for i in range(12):
            q = r * (1 - i / 14)
            sx, sy = cx - (r - q) * 0.45, cy - (r - q) * 0.5
            self.d.ellipse((sx - q, sy - q, sx + q, sy + q), fill=tone(colour, 0.7 + i * 0.045))

    def line(self, a, b, colour, width):
        self.d.line([self.at(*a), self.at(*b)], fill=colour, width=int(width * self.s))
        for p in (a, b):
            cx, cy = self.at(*p)
            q = width * self.s / 2
            self.d.ellipse((cx - q, cy - q, cx + q, cy + q), fill=colour)

    def side(self, x, pts, colour):
        """A shape on the face that looks down to the right (a plane of one x)."""
        self.face([(x, y, z) for y, z in pts], colour)

    def front(self, y, pts, colour):
        """A shape on the face that looks down to the left (a plane of one y)."""
        self.face([(x, y, z) for x, z in pts], colour)


def tone(colour, share):
    return tuple(min(255, int(v * share)) for v in colour[:3]) + (255,)


def handheld(m):
    m.box(0, 0, 0, 30, 46, 10, (141, 153, 174))
    m.face([(-10, -10, 10.4), (10, -10, 10.4), (10, 10, 10.4), (-10, 10, 10.4)], (40, 62, 74))
    m.face([(-7, -7, 10.6), (2, -7, 10.6), (-7, 6, 10.6)], (123, 223, 242), False)
    m.box(0, -16, 10, 10, 3.5, 2.5, (61, 43, 86))
    m.box(0, -16, 10, 3.5, 10, 2.5, (61, 43, 86))
    m.can(-4, 17, 10, 4, 3, (239, 71, 111))
    m.can(6, 15, 10, 4, 3, (255, 209, 102))


def record(m):
    m.box(0, 0, 0, 44, 44, 12, (201, 162, 126))
    m.flat(-2, 2, 12.5, 18, (38, 34, 40))
    for r in (15, 12, 9):
        m.flat(-2, 2, 12.6, r, (38, 34, 40))
    m.flat(-2, 2, 13, 6, (255, 209, 102))
    m.flat(-2, 2, 13.2, 1.5, (38, 34, 40), False)
    m.can(16, -16, 12, 3.5, 6, (200, 204, 212))
    m.line((16, -16, 19), (4, 6, 17), (225, 228, 235), 2.6)
    m.box(4, 7, 14, 5, 5, 3, (239, 71, 111))


def books(m):
    for z, colour, dx, dy in ((0, (17, 138, 178), 40, 32), (11, (6, 214, 160), 36, 30), (22, (239, 71, 111), 32, 26)):
        m.box(0, 0, z, dx, dy, 3, colour)
        m.box(-1, -1, z + 3, dx - 3, dy - 3, 5, (255, 243, 214))
        m.box(0, 0, z + 8, dx, dy, 3, colour)


def television(m):
    for x, y in ((-10, -14), (10, 14), (-10, 14), (10, -14)):
        m.can(x, y, 0, 2.5, 6, (85, 85, 85))
    m.box(0, 0, 5, 30, 42, 32, (173, 181, 189))
    m.side(15.3, [(-17, 10), (11, 10), (11, 33), (-17, 33)], (52, 58, 64))
    m.side(15.6, [(-14, 13), (8, 13), (8, 30), (-14, 30)], (123, 223, 242))
    m.side(15.8, [(-12, 27), (-4, 29), (-13, 17)], (214, 247, 253))
    m.side(15.6, [(15, 28), (18, 28), (18, 31), (15, 31)], (61, 43, 86))
    m.side(15.6, [(15, 20), (18, 20), (18, 23), (15, 23)], (61, 43, 86))
    m.line((-4, -4, 37), (-12, -16, 56), (90, 90, 100), 1.8)
    m.line((-4, -4, 37), (-8, 10, 54), (90, 90, 100), 1.8)


def brushes(m):
    for (x, y, tx, ty, tz, wood, tip) in ((-4, -4, -14, -8, 52, (255, 190, 11), (239, 71, 111)),
                                          (2, -2, 2, -14, 56, (84, 160, 200), (6, 214, 160)),
                                          (-2, 2, 0, 12, 50, (230, 120, 80), (61, 43, 86))):
        m.line((x, y, 14), (tx, ty, tz), wood, 3.6)
        m.line((tx, ty, tz), (tx * 1.12, ty * 1.12, tz + 6), tip, 4.4)
    m.can(0, 0, 0, 15, 26, (244, 162, 97), (120, 80, 60))
    m.can(0, 0, 8, 15.4, 6, (255, 243, 214), (0, 0, 0, 0))
    m.can(0, 0, 14, 15, 12, (244, 162, 97), (0, 0, 0, 0))


def toolbox(m):
    m.box(0, 0, 0, 24, 46, 18, (230, 57, 70))
    m.box(0, 0, 18, 26, 48, 6, (193, 18, 31))
    m.side(12.3, [(-7, 12), (7, 12), (7, 19), (-7, 19)], (255, 209, 102))
    for y in (-12, 12):
        m.line((0, y, 24), (0, y, 36), (70, 74, 86), 3.5)
    m.line((0, -12, 36), (0, 12, 36), (70, 74, 86), 5)


def clock(m):
    for y in (-11, 11):
        m.can(-y * 0.4, y, 0, 3.5, 8, (61, 43, 86))
    m.ball(-8, -12, 45, 7, (255, 190, 11))
    m.ball(-12, 8, 45, 7, (255, 190, 11))
    m.ball(0, 0, 25, 21, (239, 71, 111))
    cx, cy = m.at(2, 2, 25)
    s = m.s
    m.d.ellipse((cx - 15 * s, cy - 15 * s, cx + 15 * s, cy + 15 * s), fill=(255, 250, 240), outline=INK, width=int(s * 1.5))
    for i in range(12):
        a = i * math.tau / 12
        m.d.line((cx + math.cos(a) * 12 * s, cy + math.sin(a) * 12 * s,
                  cx + math.cos(a) * 14 * s, cy + math.sin(a) * 14 * s), fill=INK, width=int(s))
    m.d.line((cx, cy, cx, cy - 10 * s), fill=INK, width=int(2.4 * s))
    m.d.line((cx, cy, cx + 7 * s, cy + 3 * s), fill=INK, width=int(2.4 * s))


def mixer(m):
    m.box(0, 0, 0, 38, 46, 12, (108, 117, 125))
    for x, at, colour in ((-10, 8, (239, 71, 111)), (1, -10, (255, 209, 102)), (12, 2, (6, 214, 160))):
        m.line((x, -16, 12.6), (x, 16, 12.6), (44, 48, 56), 2.4)
        m.box(x, at, 12, 8, 7, 7, colour)


def door(m):
    m.box(-2, 0, 0, 10, 38, 54, (109, 76, 65))
    m.side(3.3, [(-15, 1), (15, 1), (15, 50), (-15, 50)], (181, 140, 120))
    for z0, z1 in ((7, 23), (28, 45)):
        m.side(3.6, [(-10, z0), (10, z0), (10, z1), (-10, z1)], (161, 120, 101))
    m.ball(6, -10, 25, 3, (255, 209, 102))
    m.box(10, 0, 0, 14, 30, 2, (6, 214, 160))


def magnifier(m):
    cx, cy = m.at(0, 0, 34)
    s = m.s
    m.d.line((cx + 8 * s, cy + 9 * s, cx + 22 * s, cy + 27 * s), fill=(109, 76, 65), width=int(8 * s))
    m.d.ellipse((cx - 18 * s, cy - 18 * s, cx + 15 * s, cy + 15 * s), fill=(190, 232, 244), outline=INK, width=int(5 * s))
    m.d.arc((cx - 12 * s, cy - 12 * s, cx + 8 * s, cy + 8 * s), 180, 270, fill=(255, 255, 255), width=int(3 * s))


def star(m):
    cx, cy = m.at(0, 0, 30)
    s = m.s

    def points(dx, dy):
        return [(cx + dx + math.sin(i * math.pi / 5) * (11 if i % 2 else 26) * s,
                 cy + dy - math.cos(i * math.pi / 5) * (11 if i % 2 else 26) * s) for i in range(10)]

    for i in range(6, -1, -1):
        m.d.polygon(points(i * s, i * 0.5 * s), fill=(206, 130, 0))
    m.d.polygon(points(0, 0), fill=(255, 190, 11))
    m.d.polygon([(cx, cy - 20 * s), (cx - 5 * s, cy - 6 * s), (cx, cy)], fill=(255, 220, 110))


def console(m):
    m.box(0, 0, 0, 36, 48, 14, (173, 181, 210))
    m.box(-4, 0, 14, 12, 30, 3, (108, 117, 160))
    m.box(-4, 0, 14, 7, 24, 16, (61, 43, 86))
    m.side(1.0 - 1.5, [(-8, 19), (8, 19), (8, 28), (-8, 28)], (255, 209, 102))
    for y, colour in ((10, (239, 71, 111)), (17, (6, 214, 160))):
        m.can(12, y, 14, 2.6, 2, colour)


def cartridge(m):
    m.box(0, 0, 0, 12, 36, 40, (141, 153, 174))
    m.box(0, 0, 40, 12, 28, 4, (141, 153, 174))
    m.side(6.3, [(-13, 14), (13, 14), (13, 36), (-13, 36)], (255, 243, 214))
    m.side(6.6, [(-10, 16), (10, 16), (2, 30), (-4, 23)], (239, 71, 111))
    for y in (-8, -2, 4, 10):
        m.side(6.3, [(y - 2, 3), (y, 3), (y, 9), (y - 2, 9)], (92, 103, 125))


def crate(m):
    m.box(0, 0, 0, 36, 40, 28, (219, 160, 90))
    for z in (5, 19):
        m.side(18.3, [(-20, z), (20, z), (20, z + 4), (-20, z + 4)], (176, 120, 62))
        m.front(20.3, [(-18, z), (18, z), (18, z + 4), (-18, z + 4)], (196, 138, 76))


def parcel(m):
    m.box(0, 0, 0, 34, 34, 28, (155, 93, 229))
    m.box(0, 0, 0, 7, 34.6, 28.4, (254, 228, 64))
    m.box(0, 0, 0, 34.6, 7, 28.4, (254, 228, 64))
    m.ball(-4, 3, 33, 6, (254, 228, 64))
    m.ball(4, -3, 33, 6, (254, 228, 64))


# The order is the header's; puffin.h names them by it.
OBJECTS = [handheld, record, books, television, brushes, toolbox, clock, mixer, door, magnifier, star,
           console, cartridge, crate, parcel]


def draw(make, size):
    m = Model(size)
    make(m)
    drop = Model(size)
    drop.flat(5, 1, 0, 24, (40, 20, 60, 90), False)
    drop = drop.image.filter(ImageFilter.GaussianBlur(3 * m.s))
    # A closer, darker touch of shade right under it.
    touch = Model(size)
    touch.flat(3, 1, 0, 17, (40, 20, 60, 80), False)
    drop = Image.alpha_composite(drop, touch.image.filter(ImageFilter.GaussianBlur(1.2 * m.s)))
    # Lamp light from the upper left over the thing itself, falling off to the lower right.
    edge = size * K
    shade = Image.linear_gradient("L").rotate(45, expand=True).resize((edge, edge))
    glow = Image.new("RGBA", (edge, edge), (255, 248, 232, 0))
    glow.putalpha(ImageChops.multiply(m.image.getchannel("A"), shade.point(lambda v: max(0, 128 - v) * 3 // 4)))
    dusk = Image.new("RGBA", (edge, edge), (50, 24, 70, 0))
    dusk.putalpha(ImageChops.multiply(m.image.getchannel("A"), shade.point(lambda v: max(0, v - 128) // 2)))
    thing = Image.alpha_composite(Image.alpha_composite(m.image, glow), dusk)
    done = Image.alpha_composite(drop, thing).resize((size, size), Image.LANCZOS)
    # Soft light makes every pixel its own; in steps of 8 it packs far smaller.
    return done.point(lambda v: min(255, (v + 4) & ~7))


def text():
    lines = ["/* Made by tools/puffin/parts.py: change it there. */"]
    for label, size in SIZES.items():
        lines.append(f"#define PF_{label.upper()} {size}")
        lines.append(f"#define PF_{label.upper()}_FOOT {round(size * 0.74)}")
        lines.append(f"static const u32 pf_{label}[{len(OBJECTS)}][{size * size}] = {{")
        for make in OBJECTS:
            raw = draw(make, size).tobytes()
            words = [f"0x{a << 24 | (r * a // 255) << 16 | (g * a // 255) << 8 | b * a // 255:x}U" if a else "0"
                     for r, g, b, a in zip(raw[0::4], raw[1::4], raw[2::4], raw[3::4])]
            lines.append(f"    {{ /* {make.__name__} */")
            for i in range(0, len(words), 16):
                lines.append("    " + ",".join(words[i:i + 16]) + ",")
            lines.append("    },")
        lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--sheet" in sys.argv:
        sheet = Image.new("RGBA", (5 * 216, 3 * 216), (205, 180, 219, 255))
        for i, make in enumerate(OBJECTS):
            sheet.alpha_composite(draw(make, 216), (i % 5 * 216, i // 5 * 216))
        sheet.save(sys.argv[sys.argv.index("--sheet") + 1])
    elif "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    else:
        OUT.write_text(text())
