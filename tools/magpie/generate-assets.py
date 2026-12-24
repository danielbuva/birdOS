#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Magpie's pictures and letters, made at build time.

Every picture is our own, drawn here from plain shapes (GPL-2.0-or-later): an
island map, a building for each place, the bird, the things it finds and the
emblems on a game's stamp. The letters are Nunito (SIL Open Font License,
tools/pigeonholes/Nunito-OFL.txt).

Writes launcher/magpie/assets.generated.h; --check fails if it is stale."""
import argparse
import math
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "launcher/magpie/assets.generated.h"
FONT = ROOT / "tools/pigeonholes/Nunito.ttf"
S = 4  # everything is drawn this much larger and brought down, for smooth edges

INK = (28, 36, 48)
PAPER = (246, 233, 198)
SEA = (31, 94, 122)
WAVE = (58, 128, 152)
FOAM = (150, 204, 205)
SAND = (232, 205, 141)
GRASS = (112, 166, 88)
GRASS2 = (92, 146, 76)
LEAF = (58, 112, 70)
STONE = (168, 170, 178)
STONE2 = (122, 126, 140)
RED = (214, 82, 60)
YELLOW = (255, 210, 63)
TEAL = (42, 163, 154)
BLUE = (66, 110, 190)
PURPLE = (124, 90, 170)
WOOD = (150, 98, 62)
WHITE = (252, 250, 244)
NIGHT = (52, 62, 108)


class Pen:
    """Shapes in the picture's own pixels, drawn S times larger."""

    def __init__(self, width, height, fill=(0, 0, 0, 0)):
        self.width, self.height = width, height
        self.image = Image.new("RGBA", (width * S, height * S), fill)
        self.d = ImageDraw.Draw(self.image)

    def _c(self, colour):
        return colour if len(colour) == 4 else colour + (255,)

    def poly(self, *points, fill, edge=INK, width=2.0):
        pts = [(x * S, y * S) for x, y in points]
        self.d.polygon(pts, fill=self._c(fill))
        if edge:
            self.d.line(pts + [pts[0], pts[1]], fill=self._c(edge), width=int(width * S), joint="curve")

    def box(self, x0, y0, x1, y1, fill, r=0, edge=INK, width=2.0):
        self.d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), radius=r * S,
                                 fill=self._c(fill) if fill else None,
                                 outline=self._c(edge) if edge else None, width=int(width * S))

    def oval(self, cx, cy, rx, ry, fill, edge=INK, width=2.0):
        self.d.ellipse(((cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S),
                       fill=self._c(fill) if fill else None,
                       outline=self._c(edge) if edge else None, width=int(width * S))

    def line(self, *points, fill=INK, width=2.0):
        pts = [(x * S, y * S) for x, y in points]
        self.d.line(pts, fill=self._c(fill), width=int(width * S), joint="curve")
        r = width * S / 2
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=self._c(fill))

    def arc(self, cx, cy, rx, ry, start, end, fill=INK, width=2.0):
        self.d.arc(((cx - rx) * S, (cy - ry) * S, (cx + rx) * S, (cy + ry) * S), start, end,
                   fill=self._c(fill), width=int(width * S))

    def done(self):
        return self.image.resize((self.width, self.height), Image.LANCZOS)


# ---- the island ----

def coast(cx, cy, rx, ry, seed, grow=0.0, n=160):
    draw = random.Random(seed)
    waves = [(k, draw.uniform(0, 6.3), draw.uniform(0.008, 0.03)) for k in (3, 5, 7, 11, 17)]
    points = []
    for i in range(n):
        a = 2 * math.pi * i / n
        wob = 1 + sum(amp * math.sin(k * a + phase) for k, phase, amp in waves)
        c, s = math.cos(a), math.sin(a)
        # A rounded square: an island that fills the screen.
        x = math.copysign(abs(c) ** 0.55, c)
        y = math.copysign(abs(s) ** 0.62, s)
        points.append((cx + (rx + grow) * x * wob, cy + (ry + grow) * y * wob))
    return points


