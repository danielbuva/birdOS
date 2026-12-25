#!/usr/bin/env python3
"""Nightingale's letters, constellations, engraved figures and moon, made at build time.

The figures and the moon's face are drawn here from plain curves and noise: our own.
The letters are EB Garamond (SIL Open Font License, EBGaramond-OFL.txt beside this).
Writes launcher/nightingale/assets.generated.h; --check fails if it is stale.
--sheet PNG draws the nine figures side by side, to look at them."""
import argparse
import math
import pathlib
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/nightingale/assets.generated.h"
# name, file, pixel size
FONTS = (("BIG", "600-normal", 40), ("MID", "500-normal", 26), ("SMALL", "500-normal", 19),
         ("NOTE", "500-italic", 21))
CODES = list(range(32, 127)) + list(range(160, 256))
BOX = 240       # a figure, in screen pixels
SS = 4          # supersampling


# ---- curves ----

def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def arc(cx, cy, rx, ry, a0, a1, n=48):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


class Plate:
    """An engraving: fine strokes and dots, in coordinates of -120..120."""

    def __init__(self):
        self.image = Image.new("L", (BOX * SS, BOX * SS), 0)
        self.draw = ImageDraw.Draw(self.image)

    def at(self, p):
        return ((p[0] + BOX / 2) * SS, (p[1] + BOX / 2) * SS)

    def line(self, points, width=1.1, tone=255):
        self.draw.line([self.at(p) for p in points], fill=tone, width=round(width * SS), joint="curve")

    def dots(self, points, every=4.0, r=0.8, tone=255):
        left = 0.0
        for a, b in zip(points, points[1:]):
            length = math.dist(a, b)
            at = left
            while at < length:
                t = at / length
                self.dot((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), r, tone)
                at += every
            left = at - length

    def dot(self, p, r, tone=255):
        x, y = self.at(p)
        self.draw.ellipse((x - r * SS, y - r * SS, x + r * SS, y + r * SS), fill=tone)

    def done(self):
        return self.image.resize((BOX, BOX), Image.LANCZOS)


def kite(p):
    top, right, bottom, left = (0, -96), (60, -36), (0, 46), (-60, -36)
    for a, b, bow in ((top, right, (26, -78)), (right, bottom, (34, -2)),
                      (bottom, left, (-34, -2)), (left, top, (-26, -78))):
        p.line(bez(a, bow, bow, b), 1.4)
        inner = ((bow[0] * .84), (bow[1] + 36) * .84 - 36)
        p.line(bez((a[0] * .84, (a[1] + 36) * .84 - 36), inner, inner, (b[0] * .84, (b[1] + 36) * .84 - 36)), .8, 150)
    p.line(bez(top, (3, -50), (-3, 0), bottom))
    p.line(bez(left, (-20, -44), (20, -44), right))
    for i in range(1, 8):  # hatching in two quarters of the sail
        t = i / 8
        p.line([(0, -96 + 58 * t), (44 * t * .9, -78 + 42 * t)], .6, 110)
        p.line([(0, 46 - 80 * t), (-44 * t * .9, 16 - 50 * t)], .6, 110)
    tail = bez(bottom, (-30, 80), (30, 60), (20, 86)) + bez((20, 86), (12, 108), (44, 112), (58, 96))
    p.line(tail, .9)
    for x, y, a in ((-9, 63, 20), (11, 74, -30), (34, 105, 10)):
        d = math.radians(a)
        ux, uy = math.cos(d) * 11, math.sin(d) * 11
        for s in (-1, 1):
            p.line([(x, y), (x + s * ux - uy * .5, y + s * uy + ux * .5),
                    (x + s * ux + uy * .5, y + s * uy - ux * .5), (x, y)], .9)
    p.dots(bez((0, -30), (-50, 10), (-80, 30), (-104, 80)), 6, .7, 170)


