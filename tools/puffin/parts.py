#!/usr/bin/env python3
"""Puffin's little objects, one for each part of the menu, the gallery sketch's
own shapes seen from above at a corner, lit from the top left, drawn at four
times their size and brought down to blocks of two pixels, into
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
UNITS = 3 / 1.08               # its units in one of the sketch's
SIZES = {"big": 108, "small": 80}
K = 4
PIXEL = 2                      # an object's pixel, in the panel's pixels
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

    def face(self, points, colour, edge=False):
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

    def flat(self, x, y, z, r, colour, edge=False):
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

    # The gallery sketch's own shapes, in its units (one is three panel pixels on
    # a big object), from the point where the object stands.
    def u(self, x, y):
        return ((50 + x * UNITS) * self.s, (74 + y * UNITS) * self.s)

    def poly(self, points, colour):
        self.d.polygon([self.u(*p) for p in points], fill=colour)

    def block(self, x, y, w, h, top, left, right):
        """A block w wide and h tall, its foot's middle at (x,y)."""
        hw, q = w / 2, w / 4
        self.poly([(x - hw, y - h), (x, y - h + q), (x, y + q), (x - hw, y)], hexa(left))
        self.poly([(x, y - h + q), (x + hw, y - h), (x + hw, y), (x, y + q)], hexa(right))
        self.poly([(x, y - h - q), (x + hw, y - h), (x, y - h + q), (x - hw, y - h)], hexa(top))
        # Light caught along the near edges of the top.
        self.stroke([(x - hw + 0.4, y - h), (x, y - h + q - 0.2), (x + hw - 0.4, y - h)],
                    tone(hexa(top), 1.2), 0.5)

    def stroke(self, points, colour, width):
        pts = [self.u(*p) for p in points]
        width = width * UNITS * self.s
        self.d.line(pts, fill=hexa(colour), width=max(1, round(width)), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=hexa(colour))

    def round(self, x, y, r, fill=None, line=None, width=0, squash=1):
        cx, cy = self.u(x, y)
        a, b = r * UNITS * self.s, r * squash * UNITS * self.s
        w = round(width * UNITS * self.s)
        self.d.ellipse((cx - a - w / 2, cy - b - w / 2, cx + a + w / 2, cy + b + w / 2) if line else
                       (cx - a, cy - b, cx + a, cy + b),
                       fill=hexa(fill) if fill else None, outline=hexa(line) if line else None, width=w)

    def side(self, x, pts, colour):
        """A shape on the face that looks down to the right (a plane of one x)."""
        self.face([(x, y, z) for y, z in pts], colour)

    def front(self, y, pts, colour):
        """A shape on the face that looks down to the left (a plane of one y)."""
        self.face([(x, y, z) for x, z in pts], colour)


def tone(colour, share):
    return tuple(min(255, int(v * share)) for v in colour[:3]) + (255,)


def hexa(c):
    if not isinstance(c, str):
        return c
    c = c[1:] if len(c) > 4 else "".join(v * 2 for v in c[1:])
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)


def handheld(m):
    m.block(0, 0, 18, 7, "#8d99ae", "#5c677d", "#474f63")
    m.block(0, -7, 8, 8, "#ef476f", "#c9365b", "#a62a4a")


def record(m):
    m.block(0, 0, 22, 4, "#c9a27e", "#a37f5d", "#85664a")
    m.round(0, -5, 8, "#222", squash=0.5)
    m.round(0, -5, 5.6, line="#3a3a40", width=0.5, squash=0.5)
    m.round(0, -5, 2.5, "#ffd166", squash=0.5)


def books(m):
    m.block(0, 0, 18, 4, "#118ab2", "#0d6e8e", "#0a556e")
    m.block(0, -4, 16, 4, "#fff3d6", "#e5d3a5", "#cbb887")
    m.block(0, -8, 18, 3, "#06d6a0", "#05a87e", "#048562")


def television(m):
    m.block(0, 0, 6, 4, "#555", "#333", "#222")
    m.block(0, -4, 22, 14, "#adb5bd", "#495057", "#343a40")
    m.poly([(-9, -15), (-1, -11), (-1, -4), (-9, -8)], hexa("#7bdff2"))
    m.poly([(-8, -13.5), (-5, -12), (-8, -9.5)], hexa("#c8f2fa"))


def brushes(m):
    m.block(0, 0, 14, 14, "#f4a261", "#d9823f", "#b56a30")
    m.round(0, -14, 4.6, "#8a4f22", squash=0.5)
    m.stroke([(-2, -15), (6, -26)], "#333", 2)
    m.stroke([(5, -24.6), (6.4, -26.6)], "#ef476f", 2.6)