def tree(p, x, y, k=1.0):
    p.oval(x + 2 * k, y + 10 * k, 9 * k, 3 * k, (0, 0, 0, 50), edge=None)
    p.line((x, y + 2 * k), (x, y + 10 * k), fill=WOOD, width=3 * k)
    p.oval(x, y - 2 * k, 8 * k, 9 * k, LEAF, width=1.4)
    p.oval(x - 2 * k, y - 4 * k, 3 * k, 3 * k, GRASS, edge=None)


def pine(p, x, y):
    p.line((x, y + 4), (x, y + 11), fill=WOOD, width=3)
    p.poly((x, y - 12), (x + 9, y + 5), (x - 9, y + 5), fill=LEAF, width=1.4)


def hill(p, x, y, w, h, snow=False):
    p.poly((x - w, y), (x - w * 0.2, y - h), (x + w * 0.1, y - h * 0.8), (x + w * 0.35, y - h * 0.95), (x + w, y),
           fill=STONE, width=1.6)
    p.poly((x - w * 0.2, y - h), (x + w * 0.1, y - h * 0.8), (x + w * 0.35, y - h * 0.95), (x + w, y), (x + w * 0.2, y),
           fill=STONE2, edge=None)
    if snow:
        p.poly((x - w * 0.42, y - h * 0.72), (x - w * 0.2, y - h), (x + w * 0.1, y - h * 0.8), (x + w * 0.35, y - h * 0.95),
               (x + w * 0.5, y - h * 0.68), (x + w * 0.22, y - h * 0.6), (x, y - h * 0.72), (x - w * 0.18, y - h * 0.6),
               fill=WHITE, width=1.2)


def island():
    p = Pen(720, 480, SEA + (255,))
    draw = random.Random(7)
    for _ in range(150):  # waves, only where the sea will show
        x, y = draw.uniform(0, 720), draw.uniform(34, 450)
        p.arc(x, y, 6, 4, 200, 340, fill=WAVE, width=1.6)
        p.arc(x + 11, y, 6, 4, 200, 340, fill=WAVE, width=1.6)
    cx, cy, rx, ry = 360, 241, 338, 193
    p.poly(*coast(cx, cy, rx, ry, 3, 9), fill=(70, 146, 160), edge=None)
    p.poly(*coast(cx, cy, rx, ry, 3, 4), fill=FOAM, edge=None)
    p.poly(*coast(cx, cy, rx, ry, 3, 0), fill=SAND, width=2)
    p.poly(*coast(cx, cy, rx, ry, 3, -13), fill=GRASS, edge=(150, 160, 90), width=2)
    for _ in range(46):  # darker meadows
        x, y = draw.uniform(70, 650), draw.uniform(90, 400)
        p.oval(x, y, draw.uniform(12, 34), draw.uniform(5, 12), GRASS2, edge=None)
    for _ in range(90):  # tufts
        x, y = draw.uniform(50, 670), draw.uniform(70, 420)
        p.line((x - 3, y - 3), (x, y), (x + 3, y - 3), fill=LEAF, width=1.3)
    # A river from the hills to the sea, between the places.
    river = [(478, 52), (466, 92), (484, 132), (462, 168), (446, 176), (408, 172), (374, 160), (330, 166),
             (290, 178), (262, 168), (248, 172)]
    river = [(250, 436), (262, 406), (244, 384), (256, 352), (246, 318), (270, 294), (320, 288), (374, 298),
             (420, 286), (462, 292), (488, 270), (478, 232), (492, 190), (470, 160), (478, 126), (462, 96), (474, 62)]
    p.line(*river, fill=(60, 128, 156), width=13)
    p.line(*river, fill=(84, 162, 180), width=8)
    for x, y, a in ((247, 340, 90), (479, 214, 90), (356, 296, 0)):  # planks over it
        for k in range(-2, 3):
            if a:
                p.box(x - 14, y + k * 5 - 2, x + 14, y + k * 5 + 2, WOOD, width=1)
            else:
                p.box(x + k * 5 - 2, y - 13, x + k * 5 + 2, y + 13, WOOD, width=1)
    hill(p, 262, 84, 40, 34, True)
    hill(p, 222, 88, 30, 22)
    hill(p, 648, 250, 30, 26, True)
    hill(p, 74, 256, 30, 22)
    for x, y in ((62, 104), (82, 96), (76, 118), (640, 96), (660, 108), (622, 92), (654, 366), (636, 380), (668, 348),
                 (58, 362), (76, 380), (100, 388), (232, 214), (490, 370), (506, 382), (218, 384)):
        (pine if draw.random() < 0.5 else tree)(p, x, y)
    # A compass in the sea, a sail and a whale's back.
    x, y = 690, 446
    p.oval(x, y, 17, 17, None, edge=PAPER, width=1.6)
    for dx, dy, long in ((0, -1, 24), (0, 1, 18), (-1, 0, 18), (1, 0, 18)):
        p.poly((x + dx * long, y + dy * long), (x - dy * 5, y + dx * 5), (x + dy * 5, y - dx * 5),
               fill=RED if dy < 0 else PAPER, width=1)
    p.poly((20, 446), (48, 446), (42, 456), (26, 456), fill=WOOD, width=1.4)
    p.poly((34, 420), (34, 444), (52, 444), fill=PAPER, width=1.4)
    p.arc(24, 46, 16, 12, 180, 360, fill=INK, width=9)
    p.arc(24, 46, 16, 12, 185, 355, fill=NIGHT, width=6)
    p.arc(30, 30, 6, 7, 180, 320, fill=FOAM, width=2)
    p.arc(20, 30, 6, 7, 220, 360, fill=FOAM, width=2)
    return p.done().convert("RGB")