def lyre(p):
    for s in (-1, 1):
        horn = bez((s * 24, 56), (s * 72, 30), (s * 70, -20), (s * 46, -46)) + \
            bez((s * 46, -46), (s * 26, -68), (s * 36, -94), (s * 58, -88))
        p.line(horn, 1.5)
        inner = bez((s * 18, 48), (s * 56, 26), (s * 56, -18), (s * 36, -40)) + \
            bez((s * 36, -40), (s * 14, -68), (s * 26, -106), (s * 62, -94))
        p.line(inner, 1.0)
        p.line(arc(s * 58, -83, 9, 9, -100 if s > 0 else -80, 160 if s > 0 else -340), .9)
        p.line(bez((s * 24, 56), (s * 34, 80), (s * 14, 92), (0, 92)), 1.5)
    p.line([(-52, -46), (52, -46)], 1.4)
    p.line([(-52, -40), (52, -40)], .9)
    for s in (-52, 52):
        p.dot((s, -43), 4.5)
    for i in range(-3, 4):
        p.line([(i * 6.5, -40), (i * 4, 56)], .7, 200)
    p.line(arc(0, 56, 24, 9, 0, 360), 1.1)
    p.line(arc(0, 72, 9, 9, 0, 360), .8, 180)
    p.line([(-14, 92), (-22, 104), (22, 104), (14, 92)], 1.1)
    for x, y in ((-84, -8), (86, 14), (78, -40)):  # two notes' worth of dots
        p.dots(arc(x, y, 8, 8, 0, 300), 5, .7, 160)


def book(p):
    for s in (-1, 1):
        top = bez((0, -34), (s * 22, -62), (s * 62, -66), (s * 92, -48))
        low = bez((0, 52), (s * 22, 26), (s * 62, 24), (s * 92, 40))
        p.line(top, 1.4)
        p.line(low, 1.4)
        p.line([top[-1], low[-1]], 1.4)
        for k in (5, 10):
            p.line(bez((0, 52 + k), (s * 22, 26 + k), (s * 62, 24 + k), (s * (92 + k / 2), 40 + k)), .8, 170)
        p.line([(s * 92, -44), (s * 98, -42), (s * 98, 46)], .9)
        for i in range(7):
            dy = -34 + i * 10.5
            row = bez((s * 14, dy + 8), (s * 32, dy - 9), (s * 54, dy - 11), (s * 78, dy - 1))
            p.line(row if i != 3 else row[:24], .7, 120)
    p.line([(0, -34), (0, 64)], 1.2)
    p.line(bez((2, 62), (8, 80), (-6, 90), (4, 106)), 1.0)
    p.line([(-3, 98), (4, 106), (10, 96)], .9)
    for i in range(3):  # what rises from the pages
        p.dots(bez((-8 + i * 8, -48), (-30 + i * 30, -68), (6 + i * 10, -80), (-24 + i * 28, -100)), 7, .8, 160)


def glass(p):
    """A telescope on three legs."""
    ux, uy = .857, -.515       # along the tube
    nx, ny = -uy, ux
    cx, cy = -2, -22

    def t(a, b):
        return (cx + ux * a + nx * b, cy + uy * a + ny * b)

    for a0, a1, w in ((-86, -62, 6), (-62, 4, 10), (4, 68, 14), (68, 92, 18)):
        p.line([t(a0, -w), t(a1, -w), t(a1, w), t(a0, w), t(a0, -w)], 1.3)
        p.line([t(a0 + 3, w * .45), t(a1 - 3, w * .45)], .6, 130)
    for a in (-62, 4, 68):
        p.line([t(a + 4, -15 if a == 68 else -11), t(a + 4, 15 if a == 68 else 11)], .8, 180)
    p.line([t(92, -18), t(96, -13), t(96, 13), t(92, 18)], 1.0)
    p.line([t(-86, -3), t(-96, -3), t(-96, 3), t(-86, 3)], 1.0)
    p.line(arc(0, -8, 8, 8, 0, 360), 1.2)
    for x, y in ((-44, 96), (2, 104), (48, 92)):
        p.line([(-2, 0), (x, y)], 1.3)
        p.line([(x - 6, y), (x + 6, y)], 1.0)
    p.line(arc(0, 52, 26, 8, 0, 180), .8, 170)
    p.dots([(74, -76), (108, -96)], 6, .8, 190)
    p.dots(arc(92, -64, 14, 14, 200, 340), 5, .7, 160)


