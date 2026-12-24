#!/usr/bin/env python3
"""Gannet's sea life and letters, made at build time.

Every animal is drawn here from curves and plain shapes: our own. The letters
are Nunito (SIL Open Font License, tools/pigeonholes/Nunito-OFL.txt). Writes
launcher/gannet/assets.generated.h; --check fails if it is stale, --sheet FILE
draws every sprite on one picture to look at. Needs Pillow."""
import argparse
import math
import pathlib
import random
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/gannet/assets.generated.h"
FONT = HERE.parent / "pigeonholes/Nunito.ttf"
SIZES = (("BIG", 800, 34), ("MID", 700, 23), ("SMALL", 700, 15))
CODES = list(range(32, 127)) + list(range(160, 256))
S = 4  # drawn this many times larger, then made small


def bez(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append(tuple(u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d
                         for a, b, c, d in zip(p0, p1, p2, p3)))
    return out


def path(start, *curves):
    """start, then (control, control, end) in turn: a closed outline."""
    points, at = [], start
    for c1, c2, end in curves:
        points += bez(at, c1, c2, end)
        at = end
    return points


class Art:
    def __init__(self, width, height):
        self.w, self.h = width, height
        self.image = Image.new("RGBA", (width * S, height * S), (0, 0, 0, 0))

    def mask(self, points):
        m = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(m).polygon([(x * S, y * S) for x, y in points], fill=255)
        return m

    def paint(self, mask, tone, alpha=255):
        layer = Image.new("RGBA", self.image.size, tone + (0,))
        layer.putalpha(mask.point(lambda v: v * alpha // 255))
        self.image.alpha_composite(layer)

    def shade(self, points, top, low, y0, y1, alpha=255):
        """A shape, its colour running from top (at y0) to low (at y1)."""
        ramp = Image.new("RGB", (1, self.h * S))
        for y in range(self.h * S):
            t = min(1.0, max(0.0, (y / S - y0) / max(1, y1 - y0)))
            ramp.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, low)))
        layer = ramp.resize(self.image.size).convert("RGBA")
        layer.putalpha(self.mask(points).point(lambda v: v * alpha // 255))
        self.image.alpha_composite(layer)

    def fill(self, points, tone, alpha=255):
        self.paint(self.mask(points), tone, alpha)

    def soft(self, points, tone, alpha, blur, within=None):
        m = self.mask(points).filter(ImageFilter.GaussianBlur(blur * S))
        if within is not None:
            m = ImageChops.multiply(m, self.mask(within))
        self.paint(m, tone, alpha)

    def oval(self, x, y, rx, ry, tone, alpha=255):
        m = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(m).ellipse(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), fill=255)
        self.paint(m, tone, alpha)

    def glow(self, x, y, r, tone, alpha):
        m = Image.new("L", self.image.size, 0)
        ImageDraw.Draw(m).ellipse(((x - r / 2) * S, (y - r / 2) * S, (x + r / 2) * S, (y + r / 2) * S), fill=255)
        self.paint(m.filter(ImageFilter.GaussianBlur(r * S / 3)), tone, alpha)

    def line(self, points, tone, width, alpha=255, taper=False):
        m = Image.new("L", self.image.size, 0)
        d = ImageDraw.Draw(m)
        n = len(points) - 1
        for i in range(n):
            w = width * (1 - 0.75 * i / n) if taper else width
            a, b = points[i], points[i + 1]
            d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=255, width=max(1, round(w * S)))
            r = w * S / 2
            d.ellipse((b[0] * S - r, b[1] * S - r, b[0] * S + r, b[1] * S + r), fill=255)
        self.paint(m, tone, alpha)

    def done(self):
        return self.image.resize((self.w, self.h), Image.LANCZOS)


def mirror(points, cx):
    return [(2 * cx - x, y) for x, y in points]