# ---- the places (112 x 92, standing on y = 82) ----

def flag(p, x, y, colour):
    p.line((x, y), (x, y + 16), width=2)
    p.poly((x + 1, y), (x + 17, y + 4), (x + 1, y + 10), fill=colour, width=1.4)


def shadow(p, rx=46):
    p.oval(58, 83, rx, 7, (0, 0, 0, 60), edge=None)


def castle(p):  # Play
    shadow(p)
    p.box(32, 44, 80, 82, STONE)
    for x in (32, 46, 60, 72):
        p.box(x, 36, x + 8, 46, STONE)
    for x in (16, 76):
        p.box(x, 34, x + 20, 82, (188, 190, 198))
        p.poly((x - 3, 35), (x + 10, 15), (x + 23, 35), fill=RED)
        p.box(x + 7, 44, x + 13, 56, INK, r=3, edge=None)
    p.box(46, 60, 66, 82, WOOD, r=9)
    p.line((56, 62), (56, 81), width=1.4)
    flag(p, 26, 1, YELLOW)
    flag(p, 86, 1, TEAL)


def bandstand(p):  # Listen
    shadow(p)
    p.box(18, 70, 94, 82, WOOD, r=4)
    p.box(24, 40, 88, 70, (232, 214, 170))
    for x in (24, 44, 64, 82):
        p.box(x, 38, x + 6, 72, WHITE, width=1.6)
    p.poly((12, 42), (30, 22), (56, 14), (82, 22), (100, 42), fill=PURPLE)
    p.line((38, 20), (30, 41), width=1.4)
    p.line((74, 20), (82, 41), width=1.4)
    p.oval(56, 12, 4, 4, YELLOW)
    for x, y in ((45, 60), (64, 54)):  # two notes
        p.oval(x, y, 5, 4, INK, edge=None)
        p.line((x + 4, y), (x + 4, y - 17), width=2.2)
        p.line((x + 4, y - 17), (x + 11, y - 13), width=2.6)


def bookhouse(p):  # Read
    shadow(p)
    p.box(24, 44, 90, 82, (238, 220, 180))
    p.poly((12, 46), (30, 20), (56, 34), (56, 52), fill=BLUE)
    p.poly((100, 46), (82, 20), (56, 34), (56, 52), fill=(92, 140, 214))
    for i in range(3):
        p.line((22 + i * 4, 40 - i * 5), (52, 49 - i * 5), fill=WHITE, width=1.4)
        p.line((90 - i * 4, 40 - i * 5), (60, 49 - i * 5), fill=WHITE, width=1.4)
    p.box(47, 62, 65, 82, WOOD, r=8)
    p.box(30, 56, 42, 68, YELLOW, width=1.6)
    p.box(70, 56, 82, 68, YELLOW, width=1.6)


