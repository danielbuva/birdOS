#!/usr/bin/env python3
"""Lookout's bird slides, letters and sine table, made at build time.

The slides are our own, drawn here from plain shapes in three depths (far, middle,
near); the menu fills the polygons itself. The letters are M PLUS 1p (SIL Open
Font License, tools/xmbird/MPLUS1p-OFL.txt).
Writes launcher/lookout/assets.generated.h; --check fails if it is stale."""
import argparse
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/lookout/assets.generated.h"
FONT = HERE.parents[1] / "tools/xmbird/MPLUS1p-Regular.ttf"
SIZES = (("BIG", 27), ("MID", 20), ("SMALL", 15))
CODES = list(range(32, 127)) + list(range(160, 256))

# Colours. The first three change with the bird's plumage.
BODY, WING, BELLY = 0, 1, 2
FIXED = dict(beak=0xF2A93B, eye=0x1C1A22, white=0xF7F3E8, bark=0x6B4A33, bark2=0x4E3526,
             leaf=0x4F8A4B, leaf2=0x6FA85A, hill=0x5E8F7B, hill2=0x3F6E66, sun=0xFFD36B,
             moon=0xF4EFD2, cloud=0xFBF7EE, nest=0xA9844F, nest2=0x84623A, egg=0xD9E7E4,
             ink=0x2B2A35, red=0xD8574E, page=0xF2EAD6, water=0x4C8FA8, night=0x223250,
             star=0xFFF2B0, metal=0x9AA6B2)
COLORS = [0x000000] * 3 + list(FIXED.values())
for i, name in enumerate(FIXED):
    globals()[name.upper()] = 3 + i
PLUMAGE = (  # body, wing, belly
    (0x3D7FC4, 0x2A5C98, 0xF4B183), (0xC9503F, 0x8E3128, 0xF2D0A4), (0x4E9B6E, 0x2F6E4C, 0xF1E3A2),
    (0x8A5FB0, 0x5E3D82, 0xE9C9E0), (0xE0A526, 0x4A4038, 0xF9E7A6), (0x6E7B8C, 0x45505F, 0xE7E2D6),
)


class Slide:
    def __init__(self, top, bottom):
        self.top, self.bottom, self.shapes = top, bottom, []

    def poly(self, layer, color, *points):
        self.shapes.append((layer, color, [(max(0, min(255, round(x))), max(0, min(255, round(y))))
                                           for x, y in points]))

    def oval(self, layer, color, x, y, rx, ry, tilt=0, n=None):
        n = n or max(8, min(28, int((rx + ry) / 4)))
        c, s = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
        points = []
        for i in range(n):
            a = 2 * math.pi * i / n
            u, v = rx * math.cos(a), ry * math.sin(a)
            points.append((x + u * c - v * s, y + u * s + v * c))
        self.poly(layer, color, *points)

    def line(self, layer, color, width, *points):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            length = math.hypot(x1 - x0, y1 - y0) or 1
            dx, dy = -(y1 - y0) / length * width / 2, (x1 - x0) / length * width / 2
            self.poly(layer, color, (x0 + dx, y0 + dy), (x1 + dx, y1 + dy),
                      (x1 - dx, y1 - dy), (x0 - dx, y0 - dy))
        for x, y in points[1:-1]:
            self.oval(layer, color, x, y, width / 2, width / 2, n=8)


def bird(sl, x, y, s=1.0, face=1, layer=2, beak_open=False, shut=False, legs=True):
    """A songbird whose body is centred on x, y; s = 1 is about 110 wide."""
    X = lambda u: x + face * u * s
    Y = lambda v: y + v * s
    P = lambda color, *pts: sl.poly(layer, color, *[(X(u), Y(v)) for u, v in pts])
    O = lambda color, u, v, rx, ry, t=0: sl.oval(layer, color, X(u), Y(v), rx * s, ry * s, face * t)
    P(WING, (-30, -2), (-74, -18), (-70, 2), (-78, 10), (-28, 18))          # tail
    if legs:
        sl.line(layer, BEAK, 4 * s, (X(-6), Y(28)), (X(-8), Y(46)))
        sl.line(layer, BEAK, 4 * s, (X(12), Y(28)), (X(12), Y(46)))
    O(BODY, 0, 4, 40, 29, -14)
    O(BELLY, 10, 14, 27, 18, -14)
    O(BODY, 24, -20, 23, 22)                                               # head
    O(BELLY, 30, -10, 13, 9)
    O(WING, -10, 2, 26, 15, 12)
    P(WING, (-20, 4), (-52, 14), (-14, 18))
    if beak_open:
        P(BEAK, (43, -26), (66, -34), (45, -20))
        P(BEAK, (44, -18), (62, -8), (40, -12))
    else:
        P(BEAK, (43, -26), (66, -18), (43, -13))
    if shut:
        sl.line(layer, EYE, 3 * s, (X(24), Y(-24)), (X(30), Y(-21)), (X(36), Y(-24)))
    else:
        O(WHITE, 30, -24, 7, 7)
        O(EYE, 31, -24, 4.5, 4.5)
        O(WHITE, 33, -26, 1.6, 1.6)


