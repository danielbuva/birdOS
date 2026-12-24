#!/usr/bin/env python3
"""Amber's letters, icons and home wallpaper, made at build time.

The icons and the wallpaper are drawn here by this program: our own, taken from
no other system. The letters are Noto Sans SemiBold (SIL Open Font License,
NotoSans-OFL.txt), cut down to Latin-1. Writes launcher/amber/assets.generated.h;
--check fails if it is stale."""
import argparse
import math
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/amber/assets.generated.h"
CODES = list(range(32, 127)) + list(range(160, 256))
FONTS = (("list", 22, 30), ("head", 24, 33))  # name, pixels, line height

BG_W, BG_H = 360, 240          # the wallpaper, shown at twice the size
TEX_R, TEX_A = 96, 512         # the disk's texture: rings and turns


# ---- letters ----

def packed(image):
    """4-bit alpha, two pixels a byte, high first; each row starts a byte."""
    w, h = image.size
    px = image.load()
    out = bytearray()
    for y in range(h):
        for x in range(0, w, 2):
            a = (px[x, y] + 8) // 17
            b = (px[x + 1, y] + 8) // 17 if x + 1 < w else 0
            out.append(a << 4 | b)
    return out


def letters(size, line):
    font = ImageFont.truetype(str(HERE / "NotoSans-SemiBold.ttf"), size,
                              layout_engine=ImageFont.Layout.BASIC)
    advance = [int(font.getlength(chr(c)) + 0.5) for c in CODES]
    cell = (max(advance) + 3) & ~1
    data = bytearray()
    ascent, descent = font.getmetrics()
    base = (line - (ascent + descent)) // 2
    for code in CODES:
        image = Image.new("L", (cell, line), 0)
        ImageDraw.Draw(image).text((0, base), chr(code), font=font, fill=255)
        data += packed(image)
    return cell, advance, data


# ---- icons: round strokes on a 24 by 24 field, drawn large and shrunk ----

SCALE = 16