def observatory(p):  # Watch
    shadow(p)
    p.box(26, 48, 86, 82, (214, 216, 222))
    p.oval(56, 48, 30, 28, STONE)
    p.box(24, 46, 88, 56, STONE2, r=3)
    p.poly((54, 40), (86, 6), (100, 18), (66, 48), fill=(70, 78, 98))
    p.poly((84, 8), (92, 0), (106, 12), (98, 20), fill=YELLOW)
    p.box(48, 62, 64, 82, WOOD, r=8)
    for x, y in ((14, 18), (30, 8), (10, 40)):
        p.poly((x, y - 6), (x + 2, y - 2), (x + 6, y), (x + 2, y + 2), (x, y + 6), (x - 2, y + 2), (x - 6, y),
               (x - 2, y - 2), fill=YELLOW, width=1)


def windmill(p):  # Create
    shadow(p)
    p.poly((40, 82), (46, 34), (68, 34), (76, 82), fill=(240, 226, 196))
    p.poly((40, 36), (57, 18), (74, 36), fill=RED)
    p.box(50, 62, 64, 82, WOOD, r=7)
    cx, cy = 57, 36
    for i, colour in enumerate((YELLOW, TEAL, PURPLE, BLUE)):
        a = math.pi / 4 + i * math.pi / 2
        c, s = math.cos(a), math.sin(a)
        p.poly((cx + 6 * c, cy + 6 * s), (cx + 40 * c, cy + 40 * s), (cx + 34 * c - 13 * s, cy + 34 * s + 13 * c),
               (cx + 8 * c - 9 * s, cy + 8 * s + 9 * c), fill=colour, width=1.6)
    p.oval(cx, cy, 5, 5, INK)


def gear(p, cx, cy, r, colour, teeth=8):
    for i in range(teeth):
        a = 2 * math.pi * i / teeth
        c, s = math.cos(a), math.sin(a)
        p.poly((cx + r * c - 4 * s, cy + r * s + 4 * c), (cx + (r + 6) * c - 3 * s, cy + (r + 6) * s + 3 * c),
               (cx + (r + 6) * c + 3 * s, cy + (r + 6) * s - 3 * c), (cx + r * c + 4 * s, cy + r * s - 4 * c),
               fill=colour, width=1.2)
    p.oval(cx, cy, r + 1, r + 1, colour, width=1.6)
    p.oval(cx, cy, r * 0.4, r * 0.4, INK)


def workshop(p):  # Tools
    shadow(p)
    p.box(76, 22, 88, 50, STONE2)
    for x, y, r in ((84, 14, 6), (92, 6, 4)):
        p.oval(x, y, r, r, (236, 238, 240), width=1)
    p.box(22, 44, 92, 82, (196, 148, 98))
    p.poly((14, 48), (40, 24), (76, 24), (100, 48), fill=(96, 104, 128))
    gear(p, 58, 38, 13, YELLOW)
    p.box(32, 58, 56, 82, WOOD)
    p.line((32, 58), (56, 82), width=1.4)
    p.line((56, 58), (32, 82), width=1.4)
    p.box(66, 58, 82, 70, TEAL, width=1.6)


def camp(p):  # Recent
    shadow(p)
    p.poly((6, 80), (40, 26), (74, 80), fill=TEAL)
    p.poly((28, 80), (40, 44), (52, 80), fill=NIGHT, width=1.6)
    p.line((40, 26), (40, 18), width=2)
    p.line((70, 82), (102, 72), fill=WOOD, width=7)
    p.line((70, 72), (102, 82), fill=WOOD, width=7)
    p.poly((86, 36), (98, 56), (100, 68), (86, 74), (73, 68), (74, 54), (80, 60), fill=RED)
    p.poly((87, 52), (94, 66), (86, 72), (79, 66), fill=YELLOW, edge=None)