def owl(sl, x, y, s=1.0, layer=2, look=0):
    O = lambda color, u, v, rx, ry, t=0: sl.oval(layer, color, x + u * s, y + v * s, rx * s, ry * s, t)
    P = lambda color, *pts: sl.poly(layer, color, *[(x + u * s, y + v * s) for u, v in pts])
    P(BODY, (-40, -36), (-34, -66), (-16, -46))
    P(BODY, (40, -36), (34, -66), (16, -46))
    O(BODY, 0, 2, 42, 54)
    O(BELLY, 0, 20, 28, 33)
    for i, (u, v) in enumerate(((-10, 14), (10, 14), (0, 28), (-13, 34), (13, 34))):
        P(WING, (u - 5, v), (u, v + 6), (u + 5, v), (u, v + 3))
    O(WING, -36, 10, 12, 30, 10)
    O(WING, 36, 10, 12, 30, -10)
    for side in (-17, 17):
        O(BELLY, side, -24, 20, 20)
        O(WHITE, side, -24, 14, 14)
        O(EYE, side + look, -23, 8, 8)
        O(WHITE, side + look + 3, -27, 2.5, 2.5)
    P(BEAK, (-7, -12), (7, -12), (0, 2))
    for u in (-16, 16):
        sl.line(layer, BEAK, 5 * s, (x + u * s, y + 52 * s), (x + u * s, y + 62 * s))


def hills(sl, y=190):
    sl.poly(0, HILL, (0, y), (40, y - 26), (85, y - 8), (130, y - 40), (190, y - 4), (255, y - 30), (255, 255), (0, 255))
    sl.poly(0, HILL2, (0, y + 24), (60, y + 2), (120, y + 30), (185, y + 8), (255, y + 34), (255, 255), (0, 255))


def cloud(sl, x, y, s=1.0):
    for u, v, r in ((0, 0, 15), (18, -8, 19), (40, 0, 14), (20, 5, 18)):
        sl.oval(0, CLOUD, x + u * s, y + v * s, r * s * 1.2, r * s * .8)


def branch(sl, y=190, layer=1):
    sl.line(layer, BARK, 17, (0, y + 14), (70, y + 2), (150, y + 8), (255, y - 10))
    sl.line(layer, BARK2, 7, (60, y + 6), (38, y + 40))
    sl.line(layer, BARK, 8, (185, y), (222, y - 36))
    for x, v, t in ((226, y - 44, -40), (210, y - 34, 190), (30, y + 44, 120), (48, y + 40, 40), (238, y - 12, -15)):
        sl.oval(layer, LEAF, x, v, 17, 8, t)
        sl.line(layer, LEAF2, 2, (x - 12 * math.cos(math.radians(t)), v - 12 * math.sin(math.radians(t))),
                (x + 12 * math.cos(math.radians(t)), v + 12 * math.sin(math.radians(t))))


def note(sl, x, y, s=1.0):
    sl.oval(1, INK, x, y, 11 * s, 8 * s, -20)
    sl.line(1, INK, 4 * s, (x + 9 * s, y), (x + 9 * s, y - 34 * s), (x + 22 * s, y - 24 * s))


def star(sl, x, y, r, layer=1, color=None):
    points = []
    for i in range(10):
        a, k = math.radians(-90 + i * 36), r if not i % 2 else r * .45
        points.append((x + k * math.cos(a), y + k * math.sin(a)))
    sl.poly(layer, color or STAR, *points)