def quill(p):
    spine = bez((-70, 92), (-30, 40), (10, -30), (74, -92))
    p.line(spine, 1.3)
    left = bez((-44, 56), (-76, -6), (-20, -84), (74, -92))
    right = bez((-44, 56), (12, 40), (74, -18), (74, -92))
    p.line(left, 1.1)
    p.line(right, 1.1)
    for i in range(5, 38, 3):
        s = spine[i]
        for edge, lift in ((left, 0), (right, 2)):
            e = edge[min(40, i + lift)]
            if math.dist(s, e) > 5:
                p.line(bez(s, ((s[0] + e[0]) / 2 + 4, (s[1] + e[1]) / 2 + 2), e, e), .6, 135)
    p.line(bez((-70, 92), (-78, 104), (-64, 108), (-52, 102)), 1.0)
    swirl = bez((-52, 102), (-10, 82), (20, 118), (52, 96)) + bez((52, 96), (78, 78), (44, 62), (42, 84)) + \
        bez((42, 84), (42, 98), (64, 100), (92, 82))
    p.line(swirl, .9, 210)
    p.dot((98, 76), 1.8)
    p.dot((-84, 112), 1.2)


def compass(p):
    """A pair of drawing compasses and the circle they are drawing."""
    p.line(arc(0, -86, 8, 8, 0, 360), 1.2)
    p.line([(0, -104), (0, -94)], 2.2)
    p.line(arc(0, -68, 11, 11, 0, 360), 1.4)
    p.dot((0, -68), 3)
    for s in (-1, 1):
        p.line([(s * 4, -58), (s * 44, 52), (s * 50, 92)], 1.3)
        p.line([(s * 13, -62), (s * 56, 50), (s * 50, 92)], 1.3)
        p.line([(s * 44, 52), (s * 56, 50)], 1.0)
    p.line(arc(0, -68, 70, 70, 58, 122), 1.0)
    for a in range(62, 120, 7):
        d = math.radians(a)
        p.line([(70 * math.cos(d), -68 + 70 * math.sin(d)), (75 * math.cos(d), -68 + 75 * math.sin(d))], .8, 190)
    p.line(arc(0, 92, 50, 14, -8, 188), .9, 200)
    p.dots(arc(0, 92, 50, 14, 188, 352), 7, .8, 180)
    p.dots(arc(0, -10, 100, 100, 200, 250), 6, .7, 140)
    p.dots(arc(0, -10, 100, 100, 290, 340), 6, .7, 140)


def hourglass(p):
    for y in (-86, 86):
        p.line(arc(0, y - 6, 58, 9, 0, 360), 1.3)
        p.line(arc(0, y + 4, 58, 9, 0, 180), 1.3)
        p.line([(-58, y - 6), (-58, y + 4)], 1.2)
        p.line([(58, y - 6), (58, y + 4)], 1.2)
    for s in (-1, 1):
        p.line([(s * 50, -73), (s * 50, 73)], 1.1)
        for y in (-52, 0, 52):
            p.line(arc(s * 50, y, 4.5, 7, 0, 360), .9)
        p.line(bez((s * 36, -74), (s * 40, -30), (s * 4, -16), (s * 4, 0)), 1.2)
        p.line(bez((s * 4, 0), (s * 4, 16), (s * 40, 30), (s * 36, 74)), 1.2)
    p.line(bez((-28, -42), (-10, -34), (10, -34), (28, -42)), .9)
    p.line(bez((-28, -42), (-22, -20), (-4, -14), (0, -6)), .8, 160)
    p.line(bez((28, -42), (22, -20), (4, -14), (0, -6)), .8, 160)
    p.dots([(0, -4), (0, 48)], 5, .9)
    p.line(bez((-32, 74), (-12, 52), (12, 52), (32, 74)), 1.0)
    rnd = random.Random(3)
    for _ in range(90):
        x = rnd.uniform(-26, 26)
        p.dot((x, rnd.uniform(58 + x * x / 40, 73)), .7, 150)
        x = rnd.uniform(-20, 20)
        p.dot((x, rnd.uniform(-38, -22 - x * x / 30)), .7, 150)