def lighthouse(p):  # Manage
    shadow(p, 38)
    p.poly((28, 82), (36, 72), (80, 72), (90, 82), fill=STONE2)
    p.poly((42, 74), (47, 28), (69, 28), (74, 74), fill=WHITE)
    p.poly((44.4, 52), (45.6, 40), (70.4, 40), (71.6, 52), fill=RED, width=1.6)
    p.poly((43, 74), (43.6, 64), (72.4, 64), (73, 74), fill=RED, width=1.6)
    p.box(42, 24, 74, 30, STONE, width=1.6)
    p.box(48, 12, 68, 25, YELLOW, width=1.6)
    p.poly((44, 13), (58, 2), (72, 13), fill=RED)
    for a, b in (((46, 17), (14, 8)), ((46, 21), (14, 30)), ((70, 17), (102, 8)), ((70, 21), (102, 30))):
        p.line(a, b, fill=(255, 224, 120, 210), width=3)


def jetty(p):  # Quit
    p.oval(56, 76, 50, 14, (70, 140, 168), width=1.6)
    for x in (16, 30, 44):
        p.box(x, 62, x + 12, 70, WOOD, width=1.4)
        p.line((x + 6, 70), (x + 6, 80), fill=WOOD, width=4)
    p.poly((52, 66), (102, 66), (92, 82), (62, 82), fill=RED)
    p.line((76, 20), (76, 66), width=2.6)
    p.poly((73, 24), (73, 60), (50, 58), fill=WHITE, width=1.6)
    p.poly((79, 30), (79, 58), (96, 56), fill=PAPER, width=1.6)
    p.oval(24, 24, 15, 15, YELLOW)
    p.oval(31, 19, 13, 13, (0, 0, 0, 0), edge=None)
    p.arc(31, 19, 13, 13, 90, 200, width=2)


def keep(p):  # a favorite that is no root: a chest with a heart
    shadow(p)
    p.box(22, 46, 92, 80, WOOD, r=4)
    p.d.chord((22 * S, 24 * S, 92 * S, 70 * S), 180, 360, fill=(176, 118, 74, 255), outline=INK + (255,), width=2 * S)
    for x in (32, 76):
        p.box(x, 30, x + 7, 80, YELLOW, width=1.4)
    p.oval(51, 52, 8, 8, RED, width=1.6)
    p.oval(63, 52, 8, 8, RED, width=1.6)
    p.poly((43.5, 55), (57, 72), (70.5, 55), (57, 56), fill=RED, edge=None)
    p.line((44, 56), (57, 71), (70, 56), width=1.6)


PLACES = (castle, bandstand, bookhouse, observatory, windmill, workshop, camp, lighthouse, jetty, keep)


def place(draw):
    p = Pen(112, 92)
    draw(p)
    return p.done()


# ---- the magpie (64 x 56, looking right, feet at y = 52) ----

def magpie(pose):
    p = Pen(64, 56)
    blue, black, white = (40, 116, 160), (22, 28, 42), (250, 250, 246)
    lift = -5 if pose else 0
    # The long tail that makes it a magpie.
    p.poly((24, 30 + lift), (1, 12 + lift), (0, 20 + lift), (20, 38 + lift), fill=blue, width=1.8)
    p.line((3, 17 + lift), (24, 34 + lift), fill=TEAL, width=2.4)
    if pose == 1:  # wings up
        p.poly((30, 26), (14, 1), (26, 8), (30, 2), (34, 12), (40, 10), (42, 26), fill=black)
        p.poly((31, 22), (24, 9), (34, 15), (38, 24), fill=white, edge=None)
    if pose == 0:
        for x in (30, 40):
            p.line((x, 40), (x - 1, 51), width=2.4)
            p.line((x - 5, 52), (x + 4, 52), width=2.4)
    p.oval(34, 32 + lift, 17, 13, black)
    p.oval(38, 37 + lift, 11, 7.5, white, edge=None)
    p.oval(46, 19 + lift, 11.5, 11.5, black)
    p.poly((54, 15 + lift), (64, 21 + lift), (55, 24 + lift), fill=(70, 74, 86), width=1.6)
    p.oval(49, 17 + lift, 3.4, 3.4, white, edge=None)
    p.oval(50, 17 + lift, 1.8, 1.8, INK, edge=None)
    if pose == 0:  # folded wing
        p.poly((24, 27), (38, 25), (44, 31), (34, 38), (18, 36), fill=blue, width=1.6)
        p.poly((28, 29), (38, 28), (40, 32), (32, 34), fill=white, edge=None)
    if pose == 2:  # wings down
        p.poly((28, 26), (40, 28), (36, 42), (28, 54), (26, 44), (18, 50), (20, 34), fill=black)
        p.poly((29, 32), (35, 32), (30, 45), (24, 40), fill=white, edge=None)
    return p.done()