def day():
    return Slide(0x7EC4E8, 0xE9F4E4)


def dawn():
    return Slide(0xF6A77A, 0xFCE5B8)


def dusk():
    return Slide(0x6D5C9E, 0xF4B58C)


def night():
    return Slide(0x16213F, 0x40577E)


def s_play():
    s = day(); cloud(s, 24, 46); s.oval(0, SUN, 206, 48, 22, 22); hills(s)
    branch(s, 200)
    s.oval(1, RED, 196, 172, 23, 23); s.line(1, WHITE, 5, (176, 164), (196, 176), (216, 166))
    bird(s, 98, 148, 1.15, beak_open=True)
    return s


def s_listen():
    s = dawn(); s.oval(0, SUN, 60, 170, 40, 40); hills(s, 200); branch(s, 194)
    note(s, 176, 84); note(s, 212, 124, .75); note(s, 196, 46, .6)
    bird(s, 98, 144, 1.15, beak_open=True, shut=True)
    return s


def s_read():
    s = dusk(); hills(s, 204)
    s.poly(1, RED, (24, 204), (128, 226), (232, 204), (232, 224), (128, 248), (24, 224))
    s.poly(1, PAGE, (28, 196), (126, 216), (126, 238), (28, 216))
    s.poly(1, WHITE, (228, 196), (130, 216), (130, 238), (228, 216))
    for i in range(3):
        s.line(1, METAL, 2, (44, 206 + i * 7), (112, 220 + i * 7))
        s.line(1, METAL, 2, (212, 206 + i * 7), (144, 220 + i * 7))
    owl(s, 128, 136, 1.15)
    return s


def s_watch():
    s = night(); s.oval(0, MOON, 196, 54, 30, 30); s.oval(0, NIGHT, 184, 46, 24, 24)
    for x, y, r in ((40, 40, 5), (90, 74, 3), (140, 28, 4), (230, 130, 3), (24, 120, 3)):
        star(s, x, y, r, 0)
    hills(s, 214); branch(s, 200); owl(s, 124, 134, 1.15, look=3)
    return s


def s_create():
    s = day(); cloud(s, 170, 60, .9); hills(s); branch(s, 208)
    bird(s, 122, 138, 1.05, legs=False)
    s.line(2, BARK2, 4, (182, 116), (222, 130))
    s.poly(2, NEST, (52, 166), (204, 166), (182, 214), (78, 214))
    for i in range(7):
        s.line(2, NEST2, 5, (56 + i * 20, 170 + (i % 3) * 5), (110 + i * 14, 208 - (i % 2) * 9))
        s.line(2, SUN, 2, (66 + i * 19, 196 - (i % 3) * 7), (112 + i * 16, 168 + (i % 2) * 8))
    s.line(2, NEST2, 8, (50, 166), (206, 166))
    return s


def s_tools():
    s = day(); hills(s, 206)
    s.poly(1, BARK, (146, 0), (208, 0), (214, 255), (140, 255))
    for i in range(9):
        s.line(1, BARK2, 4, (152 + (i * 23) % 50, i * 29 + 8), (154 + (i * 23) % 50, i * 29 + 26))
    s.oval(1, EYE, 162, 110, 8, 11)
    bird(s, 94, 142, 1.0, legs=False)
    s.line(2, BEAK, 4, (108, 168), (146, 182)); s.line(2, BEAK, 4, (104, 168), (146, 196))
    for x, y in ((176, 88), (190, 118), (172, 134)):
        s.line(2, SUN, 3, (x - 14, y + 2), (x - 2, y))
    return s


def s_recent():
    s = dusk(); s.oval(0, SUN, 196, 188, 34, 34); hills(s, 206)
    bird(s, 144, 112, .95, legs=False)
    s.poly(2, WING, (140, 108), (86, 40), (118, 100))
    bird(s, 66, 180, .55, layer=1, legs=False); s.poly(1, WING, (64, 178), (34, 138), (52, 176))
    bird(s, 40, 70, .36, layer=1, legs=False); s.poly(1, WING, (39, 68), (20, 44), (31, 68))
    return s