def manta():
    a = Art(280, 170)
    # tail first, behind
    a.line(bez((150, 105), (175, 140), (215, 150), (268, 162)), (16, 44, 78), 3.2, taper=True)
    body = path((140, 38), ((168, 40), (184, 52), (200, 60)), ((226, 70), (252, 56), (278, 24)),
                ((262, 70), (226, 108), (188, 112)), ((170, 114), (158, 122), (140, 124)),
                ((122, 122), (110, 114), (92, 112)), ((54, 108), (18, 70), (2, 24)),
                ((28, 56), (54, 70), (80, 60)), ((96, 52), (112, 40), (140, 38)))
    a.shade(body, (62, 112, 160), (14, 38, 72), 30, 125)
    # pale wing fronts and a light back
    a.soft(path((140, 44), ((180, 50), (220, 66), (262, 44)), ((230, 74), (180, 66), (140, 62)),
                ((100, 66), (50, 74), (18, 44)), ((60, 66), (100, 50), (140, 44))), (150, 205, 232), 120, 4, body)
    # the two white shoulder marks of an oceanic manta
    for side in (1, -1):
        mark = path((140 + side * 6, 54), ((140 + side * 30, 48), (140 + side * 50, 62), (140 + side * 62, 70)),
                    ((140 + side * 40, 72), (140 + side * 22, 80), (140 + side * 8, 70)),
                    ((140 + side * 6, 66), (140 + side * 6, 60), (140 + side * 6, 54)))
        a.soft(mark, (214, 236, 244), 205, 1.2, body)
    # head fins, curled forward
    for side in (1, -1):
        horn = path((140 + side * 12, 44), ((140 + side * 18, 30), (140 + side * 20, 20), (140 + side * 12, 12)),
                    ((140 + side * 30, 16), (140 + side * 30, 34), (140 + side * 25, 46)),
                    ((140 + side * 20, 46), (140 + side * 16, 46), (140 + side * 12, 44)))
        a.shade(horn, (88, 140, 184), (26, 60, 100), 12, 46)
        a.oval(140 + side * 27, 49, 3.4, 3.4, (6, 16, 30))
        a.oval(140 + side * 28, 48, 1.1, 1.1, (220, 245, 255))
    a.line(bez((140, 52), (140, 72), (140, 96), (140, 122)), (10, 30, 58), 1.4, 120)
    for side in (1, -1):  # rim light along the leading edge
        a.line(bez((140 + side * 30, 44), (140 + side * 70, 74), (140 + side * 106, 62), (140 + side * 136, 26)),
               (178, 228, 250), 1.6, 170)
    return a.done()


def turtle():
    a = Art(230, 170)
    skin, dark = (120, 156, 108), (48, 82, 66)

    def flipper(points, y0, y1):
        a.shade(points, (142, 176, 118), dark, y0, y1)

    # far flippers
    flipper(path((128, 66), ((146, 30), (178, 12), (214, 8)), ((196, 36), (174, 66), (150, 82)),
                 ((140, 80), (132, 74), (128, 66))), 0, 80)
    flipper(path((62, 112), ((40, 120), (22, 134), (12, 154)), ((38, 152), (66, 140), (80, 122)),
                 ((74, 118), (68, 114), (62, 112))), 108, 160)
    # head
    head = path((150, 70), ((166, 54), (188, 52), (206, 62)), ((220, 72), (220, 86), (206, 92)),
                ((188, 98), (170, 100), (152, 96)), ((148, 88), (148, 78), (150, 70)))
    a.shade(head, (164, 190, 128), (70, 104, 80), 54, 98)
    a.oval(199, 70, 4.6, 4.6, (14, 26, 24))
    a.oval(200.5, 68.5, 1.6, 1.6, (240, 255, 235))
    a.line(bez((218, 82), (208, 86), (200, 86), (192, 83)), dark, 1.3)
    rnd = random.Random(4)
    for _ in range(16):
        x, y = rnd.uniform(160, 208), rnd.uniform(62, 92)
        if (x - 199) ** 2 + (y - 70) ** 2 > 60:
            a.oval(x, y, rnd.uniform(1.6, 3.2), rnd.uniform(1.3, 2.6), dark, 150)
    # shell
    shell = path((34, 92), ((46, 52), (92, 36), (124, 46)), ((152, 54), (170, 74), (170, 92)),
                 ((150, 118), (108, 130), (76, 122)), ((56, 116), (40, 106), (34, 92)))
    a.shade(shell, (172, 130, 70), (70, 52, 38), 40, 124)
    plates = [(58, 82), (82, 64), (84, 94), (110, 62), (114, 92), (138, 74), (140, 100), (66, 106), (104, 114)]
    for x, y in plates:
        ring = [(x + 15 * math.cos(math.pi / 3 * i), y + 13 * math.sin(math.pi / 3 * i)) for i in range(6)]
        a.soft(ring, (214, 174, 96), 130, 1.5, shell)
        a.line(ring + ring[:1], (64, 44, 30), 1.5, 170)
    a.line(bez((34, 92), (60, 122), (130, 138), (170, 92)), (222, 206, 150), 4.5, 255)
    a.line(bez((44, 70), (70, 42), (116, 38), (148, 56)), (250, 226, 160), 2.0, 150)
    # near flippers
    flipper(path((118, 108), ((140, 118), (160, 140), (166, 168)), ((138, 158), (112, 138), (100, 114)),
                 ((106, 110), (112, 108), (118, 108))), 106, 168)
    flipper(path((46, 100), ((30, 96), (16, 100), (2, 108)), ((16, 118), (34, 116), (52, 108)),
                 ((50, 104), (48, 102), (46, 100))), 96, 118)
    for x, y in ((128, 124), (140, 138), (152, 152), (120, 118)):
        a.oval(x, y, 4, 3, skin, 160)
    return a.done()