class Pen:
    def __init__(self, width=1.7):
        self.image = Image.new("L", (24 * SCALE, 24 * SCALE), 0)
        self.d = ImageDraw.Draw(self.image)
        self.w = width

    def line(self, *points, fill=255, width=None):
        w = (width or self.w) * SCALE
        pts = [(x * SCALE, y * SCALE) for x, y in points]
        self.d.line(pts, fill=fill, width=int(w), joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=fill)

    def loop(self, *points):
        self.line(*points, points[0], points[1])

    def arc(self, cx, cy, r, a0, a1, **kw):
        steps = max(8, int(abs(a1 - a0) / 6))
        self.line(*[(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
                     cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
                    for i in range(steps + 1)], **kw)

    def box(self, x0, y0, x1, y1, r=1.5):
        self.arc(x0 + r, y0 + r, r, 180, 270)
        self.line((x0 + r, y0), (x1 - r, y0))
        self.arc(x1 - r, y0 + r, r, 270, 360)
        self.line((x1, y0 + r), (x1, y1 - r))
        self.arc(x1 - r, y1 - r, r, 0, 90)
        self.line((x1 - r, y1), (x0 + r, y1))
        self.arc(x0 + r, y1 - r, r, 90, 180)
        self.line((x0, y1 - r), (x0, y0 + r))

    def dot(self, x, y, r):
        self.d.ellipse(((x - r) * SCALE, (y - r) * SCALE, (x + r) * SCALE, (y + r) * SCALE), fill=255)


def star(p):
    pts = []
    for i in range(10):
        a = math.radians(-90 + 36 * i)
        r = 9.5 if i % 2 == 0 else 4.4
        pts.append((12 + r * math.cos(a), 12.8 + r * math.sin(a)))
    p.loop(*pts)


def gear(p):
    pts = []
    for i in range(8):
        for off, r in ((-15, 7.4), (-9, 9.6), (9, 9.6), (15, 7.4)):
            a = math.radians(45 * i + off)
            pts.append((12 + r * math.cos(a), 12 + r * math.sin(a)))
    p.loop(*pts)
    p.arc(12, 12, 3.2, 0, 360)


def icon(name, width):
    p = Pen(width)
    if name == "PLAY":
        p.loop((7.5, 4.5), (19.5, 12), (7.5, 19.5))
    elif name == "LISTEN":
        p.line((9, 17.5), (9, 5.5), (19, 3.8), (19, 15.5))
        p.arc(6.4, 17.8, 2.6, 0, 360)
        p.arc(16.4, 15.8, 2.6, 0, 360)
    elif name == "READ":
        p.line((12, 6), (12, 20))
        p.line((12, 6), (8, 4), (3.5, 4.5), (3.5, 18), (8, 17.8), (12, 20), (16, 17.8), (20.5, 18),
               (20.5, 4.5), (16, 4), (12, 6))
    elif name == "WATCH":
        p.box(3, 5, 21, 17.5)
        p.line((8, 20.5), (16, 20.5))
        p.loop((10, 8.5), (15, 11.2), (10, 14))
    elif name == "CREATE":
        p.loop((4, 20), (5, 15.5), (15.5, 5), (19, 8.5), (8.5, 19))
        p.line((13.5, 7), (17, 10.5))
    elif name == "TOOLS":
        p.arc(16, 8, 5, -15, 100)
        p.arc(16, 8, 5, 170, 285)
        p.line((12.6, 11.6), (5, 19.2))
        p.line((17.4, 3.4), (15.4, 6.4), (17.6, 8.6), (20.6, 6.6))
    elif name == "RECENT":
        p.arc(12.5, 12, 8.5, -150, 165)
        p.line((3.6, 5.2), (5.0, 8.0), (8.0, 7.2))
        p.line((12, 7.5), (12, 12.5), (15.8, 12.5))
    elif name == "MANAGE":
        gear(p)
    elif name == "QUIT":
        p.arc(12, 13, 8, -58, 238)
        p.line((12, 3), (12, 12))
    elif name == "FAVORITES":
        star(p)
    elif name == "FOLDER":
        p.loop((3, 6), (9.5, 6), (11.5, 8.5), (21, 8.5), (21, 19), (3, 19))
    elif name == "GAME":
        p.box(4.5, 3.5, 19.5, 20.5, 2)
        p.line((5, 9), (19, 9))
    elif name == "SONG":
        p.line((10, 17), (10, 5), (17, 8))
        p.arc(7.4, 17.3, 2.6, 0, 360)
    elif name == "PAGE":
        p.loop((5.5, 3.5), (14, 3.5), (18.5, 8), (18.5, 20.5), (5.5, 20.5))
        p.line((8.5, 12), (15.5, 12))
        p.line((8.5, 16), (15.5, 16))
    elif name == "APP":
        for x, y in ((4, 4), (14, 4), (4, 14), (14, 14)):
            p.box(x, y, x + 6, y + 6, 1.4)
    elif name == "SEARCH":
        p.arc(10.5, 10.5, 6.5, 0, 360)
        p.line((15.5, 15.5), (20, 20))
    return p.image


ICONS = ["PLAY", "LISTEN", "READ", "WATCH", "CREATE", "TOOLS", "RECENT", "MANAGE", "QUIT",
         "FAVORITES", "FOLDER", "GAME", "SONG", "PAGE", "APP", "SEARCH"]
ICON_SETS = (("big", 88, 1.45), ("mid", 76, 1.55), ("small", 22, 2.3))


# ---- the wallpaper: a disk of dust turning round a dark middle ----

def noise_grid(rng, w, h):
    return [[rng.random() for _ in range(w)] for _ in range(h)]


def sample(grid, x, y):
    """Smooth value noise that repeats at the grid's edges."""
    h, w = len(grid), len(grid[0])
    ix, iy = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - ix, y - iy
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = grid[iy % h][ix % w], grid[iy % h][(ix + 1) % w]
    c, d = grid[(iy + 1) % h][ix % w], grid[(iy + 1) % h][(ix + 1) % w]
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy


def mix(a, b, t):
    t = min(1.0, max(0.0, t))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def rgb565(c):
    r, g, b = (min(255, max(0, int(v + 0.5))) for v in c)
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


def background():
    rng = random.Random(34)
    n1, n2, n3 = noise_grid(rng, 64, 64), noise_grid(rng, 64, 64), noise_grid(rng, 64, 64)
    out = []
    for y in range(BG_H):
        for x in range(BG_W):
            u, v = x / BG_W, y / BG_H
            c = mix((10, 22, 44), (2, 3, 8), v * 1.3 - u * 0.2)
            glow = max(0.0, 1 - math.hypot((x - 310) / 150, (y - 105) / 80))
            c = mix(c, (50, 110, 170), glow * glow * 0.9)
            f = sample(n1, x / 38, y / 30) * 0.55 + sample(n2, x / 13, y / 11) * 0.3 + sample(n3, x / 5, y / 5) * 0.15
            cloud = max(0.0, 1 - math.hypot((x - 40) / 230, (y - 185) / 125))
            c = mix(c, mix((48, 24, 20), (150, 84, 58), (f - 0.45) * 3), cloud * (f - 0.22) * 2.6)
            out.append(c)
    for _ in range(150):
        x, y = rng.randrange(BG_W), rng.randrange(BG_H)
        k = rng.random() ** 3
        tint = rng.choice(((255, 255, 255), (170, 200, 255), (255, 190, 140)))
        out[y * BG_W + x] = mix(out[y * BG_W + x], tint, 0.25 + 0.75 * k)
    x, y = 205, 6
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            a = max(0.0, 1 - math.hypot(dx, dy) / 3.2)
            out[(y + dy) * BG_W + x + dx] = mix(out[(y + dy) * BG_W + x + dx], (150, 210, 255), a)
    return [rgb565(c) for c in out]


def disk():
    """Colour and cover for each ring (inside out) and turn."""
    rng = random.Random(720)
    g1, g2, g3 = noise_grid(rng, 16, 48), noise_grid(rng, 32, 64), noise_grid(rng, 128, 32)
    # radius (0..1), colour, cover
    stops = [(0.00, (4, 5, 12), 1.0), (0.15, (16, 16, 26), 1.0), (0.21, (120, 110, 120), 1.0),
             (0.27, (238, 232, 224), 1.0), (0.38, (210, 214, 226), 0.95), (0.47, (226, 170, 124), 0.95),
             (0.57, (206, 108, 58), 0.92), (0.68, (132, 72, 50), 0.82), (0.82, (88, 50, 42), 0.55),
             (1.00, (50, 30, 30), 0.0)]
    colour, cover = [], []
    for ri in range(TEX_R):
        r = ri / (TEX_R - 1)
        k = next(i for i in range(1, len(stops)) if stops[i][0] >= r)
        (r0, c0, a0), (r1, c1, a1) = stops[k - 1], stops[k]
        t = (r - r0) / (r1 - r0)
        base, alpha = mix(c0, c1, t), a0 + (a1 - a0) * t
        for ai in range(TEX_A):
            turn = ai / TEX_A
            swirl = turn + r * 0.9
            n = (sample(g1, swirl * 16, r * 20) * 0.55 + sample(g2, swirl * 32, r * 32) * 0.35
                 + sample(g3, swirl * 64, r * 30) * 0.1)
            strength = 0.3 if r < 0.2 else 0.95
            light = 1 + (n - 0.5) * strength * 1.6
            c = tuple(v * light for v in base)
            ember = sample(g3, swirl * 128 + 7, r * 31 + 3)
            if ember > 0.80 and 0.45 < r < 0.85:
                c = mix(c, (255, 190, 90), (ember - 0.80) * 5)
            colour.append(rgb565(c))
            a = alpha * (1 + (n - 0.5) * (1.4 if r > 0.5 else 0.3))
            cover.append(int(min(1.0, max(0.0, a)) * 32 + 0.5))
    return colour, cover


# ---- the header ----

def array(kind, name, data, per=20):
    lines = [f"static const {kind} {name}[{len(data)}] = {{"]
    for i in range(0, len(data), per):
        lines.append("    " + ",".join(str(b) for b in data[i:i + per]) + ",")
    lines.append("};")
    return "\n".join(lines)


def build():
    out = ["/* Made by tools/amber/generate-assets.py. Letters: Noto Sans, SIL OFL 1.1. */"]
    for name, size, line in FONTS:
        cell, advance, data = letters(size, line)
        out += [f"#define AM_{name.upper()}_CELL {cell}", f"#define AM_{name.upper()}_LINE {line}",
                array("u8", f"am_{name}_advance", advance), array("u8", f"am_{name}_letters", data, 32)]
    out.append("enum { " + ", ".join(f"AI_{n}" for n in ICONS) + ", AI_COUNT };")
    for name, size, width in ICON_SETS:
        data = bytearray()
        for n in ICONS:
            data += packed(icon(n, width).resize((size, size), Image.LANCZOS))
        out += [f"#define AM_ICON_{name.upper()} {size}", array("u8", f"am_icons_{name}", data, 32)]
    colour, cover = disk()
    out += [f"#define AM_TEX_R {TEX_R}", f"#define AM_TEX_A {TEX_A}",
            array("u16", "am_sky", background(), 16), array("u16", "am_disk", colour, 16),
            array("u8", "am_disk_cover", cover, 32), ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit("launcher/amber/assets.generated.h is stale: run tools/amber/generate-assets.py")
        return
    OUT.write_text(text)


if __name__ == "__main__":
    main()