def key(p):
    for cx, cy in ((-58, -58), (-82, -34), (-34, -82)):
        p.line(arc(cx, cy, 20, 20, 0, 360), 1.4)
        p.line(arc(cx, cy, 11, 11, 0, 360), .8, 170)
    p.line(arc(-46, -46, 16, 16, 0, 360), 1.2)
    p.dot((-46, -46), 3)
    ux, uy = .707, .707

    def t(a, b):
        return (-36 + ux * a - uy * b, -36 + uy * a + ux * b)

    p.line([t(0, -5), t(150, -5), t(158, 0), t(150, 5), t(0, 5)], 1.3)
    for a in (8, 16, 96):
        p.line([t(a, -10), t(a, 10)], 1.6)
    p.line([t(114, 5), t(114, 32), t(124, 32), t(124, 18), t(132, 18), t(132, 32), t(142, 32), t(142, 5)], 1.3)
    p.line([t(24, 0), t(90, 0)], .6, 130)
    p.line(bez((-70, -20), (-96, 20), (-40, 30), (-62, 70)), .8, 190)  # its ribbon
    p.line(bez((-70, -20), (-108, 6), (-80, 44), (-98, 62)), .8, 190)


def candle(p):
    """A candle just put out."""
    p.line(arc(0, 76, 68, 17, 0, 360), 1.3)
    p.line(arc(0, 82, 68, 17, 0, 180), 1.1)
    p.line(arc(78, 72, 15, 13, 110, 430), 1.2)
    for s in (-1, 1):
        p.line([(s * 24, -4), (s * 24, 72)], 1.3)
    p.line(arc(0, 72, 24, 7, 0, 180), 1.1)
    p.line(arc(0, -4, 24, 7, 0, 360), 1.2)
    p.line(bez((-24, -2), (-22, 22), (-14, 4), (-12, 18)), .9)
    p.line(arc(-12, 22, 3.5, 5, 0, 360), .9)
    p.line(bez((10, 3), (12, 14), (18, 6), (19, 30)), .9)
    for x in (-16, -10, 14, 19):
        p.line([(x, 34), (x, 64)], .6, 100)
    p.line(bez((0, -4), (0, -12), (4, -12), (3, -18)), 1.8)
    smoke = bez((3, -24), (-22, -44), (26, -56), (4, -74)) + bez((4, -74), (-16, -90), (4, -112), (20, -100)) + \
        bez((20, -100), (32, -90), (14, -78), (9, -88))
    p.line(smoke, 1.0, 230)
    p.line(bez((7, -26), (-8, -44), (36, -56), (14, -76)), .6, 120)