def angler():
    a = Art(220, 200)
    body_tone, low = (74, 46, 72), (20, 12, 30)
    # tail
    tail = path((160, 118), ((186, 100), (204, 86), (216, 92)), ((204, 116), (206, 140), (216, 164)),
                ((196, 160), (178, 146), (160, 136)), ((158, 130), (158, 124), (160, 118)))
    a.shade(tail, (92, 54, 84), low, 90, 165, 225)
    for y in (100, 116, 132, 148):
        a.line([(164, 127), (212, y)], (150, 100, 130), 0.9, 130)
    body = path((24, 116), ((30, 70), (74, 48), (118, 58)), ((150, 66), (168, 96), (172, 126)),
                ((168, 160), (136, 188), (92, 188)), ((64, 188), (40, 178), (26, 160)),
                ((48, 152), (64, 140), (66, 130)), ((52, 122), (36, 118), (24, 116)))
    a.shade(body, body_tone, low, 50, 188)
    a.soft(path((50, 76), ((80, 56), (130, 58), (156, 92)), ((126, 74), (88, 70), (50, 76))), (168, 108, 150), 170, 4, body)
    # the open mouth
    mouth = path((24, 116), ((52, 118), (76, 126), (80, 134)), ((72, 150), (50, 162), (26, 160)),
                 ((34, 148), (34, 130), (24, 116)))
    a.fill(mouth, (8, 2, 12))
    tooth = (226, 232, 214)
    for i, (x, y, n) in enumerate(((28, 117, 13), (37, 119, 8), (46, 121, 15), (56, 124, 9), (66, 127, 12), (74, 131, 7))):
        a.fill([(x, y), (x + 4, y + 1.5), (x - 1, y + n)], tooth)
    for x, y, n in ((30, 160, 16), (40, 159, 10), (50, 156, 18), (60, 150, 9), (70, 143, 12)):
        a.fill([(x, y), (x + 4.5, y - 2), (x - 2, y - n)], tooth)
    a.line(bez((24, 116), (56, 118), (80, 126), (82, 136)), (132, 84, 118), 2.6)
    a.line(bez((82, 136), (76, 156), (50, 166), (24, 161)), (132, 84, 118), 3.0)
    # a small cold eye
    a.oval(84, 96, 8, 8, (26, 14, 34))
    a.oval(84, 96, 5.4, 5.4, (160, 236, 216))
    a.oval(82.6, 96, 2.8, 2.8, (6, 14, 20))
    a.oval(86.4, 93.6, 1.2, 1.2, (255, 255, 255))
    fin = path((118, 134), ((140, 130), (152, 142), (154, 158)), ((140, 154), (126, 150), (114, 144)),
               ((114, 140), (116, 136), (118, 134)))
    a.shade(fin, (120, 72, 108), (44, 24, 56), 130, 158)
    for x, y in ((140, 136), (148, 146), (151, 155)):
        a.line([(118, 139), (x, y)], (172, 116, 150), 0.8, 150)
    rnd = random.Random(9)
    for _ in range(46):  # warts and faint lights on its flank
        x, y = rnd.uniform(60, 160), rnd.uniform(70, 180)
        if a.mask(body).getpixel((int(x * S), int(y * S))) and (x - 84) ** 2 + (y - 96) ** 2 > 150 and x > 78:
            a.oval(x, y, rnd.uniform(.8, 2), rnd.uniform(.8, 2), (150, 104, 140), 120)
    # the rod and its lamp
    a.line(bez((100, 56), (96, 4), (48, -6), (30, 46)), (130, 88, 122), 3.0, taper=True)
    a.glow(30, 52, 40, (120, 255, 214), 190)
    a.oval(30, 52, 8.5, 9.5, (190, 255, 232))
    a.oval(28, 49, 3.4, 3.8, (255, 255, 255))
    for dx in (-5, 1, 7):
        a.line(bez((30, 60), (30 + dx, 68), (30 + dx * 1.6, 72), (30 + dx, 80)), (150, 250, 220), 0.9, 190)
    return a.done()


