#!/usr/bin/env python3
"""Cockatoo's pictures and letters, drawn once at build time. All of the art is
made here from shapes, none of it is traced or copied. The letters are Andika
Bold by SIL International, a face designed for people learning to read (single
storey a and g, I, l and 1 all different), SIL Open Font License
(andika-OFL.txt). Writes launcher/cockatoo/assets.generated.h; --check fails if
it is stale, --sheet OUT.png shows every picture. Needs Pillow."""
import argparse
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/cockatoo/assets.generated.h"
FACE = str(HERE / "andika-bold.woff")
S = 4  # drawn this many times larger, then scaled down

INK = (58, 40, 78)
WHITE = (255, 255, 255)
CREAM = (255, 247, 232)
YELLOW = (255, 206, 46)
ORANGE = (255, 142, 60)
CORAL = (255, 107, 107)
PINK = (255, 150, 190)
TEAL = (38, 182, 170)
BLUE = (72, 150, 240)
SKY = (150, 215, 255)
GREEN = (102, 196, 82)
PURPLE = (150, 110, 220)
BROWN = (170, 112, 72)
GREY = (168, 172, 188)
DARK = (86, 86, 110)


class Pen:
    """Shapes on a 100 by 100 field (or w by h), with a dark outline."""

    def __init__(self, size_w, size_h, unit_w=100, unit_h=100, line=4.2):
        self.im = Image.new("RGBA", (size_w * S, size_h * S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.kx, self.ky = size_w * S / unit_w, size_h * S / unit_h
        self.line = max(1, round(line * self.kx))
        self.size = (size_w, size_h)

    def p(self, pts):
        return [(x * self.kx, y * self.ky) for x, y in pts]

    def box(self, b):
        return (b[0] * self.kx, b[1] * self.ky, b[2] * self.kx, b[3] * self.ky)

    def ell(self, b, fill, out=INK):
        self.d.ellipse(self.box(b), fill=fill, outline=out, width=self.line if out else 0)

    def circ(self, x, y, r, fill, out=INK):
        self.ell((x - r, y - r, x + r, y + r), fill, out)

    def rect(self, b, r, fill, out=INK):
        self.d.rounded_rectangle(self.box(b), r * self.kx, fill=fill, outline=out, width=self.line if out else 0)

    def poly(self, pts, fill, out=INK):
        q = self.p(pts)
        self.d.polygon(q, fill=fill)
        if out:
            self.d.line(q + q[:2], fill=out, width=self.line, joint="curve")

    def stroke(self, pts, fill=INK, w=4.2):
        q = self.p(pts)
        width = max(1, round(w * self.kx))
        self.d.line(q, fill=fill, width=width, joint="curve")
        for x, y in (q[0], q[-1]):
            self.d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=fill)

    def arc(self, b, a0, a1, fill=INK, w=4.2):
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        rx, ry = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2
        self.stroke([(cx + rx * math.cos(math.radians(a)), cy + ry * math.sin(math.radians(a)))
                     for a in [a0 + (a1 - a0) * i / 32 for i in range(33)]], fill, w)

    def star(self, x, y, r, fill, out=INK, points=5, inner=0.48):
        pts = []
        for i in range(points * 2):
            a = math.radians(-90 + i * 180 / points)
            k = r if i % 2 == 0 else r * inner
            pts.append((x + k * math.cos(a), y + k * math.sin(a)))
        self.poly(pts, fill, out)

    def heart(self, x, y, r, fill=CORAL, out=INK):
        pts = []
        for i in range(48):
            t = math.pi * 2 * i / 48
            pts.append((x + r * math.sin(t) ** 3,
                        y - r * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16))
        self.poly(pts, fill, out)

    def note(self, x, y, k, fill=INK):
        self.circ(x, y, 7 * k, fill, None)
        self.stroke([(x + 6 * k, y), (x + 6 * k, y - 26 * k), (x + 17 * k, y - 21 * k)], fill, 4 * k)

    def done(self):
        return self.im.resize(self.size, Image.LANCZOS)


# ---- the icons, one for every kind of thing in the menu ----

def i_play(c):
    c.rect((8, 28, 92, 76), 22, TEAL)
    c.rect((20, 45, 44, 57), 3, CREAM, None)
    c.rect((26, 39, 38, 63), 3, CREAM, None)
    c.circ(66, 58, 7, CORAL)
    c.circ(79, 45, 7, YELLOW)


def i_listen(c):
    c.arc((18, 16, 82, 92), 180, 360, INK, 15)
    c.arc((18, 16, 82, 92), 180, 360, PURPLE, 7)
    c.rect((8, 50, 32, 86), 11, ORANGE)
    c.rect((68, 50, 92, 86), 11, ORANGE)


def i_read(c):
    c.poly([(50, 28), (12, 18), (8, 72), (50, 84), (92, 72), (88, 18)], BLUE)
    c.poly([(50, 30), (16, 22), (13, 67), (50, 77)], CREAM)
    c.poly([(50, 30), (84, 22), (87, 67), (50, 77)], WHITE)
    for k in range(3):
        c.stroke([(23, 36 + 11 * k), (42, 40 + 11 * k)], GREY, 3.4)
        c.stroke([(58, 40 + 11 * k), (77, 36 + 11 * k)], GREY, 3.4)


def i_watch(c):
    c.stroke([(32, 8), (50, 26), (68, 8)], INK, 4.5)
    c.rect((8, 24, 92, 86), 14, CORAL)
    c.rect((18, 34, 70, 76), 8, SKY)
    c.poly([(36, 44), (58, 55), (36, 66)], WHITE)
    c.circ(81, 42, 4.5, CREAM)
    c.circ(81, 57, 4.5, CREAM)


def i_create(c):
    c.ell((8, 16, 90, 84), (232, 190, 130))
    c.circ(68, 64, 9, CREAM)
    for x, y, col in ((28, 38, CORAL), (48, 29, YELLOW), (69, 36, BLUE), (27, 60, GREEN), (46, 68, PURPLE)):
        c.circ(x, y, 8, col)


def i_tools(c):
    c.poly([(16, 76), (52, 40), (64, 52), (28, 88)], ORANGE)
    c.circ(66, 34, 24, GREY)
    c.poly([(66, 34), (78, 4), (100, 24), (76, 40)], (0, 0, 0, 0), None)
    c.poly([(62, 30), (76, 8), (92, 24), (72, 40)], CREAM, None)
    c.arc((42, 10, 90, 58), 330, 390, INK, 4.2)


def i_recent(c):
    c.circ(52, 52, 36, CREAM)
    c.circ(52, 52, 29, WHITE, None)
    c.stroke([(52, 30), (52, 52), (68, 62)], INK, 6)
    c.arc((8, 8, 96, 96), 150, 265, TEAL, 7)
    c.poly([(36, 4), (56, 9), (40, 24)], TEAL, None)


def i_manage(c):
    pts = []
    for i in range(16):
        a0 = math.radians(i * 22.5 - 6)
        a1 = math.radians(i * 22.5 + 6)
        r = 42 if i % 2 == 0 else 31
        pts += [(50 + r * math.cos(a0), 50 + r * math.sin(a0)), (50 + r * math.cos(a1), 50 + r * math.sin(a1))]
    c.poly(pts, GREY)
    c.circ(50, 50, 14, CREAM)


def i_quit(c):
    c.rect((22, 8, 78, 92), 6, BROWN)
    c.rect((32, 18, 68, 42), 6, (196, 140, 96))
    c.rect((32, 50, 68, 82), 6, (196, 140, 96))
    c.circ(63, 50, 5.5, YELLOW)
    c.stroke([(10, 92), (90, 92)], INK, 5)


def i_star(c):
    c.star(50, 54, 46, YELLOW)
    c.circ(41, 52, 3.6, INK, None)
    c.circ(59, 52, 3.6, INK, None)
    c.arc((40, 52, 60, 68), 20, 160, INK, 3.6)


def i_search(c):
    c.stroke([(60, 60), (86, 86)], INK, 17)
    c.stroke([(60, 60), (86, 86)], ORANGE, 9)
    c.circ(43, 43, 31, SKY)
    c.arc((24, 24, 62, 62), 190, 260, WHITE, 6)


def i_systems(c):
    c.rect((20, 6, 80, 94), 12, PURPLE)
    c.rect((28, 14, 72, 48), 5, SKY)
    c.rect((30, 65, 48, 71), 2, INK, None)
    c.rect((36, 59, 42, 77), 2, INK, None)
    c.circ(60, 72, 5.5, CORAL)
    c.circ(70, 62, 5.5, YELLOW)


def i_ports(c):
    c.stroke([(48, 12), (48, 62)], INK, 5)
    c.poly([(51, 14), (84, 52), (51, 52)], CORAL)
    c.poly([(45, 22), (18, 52), (45, 52)], CREAM)
    c.poly([(8, 62), (92, 62), (76, 86), (24, 86)], BROWN)
    c.arc((4, 80, 36, 98), 20, 160, BLUE, 5)
    c.arc((36, 80, 68, 98), 20, 160, BLUE, 5)
    c.arc((66, 80, 98, 98), 20, 160, BLUE, 5)


def i_together(c):
    for x, col in ((32, ORANGE), (68, TEAL)):
        c.rect((x - 22, 52, x + 22, 92), 18, col)
        c.circ(x, 32, 19, CREAM)
        c.circ(x - 6, 30, 2.8, INK, None)
        c.circ(x + 6, 30, 2.8, INK, None)
        c.arc((x - 8, 28, x + 8, 42), 30, 150, INK, 3)


def i_sleep(c):
    c.circ(48, 52, 40, YELLOW)
    c.circ(68, 36, 32, (0, 0, 0, 0), None)
    c.arc((36, 4, 100, 68), 100, 200, INK, 4.2)
    c.arc((20, 52, 36, 64), 20, 160, INK, 3.4)
    c.stroke([(68, 20), (82, 20), (68, 34), (82, 34)], PURPLE, 4)


def i_restart(c):
    c.arc((18, 18, 82, 82), -50, 240, INK, 17)
    c.arc((18, 18, 82, 82), -50, 240, GREEN, 9)
    c.poly([(68, 8), (92, 32), (60, 38)], GREEN)


def i_power(c):
    c.circ(50, 52, 40, CORAL)
    c.arc((31, 33, 69, 71), -55, 235, CREAM, 8)
    c.stroke([(50, 24), (50, 50)], CREAM, 8)


def i_basket(c):
    c.arc((24, 10, 76, 80), 180, 360, INK, 11)
    c.arc((24, 10, 76, 80), 180, 360, BROWN, 4)
    c.poly([(10, 44), (90, 44), (78, 90), (22, 90)], (222, 160, 90))
    c.rect((6, 38, 94, 52), 6, BROWN)
    for x in (32, 50, 68):
        c.stroke([(x, 56), (x, 82)], BROWN, 4)


def i_sliders(c):
    c.rect((10, 10, 90, 90), 16, BLUE)
    for x, y, col in ((30, 36, YELLOW), (50, 64, CORAL), (70, 46, GREEN)):
        c.stroke([(x, 22), (x, 78)], CREAM, 6)
        c.circ(x, y, 9, col)


def i_info(c):
    c.circ(50, 50, 42, BLUE)
    c.circ(50, 28, 7, CREAM, None)
    c.rect((43, 42, 57, 78), 6, CREAM, None)


def i_puzzle(c):
    c.rect((14, 30, 72, 88), 8, GREEN)
    c.circ(43, 28, 13, GREEN)
    c.circ(74, 59, 13, GREEN)
    c.rect((17, 33, 69, 85), 6, GREEN, None)
    c.circ(43, 29, 9, GREEN, None)
    c.circ(73, 59, 9, GREEN, None)


def i_cartridge(c):
    c.rect((18, 10, 82, 90), 9, GREY)
    c.rect((27, 30, 73, 68), 5, YELLOW)
    c.star(50, 50, 13, CORAL, None)
    for x in (32, 44, 56, 68):
        c.stroke([(x, 16), (x, 22)], INK, 4)
    c.stroke([(30, 80), (70, 80)], DARK, 5)


def i_note(c):
    c.circ(50, 50, 44, PINK)
    c.note(34, 70, 1.5)
    c.note(64, 62, 1.1, WHITE)


def i_film(c):
    c.rect((10, 26, 90, 84), 9, DARK)
    for x in (18, 34, 50, 66, 80):
        c.rect((x - 3, 30, x + 4, 37), 1, CREAM, None)
        c.rect((x - 3, 73, x + 4, 80), 1, CREAM, None)
    c.rect((18, 42, 82, 68), 4, SKY)
    c.poly([(42, 46), (62, 55), (42, 64)], CORAL)


def i_folder(c):
    c.poly([(8, 22), (38, 22), (46, 32), (90, 32), (90, 82), (8, 82)], ORANGE)
    c.rect((8, 40, 92, 84), 7, YELLOW)


def i_plus(c):
    c.circ(50, 50, 40, GREEN)
    c.stroke([(50, 30), (50, 70)], CREAM, 10)
    c.stroke([(30, 50), (70, 50)], CREAM, 10)


def i_palette_art(c):
    c.rect((14, 14, 86, 86), 6, CREAM)
    c.circ(66, 34, 9, YELLOW)
    c.poly([(18, 82), (40, 46), (58, 72), (68, 58), (82, 82)], GREEN)


def i_pencil(c):
    c.poly([(20, 66), (66, 20), (82, 36), (36, 82)], YELLOW)
    c.poly([(20, 66), (36, 82), (10, 92)], CREAM)
    c.poly([(16, 76), (26, 86), (10, 92)], INK)
    c.poly([(66, 20), (76, 10), (92, 26), (82, 36)], PINK)


def i_wifi(c):
    for r, col in ((38, BLUE), (26, TEAL), (14, GREEN)):
        c.arc((50 - r * 1.25, 74 - r * 1.25, 50 + r * 1.25, 74 + r * 1.25), 222, 318, col, 9)
    c.circ(50, 76, 8, ORANGE)


def i_battery(c):
    c.rect((10, 30, 82, 74), 9, CREAM)
    c.rect((82, 42, 92, 62), 3, DARK)
    for x in (20, 40, 60):
        c.rect((x - 2, 38, x + 14, 66), 4, GREEN, None)


def i_sun(c):
    for i in range(8):
        a = math.radians(i * 45)
        c.stroke([(50 + 32 * math.cos(a), 50 + 32 * math.sin(a)), (50 + 44 * math.cos(a), 50 + 44 * math.sin(a))], ORANGE, 8)
    c.circ(50, 50, 23, YELLOW)


def i_card(c):
    c.poly([(24, 8), (64, 8), (80, 24), (80, 92), (24, 92)], PURPLE)
    for x in (32, 43, 54, 65):
        c.rect((x, 16, x + 6, 34), 2, YELLOW, None)


def i_wrench_box(c):
    c.rect((34, 22, 66, 40), 6, INK, None)
    c.rect((10, 36, 90, 82), 10, CORAL)
    c.rect((10, 52, 90, 60), 0, CREAM, None)
    c.rect((42, 46, 58, 66), 4, YELLOW)


ICONS = [("play", i_play), ("listen", i_listen), ("read", i_read), ("watch", i_watch), ("create", i_create),
         ("tools", i_wrench_box), ("recent", i_recent), ("manage", i_manage), ("quit", i_quit), ("star", i_star),
         ("search", i_search), ("systems", i_systems), ("ports", i_ports), ("together", i_together),
         ("sleep", i_sleep), ("restart", i_restart), ("power", i_power), ("basket", i_basket),
         ("sliders", i_sliders), ("info", i_info), ("puzzle", i_puzzle), ("cartridge", i_cartridge),
         ("note", i_note), ("film", i_film), ("folder", i_folder), ("plus", i_plus), ("art", i_palette_art),
         ("pencil", i_pencil), ("wifi", i_wifi), ("battery", i_battery), ("sun", i_sun), ("card", i_card)]
ICON_BIG, ICON_SMALL = 156, 92


# ---- the cockatoo ----

def bird(look=0, eyes="open", crest=1, wing="down", hop=0, beak="shut", tilt=0, extra=None):
    """150 by 170. look: -1 left, 0 ahead, 1 right. crest 0 flat, 1 half, 2 fanned."""
    c = Pen(150, 170, 150, 170, 3.4)
    y = -hop
    dx = look * 9
    body, shade, crest_c = (255, 252, 244), (232, 226, 240), YELLOW
    if not hop:
        c.ell((34, 156, 120, 168), (58, 40, 78, 60), None)
    for fx in (60, 90):
        c.stroke([(fx, 138 + y), (fx, 156 + y)], ORANGE, 6)
        c.stroke([(fx - 9, 160 + y), (fx, 156 + y), (fx + 9, 160 + y)], ORANGE, 5)
    # tail
    c.poly([(46, 122 + y), (18, 152 + y), (36, 156 + y), (64, 136 + y)], shade)
    # wing behind, raised
    if wing == "up":
        for side in (-1, 1):
            bx = 75 + side * 36
            c.poly([(bx - side * 6, 96 + y), (bx + side * 26, 50 + y), (bx + side * 34, 72 + y),
                    (bx + side * 24, 78 + y), (bx + side * 30, 92 + y), (bx + side * 4, 118 + y)], shade)
    c.ell((36, 72 + y, 114, 146 + y), body)
    # crest: three or five yellow feathers
    top = (75 + dx + tilt, 26 + y)
    feathers = {0: [(-124, 30), (-142, 36), (-160, 32)], 1: [(-70, 34), (-92, 40), (-114, 36)],
                2: [(-30, 42), (-60, 50), (-90, 56), (-120, 50), (-150, 42)]}[crest]
    for angle, length in feathers:
        a = math.radians(angle)
        ex, ey = top[0] + length * math.cos(a), top[1] + 14 + length * math.sin(a)
        nx, ny = -math.sin(a) * 9, math.cos(a) * 9
        mx, my = (top[0] + ex) / 2, (top[1] + 14 + ey) / 2
        c.poly([(top[0], top[1] + 16), (mx + nx, my + ny), (ex, ey), (mx - nx, my - ny)], crest_c)
    hx, hy = 75 + dx + tilt, 58 + y
    c.ell((hx - 38, hy - 34, hx + 38, hy + 36), body)
    # cheeks
    for side in (-1, 1):
        c.circ(hx + side * 25 + dx * 0.4, hy + 9, 7.5, (255, 160, 140), None)
    # eyes
    for side in (-1, 1):
        ex, ey = hx + side * 16 + dx * 0.7, hy - 7
        if eyes == "happy":
            c.arc((ex - 8, ey - 5, ex + 8, ey + 10), 200, 340, INK, 4.6)
        elif eyes == "shut":
            c.arc((ex - 8, ey - 10, ex + 8, ey + 3), 20, 160, INK, 4.6)
        else:
            r = 9.5 if eyes == "wide" else 7.6
            c.circ(ex, ey, r, INK, None)
            c.circ(ex + 2.6 + look, ey - 2.8, r * 0.36, WHITE, None)
    # beak
    bx = hx + dx * 0.9
    if beak == "open":
        c.poly([(bx - 9, hy + 16), (bx + 9, hy + 16), (bx, hy + 29)], (120, 60, 80))
    c.poly([(bx - 13, hy + 3), (bx, hy - 1), (bx + 13, hy + 3), (bx + 8, hy + 14), (bx, hy + 20),
            (bx - 8, hy + 14)], (108, 112, 134))
    c.stroke([(bx - 6, hy + 5), (bx + 3, hy + 4)], (200, 204, 222), 3)
    # wings in front
    if wing == "down":
        c.ell((28, 84 + y, 58, 130 + y), shade)
        c.ell((92, 84 + y, 122, 130 + y), shade)
    elif wing == "wave":
        c.ell((28, 84 + y, 58, 130 + y), shade)
        c.poly([(100, 98 + y), (122, 54 + y), (132, 60 + y), (138, 56 + y), (142, 68 + y), (148, 70 + y),
                (138, 88 + y), (112, 118 + y)], shade)
    elif wing == "cover":  # peekaboo
        c.ell((48, 34 + y, 76, 96 + y), shade)
        c.ell((74, 34 + y, 102, 96 + y), shade)
    if extra == "hearts":
        c.heart(20, 44, 12)
        c.heart(132, 26, 9)
    elif extra == "notes":
        c.note(18, 52, 0.9, PURPLE)
        c.note(128, 34, 0.75, TEAL)
    elif extra == "ask":
        c.arc((116, 8, 140, 30), 180, 420, BLUE, 7)
        c.stroke([(134, 28), (128, 34), (128, 40)], BLUE, 7)
        c.circ(128, 52, 4.5, BLUE, None)
    elif extra == "spark":
        c.star(20, 36, 12, YELLOW, INK, 4, 0.38)
        c.star(134, 50, 10, YELLOW, INK, 4, 0.38)
        c.star(122, 14, 7, YELLOW, None, 4, 0.38)
    return c.done()


POSES = [
    ("idle", dict()),
    ("left", dict(look=-1, crest=1)),
    ("right", dict(look=1, crest=1)),
    ("up", dict(crest=2, eyes="wide", beak="open")),
    ("cheer", dict(crest=2, eyes="happy", wing="up", hop=10, beak="open")),
    ("wave", dict(crest=1, eyes="happy", wing="wave")),
    ("love", dict(crest=2, eyes="happy", extra="hearts")),
    ("spin", dict(look=-1, crest=2, eyes="happy", wing="up", hop=8, extra="spark")),
    ("spin2", dict(look=1, crest=2, eyes="happy", wing="up", hop=2, extra="spark")),
    ("puzzled", dict(tilt=8, crest=0, eyes="wide", extra="ask")),
    ("peek", dict(crest=0, wing="cover")),
    ("boo", dict(crest=2, eyes="wide", wing="wave", beak="open", extra="spark")),
    ("sing", dict(crest=1, eyes="shut", beak="open", extra="notes")),
]

# ---- letters ----

ACCENTS = "ÁÀÂÃÉÊÍÓÔÕÚÑÇÈÌÒÙÄÖÜËÎÏÛ"
# The menu has capitals, and writes a marked capital as a small letter a..x. An
# early reader meets small letters first, so both are shown small here.
LOWER = [chr(c) for c in range(32, 97)] + [chr(c) for c in range(97, 123)]
# name, x-height or cap height reference in pixels
SIZES = [("XL", 68), ("L", 46), ("M", 32), ("S", 24), ("XS", 19)]
CODES = list(range(32, 127)) + list(range(128, 128 + len(ACCENTS)))


def char_of(code):
    """Codes 128.. are the small accented letters."""
    return ACCENTS[code - 128].lower() if code >= 128 else chr(code)


def rle(levels):
    """(run - 1) in the high four bits, the level in the low four."""
    out = bytearray()
    i = 0
    while i < len(levels):
        run = 1
        while i + run < len(levels) and run < 16 and levels[i + run] == levels[i]:
            run += 1
        out.append((run - 1) << 4 | levels[i])
        i += run
    return out


def font_for(cap):
    size = cap
    while True:
        font = ImageFont.truetype(FACE, size)
        box = font.getbbox("H", anchor="ls")
        if -box[1] >= cap:
            return font
        size += 1


def pictures():
    for name, draw in ICONS:
        for tag, size in (("big", ICON_BIG), ("small", ICON_SMALL)):
            pen = Pen(size, size)
            draw(pen)
            yield f"{tag}:{name}", pen.done()
    for name, args in POSES:
        yield f"bird:{name}", bird(**args)


def encode(image):
    """A palette of up to 64 colours with alpha, then runs of (index, length)."""
    small = image.quantize(64, method=Image.Quantize.FASTOCTREE)
    palette = small.getpalette("RGBA")
    colours = []
    for i in range(len(palette) // 4):
        r, g, b, a = palette[i * 4:i * 4 + 4]
        colours.append((a << 24 | r << 16 | g << 8 | b) if a > 8 else 0)
    pixels = small.tobytes()
    data = bytearray()
    i = 0
    while i < len(pixels):
        run = 1
        while i + run < len(pixels) and run < 255 and pixels[i + run] == pixels[i]:
            run += 1
        data += bytes((pixels[i], run))
        i += run
    return colours, data


def array(kind, name, values, per, fmt):
    lines = [f"static const {kind} {name}[{len(values)}] = {{"]
    for i in range(0, len(values), per):
        lines.append("    " + "".join(fmt % v + "," for v in values[i:i + per]))
    lines.append("};")
    return "\n".join(lines)


def build():
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later",
           " * Made by tools/cockatoo/generate-assets.py. Do not edit. The letters are from",
           " * Andika, Copyright SIL International, SIL Open Font License. */", ""]
    data, palette, sprites = bytearray(), [], []
    for _, image in pictures():
        colours, runs = encode(image)
        sprites.append((image.width, image.height, len(palette), len(data)))
        palette += colours
        data += runs
    for i, (name, _) in enumerate(ICONS):
        out.append(f"#define CKT_I_{name.upper()} {i}U")
    for i, (name, _) in enumerate(POSES):
        out.append(f"#define CKT_P_{name.upper()} {i}U")
    out.append(f"#define CKT_ICONS {len(ICONS)}U")
    out.append(f"#define CKT_ICON_BIG {ICON_BIG}")
    out.append(f"#define CKT_ICON_SMALL {ICON_SMALL}")
    out.append("struct ckt_sprite { unsigned short w, h, palette; unsigned data; };")
    out.append(f"static const struct ckt_sprite ckt_sprites[{len(sprites)}] = {{")
    out += [f"    {{{w}, {h}, {p}, {at}U}}," for w, h, p, at in sprites]
    out.append("};")
    out.append(array("unsigned", "ckt_palette", palette, 8, "0x%08xU"))
    out.append(array("unsigned char", "ckt_runs", list(data), 24, "%d"))
    ink, glyphs, caps = bytearray(), [], []
    for name, cap in SIZES:
        font = font_for(cap)
        caps.append((cap, -font.getbbox("x", anchor="ls")[1]))
        row = []
        for code in CODES:
            ch = char_of(code)
            box = font.getbbox(ch, anchor="ls")
            advance = round(font.getlength(ch))
            w, h = box[2] - box[0], box[3] - box[1]
            if w <= 0 or h <= 0:
                row.append((advance, 0, 0, 0, 0, 0))
                continue
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).text((-box[0], -box[1]), ch, 255, font=font, anchor="ls")
            levels = [(v * 3 + 127) // 255 * 5 for v in mask.tobytes()]
            row.append((advance, box[0], box[1], w, h, len(ink)))
            ink += rle(levels)
        glyphs.append(row)
    for i, (name, _) in enumerate(SIZES):
        out.append(f"#define CKT_{name} {i}U")
    out.append(f"#define CKT_SIZES {len(SIZES)}U")
    out.append(f"static const unsigned char ckt_cap[{len(SIZES)}] = {{{', '.join(str(c) for c, _ in caps)}}};")
    out.append("struct ckt_glyph { unsigned char advance; signed char left, top; unsigned char width, height; unsigned at; };")
    out.append(f"static const struct ckt_glyph ckt_glyphs[{len(SIZES)}][{len(CODES)}] = {{")
    for row in glyphs:
        out.append("    {" + "".join("{%d,%d,%d,%d,%d,%d}," % g for g in row) + "},")
    out.append("};")
    out.append(array("unsigned char", "ckt_ink", list(ink), 24, "%d"))
    return "\n".join(out) + "\n"


def sheet(path):
    images = list(pictures())
    big = [i for n, i in images if not n.startswith("small:")]
    cell = 180
    page = Image.new("RGB", (cell * 8, cell * ((len(big) + 7) // 8)), (170, 220, 245))
    for n, image in enumerate(big):
        page.paste(image, (n % 8 * cell + 12, n // 8 * cell + 6), image)
    page.save(path)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--check", action="store_true")
    args.add_argument("--sheet")
    opts = args.parse_args()
    if opts.sheet:
        sheet(opts.sheet)
        return
    text = build()
    if opts.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run {__file__}")
        return
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(text)


if __name__ == "__main__":
    main()