# ---- what it finds (44 x 44) ----

def coin(p):
    p.oval(22, 22, 18, 18, YELLOW)
    p.oval(22, 22, 12, 12, (240, 184, 40), width=1.4)
    p.poly((22, 13), (25, 19), (31, 20), (26, 25), (28, 31), (22, 28), (16, 31), (18, 25), (13, 20), (19, 19), fill=YELLOW,
           width=1.2)


def bell(p):
    p.oval(22, 9, 5, 5, None, width=2.6)
    p.poly((9, 32), (13, 16), (19, 12), (25, 12), (31, 16), (35, 32), fill=(204, 210, 222))
    p.box(6, 31, 38, 36, STONE, r=2)
    p.oval(22, 39, 4, 4, YELLOW)


def ribbon(p):
    p.poly((12, 4), (32, 4), (32, 40), (22, 31), (12, 40), fill=RED)
    p.line((17, 8), (17, 30), fill=(255, 150, 130), width=2)
    p.oval(24, 14, 4, 4, YELLOW, width=1.2)


def marble(p):
    p.oval(22, 23, 17, 17, BLUE)
    p.arc(22, 23, 11, 11, 20, 200, fill=TEAL, width=5)
    p.arc(22, 23, 7, 7, 190, 340, fill=YELLOW, width=3)
    p.oval(15, 15, 4, 3, WHITE, edge=None)


def acorn(p):
    p.poly((11, 18), (33, 18), (30, 33), (22, 41), (14, 33), fill=(196, 134, 70))
    p.box(8, 10, 36, 21, WOOD, r=6)
    p.line((22, 10), (25, 3), width=3)
    for x in (13, 19, 25, 31):
        p.line((x, 12), (x - 3, 19), fill=INK, width=1)


def key(p):
    p.oval(13, 22, 10, 10, YELLOW)
    p.oval(13, 22, 4, 4, PAPER)
    p.box(21, 19, 41, 25, YELLOW)
    p.box(31, 24, 35, 33, YELLOW)
    p.box(37, 24, 41, 30, YELLOW)


def shell(p):
    p.poly((22, 40), (4, 22), (7, 12), (14, 7), (22, 5), (30, 7), (37, 12), (40, 22), fill=(244, 176, 150))
    for x, y in ((8, 17), (15, 9), (22, 7), (29, 9), (36, 17)):
        p.line((22, 38), (x, y), fill=(190, 100, 90), width=1.6)
    p.box(16, 36, 28, 42, (244, 176, 150), r=2, width=1.6)


def die(p):
    p.box(8, 8, 36, 36, WHITE, r=6)
    for x, y in ((15, 15), (29, 15), (22, 22), (15, 29), (29, 29)):
        p.oval(x, y, 2.8, 2.8, INK, edge=None)


def feather(p):
    p.poly((6, 40), (10, 24), (22, 9), (38, 3), (36, 18), (28, 29), (18, 34), fill=BLUE)
    p.line((3, 42), (34, 7), fill=WHITE, width=2)
    for a, b in (((13, 31), (10, 26)), ((19, 25), (16, 18)), ((25, 19), (33, 21)), ((20, 25), (27, 27))):
        p.line(a, b, fill=INK, width=1.2)


def snail(p):
    p.poly((4, 38), (10, 24), (14, 26), (16, 33), (40, 33), (38, 40), fill=(190, 214, 130))
    p.line((9, 25), (7, 15), width=2)
    p.line((13, 26), (16, 16), width=2)
    p.oval(27, 24, 13, 13, (204, 130, 74))
    p.arc(27, 24, 8, 8, 0, 270, width=1.8)
    p.arc(28, 24, 3.5, 3.5, 90, 360, width=1.6)