def jelly(tone, lit, w=96, h=170, seed=2):
    a = Art(w, h)
    cx = w / 2
    rnd = random.Random(seed)
    a.glow(cx, 40, w * 0.55, tone, 90)
    for i in range(9):  # fine tentacles
        x = cx - 36 + i * 9
        a.line(bez((x, 52), (x - 10 + rnd.uniform(-6, 6), 90), (x + 14, 116), (x + rnd.uniform(-12, 12), h - 8)),
               tone, 1.0, 150, taper=True)
    for side in (-1, 1):  # frilled arms
        pts = bez((cx + side * 7, 48), (cx + side * 22, 78), (cx - side * 6, 100), (cx + side * 10, 134))
        a.line(pts, tone, 7, 110, taper=True)
        a.line([(x + math.sin(i * .9) * 3.5, y) for i, (x, y) in enumerate(pts)], lit, 2.0, 180, taper=True)
    bell = path((cx - 42, 52), ((cx - 42, 4), (cx - 16, 4), (cx, 4)), ((cx + 16, 4), (cx + 42, 4), (cx + 42, 52)),
                ((cx + 30, 44), (cx + 20, 60), (cx + 10, 52)), ((cx + 4, 46), (cx - 4, 46), (cx - 10, 52)),
                ((cx - 20, 60), (cx - 30, 44), (cx - 42, 52)))
    a.shade(bell, lit, tone, 4, 56, 170)
    a.soft(path((cx - 30, 32), ((cx - 24, 8), (cx + 8, 6), (cx + 20, 14)), ((cx, 14), (cx - 18, 20), (cx - 30, 32))),
           (255, 255, 255), 190, 1.5, bell)
    for dx, dy in ((-13, 28), (13, 28), (-7, 17), (7, 17)):  # the four rings
        a.line([(cx + dx + 6 * math.cos(t / 8), 0 + dy + 4.4 * math.sin(t / 8)) for t in range(0, 52, 4)],
               (255, 236, 250), 1.6, 210)
    a.line(bez((cx - 42, 52), (cx - 30, 44), (cx - 20, 60), (cx - 10, 52)), lit, 1.4, 220)
    a.line(bez((cx + 42, 52), (cx + 30, 44), (cx + 20, 60), (cx + 10, 52)), lit, 1.4, 220)
    return a.done()


