#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hummingbird's charms and letters (apps/hummingbird/README.md).

    generate-assets.py                 write launcher/hummingbird/assets.generated.h
    generate-assets.py --sheet OUT.png the charms side by side, to look at

Every charm is drawn here from shapes and lit by the few lines below: our own
art. The letters are Fredoka (SIL OFL 1.1, Fredoka-OFL.txt). Needs Pillow and
numpy."""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/hummingbird/assets.generated.h"
S = 512          # a charm is drawn this large
SIZE = 128       # and kept this large


# ---- shapes ----

class Shape:
    def __init__(self):
        self.image = Image.new("L", (S, S), 0)
        self.draw = ImageDraw.Draw(self.image)

    def disc(self, x, y, r, fill=255):
        self.draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)
        return self

    def oval(self, x0, y0, x1, y1, fill=255):
        self.draw.ellipse((x0, y0, x1, y1), fill=fill)
        return self

    def ring(self, x, y, r, width):
        self.disc(x, y, r).disc(x, y, r - width, 0)
        return self

    def rect(self, x0, y0, x1, y1, r=0, fill=255):
        self.draw.rounded_rectangle((x0, y0, x1, y1), r, fill=fill)
        return self

    def poly(self, points, fill=255):
        self.draw.polygon(points, fill=fill)
        return self

    def line(self, points, width, fill=255):
        self.draw.line(points, fill=fill, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            self.disc(x, y, width / 2, fill)
        return self

    def soft(self, r):
        """Rounds the corners."""
        self.image = self.image.filter(ImageFilter.GaussianBlur(r)).point(lambda v: 255 if v > 127 else 0)
        self.draw = ImageDraw.Draw(self.image)
        return self

    def mask(self):
        return np.asarray(self.image, np.float32) / 255.0


def heart(cx, cy, w):
    points = []
    for i in range(120):
        t = i / 120 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        points.append((cx + x * w / 32, cy - (y + 2.5) * w / 32))
    return points


def star(cx, cy, r, inner, points=5, turn=-90):
    return [(cx + (r if i % 2 == 0 else inner) * math.cos(math.radians(turn + i * 180 / points)),
             cy + (r if i % 2 == 0 else inner) * math.sin(math.radians(turn + i * 180 / points)))
            for i in range(points * 2)]


# ---- light ----

def blur(a, r):
    image = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return np.asarray(image.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0


def normals(mask, bevel, depth):
    """A puffed surface: flat in the middle, falling away at the edge."""
    h = np.clip(blur(mask, bevel) * 2.0 - 1.0, 0, 1)
    h = np.sqrt(np.clip(1.0 - (1.0 - h) ** 2, 0, 1))
    h = blur(h * 0.7 + blur(mask, bevel * 2.5) * 0.3, 3)
    gy, gx = np.gradient(h * depth)
    n = np.dstack((-gx, -gy, np.ones_like(gx)))
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def ramp(t, stops):
    t = np.clip(t, 0, 1)
    at = [s for s, _ in stops]
    return np.dstack([np.interp(t, at, [c[i] for _, c in stops]) for i in range(3)])


LIGHT = np.array((-0.45, -0.72, 0.53))
LIGHT = LIGHT / np.linalg.norm(LIGHT)
Y, X = np.mgrid[0:S, 0:S].astype(np.float32)


def reflected(n):
    return 2.0 * n[..., 2:3] * n - np.array((0.0, 0.0, 1.0))


def glint(n, sharp):
    r = reflected(n)
    return np.clip(r @ LIGHT, 0, 1) ** sharp


def chrome(mask, tint=(255, 255, 255), bevel=14, depth=70):
    n = normals(mask, bevel, depth)
    r = reflected(n)
    # What a polished charm mirrors: a pale sky, a dark horizon, a pink table.
    sweep = r[..., 1] * 0.5 + 0.5 + (Y - 290) / S * 0.55 + 0.05 * np.sin((X + Y * 0.6) / 37.0)
    c = ramp(sweep, [(0.0, (236, 244, 255)), (0.28, (255, 255, 255)), (0.47, (158, 168, 205)),
                     (0.55, (82, 68, 118)), (0.66, (196, 150, 196)), (0.84, (255, 222, 238)),
                     (1.0, (178, 150, 200))])
    c = c * (np.array(tint, np.float32) / 255.0)
    c += (glint(n, 24) * 210)[..., None]
    return np.clip(c, 0, 255)


def jelly(mask, colour, bevel=24, depth=80):
    n = normals(mask, bevel, depth)
    base = np.array(colour, np.float32)
    lit = np.clip(n @ LIGHT, 0, 1)[..., None]
    c = base * (0.56 + 0.62 * lit)
    # Light that went in at the top comes out at the foot.
    low = np.clip(n[..., 1], 0, 1)[..., None]
    c += low * (255 - base) * 0.75 + low * base * 0.35
    ys = np.nonzero(mask > 0.5)[0]
    top, bottom = ys.min(), ys.max()
    high = np.clip(1.0 - (Y - top) / ((bottom - top) * 0.52), 0, 1)
    inner = np.clip(blur(mask, bevel) * 2.4 - 1.35, 0, 1)
    c += (high * inner * 0.55)[..., None] * (255 - c)
    c += (glint(n, 40) * 235)[..., None]
    return np.clip(c, 0, 255)


def gem(mask, colour, cx, cy, r, facets=8):
    base = np.array(colour, np.float32)
    angle = np.arctan2(Y - cy, X - cx)
    dist = np.hypot(X - cx, Y - cy) / r
    wedge = np.floor((angle / (2 * math.pi) + 1.0) * facets)
    table = dist < 0.52
    inner_wedge = np.floor((angle / (2 * math.pi) + 1.0) * facets + 0.5)
    lit = np.cos(wedge * 2 * math.pi / facets + 2.2) * 0.5 + 0.5
    lit = np.where(table, 0.55 + 0.45 * ((inner_wedge % 2)) - (Y - cy) / r * 0.35, lit)
    c = ramp(lit, [(0.0, tuple(base * 0.55)), (0.5, tuple(base)), (1.0, tuple(base * 0.25 + 191))])
    spark = np.exp(-(((X - cx + r * 0.28) ** 2 + (Y - cy + r * 0.34) ** 2) / (r * 0.17) ** 2))
    c += spark[..., None] * (255 - c)
    return np.clip(c, 0, 255)


class Charm:
    """Layers painted one over another, each with its own dark edge."""

    def __init__(self):
        self.rgb = np.zeros((S, S, 3), np.float32)
        self.a = np.zeros((S, S), np.float32)

    def put(self, mask, colours, edge=True):
        if edge:
            grown = np.clip(blur(mask, 4) * 6.0, 0, 1)
            self._over(grown * 0.8, np.array((88, 54, 108), np.float32))
        self._over(mask, colours)

    def _over(self, m, colours):
        out = m + self.a * (1 - m)
        keep = np.where(out > 0, self.a * (1 - m) / np.maximum(out, 1e-6), 0)
        self.rgb = colours * (1 - keep)[..., None] + self.rgb * keep[..., None]
        self.a = out

    def chrome(self, shape, **kw):
        m = shape.mask()
        self.put(m, chrome(m, **kw))

    def gold(self, shape, **kw):
        m = shape.mask()
        self.put(m, chrome(m, tint=(255, 208, 128), **kw))

    def jelly(self, shape, colour, **kw):
        m = shape.mask()
        self.put(m, jelly(m, colour, **kw))

    def stone(self, x, y, r, colour, rim=True):
        if rim:
            self.chrome(Shape().disc(x, y, r + 9), bevel=5, depth=30)
        m = Shape().disc(x, y, r).mask()
        self.put(m, gem(m, colour, x, y, r), edge=False)

    def pearl(self, x, y, r):
        self.jelly(Shape().disc(x, y, r), (232, 214, 236), bevel=int(r * 0.45), depth=r * 1.6)

    def spark(self, x, y, r):
        d = np.abs(X - x) ** 0.55 + np.abs(Y - y) ** 0.55
        m = np.clip((r ** 0.55 - d) * 1.6, 0, 1)
        self._over(np.maximum(m, np.exp(-((X - x) ** 2 + (Y - y) ** 2) / (r * 0.2) ** 2)),
                   np.array((255, 255, 255), np.float32))

    def bail(self, top=120):
        """The loop a charm hangs by: its top is where it swings from."""
        self.chrome(Shape().ring(256, 62, 40, 20), bevel=5, depth=28)
        self.chrome(Shape().rect(238, 90, 274, top + 14, 12), bevel=7, depth=36)

    def image(self):
        rgba = np.dstack((self.rgb, self.a * 255))
        big = Image.fromarray(np.clip(rgba + 0.5, 0, 255).astype(np.uint8), "RGBA")
        return big.convert("RGBa").resize((SIZE, SIZE), Image.LANCZOS).convert("RGBA")


PINK, HOT = (255, 120, 188), (238, 62, 150)
LILAC, AQUA = (176, 138, 255), (78, 208, 226)
BUTTER, MINT = (255, 204, 84), (110, 222, 164)
SKY, PEACH = (116, 176, 255), (255, 150, 116)


def play(c):
    c.bail(130)
    c.chrome(Shape().poly(heart(256, 296, 396)))
    c.jelly(Shape().poly(heart(256, 297, 332)), HOT, bevel=44, depth=130)
    c.chrome(Shape().poly([(206, 214), (206, 378), (352, 296)]).soft(9), bevel=10, depth=50)
    c.spark(150, 196, 46)


def listen(c):
    c.bail(112)
    band = Shape().ring(256, 286, 184, 52)
    band.draw.rectangle((0, 300, S, S), fill=0)
    c.chrome(band, bevel=10, depth=55)
    for x0 in (50, 334):
        c.chrome(Shape().rect(x0 - 6, 262, x0 + 134, 450, 62))
        c.jelly(Shape().rect(x0 + 14, 282, x0 + 114, 430, 48), LILAC, bevel=28, depth=90)
    c.stone(110, 356, 26, PINK)
    c.stone(402, 356, 26, PINK)
    c.spark(402, 176, 40)


def read(c):
    c.bail(148)
    c.chrome(Shape().poly([(56, 160), (256, 190), (456, 160), (456, 424), (256, 462), (56, 424)]).soft(12))
    for side in (-1, 1):
        def x(v, side=side):
            return 256 + side * v
        page = Shape().poly([(x(6), 204), (x(60), 174), (x(128), 168), (x(178), 180), (x(178), 400),
                             (x(110), 394), (x(50), 408), (x(6), 434)]).soft(6)
        c.jelly(page, (246, 228, 246), bevel=16, depth=36)
        for i in range(4):
            c.put(Shape().line([(x(44), 232 + i * 40), (x(142), 224 + i * 40)], 13).mask(),
                  np.array((176, 138, 220), np.float32), edge=False)
    c.jelly(Shape().poly([(326, 160), (380, 160), (380, 300), (353, 272), (326, 300)]), HOT, bevel=9)
    c.stone(256, 176, 30, AQUA)
    c.spark(104, 180, 38)


def watch(c):
    c.bail(134)
    c.chrome(Shape().rect(70, 200, 442, 452, 44))
    c.jelly(Shape().rect(96, 254, 416, 428, 28), AQUA, bevel=30, depth=80)
    c.chrome(Shape().poly([(70, 178), (424, 122), (440, 186), (86, 244)]).soft(10), bevel=10)
    for i in range(4):
        x = 112 + i * 84
        c.jelly(Shape().poly([(x, 182 - i * 13), (x + 40, 176 - i * 13), (x + 12, 230 - i * 13),
                              (x - 26, 236 - i * 13)]), HOT, bevel=8, depth=30)
    c.put(Shape().poly(heart(256, 340, 130)).mask(), np.array((255, 255, 255), np.float32))
    c.stone(98, 210, 22, BUTTER)
    c.spark(400, 236, 40)


def create(c):
    c.bail(128)
    palette = Shape().oval(52, 138, 470, 456).disc(372, 372, 50, 0).disc(470, 420, 70, 0).soft(10)
    c.chrome(palette)
    inner = Shape().oval(76, 162, 446, 432).disc(372, 372, 68, 0).disc(470, 420, 90, 0).soft(10)
    c.jelly(inner, (255, 214, 232), bevel=26, depth=70)
    for x, y, colour in ((150, 250, HOT), (236, 208, BUTTER), (332, 222, MINT), (380, 292, SKY), (146, 344, LILAC)):
        c.stone(x, y, 36, colour)
    c.spark(250, 340, 48)


def tools(c):
    c.bail(128)
    c.chrome(Shape().line([(256, 270), (256, 452)], 50), bevel=12)
    c.chrome(Shape().rect(256, 372, 340, 404, 14).rect(256, 424, 362, 458, 14), bevel=8)
    c.chrome(Shape().poly(heart(256, 222, 260)))
    c.jelly(Shape().poly(heart(256, 224, 176)), LILAC, bevel=22, depth=70)
    c.stone(256, 216, 34, PINK)
    c.spark(160, 160, 42)


def recent(c):
    c.bail(120)
    c.chrome(Shape().rect(228, 118, 284, 170, 16))
    c.chrome(Shape().disc(256, 310, 166))
    c.jelly(Shape().disc(256, 310, 130), (214, 232, 255), bevel=26, depth=60)
    ink = np.array((92, 58, 128), np.float32)
    for i in range(12):
        t = i * math.pi / 6
        c.put(Shape().disc(256 + 102 * math.sin(t), 310 - 102 * math.cos(t), 9 if i % 3 else 14).mask(), ink,
              edge=False)
    c.put(Shape().line([(256, 310), (256, 232)], 22).line([(256, 310), (318, 342)], 22).mask(), ink, edge=False)
    c.stone(256, 310, 22, HOT)
    c.spark(148, 212, 46)


def manage(c):
    c.bail(122)
    for k in range(6):
        t = k * math.pi / 3
        c.chrome(Shape().disc(256 + 108 * math.sin(t), 298 - 108 * math.cos(t), 72), bevel=26, depth=110)
    for k in range(6):
        t = k * math.pi / 3
        c.jelly(Shape().disc(256 + 112 * math.sin(t), 298 - 112 * math.cos(t), 46), MINT, bevel=20, depth=80)
    c.chrome(Shape().disc(256, 298, 80), bevel=20, depth=80)
    c.stone(256, 298, 54, BUTTER, rim=False)
    c.spark(348, 180, 40)


def quit_(c):
    c.bail(118)
    moon = Shape().disc(244, 300, 174).disc(336, 244, 146, 0).soft(7)
    c.chrome(moon)
    inner = Shape().disc(244, 300, 150).disc(336, 244, 170, 0).soft(7)
    c.jelly(inner, SKY, bevel=18, depth=70)
    c.chrome(Shape().line([(380, 170), (380, 262)], 10), bevel=3, depth=10)
    c.gold(Shape().poly(star(380, 312, 70, 33)).soft(5), bevel=14)
    c.stone(150, 372, 24, PINK)
    c.spark(128, 226, 40)


def favorites(c):
    c.bail(122)
    c.gold(Shape().poly(star(256, 308, 214, 108)).soft(14), bevel=30, depth=110)
    c.jelly(Shape().poly(star(256, 308, 148, 76)).soft(10), BUTTER, bevel=26, depth=90)
    c.stone(256, 312, 40, HOT)
    c.spark(170, 236, 48)


def butterfly(c):
    c.bail(150)
    for side in (-1, 1):
        def x(v, side=side):
            return 256 + side * v
        upper = Shape().poly([(x(10), 270), (x(96), 152), (x(196), 138), (x(208), 224), (x(150), 300)]).soft(22)
        lower = Shape().poly([(x(10), 300), (x(150), 310), (x(168), 396), (x(100), 452), (x(32), 400)]).soft(22)
        c.chrome(upper)
        c.chrome(lower)
        c.jelly(Shape().poly([(x(34), 260), (x(104), 178), (x(174), 164), (x(182), 224), (x(134), 280)]).soft(18),
                PINK, bevel=18)
        c.jelly(Shape().poly([(x(34), 318), (x(128), 328), (x(142), 386), (x(94), 424), (x(46), 388)]).soft(16),
                LILAC, bevel=16)
        c.chrome(Shape().line([(x(8), 236), (x(56), 156)], 12).disc(x(56), 156, 15), bevel=4, depth=14)
        c.stone(x(120), 224, 24, AQUA)
    c.chrome(Shape().rect(232, 168, 280, 430, 24), bevel=14)


def jewel(c):
    c.bail(132)
    c.chrome(Shape().poly([(146, 130), (366, 130), (466, 254), (256, 474), (46, 254)]).soft(14), bevel=14)
    body = Shape().poly([(160, 156), (352, 156), (434, 256), (256, 442), (78, 256)]).mask()
    facets = Image.new("RGB", (S, S), (176, 138, 255))
    d = ImageDraw.Draw(facets)
    for points, colour in (([(160, 156), (200, 254), (78, 256)], (214, 190, 255)),
                           ([(160, 156), (256, 156), (200, 254)], (246, 234, 255)),
                           ([(256, 156), (312, 254), (200, 254)], (188, 152, 255)),
                           ([(256, 156), (352, 156), (312, 254)], (232, 214, 255)),
                           ([(352, 156), (434, 256), (312, 254)], (150, 112, 232)),
                           ([(78, 256), (200, 254), (256, 442)], (160, 120, 244)),
                           ([(200, 254), (312, 254), (256, 442)], (206, 176, 255)),
                           ([(312, 254), (434, 256), (256, 442)], (124, 88, 210))):
        d.polygon(points, fill=colour)
    c.put(body, np.asarray(facets, np.float32), edge=False)
    c.spark(190, 196, 56)


def bird(c):
    """The hummingbird by the battery."""
    c.jelly(Shape().poly([(196, 300), (60, 436), (132, 442), (158, 418), (240, 342)]).soft(8), LILAC, bevel=14)
    c.jelly(Shape().oval(148, 214, 344, 368), MINT, bevel=40, depth=130)
    c.jelly(Shape().disc(326, 212, 68), (64, 196, 208), bevel=26, depth=90)
    c.jelly(Shape().oval(238, 250, 340, 340), HOT, bevel=24, depth=70)
    c.chrome(Shape().poly([(380, 196), (502, 170), (502, 180), (384, 224)]), bevel=4, depth=14)
    c.jelly(Shape().poly([(268, 282), (100, 92), (196, 104), (318, 244)]).soft(14), SKY, bevel=18)
    c.put(Shape().disc(346, 200, 15).mask(), np.array((44, 24, 70), np.float32), edge=False)
    c.put(Shape().disc(351, 195, 5).mask(), np.array((255, 255, 255), np.float32), edge=False)


CHARMS = (("PLAY", play), ("LISTEN", listen), ("READ", read), ("WATCH", watch), ("CREATE", create),
          ("TOOLS", tools), ("RECENT", recent), ("MANAGE", manage), ("QUIT", quit_),
          ("FAVORITES", favorites), ("COLLECTIONS", butterfly), ("OTHER", jewel), ("BIRD", bird))


def draw():
    out = []
    for name, maker in CHARMS:
        charm = Charm()
        maker(charm)
        out.append((name, charm.image()))
    return out


def sheet(path):
    charms = draw()
    page = Image.new("RGBA", (SIZE * 7 * 2, SIZE * 2 * 2), (238, 224, 244, 255))
    for i, (_, image) in enumerate(charms):
        big = image.resize((SIZE * 2, SIZE * 2), Image.NEAREST)
        page.alpha_composite(big, (i % 7 * SIZE * 2, i // 7 * SIZE * 2))
    page.save(path)


# ---- the header ----

FONTS = (("BIG", "Fredoka-SemiBold.woff", 46), ("HEAD", "Fredoka-SemiBold.woff", 30),
         ("MID", "Fredoka-Medium.woff", 23), ("SMALL", "Fredoka-Medium.woff", 17))


def numbers(values):
    values = list(values)
    return "".join("    " + "".join(f"{v}," for v in values[i:i + 24]) + "\n" for i in range(0, len(values), 24))


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--sheet":
        sheet(sys.argv[2])
        return
    out = ["/* Generated by tools/hummingbird/generate-assets.py. Do not edit.\n"
           " * Charms: our own, GPL-2.0-or-later. Letters: Fredoka, SIL OFL 1.1. */\n"
           "#ifndef HUMMINGBIRD_ASSETS_H\n#define HUMMINGBIRD_ASSETS_H\n\n"]
    charms = draw()
    for i, (name, _) in enumerate(charms):
        out.append(f"#define HB_CHARM_{name} {i}U\n")
    out.append(f"#define HB_CHARMS {len(charms)}U\n#define HB_SIZE {SIZE}\n\n")
    palettes, pixels, alphas = [], [], []
    for _, image in charms:
        a = np.asarray(image)
        flat = Image.fromarray(a[..., :3]).quantize(128, Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        colours = flat.getpalette()[:768]
        colours += [0] * (768 - len(colours))
        palettes += [colours[i] << 16 | colours[i + 1] << 8 | colours[i + 2] for i in range(0, 768, 3)]
        a = a.copy()
        # 64 steps of edge: the eye sees no more, and the start archive is smaller.
        a[..., 3] = np.where(a[..., 3] > 251, 255, a[..., 3] & 0xfc)
        clear = a[..., 3] == 0
        pixels += list(np.where(clear, 0, np.asarray(flat)).ravel())
        alphas += list(a[..., 3].ravel())
    out.append(f"static const unsigned int hb_palettes[{len(palettes)}] = {{\n{numbers(palettes)}}};\n")
    out.append(f"static const unsigned char hb_pixels[{len(pixels)}] = {{\n{numbers(pixels)}}};\n")
    out.append(f"static const unsigned char hb_alphas[{len(alphas)}] = {{\n{numbers(alphas)}}};\n")
    out.append("\nstruct hb_glyph { unsigned int at; unsigned char width, height, advance; signed char left, top; };\n")
    for name, file, size in FONTS:
        font = ImageFont.truetype(str(HERE / file), size)
        ascent = font.getmetrics()[0]
        bits, glyphs = [], []
        for code in range(32, 127):
            box = font.getbbox(chr(code))
            w, h = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            glyph = Image.new("L", (w, h))
            if w and h:
                ImageDraw.Draw(glyph).text((-box[0], -box[1]), chr(code), 255, font=font)
            glyphs.append(f"{{{len(bits)},{w},{h},{round(font.getlength(chr(code)))},{box[0]},{box[1]}}}")
            bits += list(np.asarray(glyph).ravel()) if w and h else []
        out.append(f"#define HB_{name}_ASCENT {ascent}\n")
        out.append(f"static const struct hb_glyph hb_{name.lower()}_glyphs[95] = {{\n    "
                   + ",\n    ".join(glyphs) + "};\n")
        out.append(f"static const unsigned char hb_{name.lower()}_bits[{len(bits)}] = {{\n{numbers(bits)}}};\n")
    out.append("\n#endif\n")
    OUT.write_text("".join(out))
    print(OUT, OUT.stat().st_size)


if __name__ == "__main__":
    main()