def toolbox(m):
    m.block(0, 0, 20, 9, "#e63946", "#c1121f", "#9b0e19")
    m.stroke([(-6, -13), (-6, -17), (6, -17), (6, -13)], "#333", 2)
    m.poly([(-6, -3.4), (-3, -1.9), (-3, 0.6), (-6, -0.9)], hexa("#ffd166"))


def clock(m):
    m.round(1.2, -11.4, 10, "#3d2b56", "#3d2b56", 2)
    m.round(0, -12, 10, "#fffaf0", "#3d2b56", 2)
    for i in range(12):
        a = i * math.tau / 12
        m.round(math.cos(a) * 7.6, -12 + math.sin(a) * 7.6, 0.55, "#9b86b8")
    m.stroke([(0, -19), (0, -12), (5, -10)], "#3d2b56", 1.5)


def mixer(m):
    for off, colour in ((1.2, "#495057"), (0, "#6c757d")):
        for k in range(8):
            a = k * math.pi / 4
            m.round(off + math.cos(a) * 9, -11 + off / 2 + math.sin(a) * 9, 2.5, colour)
        m.round(off, -11 + off / 2, 8, colour)
    m.round(0, -11, 3.6, "#495057")
    m.round(0, -11, 3, "#ffe8d6")


def door(m):
    m.block(0, 0, 14, 22, "#8d6e63", "#6d4c41", "#5d4037")
    for top, low in ((-17, -10), (-7, -2)):
        m.stroke([(-5.4, top), (-1.6, top + 1.9), (-1.6, low + 1.9), (-5.4, low), (-5.4, top)], "#8d6e63", 0.6)
    m.round(-2, -10, 1.5, "#ffd166")


def magnifier(m):
    m.stroke([(3, -9), (9, -3)], "#3d2b56", 3)
    m.round(-2, -14, 7, "#bee8f4", "#3d2b56", 2.5)
    m.round(-4.2, -16.2, 1.8, "#ffffff")


def star(m):
    star = [(0, -22), (3, -14), (11, -14), (5, -9), (7, -1), (0, -6), (-7, -1), (-5, -9), (-11, -14), (-3, -14)]
    m.poly([(x + 1.2, y + 0.8) for x, y in star], hexa("#c77f00"))
    m.poly(star, hexa("#ffb703"))
    m.poly([(0, -20), (-2.4, -13), (0, -11)], hexa("#ffd56b"))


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
    m.block(0, 0, 16, 10, "#9b5de5", "#7b41c2", "#63339d")
    m.round(0, -14, 4, "#fee440")
    m.round(-1.2, -15.2, 1.2, "#fff6b0")


# The order is the header's; puffin.h names them by it.
OBJECTS = [handheld, record, books, television, brushes, toolbox, clock, mixer, door, magnifier, star,
           console, cartridge, crate, parcel]


def draw(make, size):
    m = Model(size)
    make(m)
    drop = Model(size)
    drop.flat(3, 1, 0, 19, (60, 30, 60, 60), False)
    drop = drop.image.filter(ImageFilter.GaussianBlur(3 * m.s))
    # A closer, darker touch of shade right under it.
    touch = Model(size)
    touch.flat(2, 1, 0, 13, (60, 30, 60, 60), False)
    drop = Image.alpha_composite(drop, touch.image.filter(ImageFilter.GaussianBlur(1.2 * m.s)))
    # Lamp light from the upper left over the thing itself, falling off to the lower right.
    edge = size * K
    shade = Image.linear_gradient("L").rotate(45, expand=True).resize((edge, edge))
    glow = Image.new("RGBA", (edge, edge), (255, 248, 232, 0))
    glow.putalpha(ImageChops.multiply(m.image.getchannel("A"), shade.point(lambda v: max(0, 128 - v) * 3 // 4)))
    dusk = Image.new("RGBA", (edge, edge), (50, 24, 70, 0))
    dusk.putalpha(ImageChops.multiply(m.image.getchannel("A"), shade.point(lambda v: max(0, v - 128) // 2)))
    thing = Image.alpha_composite(Image.alpha_composite(m.image, glow), dusk)
    # The thing in blocks of two panel pixels, a little like a sprite; its shade stays soft.
    thing = thing.resize((size // PIXEL, size // PIXEL), Image.BOX)
    thing.putalpha(thing.getchannel("A").point(lambda v: 0 if v < 64 else 255 if v > 192 else 128))
    thing = thing.resize((size, size), Image.NEAREST)
    done = Image.alpha_composite(drop.resize((size, size), Image.LANCZOS), thing)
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