def ruby(p):
    p.poly((13, 8), (31, 8), (40, 19), (22, 40), (4, 19), fill=RED)
    p.line((4, 19), (40, 19), width=1.2)
    p.line((13, 8), (17, 19), (22, 40), (27, 19), (31, 8), width=1.2)
    p.poly((14, 10), (20, 10), (17, 17), (9, 18), fill=(255, 160, 140), edge=None)


def egg(p):
    p.oval(22, 35, 18, 6, WOOD)
    p.poly((22, 4), (29, 8), (33, 16), (35, 24), (32, 32), (27, 35), (17, 35), (12, 32), (9, 24), (11, 16), (15, 8),
           fill=YELLOW)
    p.oval(17, 15, 3, 5, WHITE, edge=None)
    p.arc(22, 33, 18, 7, 0, 180, width=3)


THINGS = (coin, bell, ribbon, marble, acorn, key, shell, die, feather, snail, ruby, egg)


def thing(draw):
    p = Pen(44, 44)
    draw(p)
    return p.done()


def sparkle():
    p = Pen(22, 22)
    p.poly((11, 0), (14, 8), (22, 11), (14, 14), (11, 22), (8, 14), (0, 11), (8, 8), fill=WHITE, edge=(220, 150, 20),
           width=1.2)
    return p.done()


# ---- emblems on a stamp (56 x 56 masks) ----

def stamp_marks():
    def star(d, n, r0, r1, turn=0.0):
        pts = []
        for i in range(n * 2):
            a = math.pi * i / n - math.pi / 2 + turn
            r = r0 if i % 2 == 0 else r1
            pts.append(((28 + r * math.cos(a)) * S, (28 + r * math.sin(a)) * S))
        d.polygon(pts, fill=255)

    def poly(d, *pts):
        d.polygon([(x * S, y * S) for x, y in pts], fill=255)

    def oval(d, x, y, r, v=255):
        d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=v)

    shapes = (
        lambda d: star(d, 5, 27, 12),
        lambda d: star(d, 12, 27, 19),
        lambda d: poly(d, (28, 2), (54, 28), (28, 54), (2, 28)),
        lambda d: (oval(d, 28, 28, 26), oval(d, 40, 20, 22, 0)),
        lambda d: poly(d, (28, 2), (52, 16), (48, 42), (28, 54), (8, 42), (4, 16)),
        lambda d: poly(d, (34, 0), (10, 32), (25, 32), (18, 56), (46, 22), (31, 22), (42, 0)),
        lambda d: (oval(d, 28, 15, 13), oval(d, 41, 30, 13), oval(d, 34, 44, 12), oval(d, 19, 43, 12), oval(d, 14, 29, 13),
                   oval(d, 28, 30, 9, 0)),
        lambda d: (poly(d, (2, 46), (22, 12), (34, 32), (40, 22), (54, 46)), oval(d, 43, 12, 6)),
    )
    marks = []
    for shape in shapes:
        im = Image.new("L", (56 * S, 56 * S), 0)
        shape(ImageDraw.Draw(im))
        marks.append(im.resize((56, 56), Image.LANCZOS))
    return marks


# ---- writing it out ----

SIZES = (("BIG", 30, b"ExtraBold"), ("MID", 21, b"ExtraBold"), ("SMALL", 16, b"Bold"))
CODES = list(range(32, 127)) + list(range(160, 256))


