#!/usr/bin/env python3
"""Plover's world, drawn here at three times its size and brought down: the
buildings and trees that stand on the planet, the ground that turns under them
(a strip that goes once round), the moon, a ringed neighbour and the clouds, into
launcher/plover/parts.generated.h (tools/flock/sprites.py).
usage: parts.py [--check] [--sheet OUT.png]"""
import importlib.util
import math
import pathlib
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/plover/parts.generated.h"
spec = importlib.util.spec_from_file_location("sprites", ROOT / "tools/flock/sprites.py")
sprites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sprites)
K = 3
W, H, BASE = 164, 188, 178          # a place's canvas, its foot at (W/2, BASE)

INK = (44, 30, 60)
NIGHT = (58, 40, 90)


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


class Art:
    def __init__(self, w, h, seed):
        self.w, self.h = w, h
        self.image = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.image)
        self.r = random.Random(seed)

    def p(self, pts):
        return [(x * K, y * K) for x, y in pts]

    def poly(self, pts, fill):
        self.d.polygon(self.p(pts), fill=fill)

    def rect(self, x0, y0, x1, y1, fill, r=0):
        self.d.rounded_rectangle((x0 * K, y0 * K, x1 * K, y1 * K), r * K, fill=fill)

    def disc(self, x, y, r, fill, ry=None):
        ry = r if ry is None else ry
        self.d.ellipse(((x - r) * K, (y - ry) * K, (x + r) * K, (y + ry) * K), fill=fill)

    def line(self, pts, fill, width):
        self.d.line(self.p(pts), fill=fill, width=max(1, int(width * K)), joint="curve")

    def slab(self, x0, y0, x1, y1, colour):
        """A wall: light from the left, a shaded right side, a grain."""
        for x in range(int(x0 * K), int(x1 * K)):
            t = int((x / K - x0) / (x1 - x0) * 6) / 6     # broad bands of light pack small
            c = mix(mix(colour, (255, 240, 220), 0.18), mix(colour, NIGHT, 0.34), t)
            self.d.line((x, y0 * K, x, y1 * K), fill=c)
        for _ in range(int((x1 - x0) * (y1 - y0) / 160)):
            x, y = self.r.uniform(x0 + 1, x1 - 4), self.r.uniform(y0 + 1, y1 - 2)
            self.line([(x, y), (x + self.r.uniform(2, 4), y)], mix(colour, NIGHT, 0.3) + (110,), 0.8)
        self.line([(x0, y0), (x0, y1)], (255, 232, 200, 150), 1.2)
        self.line([(x1, y0), (x1, y1)], mix(colour, NIGHT, 0.6), 1.4)

    def glow(self, x, y, r, colour, strength=150):
        layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse(((x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K),
                                      fill=colour + (strength,))
        layer = layer.filter(ImageFilter.GaussianBlur(r * K * 0.45))
        # Light falls on what is drawn and a little into the air beside it.
        self.image.alpha_composite(layer)
        self.d = ImageDraw.Draw(self.image)

    def window(self, x, y, w, h, lit=True, arch=False, cross=True):
        self.rect(x - 2, y - 2, x + w + 2, y + h + 2, (255, 238, 214), 1.5)
        if arch:
            self.disc(x + w / 2, y, w / 2 + 2, (255, 238, 214))
        fill = (255, 208, 92) if lit else (70, 74, 128)
        self.rect(x, y, x + w, y + h, fill)
        if arch:
            self.disc(x + w / 2, y, w / 2, fill)
        if lit:
            self.rect(x, y + h * 0.55, x + w, y + h, (255, 170, 70))
            self.poly([(x, y), (x + w * 0.5, y), (x, y + h * 0.5)], (255, 236, 160))
        if cross:
            self.line([(x + w / 2, y - (w / 2 if arch else 0)), (x + w / 2, y + h)], (120, 80, 60), 1.3)
            self.line([(x, y + h * 0.45), (x + w, y + h * 0.45)], (120, 80, 60), 1.3)
        self.rect(x - 3, y + h + 1, x + w + 3, y + h + 4, (200, 150, 130), 1)

    def door(self, x, y1, w, h, colour=(120, 62, 70)):
        self.rect(x - w / 2 - 2, y1 - h - 2, x + w / 2 + 2, y1, (255, 232, 204), 2)
        self.disc(x, y1 - h, w / 2 + 2, (255, 232, 204))
        self.rect(x - w / 2, y1 - h, x + w / 2, y1, colour)
        self.disc(x, y1 - h, w / 2, colour)
        for dx in (-w / 6, w / 6):
            self.line([(x + dx, y1 - h - 3), (x + dx, y1)], mix(colour, NIGHT, 0.35), 0.9)
        self.disc(x + w * 0.24, y1 - h * 0.4, 1.8, (255, 214, 110))

    def roof(self, x0, x1, y_eave, y_top, colour, flat=0.0):
        """Tiled roof: rows of scallops, a lit left slope."""
        mid = (x0 + x1) / 2
        half = (x1 - x0) / 2 * flat
        shape = [(x0, y_eave), (mid - half, y_top), (mid + half, y_top), (x1, y_eave)]
        mask = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(mask).polygon(self.p(shape), fill=255)
        layer = Image.new("RGBA", self.image.size, (0, 0, 0, 0))
        other, self.image = self.image, layer
        self.d = ImageDraw.Draw(layer)
        self.rect(x0, y_top, x1, y_eave, colour)
        row, y = 0, y_top + 3
        while y < y_eave + 4:
            x = x0 - 6 + (row % 2) * 4.5
            while x < x1 + 6:
                t = (x - x0) / (x1 - x0)
                c = mix(mix(colour, (255, 220, 190), 0.22), mix(colour, NIGHT, 0.4), t)
                self.disc(x, y, 5, mix(c, NIGHT, 0.35))
                self.disc(x, y - 1.6, 4.6, c)
                x += 9
            y += 6.5
            row += 1
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
        self.image = other
        self.image.alpha_composite(layer)
        self.d = ImageDraw.Draw(self.image)
        self.line([shape[0], shape[1], shape[2], shape[3]], mix(colour, NIGHT, 0.55), 2.2)
        self.line([shape[0], shape[1]], (255, 224, 190, 170), 1.2)
        self.line([(x0, y_eave + 1.5), (x1, y_eave + 1.5)], mix(colour, NIGHT, 0.65), 3)

    def bush(self, x, y, r, colour=(66, 132, 96), flowers=None):
        dots = [(x - r * 0.8, y, r * 0.66), (x + r * 0.8, y, r * 0.7), (x, y - r * 0.4, r)]
        for bx, by, br in dots:
            self.disc(bx, by, br, mix(colour, NIGHT, 0.45))
        for bx, by, br in dots:
            self.disc(bx - br * 0.14, by - br * 0.18, br * 0.84, colour)
            for _ in range(int(br * 2.2)):
                a, q = self.r.uniform(2.4, 5.6), self.r.uniform(0, br * 0.75)
                lx, ly = bx + math.cos(a) * q, by + math.sin(a) * q
                self.disc(lx, ly, 1.7, mix(colour, (220, 255, 170), self.r.uniform(0.2, 0.55)), 1.1)
        if flowers:
            for _ in range(int(r)):
                self.disc(x + self.r.uniform(-r, r), y + self.r.uniform(-r * 0.7, r * 0.4), 1.5, flowers)

    def person(self, x, y, coat, s=1.0):
        self.line([(x - 2 * s, y - 6 * s), (x - 3 * s, y)], INK, 1.8 * s)
        self.line([(x + 2 * s, y - 6 * s), (x + 3 * s, y)], INK, 1.8 * s)
        self.poly([(x - 4.5 * s, y - 5 * s), (x - 2.5 * s, y - 15 * s), (x + 2.5 * s, y - 15 * s),
                   (x + 4.5 * s, y - 5 * s)], coat)
        self.disc(x, y - 18.5 * s, 3.8 * s, (255, 206, 170))
        self.disc(x, y - 20.5 * s, 3.6 * s, (90, 52, 50), 2.4 * s)

    def smoke(self, x, y):
        for i, (dx, dy, r) in enumerate(((0, -6, 4), (5, -15, 5.5), (3, -27, 7), (11, -38, 8))):
            self.disc(x + dx, y + dy, r, (236, 226, 244, 200 - i * 38))

    def done(self):
        return self.image.resize((self.w, self.h), Image.LANCZOS)


def footing(a, x0, x1):
    """Stones and tufts where a building meets the ground, and its path."""
    a.poly([(W / 2 - 8, BASE - 2), (W / 2 + 8, BASE - 2), (W / 2 + 16, BASE + 9), (W / 2 - 16, BASE + 9)],
           (214, 176, 148, 220))
    x = x0
    while x < x1:
        w = a.r.uniform(7, 12)
        a.rect(x, BASE - 5, min(x + w, x1), BASE + 1, mix((168, 150, 170), NIGHT, a.r.uniform(0, 0.35)), 2.5)
        x += w + 0.6
    a.bush(x0, BASE - 3, 9, (72, 140, 100), (255, 170, 190))
    a.bush(x1 + 1, BASE - 2, 8, (60, 124, 96), (255, 224, 120))


def arcade(a):                      # Play
    a.smoke(112, 62)
    a.rect(106, 60, 118, 96, (150, 80, 76))
    a.rect(104, 58, 120, 64, (110, 56, 62))
    a.slab(38, 100, 126, BASE, (246, 134, 100))
    a.roof(26, 138, 103, 52, (112, 66, 140), 0.08)
    a.window(74, 74, 16, 14, arch=True)
    a.window(48, 116, 22, 22)
    a.window(94, 116, 22, 22)
    a.door(82, BASE - 2, 20, 30)
    for i in range(7):              # a striped awning
        x = 42 + i * 11.5
        c = (255, 244, 230) if i % 2 else (224, 74, 96)
        a.poly([(x, 100), (x + 11.5, 100), (x + 12.5, 110), (x - 1, 110)], c)
        a.disc(x + 5.8, 110, 6, c, 4)
    a.rect(52, 146, 66, 150, (90, 60, 100))
    footing(a, 34, 130)
    a.person(136, BASE, (84, 170, 220))
    a.glow(82, 140, 34, (255, 190, 90), 46)


def bandstand(a):                   # Listen
    a.rect(34, 158, 130, BASE, (232, 214, 206), 3)
    a.rect(34, 158, 130, 163, (255, 240, 228), 3)
    for x in (44, 62, 100, 118):
        a.slab(x - 3, 96, x + 3, 160, (240, 226, 222))
    a.disc(82, 132, 17, (80, 52, 110))
    a.person(82, 158, (236, 84, 120), 1.25)
    a.line([(89, 140), (101, 132)], (255, 214, 110), 3)
    a.disc(102, 131, 4, (255, 214, 110))
    a.roof(30, 134, 100, 58, (64, 150, 160), 0.1)
    a.disc(82, 55, 6, (255, 214, 110))
    a.line([(82, 50), (82, 34)], (255, 214, 110), 2)
    a.poly([(83, 34), (100, 39), (83, 45)], (236, 84, 120))
    for i, x in enumerate(range(42, 126, 12)):
        a.disc(x, 106 + 3 * math.sin(i), 3, [(255, 210, 100), (255, 130, 150), (140, 220, 255)][i % 3])
    for x, y in ((22, 92), (140, 76), (30, 60)):
        a.disc(x, y + 12, 4, (255, 236, 190), 3)
        a.line([(x + 3.4, y + 12), (x + 3.4, y - 2), (x + 10, y + 2)], (255, 236, 190), 1.6)
    footing(a, 34, 130)
    a.glow(82, 122, 40, (255, 200, 120), 44)


def library(a):                     # Read
    a.slab(36, 92, 128, BASE - 8, (232, 196, 150))
    a.poly([(28, 94), (82, 58), (136, 94)], (244, 222, 190))
    a.poly([(40, 89), (82, 62), (124, 89)], (190, 132, 120))
    a.disc(82, 79, 9, (255, 238, 214))
    a.poly([(75, 76), (81, 78), (81, 85), (75, 83)], (70, 130, 190))
    a.poly([(89, 76), (83, 78), (83, 85), (89, 83)], (70, 130, 190))
    a.line([(28, 94), (82, 58), (136, 94)], (150, 90, 100), 2.4)
    a.rect(30, 93, 134, 101, (250, 232, 204))
    for x in (46, 66, 98, 118):
        a.slab(x - 4.5, 101, x + 4.5, BASE - 10, (250, 232, 206))
        a.rect(x - 7, 99, x + 7, 104, (255, 242, 222), 1)
        a.rect(x - 7, BASE - 12, x + 7, BASE - 8, (222, 190, 160), 1)
    a.window(53, 118, 7, 30, arch=True, cross=False)
    a.window(104, 118, 7, 30, arch=True, cross=False)
    a.door(82, BASE - 9, 20, 36, (80, 100, 150))
    for i in range(3):
        a.rect(34 - i * 5, BASE - 9 + i * 3.4, 130 + i * 5, BASE - 5.6 + i * 3.4, mix((230, 212, 200), NIGHT, i * 0.14))
    a.bush(22, BASE - 6, 10)
    a.bush(144, BASE - 5, 9)
    a.person(130, BASE, (250, 190, 90))
    a.rect(132, BASE - 14, 139, BASE - 9, (90, 170, 130))
    a.glow(82, 140, 30, (255, 196, 110), 40)


def cinema(a):                      # Watch
    a.slab(30, 80, 134, BASE, (112, 100, 176))
    a.rect(26, 74, 138, 86, (80, 66, 132), 2)
    a.rect(50, 50, 114, 80, (236, 84, 120), 6)
    a.rect(56, 56, 108, 74, (255, 244, 220), 3)
    a.poly([(76, 59), (92, 65), (76, 71)], (236, 84, 120))
    for i in range(12):
        a.disc(54 + i * 5.1, 53, 1.9, (255, 232, 140))
        a.disc(54 + i * 5.1, 77, 1.9, (255, 232, 140))
    for x0 in (38, 112):
        a.rect(x0 - 2, 94, x0 + 16, 132, (255, 232, 204), 2)
        a.rect(x0, 96, x0 + 14, 130, (255, 190, 90))
        a.disc(x0 + 7, 108, 5, (90, 70, 140))
        a.rect(x0 + 3, 113, x0 + 11, 126, (90, 70, 140))
    a.rect(52, 100, 112, 112, (255, 214, 110), 3)
    for i in range(8):
        a.rect(56 + i * 7, 103, 60 + i * 7, 109, (112, 66, 140))
    a.door(70, BASE - 1, 18, 40, (190, 60, 100))
    a.door(94, BASE - 1, 18, 40, (190, 60, 100))
    a.disc(70, 140, 5, (255, 208, 92))
    a.disc(94, 140, 5, (255, 208, 92))
    footing(a, 30, 134)
    a.person(130, BASE + 1, (255, 150, 90))
    a.person(142, BASE + 1, (120, 210, 180), 0.8)
    a.glow(82, 64, 42, (255, 150, 170), 54)


def studio(a):                      # Create
    a.slab(40, 104, 116, BASE, (110, 190, 178))
    a.poly([(34, 106), (40, 70), (122, 92), (122, 106)], (230, 120, 80))
    a.poly([(46, 77), (112, 95), (110, 103), (44, 90)], (150, 210, 240))
    for i in range(1, 5):
        a.line([(46 + i * 13, 77 + i * 3.6), (44 + i * 13, 90 + i * 2.8)], (255, 244, 230), 1.4)
    a.line([(34, 106), (40, 70), (122, 92), (122, 106)], (120, 60, 70), 2)
    a.window(48, 118, 34, 34)
    a.door(100, BASE - 2, 18, 34, (236, 120, 80))
    a.line([(128, BASE), (138, 136), (148, BASE)], (150, 100, 70), 2.4)
    a.rect(127, 128, 150, 152, (255, 244, 230), 1)
    a.disc(134, 136, 4, (255, 180, 80))
    a.poly([(128, 150), (138, 138), (149, 150)], (80, 150, 120))
    footing(a, 38, 118)
    a.bush(30, BASE - 8, 13, (90, 150, 90), (255, 130, 150))
    a.person(24, BASE, (244, 110, 130))
    a.glow(65, 136, 30, (255, 200, 110), 50)


def workshop(a):                    # Tools
    a.smoke(52, 58)
    a.rect(46, 56, 58, 100, (130, 110, 150))
    a.slab(34, 98, 130, BASE, (196, 120, 90))
    for x in range(40, 130, 10):
        a.line([(x, 100), (x, BASE - 6)], (130, 70, 70, 150), 1.2)
    a.poly([(28, 100), (46, 70), (118, 70), (136, 100)], (86, 100, 140))
    for x in range(50, 118, 9):
        a.line([(x, 72), (x + (x - 82) * 0.3, 98)], (60, 70, 108), 1.6)
    a.line([(28, 100), (46, 70), (118, 70), (136, 100)], (180, 196, 230), 1.4)
    cx, cy = 82, 87
    for i in range(10):
        t = i * math.tau / 10
        a.disc(cx + math.cos(t) * 11, cy + math.sin(t) * 11, 3.4, (255, 214, 110))
    a.disc(cx, cy, 11, (255, 214, 110))
    a.disc(cx, cy, 4, (86, 100, 140))
    a.rect(58, 118, 106, BASE - 2, (60, 40, 70), 3)
    a.rect(62, 122, 102, BASE - 2, (255, 186, 90))
    for y in (130, 142):
        a.line([(66, y), (98, y)], (150, 90, 60), 2)
        for x in (70, 80, 92):
            a.rect(x, y - 8, x + 4, y, (110, 70, 80))
    a.person(84, BASE - 2, (90, 130, 200), 1.1)
    a.window(40, 122, 12, 16)
    a.window(112, 122, 12, 16)
    footing(a, 34, 130)
    a.rect(136, BASE - 16, 152, BASE, (170, 110, 80), 2)
    a.line([(136, BASE - 11), (152, BASE - 11)], (100, 60, 70), 1.5)
    a.glow(82, 150, 34, (255, 170, 80), 60)


def clocktower(a):                  # Recent
    a.slab(58, 72, 106, BASE, (214, 160, 160))
    for y in range(116, 170, 9):
        for x in range(60, 104, 14):
            a.line([(x + (y % 2) * 6, y), (x + 8 + (y % 2) * 6, y)], (150, 96, 120, 130), 1.2)
    a.roof(50, 114, 74, 28, (70, 110, 160))
    a.line([(82, 30), (82, 14)], (255, 214, 110), 2)
    a.disc(82, 12, 3.4, (255, 214, 110))
    a.disc(82, 93, 18, (110, 66, 96))
    a.disc(82, 93, 15, (255, 246, 224))
    for i in range(12):
        t = i * math.tau / 12
        a.disc(82 + math.sin(t) * 11.6, 93 - math.cos(t) * 11.6, 1.1, INK)
    a.line([(82, 93), (82, 83)], INK, 2)
    a.line([(82, 93), (90, 96)], INK, 2)
    a.window(76, 124, 12, 16, arch=True)
    a.door(82, BASE - 2, 18, 26)
    a.slab(36, 136, 58, BASE, (232, 190, 150))
    a.roof(32, 60, 138, 118, (170, 80, 96))
    a.window(42, 148, 10, 12)
    a.slab(106, 144, 126, BASE, (170, 180, 210))
    a.roof(102, 130, 146, 128, (112, 66, 140))
    a.window(111, 155, 10, 10)
    footing(a, 34, 128)
    a.glow(82, 93, 26, (255, 232, 170), 60)


def lighthouse(a):                  # Manage
    for i in range(8):                  # two beams that fade into the dusk
        x0, x1 = 16 + i * 8, 24 + i * 8
        for side, lift in ((1, -0.12), (-1, -0.08)):
            a.poly([(82 + side * x0, 62 + x0 * lift - x0 * 0.17), (82 + side * x1, 62 + x1 * lift - x1 * 0.17),
                    (82 + side * x1, 62 + x1 * lift + x1 * 0.17), (82 + side * x0, 62 + x0 * lift + x0 * 0.17)],
                   (255, 240, 180, 84 - i * 11))
    tower = [(64, BASE - 6), (72, 74), (92, 74), (100, BASE - 6)]
    a.poly(tower, (246, 236, 232))
    for y0, y1 in ((88, 106), (124, 142), (158, 172)):
        w0, w1 = 10 + (y0 - 74) * 0.083, 10 + (y1 - 74) * 0.083
        a.poly([(82 - w0, y0), (82 + w0, y0), (82 + w1, y1), (82 - w1, y1)], (224, 74, 96))
    a.poly([(86, 74), (92, 74), (100, BASE - 6), (90, BASE - 6)], (70, 40, 90, 80))
    a.rect(64, 72, 100, 79, (80, 66, 110), 2)
    a.rect(70, 54, 94, 73, (255, 224, 130))
    for x in (70, 78, 86, 94):
        a.line([(x, 54), (x, 72)], (80, 66, 110), 1.8)
    a.roof(64, 100, 55, 34, (80, 66, 132))
    a.disc(82, 33, 3.4, (255, 214, 110))
    a.line([(65, 66), (99, 66)], (80, 66, 110), 1.4)
    a.window(78, 112, 8, 8, cross=False)
    a.door(82, BASE - 6, 14, 20, (70, 110, 160))
    for x, y, r in ((58, 176, 12), (108, 176, 13), (82, 180, 20), (44, 180, 8), (124, 180, 9)):
        a.disc(x, y, r, (120, 108, 150), r * 0.6)
        a.disc(x - 2, y - 2, r * 0.7, (162, 148, 184), r * 0.38)
    a.bush(32, BASE - 4, 8)
    a.person(122, BASE - 8, (90, 170, 130), 0.9)
    a.glow(82, 62, 34, (255, 228, 140), 110)


def camp(a):                        # Quit
    a.poly([(40, BASE - 2), (80, 100), (122, BASE - 2)], (236, 150, 90))
    a.poly([(80, 100), (122, BASE - 2), (100, BASE - 2)], (176, 92, 92))
    a.poly([(62, BASE - 2), (80, 126), (98, BASE - 2)], (80, 44, 84))
    a.poly([(72, BASE - 2), (80, 134), (90, BASE - 2)], (255, 196, 100))
    a.line([(40, BASE - 2), (80, 100), (122, BASE - 2)], (110, 56, 76), 2)
    a.line([(80, 100), (80, 88)], (150, 100, 70), 2.4)
    a.poly([(81, 88), (96, 92), (81, 97)], (120, 210, 180))
    for x in (30, 134):
        a.line([(x, BASE), (82 + (x - 82) * 0.3, 128)], (230, 210, 200, 190), 0.9)
    a.line([(126, BASE - 2), (146, BASE - 7)], (130, 86, 66), 4)
    a.line([(128, BASE - 7), (145, BASE - 1)], (150, 100, 70), 4)
    for h, w, c in ((22, 8, (255, 120, 80)), (15, 5.5, (255, 190, 80)), (8, 3, (255, 240, 170))):
        a.poly([(137 - w, BASE - 6), (136, BASE - 6 - h), (137 + w, BASE - 6), (137, BASE - 3)], c)
    a.person(151, BASE, (112, 100, 176), 0.95)
    for x, y in ((20, 56), (34, 38), (48, 24)):
        s = 3 + (56 - y) / 10
        a.line([(x, y), (x + s * 1.5, y), (x, y + s * 1.5), (x + s * 1.5, y + s * 1.5)], (240, 232, 255), 1.6)
    a.bush(30, BASE - 4, 12)
    a.glow(136, BASE - 14, 18, (255, 160, 80), 110)
    a.glow(80, 160, 26, (255, 190, 100), 60)


def cottage(a, wall, roof, shift):
    a.smoke(104, 74)
    a.rect(98, 72, 108, 104, (150, 86, 80))
    a.rect(96, 70, 110, 76, (108, 58, 66))
    a.slab(46, 112, 118, BASE, wall)
    a.roof(36, 128, 114, 66, roof, shift)
    a.window(56, 126, 18, 18)
    a.door(98, BASE - 2, 18, 30, mix(roof, NIGHT, 0.2))
    a.window(76, 88, 12, 10, lit=shift > 0.1, arch=True)
    a.rect(54, 148, 76, 154, (150, 90, 80), 1)
    for x in range(57, 76, 4):
        a.disc(x, 147, 2.2, [(255, 130, 150), (255, 224, 120)][x % 2])
    footing(a, 44, 120)
    a.glow(65, 136, 24, (255, 200, 110), 56)


def cottage_coral(a):
    cottage(a, (244, 214, 180), (210, 84, 90), 0.0)


def cottage_blue(a):
    cottage(a, (150, 200, 226), (86, 74, 140), 0.3)
    a.line([(128, BASE), (128, 140)], (90, 70, 110), 2.4)
    a.disc(128, 136, 5, (255, 224, 130))
    a.glow(128, 136, 16, (255, 224, 130), 150)


def cottage_green(a):
    cottage(a, (246, 190, 120), (70, 130, 112), 0.55)
    a.person(34, BASE, (224, 74, 96))


def windmill(a):
    a.poly([(60, BASE - 2), (70, 92), (96, 92), (108, BASE - 2)], (240, 226, 204))
    a.poly([(86, 92), (96, 92), (108, BASE - 2), (90, BASE - 2)], (90, 60, 110, 70))
    a.roof(62, 104, 94, 68, (150, 80, 76), 0.15)
    a.window(76, 118, 13, 13)
    a.door(84, BASE - 3, 18, 28)
    for i in range(4):
        t = i * math.tau / 4 + 0.5
        c, s = math.cos(t), math.sin(t)
        at = lambda d, o: (83 + c * d - s * o, 90 + s * d + c * o)
        a.line([at(0, 0), at(58, 0)], (120, 80, 70), 2.6)
        a.poly([at(16, 1), at(56, 1), at(56, 15), at(16, 12)], (255, 244, 230, 225))
        for d in range(22, 56, 8):
            a.line([at(d, 1), at(d, 13)], (190, 150, 140), 0.9)
    a.disc(83, 90, 5, (110, 66, 96))
    footing(a, 58, 110)


def great_tree(a):
    a.poly([(74, BASE), (79, 112), (87, 112), (94, BASE)], (132, 86, 72))
    a.line([(82, 134), (62, 112)], (132, 86, 72), 5)
    a.line([(84, 122), (108, 100)], (132, 86, 72), 5)
    a.line([(78, BASE - 4), (81, 116)], (182, 128, 100), 2)
    for x, y, r in ((58, 96, 26), (108, 92, 27), (82, 66, 32), (70, 108, 20), (100, 110, 22), (46, 112, 15)):
        a.bush(x, y, r * 0.72, (76, 142, 104), (255, 196, 200) if y < 90 else None)
    a.line([(64, 116), (64, 150)], (220, 200, 180), 0.9)
    a.line([(78, 122), (78, 150)], (220, 200, 180), 0.9)
    a.rect(61, 149, 81, 154, (170, 110, 80), 1)
    a.person(71, 150, (255, 180, 80), 0.8)
    for x, y in ((112, 118), (48, 124), (96, 128)):
        a.line([(x, y - 9), (x, y)], (90, 70, 90), 0.9)
        a.disc(x, y + 3, 4, (255, 214, 110), 5)
        a.glow(x, y + 3, 11, (255, 210, 110), 130)
    a.bush(56, BASE - 2, 8)
    a.bush(112, BASE - 2, 9, flowers=(255, 224, 120))


def pines(a):
    for x, base, h, c in ((60, BASE - 2, 88, (52, 116, 104)), (108, BASE - 4, 104, (44, 100, 100)),
                          (84, BASE, 130, (66, 134, 108))):
        a.rect(x - 4, base - 14, x + 4, base, (120, 78, 70))
        for i in range(5):
            y = base - 12 - i * (h - 30) / 5
            w = 27 - i * 4.4
            pts = [(x - w, y), (x, y - 30 - (4 - i)), (x + w, y)]
            a.poly(pts, c)
            a.poly([(x, y - 30 - (4 - i)), (x + w, y), (x + 2, y)], mix(c, NIGHT, 0.4))
            a.line([(x - w, y), (x, y - 30 - (4 - i))], mix(c, (210, 255, 200), 0.45), 1.2)
    a.poly([(128, BASE), (131, BASE - 16), (142, BASE - 16), (146, BASE)], (232, 214, 190))
    a.disc(136, BASE - 17, 11, (224, 74, 96), 8)
    for x, y in ((132, BASE - 19), (140, BASE - 16), (138, BASE - 22)):
        a.disc(x, y, 1.8, (255, 244, 230))
    a.person(34, BASE, (255, 150, 90), 0.85)


PLACES = [arcade, bandstand, library, cinema, studio, workshop, clocktower, lighthouse, camp,
          cottage_coral, cottage_blue, cottage_green, windmill, great_tree, pines]


def place(make, i):
    a = Art(W, H, 11 + i)
    a.disc(W / 2, BASE + 1, 62, (20, 40, 50, 70), 6)
    make(a)
    return a.done()


# The ground: one strip that goes once round the planet. Row ABOVE is the grass
# line; what stands above it (tufts, fences, sheep) turns with the world.
SW, SH, ABOVE = 2048, 180, 34


def ground():
    a = Art(SW, SH, 5)
    r = a.r
    a.rect(0, ABOVE, SW, SH, (86, 150, 100))
    bands = ((0, (112, 178, 108)), (12, (94, 160, 104)), (34, (74, 138, 100)), (62, (60, 114, 96)),
             (96, (48, 88, 90)), (132, (40, 66, 80)))
    for depth, colour in bands:
        y = ABOVE + depth
        pts = [(0, SH)] + [(x, y + 5 * math.sin(x * math.tau * 9 / SW + depth) + 3 * math.sin(x * math.tau * 23 / SW))
                           for x in range(0, SW + 1, 8)] + [(SW, SH)]
        a.poly(pts, colour)

    def wrapped(draw, x, *rest):
        for dx in (-SW, 0, SW):
            draw(x + dx, *rest)

    for x in (170, 620, 1090, 1530, 1900):          # fields in furrows
        def field(x, y=ABOVE + r.uniform(30, 44), w=r.uniform(120, 170), tone=r.choice(((226, 188, 96), (196, 132, 100), (158, 188, 92)))):
            a.disc(x, y + 14, w / 2, tone, 17)
            for i in range(-4, 5):
                a.line([(x - w / 2 + 14 + abs(i) * 4, y + 14 + i * 3.4), (x + w / 2 - 14 - abs(i) * 4, y + 14 + i * 3.4)],
                       mix(tone, NIGHT, 0.25), 1.2)
        wrapped(field, x)
    for x in (420, 1320):                            # ponds
        def pond(x):
            a.disc(x, ABOVE + 50, 62, (196, 176, 150), 17)
            a.disc(x, ABOVE + 51, 56, (84, 150, 200), 14)
            a.disc(x - 12, ABOVE + 46, 30, (140, 200, 236), 5)
            for dx in (-34, 10, 30):
                a.line([(x + dx, ABOVE + 56), (x + dx + 14, ABOVE + 56)], (210, 240, 255, 180), 1.2)
            a.disc(x + 18, ABOVE + 50, 6, (255, 244, 230), 3.4)
            a.disc(x + 24, ABOVE + 46, 3, (255, 244, 230))
            a.poly([(x + 26, ABOVE + 46), (x + 30, ABOVE + 47), (x + 26, ABOVE + 48)], (255, 170, 80))
        wrapped(pond, x)
    path = [(x, ABOVE + 22 + 9 * math.sin(x * math.tau * 4 / SW)) for x in range(-16, SW + 17, 8)]
    a.line(path, (206, 170, 136), 7)
    a.line(path, (232, 204, 164), 3.4)
    for _ in range(340):                              # bushes and rocks in the ground
        x, y = r.uniform(0, SW), ABOVE + r.uniform(8, 150)
        if r.random() < 0.7:
            wrapped(a.bush, x, y, r.uniform(2.5, 6.5), r.choice(((62, 128, 96), (84, 150, 96), (48, 104, 92))))
        else:
            q = r.uniform(2, 5)
            wrapped(a.disc, x, y, q, (140, 130, 160), q * 0.65)
            wrapped(a.disc, x - q * 0.2, y - q * 0.2, q * 0.6, (178, 168, 194), q * 0.38)
    for _ in range(420):                             # grass and flowers
        x, y = r.uniform(0, SW), ABOVE + r.uniform(2, 150)
        if r.random() < 0.82:
            c = r.choice(((150, 208, 124), (60, 118, 92), (118, 184, 112)))
            a.line([(x - 2, y - 3), (x, y), (x + 2, y - 4)], c, 0.9)
        else:
            a.disc(x, y, 1.6, r.choice(((255, 244, 230), (255, 170, 190), (255, 224, 120), (190, 170, 255))))
    x = 0
    while x < SW:                                     # the grass line
        h = r.uniform(3, 8)
        a.poly([(x - 3, ABOVE + 6), (x, ABOVE + 3 - h), (x + 3, ABOVE + 6)], r.choice(((112, 178, 108), (140, 200, 116))))
        x += r.uniform(3, 7)
    a.line([(0, ABOVE + 4), (SW, ABOVE + 4)], (150, 212, 128), 3)
    y = ABOVE + 3
    for x0 in (90, 760, 1210, 1690):                  # fences
        for x in range(x0, x0 + 90, 13):
            a.rect(x, y - 16, x + 3.4, y + 2, (244, 226, 204), 1)
        a.line([(x0 - 2, y - 11), (x0 + 92, y - 11)], (222, 196, 176), 2)
        a.line([(x0 - 2, y - 5), (x0 + 92, y - 5)], (222, 196, 176), 2)
    for x in (300, 336, 1000, 1760, 1790):            # sheep
        a.line([(x - 4, y - 6), (x - 4, y + 1)], INK, 1.6)
        a.line([(x + 5, y - 6), (x + 5, y + 1)], INK, 1.6)
        for dx, dy, q in ((-5, -10, 6), (1, -12, 7), (6, -10, 6), (0, -8, 6)):
            a.disc(x + dx, y + dy, q, (250, 244, 240))
        a.disc(x + 11, y - 13, 3.8, (66, 48, 76))
        a.disc(x + 12, y - 14, 0.9, (255, 255, 255))
    for x in (520, 880, 1440, 1980):                  # lamp posts
        a.line([(x, y + 2), (x, y - 27)], (70, 54, 90), 2.2)
        a.disc(x, y - 28, 8, (255, 220, 130, 60))
        a.disc(x, y - 28, 3.4, (255, 236, 160))
    for x, coat in ((240, (224, 74, 96)), (700, (84, 170, 220)), (712, (255, 180, 80)), (1600, (150, 110, 210))):
        a.person(x, y + 2, coat, 0.9)
    for x in (60, 570, 940, 1150, 1400, 1850):        # saplings
        a.line([(x, y + 2), (x, y - 12)], (120, 80, 70), 2.6)
        a.bush(x, y - 17, 8, (80, 148, 104))
    out = a.done()
    # Darker and bluer with depth, as a ball turns away from the light.
    shade = Image.new("RGBA", (1, SH))
    for row in range(SH):
        t = min(1.0, max(0.0, (row - ABOVE - 20) / 150))
        shade.putpixel((0, row), (26, 20, 60, int(150 * t)))
    shade = shade.resize((SW, SH))
    shade.putalpha(ImageChops.multiply(shade.getchannel("A"), out.getchannel("A")))
    out.alpha_composite(shade)
    return out


def moon():
    a = Art(92, 92, 3)
    a.glow(46, 46, 30, (255, 236, 200), 110)
    a.disc(46, 46, 27, (250, 232, 202))
    for x, y, q in ((38, 38, 7), (56, 52, 9), (40, 60, 5), (58, 33, 4), (31, 50, 3)):
        a.disc(x, y, q, (222, 196, 184))
        a.disc(x + 1, y + 1, q * 0.72, (234, 212, 194))
    shade = Image.new("RGBA", a.image.size, (0, 0, 0, 0))
    ImageDraw.Draw(shade).ellipse((19 * K, 19 * K, 73 * K, 73 * K), fill=(90, 60, 120, 120))
    cut = Image.new("L", a.image.size, 255)
    ImageDraw.Draw(cut).ellipse((6 * K, 8 * K, 64 * K, 66 * K), fill=0)
    shade.putalpha(ImageChops.multiply(shade.getchannel("A"), cut.filter(ImageFilter.GaussianBlur(5 * K))))
    a.image.alpha_composite(shade)
    return a.done()


def neighbour():
    a = Art(96, 60, 4)
    a.d.ellipse((4 * K, 20 * K, 92 * K, 42 * K), outline=(255, 214, 170, 200), width=3 * K)
    a.disc(48, 30, 18, (206, 120, 160))
    for y, c in ((22, (236, 160, 170)), (31, (170, 90, 150)), (38, (226, 140, 160))):
        a.line([(33, y + 2), (48, y), (63, y - 2)], c, 3)
    a.disc(42, 23, 6, (255, 200, 200, 120))
    a.d.arc((4 * K, 20 * K, 92 * K, 42 * K), 8, 172, fill=(255, 230, 190), width=3 * K)
    return a.done()


def cloud(seed, w):
    a = Art(w, 56, seed)
    puffs = [(w * t, q) for t, q in ((0.2, 9), (0.36, 15), (0.55, 19), (0.72, 13), (0.84, 8))]
    for grow, dy, c in ((3, 0, (206, 168, 220, 110)), (0, 0, (226, 190, 228, 205)), (-4, -2, (250, 218, 236, 225))):
        layer = Image.new("RGBA", a.image.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for x, q in puffs:
            r = q + grow
            d.ellipse(((x - r) * K, (40 - q * 0.6 + dy - r) * K, (x + r) * K, (40 - q * 0.6 + dy + r) * K), fill=c)
        d.rounded_rectangle(((w * 0.12 - grow) * K, (32 + dy - grow) * K, (w * 0.9 + grow) * K, (44 + grow + dy) * K),
                            6 * K, fill=c)
        a.image.alpha_composite(layer)
        a.d = ImageDraw.Draw(a.image)
    return a.done()


def strata():
    """Under the grass, where the hints stand."""
    a = Art(720, 40, 9)
    r = a.r
    a.rect(0, 0, 720, 40, (44, 34, 66))
    for y0, c in ((0, (56, 62, 84)), (6, (70, 46, 78)), (17, (58, 38, 70)), (31, (40, 28, 56))):
        a.poly([(0, 40)] + [(x, y0 + 2.4 * math.sin(x / 41 + y0) + r.uniform(-1, 1)) for x in range(0, 721, 16)]
               + [(720, 40)], c)
    for _ in range(90):
        x, y, q = r.uniform(0, 720), r.uniform(8, 38), r.uniform(1, 3.6)
        a.disc(x, y, q, r.choice(((96, 72, 110), (84, 64, 100), (112, 86, 116))), q * 0.7)
    for x in (36, 210, 330):                           # roots
        pts = [(x, 0)]
        for i in range(1, 6):
            pts.append((pts[-1][0] + r.uniform(-7, 7), i * 4.5))
        a.line(pts, (120, 92, 110), 1.4)
    a.disc(128, 22, 7, (214, 196, 190), 5)             # a fossil
    a.disc(128, 22, 4, (70, 46, 78), 2.8)
    a.disc(129, 22, 1.8, (214, 196, 190))
    return a.done()


def pictures():
    out = [(m.__name__, place(m, i)) for i, m in enumerate(PLACES)]
    out += [("ground", ground()), ("moon", moon()), ("neighbour", neighbour()),
            ("cloud_wide", cloud(21, 170)), ("cloud_small", cloud(34, 110)), ("strata", strata())]
    return out


def text():
    made = pictures()
    extra = (f"#define PL_PLACE_W {W}\n#define PL_PLACE_H {H}\n#define PL_PLACE_BASE {BASE}\n"
             f"#define PL_STRATA_W 720\n#define PL_GROUND_W {SW}\n#define PL_GROUND_H {SH}\n#define PL_GROUND_ABOVE {ABOVE}")
    body = sprites.header("tools/plover/parts.py", "pl", made, extra, {
        **{m.__name__: 96 for m in PLACES}, "ground": 40, "moon": 24, "neighbour": 24, "strata": 12})
    body += "static const struct fk_sprite *const pl_places_art[] = {\n    " + ", ".join(
        f"&pl_{m.__name__}" for m in PLACES) + ",\n};\n"
    body += "enum { " + ", ".join(f"PL_{m.__name__.upper()}" for m in PLACES) + " };\n"
    return body


if __name__ == "__main__":
    if "--sheet" in sys.argv:
        sheet = Image.new("RGBA", (5 * W * 2, 3 * H * 2), (110, 90, 140, 255))
        for i, m in enumerate(PLACES):
            sheet.alpha_composite(place(m, i).resize((W * 2, H * 2)), (i % 5 * W * 2, i // 5 * H * 2))
        sheet.save(sys.argv[sys.argv.index("--sheet") + 1])
    elif "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    else:
        OUT.write_text(text())