# For each root: the engraving, the stars (x, y, size 0..2) and the lines between them.
FIGURES = (
    ("play", kite,
     ((0, -96, 2), (60, -36, 1), (0, 46, 2), (-60, -36, 1), (0, -37, 0), (-9, 63, 0), (20, 86, 0), (58, 96, 1)),
     ((0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (4, 2), (2, 5), (5, 6), (6, 7))),
    ("listen", lyre,
     ((-58, -88, 1), (-52, -43, 0), (52, -43, 1), (58, -88, 2), (-56, 6, 1), (56, 6, 0), (-24, 56, 0),
      (24, 56, 1), (0, 92, 2)),
     ((0, 1), (1, 4), (4, 6), (6, 8), (8, 7), (7, 5), (5, 2), (2, 3), (1, 2))),
    ("read", book,
     ((0, -34, 2), (-52, -61, 0), (-92, -48, 1), (-92, 40, 1), (0, 52, 2), (92, 40, 0), (92, -48, 2),
      (52, -61, 0), (4, 106, 0)),
     ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 7), (7, 0), (0, 4), (4, 8))),
    ("watch", glass,
     ((-76, 23, 1), (-2, -22, 0), (78, -63, 2), (0, -6, 1), (-44, 96, 0), (2, 104, 1), (48, 92, 0), (108, -96, 2)),
     ((0, 1), (1, 2), (1, 3), (3, 4), (3, 5), (3, 6), (2, 7))),
    ("create", quill,
     ((74, -92, 2), (6, -66, 0), (-48, -6, 1), (-44, 56, 1), (-70, 92, 2), (30, 24, 0), (70, -30, 1),
      (-52, 102, 0), (48, 96, 0), (92, 82, 1)),
     ((0, 1), (1, 2), (2, 3), (3, 4), (3, 5), (5, 6), (6, 0), (4, 7), (7, 8), (8, 9))),
    ("tools", compass,
     ((0, -104, 1), (0, -68, 2), (-44, 52, 1), (-50, 92, 2), (44, 52, 0), (50, 92, 1), (-36, -8, 0), (36, -8, 0)),
     ((0, 1), (1, 6), (6, 2), (2, 3), (1, 7), (7, 4), (4, 5), (2, 4))),
    ("recent", hourglass,
     ((-58, -90, 1), (58, -90, 2), (-36, -74, 0), (36, -74, 0), (0, 0, 2), (-36, 74, 0), (36, 74, 0),
      (-58, 88, 2), (58, 88, 1)),
     ((0, 1), (0, 2), (1, 3), (2, 4), (3, 4), (4, 5), (4, 6), (5, 7), (6, 8), (7, 8))),
    ("manage", key,
     ((-72, -96, 1), (-46, -46, 2), (-96, -36, 0), (32, 32, 0), (76, 76, 1), (22, 68, 0), (50, 96, 2),
      (-62, 70, 0)),
     ((0, 1), (1, 2), (2, 0), (1, 3), (3, 4), (3, 5), (5, 6), (6, 4), (2, 7))),
    ("quit", candle,
     ((-68, 76, 1), (-24, 72, 0), (-24, -4, 1), (3, -20, 2), (24, -4, 1), (24, 72, 0), (68, 76, 1),
      (4, -74, 0), (20, -100, 2)),
     ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (3, 7), (7, 8), (1, 5))),
)


# ---- the sparkles, the moon, the sine ----

def sparkle(size, core, ray):
    """A star: a bright heart, a soft halo and, on the larger ones, four fine rays."""
    out = Image.new("L", (size, size), 0)
    mid = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            dx, dy = x - mid, y - mid
            d = math.hypot(dx, dy)
            v = max(0.0, min(1.0, core + .5 - d))
            v = max(v, .34 * math.exp(-(d / (core * 1.9)) ** 2))
            if ray:
                for a, b in ((dx, dy), (dy, dx)):
                    if abs(a) < 1.2:
                        v = max(v, max(0.0, 1 - abs(b) / mid) ** 1.6 * (1 - abs(a) / 1.2))
            out.putpixel((x, y), round(255 * v))
    return out


def noise(size, cells, rnd):
    small = Image.new("L", (cells, cells))
    small.putdata([rnd.randrange(256) for _ in range(cells * cells)])
    return small.resize((size, size), Image.BICUBIC)