def lantern():
    a = Art(96, 44)
    tail = path((70, 22), ((80, 12), (88, 8), (94, 8)), ((86, 18), (86, 26), (94, 36)), ((86, 36), (78, 32), (70, 24)),
                ((70, 23), (70, 22), (70, 22)))
    a.shade(tail, (86, 110, 160), (30, 42, 82), 8, 36, 220)
    body = path((3, 23), ((8, 7), (30, 4), (48, 10)), ((60, 15), (68, 20), (74, 22)), ((66, 28), (52, 38), (34, 37)),
                ((18, 36), (6, 30), (3, 23)))
    a.shade(body, (74, 98, 150), (168, 180, 210), 6, 38)
    a.soft(path((10, 13), ((24, 6), (44, 8), (66, 19)), ((42, 14), (24, 14), (10, 13))), (22, 30, 70), 210, 1.5, body)
    a.oval(17, 19, 6.8, 6.8, (206, 224, 244))
    a.oval(16.4, 19, 4.4, 4.4, (8, 12, 30))
    a.oval(18.4, 16.8, 1.4, 1.4, (255, 255, 255))
    a.line(bez((3, 25), (8, 29), (14, 29), (19, 27)), (20, 26, 56), 1.1)
    for x, y in ((24, 33), (32, 34), (40, 33), (48, 31), (55, 28), (62, 25)):
        a.glow(x, y, 7, (110, 230, 255), 190)
        a.oval(x, y, 1.7, 1.7, (220, 255, 255))
    a.line([(36, 22), (50, 27)], (190, 205, 235), 1.4, 180)
    return a.done()


def siphon():
    """A chain of bells and feeding parts, as long as the screen is tall."""
    a = Art(70, 330)
    rnd = random.Random(7)
    spine = bez((34, 8), (70, 100), (-2, 200), (42, 322), 90)
    a.line(spine, (150, 120, 230), 1.6, 190)
    for i, (x, y) in enumerate(spine):
        if i < 24 and i % 6 == 0:  # swimming bells
            r = 11 - i / 8
            side = 1 if i % 12 else -1
            a.glow(x + side * 7, y, r * 2.4, (120, 150, 255), 70)
            a.oval(x + side * 7, y, r, r * .78, (130, 170, 250), 110)
            a.oval(x + side * 7 - 2, y - 2, r * .45, r * .3, (235, 245, 255), 200)
        elif i >= 24 and i % 3 == 0:
            side = 1 if i % 2 else -1
            end = (x + side * rnd.uniform(9, 24), y + rnd.uniform(8, 26))
            a.line(bez((x, y), (x + side * 8, y), (end[0], end[1] - 10), end), (170, 130, 235), 0.8, 150)
            tone = ((255, 150, 190), (130, 240, 255), (255, 214, 130))[rnd.randrange(3)]
            a.glow(end[0], end[1], 8, tone, 120)
            a.oval(end[0], end[1], 1.8, 2.6, tone)
    return a.done()


def dumbo():
    a = Art(190, 170)
    lit, tone, low = (255, 176, 156), (214, 96, 112), (112, 40, 82)
    a.glow(95, 84, 70, (255, 120, 130), 46)
    for side in (-1, 1):  # ear fins
        ear = path((95 + side * 38, 48), ((95 + side * 58, 22), (95 + side * 86, 18), (95 + side * 93, 30)),
                   ((95 + side * 90, 52), (95 + side * 68, 68), (95 + side * 46, 70)),
                   ((95 + side * 40, 62), (95 + side * 38, 54), (95 + side * 38, 48)))
        a.shade(ear, lit, tone, 18, 70, 235)
        for y in (30, 42, 54):
            a.line([(95 + side * 42, 60), (95 + side * 84, y)], (150, 52, 84), 0.9, 150)
    web = path((42, 92), ((30, 120), (22, 140), (12, 150)), ((30, 148), (36, 138), (46, 146)),
               ((52, 160), (60, 160), (68, 148)), ((76, 140), (86, 156), (96, 164)),
               ((104, 154), (114, 140), (122, 148)), ((132, 162), (140, 158), (144, 146)),
               ((154, 138), (162, 148), (180, 150)), ((168, 138), (160, 118), (148, 92)),
               ((116, 76), (74, 76), (42, 92)))
    a.shade(web, tone, low, 80, 164, 242)
    for x, y in ((14, 149), (46, 145), (96, 162), (144, 145), (178, 149), (68, 147), (122, 147)):
        a.line(bez((95, 90), ((95 + x) / 2, 98), (x, y - 26), (x, y)), (255, 156, 150), 2.0, 150, taper=True)
    head = path((95, 14), ((134, 14), (156, 44), (152, 76)), ((148, 104), (122, 114), (95, 114)),
                ((68, 114), (42, 104), (38, 76)), ((34, 44), (56, 14), (95, 14)))
    a.shade(head, lit, tone, 14, 114)
    a.soft(path((58, 40), ((66, 20), (100, 18), (122, 28)), ((96, 30), (74, 34), (58, 40))), (255, 228, 214), 220, 3, head)
    for x in (68, 122):
        a.oval(x, 80, 11.5, 12.5, (255, 214, 190))
        a.oval(x, 81, 8.4, 9.4, (30, 10, 34))
        a.oval(x + 3.2, 77, 3.0, 3.0, (255, 255, 255))
        a.oval(x - 3, 85, 1.4, 1.4, (255, 220, 240))
        a.oval(x + (-14 if x < 95 else 14), 93, 7, 4, (255, 110, 120), 120)
    a.line(bez((89, 95), (92, 99), (98, 99), (101, 95)), (110, 34, 66), 1.6)
    return a.done()