def render():
    out = ["/* Generated by tools/magpie/generate-assets.py. Do not edit.",
           " * Pictures: our own, GPL-2.0-or-later. Letters: Nunito, SIL OFL 1.1. */",
           "#ifndef MAGPIE_ASSETS_H", "#define MAGPIE_ASSETS_H", ""]

    def array(kind, name, values, per=28):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    ground = island()
    sprites = [("PLACE", [place(f) for f in PLACES]),
               ("BIRD", [magpie(i) for i in range(3)]),
               ("THING", [thing(f) for f in THINGS]),
               ("SPARKLE", [sparkle()])]
    # One palette for every picture, weighted towards the map.
    flat = [im for _, group in sprites for im in group]
    sheet = Image.new("RGB", (720, 480 * 2), SEA)
    sheet.paste(ground, (0, 0))
    x = y = row = 0
    for im in flat:
        if x + im.width > 720:
            x, y, row = 0, y + row, 0
        sheet.paste(im.convert("RGB"), (x, 480 + y), im.getchannel("A").point(lambda a: 255 if a > 60 else 0))
        x, row = x + im.width, max(row, im.height)
    palette = sheet.quantize(colors=200, method=Image.MEDIANCUT, dither=Image.NONE)
    colours = palette.getpalette()[:600]
    array("unsigned int", "mp_palette",
          [(colours[i] << 16) | (colours[i + 1] << 8) | colours[i + 2] for i in range(0, len(colours), 3)], 12)

    def indexed(im):
        return im.convert("RGB").quantize(palette=palette, dither=Image.NONE).tobytes()

    # The map as runs of (length, colour), with where each row starts.
    data = indexed(ground)
    rows, runs = [], []
    for line in range(480):
        rows.append(len(runs))
        at = 0
        while at < 720:
            colour, n = data[line * 720 + at], 1
            while at + n < 720 and n < 255 and data[line * 720 + at + n] == colour:
                n += 1
            runs += [n, colour]
            at += n
    out.append("")
    array("unsigned int", "mp_map_row", rows, 16)
    array("unsigned char", "mp_map", runs)

    colour_data, alpha_data, table = [], [], []
    for name, group in sprites:
        out.append(f"#define MP_{name} {len(table)}U")
        for im in group:
            table.append(f"{{{len(colour_data)}U,{im.width},{im.height}}}")
            colour_data += indexed(im)
            alpha_data += im.getchannel("A").tobytes()
    out.append("struct mp_sprite { unsigned int at; unsigned short width, height; };")
    out.append(f"static const struct mp_sprite mp_sprite[{len(table)}] = {{" + ",".join(table) + "};")
    array("unsigned char", "mp_colour", colour_data)
    array("unsigned char", "mp_alpha", alpha_data)
    marks = stamp_marks()
    out.append(f"#define MP_MARKS {len(marks)}U")
    out.append("#define MP_MARK_SIZE 56")
    array("unsigned char", "mp_marks", list(b"".join(m.tobytes() for m in marks)))

    out.append("")
    out.append("struct mp_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, size, weight in SIZES:
        font = ImageFont.truetype(str(FONT), size)
        font.set_variation_by_name(weight)
        glyphs, bits = [], []
        ascent = font.getmetrics()[0]
        for code in CODES:
            char = chr(code)
            box = font.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            glyphs.append(f"{{{len(bits)}U,{width},{height},{round(font.getlength(char))},{box[0]},{box[1]}}}")
            if width and height:
                mask = Image.new("L", (width, height), 0)
                ImageDraw.Draw(mask).text((-box[0], -box[1]), char, font=font, fill=255)
                bits += mask.tobytes()
        out.append(f"#define MP_{name}_ASCENT {ascent}")
        out.append(f"static const struct mp_glyph mp_{name.lower()}_glyphs[{len(glyphs)}] = {{")
        for i in range(0, len(glyphs), 6):
            out.append("    " + ",".join(glyphs[i:i + 6]) + ",")
        out.append("};")
        array("unsigned char", f"mp_{name.lower()}_bits", bits)
    out += ["", "#endif", ""]
    return "\n".join(out)


def sheet(path):
    """All the pictures on one image, to look at."""
    im = Image.new("RGB", (720, 900), SEA)
    im.paste(island(), (0, 0))
    x, y = 0, 480
    for group in ([place(f) for f in PLACES], [magpie(i) for i in range(3)] + [sparkle()], [thing(f) for f in THINGS]):
        row = 0
        for sprite in group:
            if x + sprite.width > 720:
                x, y = 0, y + row
            im.paste(sprite, (x, y), sprite)
            x, row = x + sprite.width + 4, max(row, sprite.height)
        x, y = 0, y + row + 6
    im.save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sheet", help="write the pictures to this PNG instead")
    args = parser.parse_args()
    if args.sheet:
        sheet(args.sheet)
        return
    text = render()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run tools/magpie/generate-assets.py")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)


if __name__ == "__main__":
    main()