def s_manage():
    s = day(); cloud(s, 34, 56); hills(s, 200)
    for cx, cy, r, n in ((188, 172, 42, 10), (128, 214, 28, 8)):
        points = []
        for i in range(n * 4):
            a, k = 2 * math.pi * i / (n * 4), r if i % 4 < 2 else r * .76
            points.append((cx + k * math.cos(a), cy + k * math.sin(a)))
        s.poly(1, METAL, *points); s.oval(1, INK, cx, cy, r * .26, r * .26)
    bird(s, 92, 128, 1.05)
    return s


def s_quit():
    s = night(); s.oval(0, MOON, 58, 62, 28, 28)
    for x, y, r in ((130, 36, 4), (210, 66, 5), (180, 118, 3), (100, 90, 2), (232, 24, 3)):
        star(s, x, y, r, 0)
    hills(s, 212); branch(s, 196)
    bird(s, 116, 152, 1.15, shut=True)
    for x, y, k in ((182, 112, 1.0), (206, 84, .75), (222, 62, .55)):
        s.line(2, WHITE, 4 * k, (x - 10 * k, y - 10 * k), (x + 10 * k, y - 10 * k), (x - 10 * k, y + 10 * k), (x + 10 * k, y + 10 * k))
    return s


def s_game(v):
    s = [day, dawn, dusk, day][v]()
    if v == 0:
        cloud(s, 150, 44); hills(s); branch(s, 196); bird(s, 112, 146, 1.2)
    elif v == 1:
        s.oval(0, SUN, 200, 60, 26, 26); hills(s, 168)
        s.poly(1, WATER, (0, 186), (255, 180), (255, 255), (0, 255))
        for i in range(5):
            s.line(1, CLOUD, 3, (16 + i * 47, 208 + (i % 2) * 24), (46 + i * 47, 208 + (i % 2) * 24))
        bird(s, 122, 164, 1.2, legs=False)
        s.poly(2, WATER, (50, 188), (196, 188), (178, 204), (66, 204))
    elif v == 2:
        hills(s, 196)
        s.poly(1, BARK, (108, 170), (140, 170), (148, 255), (100, 255))
        s.poly(1, BARK2, (94, 164), (156, 164), (156, 180), (94, 180))
        bird(s, 122, 116, 1.2, face=-1)
    else:
        cloud(s, 30, 50); cloud(s, 180, 90, .8); hills(s, 214)
        s.line(1, INK, 3, (0, 182), (128, 194), (255, 180))
        bird(s, 132, 146, 1.1)
        bird(s, 42, 162, .5, layer=1)
    return s


def s_song():
    s = dawn(); cloud(s, 160, 50); hills(s, 206)
    s.line(1, INK, 3, (0, 196), (255, 186))
    bird(s, 78, 160, .8, beak_open=True, shut=True); bird(s, 190, 158, .8, face=-1, beak_open=True)
    note(s, 120, 82); note(s, 160, 112, .8); note(s, 138, 46, .6)
    return s


def s_star():
    s = dusk(); hills(s); branch(s, 200)
    star(s, 190, 78, 40, 1, SUN)
    bird(s, 102, 150, 1.15)
    return s


def s_folder():
    s = day(); cloud(s, 40, 48); hills(s); branch(s, 214)
    for x, t in ((88, -18), (128, 4), (168, 20)):
        s.oval(1, EGG, x, 160, 22, 29, t)
    s.poly(1, NEST, (38, 168), (218, 168), (190, 222), (66, 222))
    for i in range(8):
        s.line(1, NEST2, 5, (44 + i * 21, 174 + (i % 3) * 5), (100 + i * 15, 214 - (i % 2) * 8))
    bird(s, 62, 118, .65)
    return s


def s_search():
    s = day(); hills(s, 200); branch(s, 204)
    bird(s, 84, 156, 1.0)
    s.line(2, BARK2, 13, (190, 142), (224, 188))
    s.oval(2, METAL, 170, 114, 46, 46); s.oval(2, EGG, 170, 114, 35, 35); s.oval(2, WHITE, 156, 100, 9, 9)
    return s


def s_info():
    s = dawn(); hills(s); branch(s, 198); bird(s, 90, 148, 1.1)
    s.oval(2, WHITE, 190, 76, 38, 38); s.poly(2, WHITE, (164, 100), (146, 122), (184, 112))
    s.oval(2, INK, 190, 58, 6, 6); s.line(2, INK, 10, (190, 74), (190, 100))
    return s