def floor():
    """The bottom: ooze, glass sponges, sea pens and one sea pig."""
    a = Art(720, 120)
    rnd = random.Random(11)
    ground = path((0, 84), ((120, 66), (210, 100), (330, 90)), ((450, 80), (560, 62), (720, 80)),
                  ((720, 90), (720, 110), (720, 120)), ((480, 120), (240, 120), (0, 120)), ((0, 108), (0, 96), (0, 84)))
    a.shade(ground, (28, 30, 52), (8, 8, 18), 62, 120)
    for _ in range(220):
        x, y = rnd.uniform(0, 719), rnd.uniform(86, 118)
        a.oval(x, y, rnd.uniform(.5, 1.6), .7, (110, 118, 160), rnd.randrange(40, 130))
    for x, h, w in ((478, 66, 13), (506, 46, 10), (652, 74, 15), (690, 40, 9), (30, 36, 8)):
        top = 92 - h
        vase = path((x - w * .35, 94), ((x - w * .5, 70), (x - w * 1.2, top + 20), (x - w, top)),
                    ((x - w * .4, top + 5), (x + w * .4, top + 5), (x + w, top)),
                    ((x + w * 1.2, top + 20), (x + w * .5, 70), (x + w * .35, 94)), ((x, 96), (x, 96), (x - w * .35, 94)))
        a.shade(vase, (156, 216, 236), (52, 70, 112), top, 94, 105)
        for k in range(-3, 4):
            a.line([(x + k * w / 7, 93), (x + k * w / 3.4, top + 3)], (196, 238, 250), 0.6, 150)
        for y in range(int(top) + 8, 92, 9):
            a.line(bez((x - w * .8, y), (x - w * .3, y + 4), (x + w * .3, y + 4), (x + w * .8, y)), (196, 238, 250), 0.6, 120)
        a.line(bez((x - w, top), (x - w * .4, top - 5), (x + w * .4, top - 5), (x + w, top)), (220, 250, 255), 1.0, 220)
    for x, y, h in ((556, 84, 40), (574, 86, 26), (260, 94, 22)):
        a.line(bez((x, y), (x - 2, y - h * .5), (x + 3, y - h * .8), (x + 9, y - h)), (236, 120, 110), 1.6)
        for k in range(8):
            t = k / 9
            px, py = x + 9 * t * t, y - h * t - 6
            for side in (-1, 1):
                a.line([(px, py + 5), (px + side * (9 - k * .7), py)], (255, 164, 138), 1.0, 210)
    # the sea pig
    for dx in (0, 9, 18, 27):
        a.line([(596 + dx, 96), (592 + dx, 108)], (216, 150, 170), 3.6)
    a.oval(608, 93, 24, 11, (236, 176, 194), 235)
    a.oval(604, 89, 14, 4, (255, 224, 232), 170)
    for dx, l in ((-12, 16), (-4, 12)):
        a.line(bez((608 + dx, 86), (606 + dx, 78), (600 + dx, 76), (598 + dx, 86 - l)), (232, 170, 192), 2.2, taper=True)
    return a.done()