def moon_face(size):
    """Seas and craters in the manner of an engraved moon; our own, from noise."""
    big = size * SS
    rnd = random.Random(1226)
    base = Image.new("L", (big, big), 232)
    seas = Image.new("L", (big, big), 0)
    draw = ImageDraw.Draw(seas)
    for cx, cy, rx, ry in ((.37, .28, .14, .12), (.57, .31, .09, .085), (.64, .45, .11, .09), (.83, .36, .05, .065),
                           (.75, .58, .065, .09), (.21, .46, .11, .20), (.38, .64, .11, .075), (.27, .70, .055, .055),
                           (.49, .46, .055, .045), (.47, .14, .17, .032)):
        for _ in range(18):
            x, y = (cx + rnd.uniform(-rx, rx) * .55) * big, (cy + rnd.uniform(-ry, ry) * .55) * big
            s = rnd.uniform(.3, .62)
            draw.ellipse((x - rx * s * big, y - ry * s * big, x + rx * s * big, y + ry * s * big), fill=255)
    bend = noise(big, 22, rnd), noise(big, 22, rnd)  # ragged shores
    seas = seas.resize((size, size), Image.LANCZOS)
    pixels, dx, dy = seas.load(), bend[0].resize((size, size)).load(), bend[1].resize((size, size)).load()
    ragged = Image.new("L", (size, size))
    for y in range(size):
        for x in range(size):
            ragged.putpixel((x, y), pixels[min(size - 1, max(0, x + (dx[x, y] - 128) * size // 2400)),
                                           min(size - 1, max(0, y + (dy[x, y] - 128) * size // 2400))])
    seas = ragged.filter(ImageFilter.GaussianBlur(size / 90)).resize((big, big), Image.BICUBIC)
    wobble = noise(big, 34, rnd)
    seas = ImageChops.multiply(seas, wobble.point(lambda v: 140 + v * 115 // 255))
    base = ImageChops.subtract(base, seas.point(lambda v: v * 80 // 255))
    for cells, weight in ((9, 22), (27, 14), (71, 7)):
        grain = noise(big, cells, rnd).point(lambda v, w=weight: (v - 128) * w // 128 + 128)
        base = ImageChops.add(base, grain, 1, -128)
    craters = ImageDraw.Draw(base)
    for _ in range(34):
        x, y = rnd.uniform(.05, .95) * big, rnd.uniform(.05, .95) * big
        r = rnd.uniform(.008, .024) * big * (2.2 if rnd.random() < .08 else 1)
        craters.arc((x - r, y - r, x + r, y + r), 20, 200, fill=244, width=SS)
        craters.arc((x - r, y - r, x + r, y + r), 200, 380, fill=188, width=SS)
    x, y = .48 * big, .84 * big  # the one with rays
    for _ in range(26):
        a, length = rnd.uniform(0, 6.283), rnd.uniform(.08, .3) * big
        craters.line((x, y, x + math.cos(a) * length, y + math.sin(a) * length), fill=240, width=SS)
    craters.ellipse((x - .018 * big, y - .018 * big, x + .018 * big, y + .018 * big), fill=255)
    face = base.resize((size, size), Image.LANCZOS)
    mid = (size - 1) / 2  # darker towards the edge, so that it looks round
    for y in range(size):
        for x in range(size):
            far = min(1.0, math.hypot(x - mid, y - mid) / (size / 2))
            face.putpixel((x, y), round(face.getpixel((x, y)) * (1 - .24 * far ** 3)))
    return face


def build():
    out = ["/* Generated by tools/nightingale/generate-assets.py. Do not edit.",
           " * Figures and moon: our own, GPL-2.0-or-later. Letters: EB Garamond, SIL OFL 1.1. */",
           "#ifndef NIGHTINGALE_ASSETS_H", "#define NIGHTINGALE_ASSETS_H", ""]

    def array(kind, name, values, per=24, shape=""):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    array("short", "ng_sine", [round(16384 * math.sin(2 * math.pi * i / 512)) for i in range(640)])
    out.append("")

    # The figures: run lengths of 16 tones, as most of a plate is sky.
    out.append(f"#define NG_BOX {BOX}")
    data, starts = [], [0]
    for _, draw, _, _ in FIGURES:
        plate = Plate()
        draw(plate)
        pixels = [(v + 8) // 17 for v in plate.done().tobytes()]
        i = 0
        while i < len(pixels):
            run = 1
            while run < 16 and i + run < len(pixels) and pixels[i + run] == pixels[i]:
                run += 1
            data.append((run - 1) << 4 | pixels[i])
            i += run
        starts.append(len(data))
    array("unsigned char", "ng_plates", data)
    array("unsigned int", "ng_plate_at", starts)
    stars, lines, star_at, line_at = [], [], [0], [0]
    for _, _, points, joins in FIGURES:
        for x, y, size in points:
            stars.append(f"{{{x},{y},{size}}}")
        for a, b in joins:
            lines.append(f"{{{a},{b}}}")
        star_at.append(len(stars))
        line_at.append(len(lines))
    out.append("struct ng_star { signed char x, y; unsigned char size; };")
    out.append(f"static const struct ng_star ng_stars[{len(stars)}] = {{" + ",".join(stars) + "};")
    out.append(f"static const unsigned char ng_lines[{len(lines)}][2] = {{" + ",".join(lines) + "};")
    array("unsigned char", "ng_star_at", star_at)
    array("unsigned char", "ng_line_at", line_at)
    out.append("")

    for name, size, core, ray in (("tiny", 5, .9, 0), ("small", 9, 1.5, 0), ("mid", 15, 2.1, 1),
                                  ("large", 23, 2.7, 1)):
        out.append(f"#define NG_{name.upper()} {size}")
        array("unsigned char", f"ng_{name}", list(sparkle(size, core, ray).tobytes()))
    out.append("")
    for name, size in (("MOON", 132), ("MOON_SMALL", 52)):
        out.append(f"#define NG_{name} {size}")
        array("unsigned char", f"ng_{name.lower()}", list(moon_face(size).tobytes()))
    out.append("")

    out.append("struct ng_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, face, size in FONTS:
        font = ImageFont.truetype(str(HERE / f"EBGaramond-{face}.woff"), size)
        ascent = font.getmetrics()[0]
        glyphs, bits = [], []
        for code in CODES:
            char = chr(code)
            left, top, right, bottom = font.getbbox(char)
            width, height = max(right - left, 0), max(bottom - top, 0)
            mask = Image.new("L", (width or 1, height or 1), 0)
            ImageDraw.Draw(mask).text((-left, -top), char, font=font, fill=255)
            if not mask.getbbox():
                width = height = 0
            glyphs.append(f"{{{len(bits)},{width},{height},{round(font.getlength(char))},{left},{top}}}")
            bits += list(mask.tobytes()) if width and height else []
        # The middle of a capital, which lines are set by.
        box = font.getbbox("H")
        out.append(f"#define NG_{name}_MIDDLE {(box[1] + box[3]) // 2}")
        del ascent
        array("unsigned char", f"ng_{name.lower()}_bits", bits)
        out.append(f"static const struct ng_glyph ng_{name.lower()}_glyphs[{len(glyphs)}] = {{")
        for i in range(0, len(glyphs), 4):
            out.append("    " + ",".join(glyphs[i:i + 4]) + ",")
        out.append("};")
        out.append("")
    return "\n".join(out + ["#endif", ""])


def sheet(path):
    """The nine figures with their stars and lines, to look at."""
    out = Image.new("RGB", (BOX * 3, BOX * 3), (20, 22, 56))
    for n, (name, draw, points, joins) in enumerate(FIGURES):
        plate = Plate()
        draw(plate)
        at = (n % 3 * BOX, n // 3 * BOX)
        out.paste((150, 126, 90), at, plate.done())
        d = ImageDraw.Draw(out)
        mid = (at[0] + BOX / 2, at[1] + BOX / 2)
        for a, b in joins:
            d.line([(mid[0] + points[a][0], mid[1] + points[a][1]),
                    (mid[0] + points[b][0], mid[1] + points[b][1])], fill=(246, 222, 170), width=1)
        for x, y, size in points:
            r = 2 + size
            d.ellipse((mid[0] + x - r, mid[1] + y - r, mid[0] + x + r, mid[1] + y + r), fill=(255, 244, 214))
        d.text((at[0] + 4, at[1] + 4), name, fill=(255, 255, 255))
    out.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sheet")
    args = parser.parse_args()
    if args.sheet:
        sheet(args.sheet)
        return
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run {__file__}")
    else:
        OUT.write_text(text)


if __name__ == "__main__":
    main()