SLIDES = (s_play, s_listen, s_read, s_watch, s_create, s_tools, s_recent, s_manage, s_quit,
          lambda: s_game(0), lambda: s_game(1), lambda: s_game(2), lambda: s_game(3),
          s_song, s_star, s_folder, s_search, s_info)
NAMES = ("PLAY", "LISTEN", "READ", "WATCH", "CREATE", "TOOLS", "RECENT", "MANAGE", "QUIT",
         "GAME0", "GAME1", "GAME2", "GAME3", "SONG", "STAR", "FOLDER", "SEARCH", "INFO")


def render():
    out = ["/* Generated by tools/lookout/generate-assets.py. Do not edit.",
           " * Slides: our own, GPL-2.0-or-later. Letters: M PLUS 1p, SIL OFL 1.1. */",
           "#ifndef LOOKOUT_ASSETS_H", "#define LOOKOUT_ASSETS_H", ""]

    def array(kind, name, values, per=24):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    for i, name in enumerate(NAMES):
        out.append(f"#define LS_{name} {i}U")
    # Each shape: layer, colour, count, then x y pairs on a 256 grid.
    data, starts, skies = [], [], []
    for make in SLIDES:
        slide = make()
        starts.append(len(data))
        for layer, color, points in slide.shapes:
            data += [layer, color, len(points)] + [v for p in points for v in p]
        skies += ["0x%06xU" % slide.top, "0x%06xU" % slide.bottom]
    starts.append(len(data))
    array("unsigned char", "lk_shapes", data)
    array("unsigned int", "lk_starts", starts, 12)
    array("unsigned int", "lk_skies", skies, 8)
    array("unsigned int", "lk_palette", ["0x%06xU" % c for c in COLORS], 8)
    array("unsigned int", "lk_plumage", ["0x%06xU" % c for p in PLUMAGE for c in p], 6)
    out.append(f"#define LK_PLUMAGES {len(PLUMAGE)}U")
    out.append("")
    out.append("struct lk_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, size in SIZES:
        font = ImageFont.truetype(str(FONT), size)
        glyphs, bits = [], []
        ascent = font.getmetrics()[0]
        for code in CODES:
            char = chr(code)
            box = font.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            pixels = b""
            if width and height:
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-box[0], -box[1]), char, font=font, fill=255)
                pixels = image.tobytes()
            glyphs.append("{%d,%d,%d,%d,%d,%d}" % (len(bits), width, height,
                                                   round(font.getlength(char)), box[0], box[1]))
            bits += pixels
        out.append(f"#define LK_{name}_ASCENT {ascent}")
        array("unsigned char", f"lk_{name.lower()}_bits", bits)
        array("struct lk_glyph", f"lk_{name.lower()}_glyphs", glyphs, 8)
    array("short", "lk_sine", [round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(1024)], 16)
    out += ["", "#endif", ""]
    return "\n".join(out)


def preview(folder):
    """Each slide as a PNG sheet, for looking at them."""
    sheet = Image.new("RGB", (6 * 256, 3 * 256))
    for n, make in enumerate(SLIDES):
        slide = make()
        im = Image.new("RGB", (256, 256))
        d = ImageDraw.Draw(im)
        for y in range(256):
            a, b = slide.top, slide.bottom
            d.line((0, y, 255, y), fill=tuple(((a >> s & 255) * (255 - y) + (b >> s & 255) * y) // 255 for s in (16, 8, 0)))
        for layer in range(3):
            for l, color, points in slide.shapes:
                if l != layer:
                    continue
                rgb = PLUMAGE[n % len(PLUMAGE)][color] if color < 3 else COLORS[color]
                d.polygon(points, fill=(rgb >> 16, rgb >> 8 & 255, rgb & 255))
        sheet.paste(im, ((n % 6) * 256, n // 6 * 256))
    sheet.save(pathlib.Path(folder) / "slides.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--preview", metavar="FOLDER")
    args = parser.parse_args()
    if args.preview:
        preview(args.preview)
        return
    text = render()
    if args.check:
        sys.exit(0 if OUT.is_file() and OUT.read_text() == text else "stale: " + str(OUT))
    OUT.write_text(text)


if __name__ == "__main__":
    main()