def fish(body, back, w=34, h=16):
    a = Art(w, h)
    sx, sy = w / 34, h / 16

    def at(points):
        return [(x * sx, y * sy) for x, y in points]

    a.shade(at([(23, 8), (33, 2), (30, 8), (33, 14)]), back, body, 2, 14 * sy)
    shape = at(path((1, 9), ((6, 1), (18, 1), (26, 8)), ((18, 15), (7, 15), (1, 9))))
    a.shade(shape, back, body, 4 * sy, 11 * sy)
    a.line(at([(9, 8), (23, 8)]), (255, 255, 255), 1.0 * sy, 170)
    a.oval(7 * sx, 7.4 * sy, 2.3 * sx, 2.3 * sy, (240, 250, 255))
    a.oval(6.6 * sx, 7.4 * sy, 1.4 * sx, 1.4 * sy, (8, 20, 36))
    return a.done()


def gannet():
    """The bird itself, folding its wings into the dive."""
    a = Art(92, 66)
    far = path((42, 26), ((36, 14), (22, 6), (4, 2)), ((14, 14), (22, 26), (36, 34)), ((38, 32), (40, 28), (42, 26)))
    a.shade(far, (214, 226, 236), (170, 190, 208), 2, 34)
    a.fill([(4, 2), (20, 8), (16, 14)], (34, 40, 56))
    body = path((26, 22), ((42, 24), (58, 32), (66, 40)), ((74, 46), (78, 52), (76, 56)), ((68, 58), (56, 52), (46, 44)),
                ((36, 36), (28, 28), (26, 22)))
    a.shade(body, (255, 255, 255), (206, 220, 234), 24, 56)
    a.shade(path((64, 41), ((72, 40), (80, 46), (79, 54)), ((76, 56), (70, 50), (64, 41))), (255, 224, 150), (244, 196, 110), 40, 54)
    a.fill([(75, 49), (90, 64), (71, 56)], (170, 190, 208))
    a.line([(77, 52), (89, 63)], (70, 90, 116), 0.8)
    a.oval(73.6, 48.4, 2.0, 2.0, (16, 24, 40))
    a.fill(path((28, 24), ((18, 20), (12, 14), (8, 14)), ((12, 22), (18, 26), (30, 30)), ((29, 28), (28, 26), (28, 24))), (60, 66, 84))
    near = path((48, 40), ((34, 44), (18, 52), (6, 64)), ((24, 62), (44, 56), (60, 48)), ((56, 44), (52, 42), (48, 40)))
    a.shade(near, (255, 255, 255), (206, 220, 234), 40, 62)
    a.fill([(6, 64), (24, 52), (28, 60)], (34, 40, 56))
    return a.done()


def helpers():
    """The little lights that sit beside the chosen row."""
    little = fish((255, 214, 92), (255, 150, 60), 38, 22)
    a = Art(30, 34)
    a.oval(15, 11, 11, 9.5, (150, 240, 255), 190)
    a.fill(path((4, 12), ((8, 17), (22, 17), (26, 12)), ((20, 14), (10, 14), (4, 12))), (120, 220, 250), 230)
    a.oval(11.5, 7.5, 4.2, 3, (255, 255, 255), 235)
    a.oval(11.5, 12, 1.5, 1.8, (12, 40, 70))
    a.oval(19.5, 12, 1.5, 1.8, (12, 40, 70))
    for i, x in enumerate((8, 13, 18, 23)):
        a.line(bez((x, 15), (x - 3, 21), (x + 4, 25), (x - 1 + i, 32)), (170, 244, 255), 1.1, 210, taper=True)
    return little, a.done()


def sprites():
    little, lamp = helpers()
    return [("MANTA", manta()), ("TURTLE", turtle()), ("ANGLER", angler()),
            ("JELLY", jelly((150, 130, 255), (214, 204, 255))),
            ("JELLY2", jelly((236, 120, 200), (255, 208, 240), seed=8).resize((62, 110), Image.LANCZOS)),
            ("LANTERN", lantern()), ("SIPHON", siphon()), ("DUMBO", dumbo()), ("FLOOR", floor()),
            ("FISH", fish((196, 226, 240), (70, 130, 170))),
            ("FISHSMALL", fish((150, 200, 232), (50, 110, 170), 22, 11)),
            ("GANNET", gannet()), ("HELPFISH", little), ("HELPJELLY", lamp)]


