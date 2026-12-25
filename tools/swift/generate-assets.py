#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Swift's art: its letters, stickers, decals and row icons, all drawn by the
code here. Nothing is traced, sampled or copied from anyone.

    generate-assets.py                writes launcher/swift/assets.generated.h
    generate-assets.py --sheet PNG    a sheet of everything, to look at

Needs Pillow."""
import math
import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
SS = 6  # drawn this many times larger, then scaled down

# ---- letters: strokes on a grid 4 wide (some differ) and 6 tall ----

# "x,y x,y ...;x,y ..." are the strokes; the number before | is the width.
GLYPHS = {
    "A": "4|0,6 2,0 4,6;0.9,4 3.1,4", "B": "4|0,6 0,0 2.8,0 4,1 4,2 2.8,3 0,3;2.8,3 4,4 4,5 2.8,6 0,6",
    "C": "4|4,1 3,0 1,0 0,1 0,5 1,6 3,6 4,5", "D": "4|0,0 0,6 2.5,6 4,4.5 4,1.5 2.5,0 0,0",
    "E": "3.6|3.6,0 0,0 0,6 3.6,6;0,3 2.8,3", "F": "3.6|3.6,0 0,0 0,6;0,3 2.8,3",
    "G": "4|4,1 3,0 1,0 0,1 0,5 1,6 3,6 4,5 4,3.3 2.3,3.3", "H": "4|0,0 0,6;4,0 4,6;0,3 4,3",
    "I": "0|0,0 0,6", "J": "3.4|3.4,0 3.4,5 2.4,6 1,6 0,5", "K": "4|0,0 0,6;4,0 0,3.6;1.4,2.6 4,6",
    "L": "3.6|0,0 0,6 3.6,6", "M": "5|0,6 0,0 2.5,3 5,0 5,6", "N": "4|0,6 0,0 4,6 4,0",
    "O": "4|1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0", "P": "4|0,6 0,0 2.9,0 4,1 4,2.4 2.9,3.4 0,3.4",
    "Q": "4|1,0 3,0 4,1 4,5 3,6 1,6 0,5 0,1 1,0;2.4,4.2 4.3,6.4", "R": "4|0,6 0,0 2.9,0 4,1 4,2.2 2.9,3.2 0,3.2;2,3.2 4,6",
    "S": "4|4,1 3,0 1,0 0,1 0,2 1,3 3,3 4,4 4,5 3,6 1,6 0,5", "T": "4|0,0 4,0;2,0 2,6",
    "U": "4|0,0 0,5 1,6 3,6 4,5 4,0", "V": "4|0,0 2,6 4,0", "W": "5.6|0,0 1.3,6 2.8,1.8 4.3,6 5.6,0",
    "X": "4|0,0 4,6;4,0 0,6", "Y": "4|0,0 2,3 4,0;2,3 2,6", "Z": "4|0,0 4,0 0,6 4,6",
    "0": "3.8|1,0 2.8,0 3.8,1 3.8,5 2.8,6 1,6 0,5 0,1 1,0;2.6,1.8 1.2,4.2", "1": "2|0,1.3 1.7,0 1.7,6",
    "2": "3.8|0,1 1,0 2.8,0 3.8,1 3.8,2.2 0,6 3.8,6", "3": "3.8|0,0.6 1,0 2.8,0 3.8,1 3.8,2 2.8,3 1.4,3;2.8,3 3.8,4 3.8,5 2.8,6 1,6 0,5.4",
    "4": "4|3,6 3,0 0,4.2 4,4.2", "5": "3.8|3.6,0 0.3,0 0,2.8 2.8,2.8 3.8,3.8 3.8,5 2.8,6 1,6 0,5.2",
    "6": "3.8|3.4,0 1.6,0 0,2.2 0,5 1,6 2.8,6 3.8,5 3.8,3.8 2.8,2.8 0,2.8", "7": "3.8|0,0 3.8,0 1.4,6",
    "8": "3.8|1,0 2.8,0 3.6,0.9 3.6,2 2.8,3 1,3 0.2,2 0.2,0.9 1,0;1,3 0,4 0,5 1,6 2.8,6 3.8,5 3.8,4 2.8,3",
    "9": "3.8|3.8,3.2 1,3.2 0,2.2 0,1 1,0 2.8,0 3.8,1 3.8,3.8 2.2,6 0.4,6",
    ".": "0|0,5.9 0,6", ",": "0.6|0.6,5.6 0,7", ":": "0|0,2 0,2.1;0,4.9 0,5", ";": "0.6|0.6,2 0.6,2.1;0.6,4.9 0,6.6",
    "!": "0|0,0 0,3.8;0,5.9 0,6", "?": "3.6|0,1 1,0 2.6,0 3.6,1 3.6,2 1.8,3.4 1.8,4;1.8,5.9 1.8,6",
    "'": "0|0,0 0,1.6", '"': "1.4|0,0 0,1.6;1.4,0 1.4,1.6", "-": "2.6|0,3.2 2.6,3.2", "_": "4|0,6 4,6",
    "+": "3.6|0,3.2 3.6,3.2;1.8,1.4 1.8,5", "=": "3.6|0,2.3 3.6,2.3;0,4.1 3.6,4.1", "/": "3|0,6 3,0",
    "\\": "3|0,0 3,6", "(": "1.6|1.6,0 0,1.8 0,4.2 1.6,6", ")": "1.6|0,0 1.6,1.8 1.6,4.2 0,6",
    "[": "1.6|1.6,0 0,0 0,6 1.6,6", "]": "1.6|0,0 1.6,0 1.6,6 0,6", "<": "3|3,0.8 0,3 3,5.2", ">": "3|0,0.8 3,3 0,5.2",
    "%": "4.6|0,6 4.6,0;0.9,0.4 0.9,1.4;3.7,4.6 3.7,5.6", "#": "4.4|1.3,0.3 0.7,5.7;3.7,0.3 3.1,5.7;0,2 4.4,2;0,4 4.4,4",
    "&": "4.4|4.4,6 0.8,1.8 0.8,0.8 1.6,0 2.6,0 3.2,0.8 3.2,1.6 0,4 0,5 1,6 2.6,6 4.4,3.6",
    "*": "3.4|1.7,0.8 1.7,4.2;0.2,1.6 3.2,3.4;3.2,1.6 0.2,3.4", "@": "4.6|3.4,4 3.4,2 1.6,2 1.6,4 3.8,4 4.6,3 4.6,1.4 3.4,0 1.2,0 0,1.4 0,4.6 1.2,6 4,6",
}
FIRST, LAST = 32, 95  # capitals only: small letters are drawn as capitals
FONTS = (("S", 14, 2.7), ("M", 20, 4.2), ("L", 32, 6.6))  # name, height of a capital, brush
SLANT = 0.17


def glyph(char, cap, brush):
    """Its picture as 4-bit cover, how far the pen moves, and the box's size."""
    width, strokes = GLYPHS[char].split("|")
    unit = (cap - brush) / 6
    lean = SLANT * cap
    pad = 1
    w = int(math.ceil(float(width) * unit + brush + lean + 2 * pad)) + (2 if char in ",;@Q" else 0)
    h = int(math.ceil(cap + brush + unit))
    big = Image.new("L", (w * SS, h * SS))
    draw = ImageDraw.Draw(big)
    for stroke in strokes.split(";"):
        points = []
        for pair in stroke.split():
            x, y = map(float, pair.split(","))
            py = brush / 2 + y * unit
            px = pad + brush / 2 + x * unit + lean * (1 - py / cap)
            points.append((px * SS, py * SS))
        draw.line(points, fill=255, width=round(brush * SS), joint="curve")
        for px, py in points:
            r = brush * SS / 2
            draw.ellipse((px - r, py - r, px + r, py + r), fill=255)
    small = big.resize((w, h), Image.LANCZOS)
    cover = [min(15, (v + 8) // 17) for v in small.getdata()]
    advance = round(float(width) * unit + brush + max(1.0, cap * 0.11))
    return cover, advance, w, h


def font(cap, brush):
    bits, table = bytearray(), []
    for code in range(FIRST, LAST + 1):
        char = chr(code)
        if char not in GLYPHS:
            table.append((len(bits), 0, 0, round(cap * 0.42) if char == " " else 0))
            continue
        cover, advance, w, h = glyph(char, cap, brush)
        table.append((len(bits), w, h, advance))
        for i in range(0, len(cover), 2):
            bits.append(cover[i] | (cover[i + 1] << 4 if i + 1 < len(cover) else 0))
    return bytes(bits), table


# ---- pictures ----

INK = (24, 20, 40, 255)
WHITE = (255, 255, 255, 255)


def scaled(points):
    return [(x * SS, y * SS) for x, y in points]


class Art:
    """A canvas in final pixels, drawn SS times larger."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * SS, h * SS))
        self.d = ImageDraw.Draw(self.im)

    def poly(self, points, fill):
        self.d.polygon(scaled(points), fill=fill)

    def line(self, points, fill, width):
        pts = scaled(points)
        self.d.line(pts, fill=fill, width=round(width * SS), joint="curve")
        r = width * SS / 2
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def oval(self, x0, y0, x1, y1, fill=None, outline=None, width=0):
        self.d.ellipse((x0 * SS, y0 * SS, x1 * SS, y1 * SS), fill=fill, outline=outline, width=round(width * SS))

    def rect(self, x0, y0, x1, y1, fill, round_=0):
        self.d.rounded_rectangle((x0 * SS, y0 * SS, x1 * SS, y1 * SS), radius=round_ * SS, fill=fill)

    def done(self):
        return self.im.resize((self.w, self.h), Image.LANCZOS)


def grow(mask, px):
    """The mask, px wider all round."""
    return mask.filter(ImageFilter.GaussianBlur(px * SS * 0.5)).point(lambda v: 255 if v > 6 else 0)


def sticker(art, border, shadow, angle):
    """A die cut: white round the drawing, a dark edge, a hard shadow, a tilt."""
    im = art.im.rotate(angle, Image.BICUBIC, expand=False) if angle else art.im
    solid = im.getchannel("A").point(lambda v: 255 if v > 100 else 0)
    white = grow(solid, border)
    edge = grow(white, 1.2)
    out = Image.new("RGBA", im.size)
    cast = ImageChops.offset(edge, round(shadow * SS), round(shadow * SS))
    out.paste((8, 6, 18, 150), mask=cast)
    out.paste(INK, mask=edge)
    out.paste(WHITE, mask=white)
    out.alpha_composite(im)
    return out.resize((art.w, art.h), Image.LANCZOS)


def star(cx, cy, outer, inner, points, turn=0.0):
    out = []
    for i in range(points * 2):
        r = outer if i % 2 == 0 else inner
        a = turn + math.pi * i / points - math.pi / 2
        out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return out


def regular(cx, cy, rx, ry, n, turn=0.0):
    return [(cx + rx * math.cos(turn + 2 * math.pi * i / n), cy + ry * math.sin(turn + 2 * math.pi * i / n)) for i in range(n)]


def shade(colour, by):
    return tuple(max(0, min(255, int(c * by))) for c in colour[:3]) + (255,)


# The roots' stickers, drawn in a box 100 by 100 units with the centre at 50, 50.

def icon_play(p, ink, light):
    # a pad with a cross and two buttons
    p("rect", 14, 32, 86, 68, ink, 16)
    p("rect", 23, 46, 43, 54, light, 1)
    p("rect", 29, 40, 37, 60, light, 1)
    p("oval", 58, 49, 69, 60, light)
    p("oval", 68, 38, 79, 49, light)


def icon_listen(p, ink, light):
    p("line", [(22, 62), (22, 46), (30, 26), (50, 18), (70, 26), (78, 46), (78, 62)], ink, 8)
    p("rect", 14, 52, 34, 80, ink, 8)
    p("rect", 66, 52, 86, 80, ink, 8)
    p("rect", 26, 58, 31, 74, light, 2)
    p("rect", 69, 58, 74, 74, light, 2)


def icon_read(p, ink, light):
    p("poly", [(50, 30), (32, 20), (12, 24), (12, 74), (32, 70), (50, 80)], ink)
    p("poly", [(50, 30), (68, 20), (88, 24), (88, 74), (68, 70), (50, 80)], ink)
    p("poly", [(46, 35), (32, 27), (18, 30), (18, 66), (32, 63), (46, 71)], light)
    p("poly", [(54, 35), (68, 27), (82, 30), (82, 66), (68, 63), (54, 71)], light)
    for y in (39, 48, 57):
        p("line", [(24, y), (40, y + 3)], ink, 3)
        p("line", [(60, y + 3), (76, y)], ink, 3)


def icon_watch(p, ink, light):
    p("rect", 10, 34, 90, 80, ink, 6)
    p("poly", [(10, 30), (86, 14), (90, 28), (14, 44)], ink)
    for x in (22, 42, 62):
        p("poly", [(x, 33), (x + 9, 24), (x + 17, 22.5), (x + 8, 31.5)], light)
    p("poly", [(42, 45), (64, 57), (42, 70)], light)


def icon_create(p, ink, light):
    p("poly", [(68, 10), (90, 32), (40, 82), (18, 60)], ink)
    p("poly", [(18, 60), (40, 82), (8, 92)], ink)
    p("poly", [(20, 68), (32, 80), (16, 84)], light)
    p("line", [(62, 24), (78, 40)], light, 5)
    p("line", [(34, 66), (66, 34)], light, 4)


def icon_tools(p, ink, light):
    p("line", [(30, 74), (62, 42)], ink, 15)
    p("oval", 52, 12, 90, 50, ink)
    p("poly", [(70, 31), (84, 6), (96, 18)], light)
    p("oval", 14, 66, 36, 88, ink)
    p("oval", 20, 72, 29, 81, light)


def icon_recent(p, ink, light):
    p("oval", 14, 14, 86, 86, ink)
    p("oval", 23, 23, 77, 77, light)
    p("line", [(50, 32), (50, 51), (64, 60)], ink, 7)


def icon_manage(p, ink, light):
    for y, x in ((26, 62), (50, 30), (74, 56)):
        p("line", [(14, y), (86, y)], ink, 8)
        p("oval", x - 12, y - 12, x + 12, y + 12, ink)
        p("oval", x - 5, y - 5, x + 5, y + 5, light)


def icon_quit(p, ink, light):
    p("oval", 16, 20, 84, 88, ink)
    p("oval", 28, 32, 72, 76, light)
    p("rect", 38, 12, 62, 50, light, 2)
    p("line", [(50, 16), (50, 48)], ink, 10)


def icon_star(p, ink, light):
    p("poly", star(50, 54, 44, 20, 5), ink)
    p("poly", star(50, 54, 22, 10, 5), light)


def icon_collections(p, ink, light):
    for i, (dx, dy) in enumerate(((-12, -12), (0, 0), (12, 12))):
        p("rect", 26 + dx, 24 + dy, 74 + dx, 76 + dy, ink if i % 2 == 0 else light, 6)


def icon_folder(p, ink, light):
    p("poly", [(10, 24), (38, 24), (46, 34), (90, 34), (90, 80), (10, 80)], ink)
    p("rect", 17, 43, 83, 73, light, 3)


def icon_game(p, ink, light):
    p("rect", 20, 12, 80, 88, ink, 8)
    p("rect", 29, 24, 71, 58, light, 3)
    for x in (36, 47, 58):
        p("line", [(x, 70), (x, 80)], light, 5)


def icon_doc(p, ink, light):
    p("poly", [(22, 8), (62, 8), (80, 26), (80, 92), (22, 92)], ink)
    p("poly", [(62, 8), (62, 26), (80, 26)], light)
    for y in (42, 56, 70):
        p("line", [(34, y), (68, y)], light, 6)


def icon_search(p, ink, light):
    p("line", [(62, 62), (84, 84)], ink, 15)
    p("oval", 12, 12, 72, 72, ink)
    p("oval", 23, 23, 61, 61, light)


def icon_program(p, ink, light):
    p("rect", 10, 18, 90, 82, ink, 8)
    p("line", [(24, 40), (40, 52), (24, 64)], light, 7)
    p("line", [(48, 66), (70, 66)], light, 7)


def icon_setting(p, ink, light):
    p("poly", star(50, 50, 44, 32, 8), ink)
    p("oval", 20, 20, 80, 80, ink)
    p("oval", 36, 36, 64, 64, light)


def icon_note(p, ink, light):
    p("oval", 10, 10, 90, 90, ink)
    p("line", [(50, 44), (50, 70)], light, 11)
    p("oval", 43, 22, 57, 36, light)


def painter(a, ox, oy, size):
    s = size / 100

    def p(kind, *args):
        if kind == "rect":
            x0, y0, x1, y1, fill, r = args
            a.rect(ox + x0 * s, oy + y0 * s, ox + x1 * s, oy + y1 * s, fill, r * s)
        elif kind == "oval":
            x0, y0, x1, y1, fill = args
            a.oval(ox + x0 * s, oy + y0 * s, ox + x1 * s, oy + y1 * s, fill=fill)
        elif kind == "poly":
            points, fill = args
            a.poly([(ox + x * s, oy + y * s) for x, y in points], fill)
        else:
            points, fill, width = args
            a.line([(ox + x * s, oy + y * s) for x, y in points], fill, width * s)
    return p


# The nine roots in the menu's order, then Favorites and Collections: the shape of
# the sticker, its colour and its picture.
ROOTS = (
    ("play", "burst", (255, 84, 112), icon_play),
    ("listen", "round", (64, 200, 255), icon_listen),
    ("read", "slab", (255, 176, 40), icon_read),
    ("watch", "hexagon", (168, 112, 255), icon_watch),
    ("create", "blob", (74, 222, 128), icon_create),
    ("tools", "shield", (255, 128, 52), icon_tools),
    ("recent", "round", (45, 212, 191), icon_recent),
    ("manage", "hexagon", (120, 148, 255), icon_manage),
    ("quit", "slab", (240, 82, 82), icon_quit),
    ("favorites", "burst", (255, 204, 24), icon_star),
    ("collections", "blob", (236, 110, 220), icon_collections),
)
SMALL_ICONS = ("folder", "game", "doc", "search", "program", "setting", "note", "star", "quit", "collections")


def shape(a, kind, cx, cy, w, h, fill):
    rx, ry = w / 2, h / 2
    if kind == "burst":
        a.poly([(cx + (x - cx) * rx, cy + (y - cy) * ry) for x, y in
                [(cx + (px - cx) / 1, cy + (py - cy) / 1) for px, py in star(cx, cy, 1.0, 0.80, 12)]], fill)
    elif kind == "round":
        a.oval(cx - rx, cy - ry, cx + rx, cy + ry, fill=fill)
    elif kind == "slab":
        a.rect(cx - rx, cy - ry * 0.9, cx + rx, cy + ry * 0.9, fill, 14)
    elif kind == "hexagon":
        a.poly(regular(cx, cy, rx * 1.04, ry * 1.08, 6), fill)
    elif kind == "shield":
        a.poly([(cx - rx, cy - ry), (cx + rx, cy - ry), (cx + rx * 0.92, cy + ry * 0.25), (cx, cy + ry * 1.08),
                (cx - rx * 0.92, cy + ry * 0.25)], fill)
    else:  # blob
        a.poly([(cx + rx * (1 + 0.08 * math.sin(3 * t + 1)) * math.cos(t), cy + ry * (1 + 0.1 * math.sin(4 * t)) * math.sin(t))
                for t in (i / 60 * 2 * math.pi for i in range(60))], fill)


def root_sticker(kind, colour, icon, w, h, angle, lift):
    a = Art(w, h)
    cx, cy = w / 2 - lift / 2, h / 2 - lift / 2
    bw, bh = w * 0.74, h * 0.80
    base = colour + (255,)
    shape(a, kind, cx, cy, bw, bh, base)
    # a glint along the upper left
    a.line([(cx - bw * 0.31, cy - bh * 0.02), (cx - bw * 0.27, cy - bh * 0.2), (cx - bw * 0.17, cy - bh * 0.3)], (255, 255, 255, 190), 3.4)
    size = h * 0.66
    ox, oy = cx - size / 2, cy - size / 2
    icon(painter(a, ox + 2.5, oy + 2.5, size), shade(base, 0.55), shade(base, 0.55))
    icon(painter(a, ox, oy, size), INK, WHITE)
    return sticker(a, 4.5 + lift * 0.1, 3 + lift, angle)


TILTS = (-6, 4, -3, 5, -5, 3, -4, 6, -3, 4, -5)
STICKER_W, STICKER_H = 156, 100
LIFT_W, LIFT_H = 190, 122


def decals():
    """The stickers a person places on their wall."""
    def make(draw, fill):
        a = Art(64, 64)
        draw(a, fill + (255,))
        return sticker(a, 3.5, 2, 0)

    def bolt(a, c):
        a.poly([(36, 8), (14, 36), (28, 36), (22, 56), (50, 26), (34, 26), (44, 8)], c)

    def starry(a, c):
        a.poly(star(32, 33, 25, 11, 5), c)
        a.oval(25, 27, 30, 34, fill=INK)
        a.oval(35, 27, 40, 34, fill=INK)

    def flame(a, c):
        a.poly([(33, 7), (42, 22), (48, 18), (54, 36), (48, 50), (34, 57), (18, 52), (11, 39), (16, 22), (23, 30), (24, 16)], c)
        a.poly([(32, 30), (42, 42), (38, 52), (28, 52), (23, 43)], (255, 232, 92, 255))

    def heart(a, c):
        a.oval(10, 13, 34, 37, fill=c)
        a.oval(30, 13, 54, 37, fill=c)
        a.poly([(12.5, 31), (32, 55), (51.5, 31), (32, 22)], c)
        a.line([(34, 24), (27, 33), (36, 37), (30, 47)], WHITE, 3)

    def planet(a, c):
        a.oval(15, 15, 49, 49, fill=c)
        a.line([(8, 41), (20, 42), (40, 34), (56, 24)], (255, 214, 64, 255), 5)

    def board(a, c):
        a.line([(12, 46), (52, 20)], c, 14)
        for x, y in ((18, 52), (26, 54), (44, 34), (54, 32)):
            a.oval(x - 4, y - 4, x + 4, y + 4, fill=INK)
        a.line([(20, 40), (44, 24)], WHITE, 2.5)

    def eye(a, c):
        a.poly([(8, 32), (20, 19), (32, 15), (44, 19), (56, 32), (44, 45), (32, 49), (20, 45)], WHITE)
        a.oval(20, 20, 44, 44, fill=c)
        a.oval(27, 27, 37, 37, fill=INK)
        a.oval(33, 24, 38, 29, fill=WHITE)

    def crown(a, c):
        a.poly([(10, 48), (8, 18), (22, 30), (32, 10), (42, 30), (56, 18), (54, 48)], c)
        a.line([(14, 52), (50, 52)], c, 6)
        for x in (21, 32, 43):
            a.oval(x - 3, 37, x + 3, 43, fill=INK)

    def tape(a, c):
        a.rect(7, 16, 57, 49, c, 5)
        a.rect(13, 21, 51, 36, WHITE, 3)
        for x in (23, 41):
            a.oval(x - 5.5, 23, x + 5.5, 34, fill=INK)
        a.poly([(18, 49), (22, 40), (42, 40), (46, 49)], INK)

    def moon(a, c):
        a.oval(9, 9, 55, 55, fill=c)
        a.oval(24, 2, 64, 42, fill=(0, 0, 0, 0))
        a.oval(17, 34, 24, 41, fill=shade(c, 0.8))

    def boom(a, c):
        a.poly(star(32, 32, 28, 17, 10, 0.2), c)
        a.poly(star(32, 32, 17, 10, 10, 0.0), (255, 232, 92, 255))
        a.line([(32, 22), (32, 34)], INK, 5)
        a.line([(32, 42), (32, 43)], INK, 5)

    def wave(a, c):
        a.oval(9, 9, 55, 55, fill=c)
        for y in (26, 36, 46):
            a.line([(12, y), (20, y - 6), (28, y), (36, y - 6), (44, y), (52, y - 6)], WHITE, 3.6)

    return [make(f, c) for f, c in (
        (bolt, (255, 214, 40)), (starry, (255, 176, 40)), (flame, (255, 92, 52)), (heart, (255, 72, 128)),
        (planet, (150, 110, 255)), (board, (60, 196, 255)), (eye, (74, 222, 128)), (crown, (255, 200, 30)),
        (tape, (45, 212, 191)), (moon, (250, 226, 130)), (boom, (240, 82, 82)), (wave, (64, 140, 255)))]


def pictures():
    out = []  # (name, image)
    for i, (name, kind, colour, icon) in enumerate(ROOTS):
        out.append((f"ROOT_{name.upper()}", root_sticker(kind, colour, icon, STICKER_W, STICKER_H, TILTS[i], 0)))
        out.append((f"LIFT_{name.upper()}", root_sticker(kind, colour, icon, LIFT_W, LIFT_H, 0, 5)))
    for i, im in enumerate(decals()):
        out.append((f"DECAL_{i}", im))
    for i, im in enumerate(decals()):
        out.append((f"SMALL_{i}", im.resize((30, 30), Image.LANCZOS)))
    by_name = {"folder": icon_folder, "game": icon_game, "doc": icon_doc, "search": icon_search, "program": icon_program,
               "setting": icon_setting, "note": icon_note, "star": icon_star, "quit": icon_quit, "collections": icon_collections}
    colours = {"folder": (255, 190, 60), "game": (255, 96, 120), "doc": (120, 190, 255), "search": (64, 200, 255),
               "program": (74, 222, 128), "setting": (180, 150, 255), "note": (45, 212, 191), "star": (255, 204, 24),
               "quit": (240, 82, 82), "collections": (236, 110, 220)}
    for name in SMALL_ICONS:
        a = Art(30, 30)
        by_name[name](painter(a, 2, 2, 26), colours[name] + (255,), INK)
        out.append((f"ICON_{name.upper()}", a.done()))
    return out


def pack(im, dotted=None):
    """(palette, rows of runs, the entry that takes dots): few colours and a
    see-through one."""
    im = im.convert("RGBA")
    pixels = list(im.getdata())
    # Few colours, or the runs are short: cover and colour to a few steps each.
    def step(p):
        r, g, b, al = p
        al = min(255, (al + 42) // 85 * 85)
        if al == 0:
            return (0, 0, 0, 0)
        return tuple(min(255, (v + 25) // 51 * 51) for v in (r, g, b)) + (al,)
    pixels = [step(p) for p in pixels]
    counts = {}
    for p in pixels:
        counts[p] = counts.get(p, 0) + 1
    keep = [(0, 0, 0, 0)] + [p for p, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if p[3]][:63]
    index = {p: i for i, p in enumerate(keep)}

    def nearest(p):
        if p not in index:
            index[p] = min(range(len(keep)), key=lambda i: sum((x - y) ** 2 for x, y in zip(keep[i], p)))
        return index[p]
    w, h = im.size
    data, rows = bytearray(), []
    for y in range(h):
        rows.append(len(data))
        row = [nearest(p) for p in pixels[y * w:(y + 1) * w]]
        x = 0
        while x < w:
            n = 1
            while x + n < w and row[x + n] == row[x] and n < 255:
                n += 1
            data += bytes((n, row[x]))
            x += n
    base = nearest(step(dotted + (255,))) if dotted else 255
    return keep, bytes(data), rows, base


def numbers(values, per=20, form="{}"):
    values = list(values)
    return "".join("    " + ", ".join(form.format(v) for v in values[i:i + per]) + ",\n" for i in range(0, len(values), per))


def header():
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later */\n"
           "/* Made by tools/swift/generate-assets.py. Do not edit. */\n\n"
           "struct sw_glyph { u16 at; u8 w, h, advance; };\n"
           "struct sw_font { const u8 *bits; const struct sw_glyph *glyph; u8 cap; };\n"
           "struct sw_sprite { const u32 *palette; const u8 *data; const u32 *row; u16 w, h; u8 dotted; };\n\n"]
    for name, cap, brush in FONTS:
        bits, table = font(cap, brush)
        low = name.lower()
        out.append(f"static const u8 sw_bits_{low}[] = {{\n{numbers(bits)}}};\n")
        out.append(f"static const struct sw_glyph sw_glyph_{low}[] = {{\n" +
                   numbers((f"{{{a}, {w}, {h}, {adv}}}" for a, w, h, adv in table), 6) + "};\n")
        out.append(f"static const struct sw_font sw_font_{low} = {{sw_bits_{low}, sw_glyph_{low}, {cap}}};\n\n")
    table, names = [], []
    for i, (name, im) in enumerate(pictures()):
        colour = next((c for n, _, c, _ in ROOTS if name.endswith("_" + n.upper()) and not name.startswith("ICON")), None)
        palette, data, rows, base = pack(im, colour)
        low = name.lower()
        out.append(f"static const u32 sw_pal_{low}[] = {{\n" +
                   numbers(((a << 24 | r << 16 | g << 8 | b) for r, g, b, a in palette), 8, "0x{:08x}U") + "};\n")
        out.append(f"static const u8 sw_data_{low}[] = {{\n{numbers(data, 24)}}};\n")
        out.append(f"static const u32 sw_rows_{low}[] = {{\n{numbers(rows, 12)}}};\n")
        table.append(f"    {{sw_pal_{low}, sw_data_{low}, sw_rows_{low}, {im.width}, {im.height}, {base}}},\n")
        names.append(f"SW_{name}")
    out.append("\nenum {\n" + "".join(f"    {n},\n" for n in names) + "};\n")
    out.append("static const struct sw_sprite sw_sprite[] = {\n" + "".join(table) + "};\n")
    out.append(f"#define SW_DECALS {sum(n.startswith('SW_DECAL_') for n in names)}U\n")
    return "".join(out)


def sheet(path):
    out = Image.new("RGBA", (1200, 900), (30, 28, 52, 255))
    x = y = 10
    tall = 0
    for _, im in pictures():
        if x + im.width > 1190:
            x, y, tall = 10, y + tall + 8, 0
        out.alpha_composite(im, (x, y))
        x += im.width + 8
        tall = max(tall, im.height)
    y += tall + 14
    for name, cap, brush in FONTS:
        x = 10
        for char in "BIRDOS PLAY LISTEN READ / WATCH 0123456789:% THE QUICK BROWN FOX (JMVWXZ)?!&":
            if char == " ":
                x += round(cap * 0.42)
                continue
            cover, adv, w, h = glyph(char, cap, brush)
            g = Image.new("L", (w, h))
            g.putdata([v * 17 for v in cover])
            if x + adv > 1190:
                x, y = 10, y + cap + 14
            out.paste((255, 255, 255, 255), (x, y), g)
            x += adv
        y += cap + 18
    out.save(path)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--sheet":
        sheet(sys.argv[2])
    else:
        (ROOT / "launcher/swift/assets.generated.h").write_text(header())