def pack(image):
    """A palette of at most 32 colours and runs of (length, colour << 3 | alpha)."""
    rgba = image.convert("RGBA")
    raw = rgba.tobytes()
    solid = bytes(b for i in range(0, len(raw), 4) if raw[i + 3] > 12 for b in raw[i:i + 3])
    strip = Image.frombytes("RGB", (len(solid) // 3, 1), solid).quantize(32, method=Image.Quantize.MEDIANCUT)
    palette = strip.getpalette()[:96]
    palette += [0] * (96 - len(palette))
    colours = [tuple(palette[i:i + 3]) for i in range(0, 96, 3)]
    near = {}
    codes = []
    for i in range(0, len(raw), 4):
        r, g, b, alpha = raw[i:i + 4]
        level = (alpha * 7 + 127) // 255
        if not level:
            codes.append(0)
            continue
        key = (r, g, b)
        if key not in near:
            near[key] = min(range(32), key=lambda n: sum((p - q) ** 2 for p, q in zip(colours[n], key)))
        codes.append(near[key] << 3 | level)
    data, rows, width = bytearray(), [], rgba.width
    for y in range(rgba.height):  # a run never passes a row's end, and each row is found directly
        rows.append(len(data))
        row = codes[y * width:(y + 1) * width]
        x = 0
        while x < width:
            run = 1
            while x + run < width and run < 255 and row[x + run] == row[x]:
                run += 1
            data += bytes((run, row[x]))
            x += run
    rows.append(len(data))
    return [c[0] << 16 | c[1] << 8 | c[2] for c in colours], rows, data


def build():
    out = ["/* Generated by tools/gannet/generate-assets.py. Do not edit.",
           " * Sea life: our own, GPL-2.0-or-later. Letters: Nunito, SIL OFL 1.1. */",
           "#ifndef GANNET_ASSETS_H", "#define GANNET_ASSETS_H", ""]

    def array(kind, name, values, per=24):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    out.append("struct gn_sprite { unsigned short width, height; const unsigned int *tone; "
               "const unsigned int *row; const unsigned char *runs; };")
    table = []
    for name, image in sprites():
        tone, rows, data = pack(image)
        low = name.lower()
        array("unsigned int", f"gn_{low}_tone", tone, 8)
        array("unsigned int", f"gn_{low}_row", rows, 16)
        array("unsigned char", f"gn_{low}_runs", list(data))
        table.append((name, image.width, image.height, low))
    out.append("enum { " + ", ".join(f"GN_{n}" for n, *_ in table) + ", GN_SPRITES };")
    out.append("static const struct gn_sprite gn_sprite[GN_SPRITES] = {")
    out += [f"    {{{w},{h},gn_{l}_tone,gn_{l}_row,gn_{l}_runs}}," for _, w, h, l in table]
    out.append("};")
    out.append("struct gn_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, weight, size in SIZES:
        font = ImageFont.truetype(str(FONT), size)
        font.set_variation_by_axes([weight])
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
        out.append(f"#define GN_{name}_ASCENT {ascent}")
        array("unsigned char", f"gn_{name.lower()}_bits", bits)
        out.append(f"static const struct gn_glyph gn_{name.lower()}_glyphs[{len(glyphs)}] = {{")
        for i in range(0, len(glyphs), 4):
            out.append("    " + ",".join(glyphs[i:i + 4]) + ",")
        out.append("};")
    return "\n".join(out + ["#endif", ""])


def sheet(where):
    page = Image.new("RGB", (1000, 820), (10, 40, 70))
    x = y = tall = 0
    for _, image in sprites():
        if x + image.width > 1000:
            x, y, tall = 0, y + tall + 8, 0
        page.paste(image, (x, y), image)
        x, tall = x + image.width + 8, max(tall, image.height)
    page.save(where)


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
