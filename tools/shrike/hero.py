# SPDX-License-Identifier: GPL-2.0-or-later
"""The shrike, birdOS's own bird warrior, as flat cel shapes: a masked bird in a
long scarf with a thorn for a blade (real shrikes keep a larder on thorns).
Each pose is drawn here at four times its size and brought down. Run alone to
see the poses: hero.py OUT.png"""
import math
import sys

from PIL import Image, ImageDraw

W, H, K, LEFT = 408, 440, 4, 46
INK, SLATE, PAPER, LIME = (22, 11, 43), (104, 84, 156), (255, 250, 234), (198, 255, 31)
COLOURS = [INK, SLATE, PAPER, LIME]


def path(spec):
    """Points; a 2-tuple is a corner, a 4-tuple (cx, cy, x, y) a curve to x, y."""
    out = [spec[0][-2:]]
    for p in spec[1:]:
        if len(p) == 2:
            out.append(p)
        else:
            (x0, y0), (cx, cy, x1, y1) = out[-1], p
            for i in range(1, 17):
                t = i / 16
                out.append(((1 - t) ** 2 * x0 + 2 * t * (1 - t) * cx + t * t * x1,
                            (1 - t) ** 2 * y0 + 2 * t * (1 - t) * cy + t * t * y1))
    return out


class Canvas:
    def __init__(self):
        self.image = Image.new("RGBA", (W * K, H * K), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    def shape(self, spec, fill, line=3.0, edge=INK):
        points = [((x + LEFT) * K, y * K) for x, y in path(spec)]
        self.draw.polygon(points, fill=fill + (255,))
        if line:
            self.draw.line(points + points[:2], fill=edge + (255,), width=round(line * K), joint="curve")

    def stroke(self, spec, width, colour):
        points = [((x + LEFT) * K, y * K) for x, y in path(spec)]
        self.draw.line(points, fill=colour + (255,), width=round(width * K), joint="curve")

    def done(self):
        return self.image.resize((W, H), Image.LANCZOS)


def turn(points, origin, degrees, scale=1.0):
    """A shape drawn about (0, 0), placed at origin."""
    a = math.radians(degrees)
    c, s = math.cos(a) * scale, math.sin(a) * scale

    def one(x, y):
        return origin[0] + x * c - y * s, origin[1] + x * s + y * c
    return [one(*p) if len(p) == 2 else one(p[0], p[1]) + one(p[2], p[3]) for p in points]


def head(c, at, tilt, scale=1.0):
    """Looks to the left, towards the list."""
    def put(spec, fill, line=3.0, edge=INK):
        c.shape(turn(spec, at, tilt, scale), fill, line, edge)
    # crest feathers swept back
    put([(8, -38), (40, -66, 92, -62), (62, -46), (96, -30, 104, -12), (60, -22), (78, 0, 76, 14), (30, -6)], INK)
    put([(28, -42), (52, -56, 78, -57), (50, -40)], SLATE, 0)
    # skull
    put([(-34, -4), (-36, -44, 6, -46), (48, -46, 46, -2), (44, 36, 6, 42), (-26, 40, -34, -4)], SLATE)
    # white cheek and throat
    put([(-32, 8), (0, 14, 40, 6), (34, 36, 6, 42), (-22, 40, -32, 8)], PAPER, 0)
    # the shrike's black mask, running back to a point
    put([(-38, -12), (-10, -24, 18, -16), (44, -12, 72, 2), (40, 8, 14, 10), (-12, 14, -38, 6)], INK)
    # eye
    put([(-24, -8), (-8, -16, 6, -8), (-4, 4, -18, 2)], LIME, 0)
    put([(-14, -10), (-9, -9), (-11, 1), (-16, 0)], INK, 0)
    put([(-21, -9), (-15, -10), (-19, -4)], PAPER, 0)
    # brow
    c.stroke(turn([(-30, -20), (-10, -20), (16, -11)], at, tilt, scale), 5 * scale, INK)
    # hooked beak
    put([(-30, -14), (-60, -14, -76, 6), (-78, 16), (-70, 12), (-66, 22), (-62, 12), (-44, 10, -30, 8)], INK, 3.0)
    put([(-40, -8), (-56, -7, -66, 2), (-52, -1, -40, 0)], SLATE, 0)


def thorn(c, grip, degrees, ahead=190, behind=110):
    """A long thorn held at grip, pointing along degrees."""
    c.shape(turn([(-behind, -5), (ahead * .35, -15), (ahead * .7, -8, ahead, 0), (ahead * .6, 11, ahead * .3, 15),
                  (-behind, 5)], grip, degrees), PAPER, 3.5)
    c.stroke(turn([(-behind * .9, 0), (ahead * .9, 0)], grip, degrees), 2.5, SLATE)
    for x, up in ((ahead * .16, -1), (ahead * .34, 1)):  # the side spurs
        c.shape(turn([(x - 16, 9 * up), (x + 14, 40 * up), (x + 20, 8 * up)], grip, degrees), PAPER, 3.0)
    for x in (-26, -12, 2, 16):  # the wrapped grip
        c.stroke(turn([(x - 6, -8), (x + 6, 8)], grip, degrees), 6, LIME)
        c.stroke(turn([(x - 1, -8), (x + 11, 8)], grip, degrees), 3, INK)


def wing(c, shoulder, degrees, spread=1.0, fill=INK):
    """An arm that is a wing: along degrees, feathers trailing below."""
    s = spread
    c.shape(turn([(-6, -16), (60, -30 * s, 128, -12), (168, -4 * s), (132, 6), (160, 24 * s), (118, 20),
                  (136, 46 * s), (92, 30), (102, 62 * s), (62, 36), (62, 66 * s), (34, 34), (-4, 22)],
                 shoulder, degrees), fill)
    c.shape(turn([(4, -12), (60, -22 * s, 122, -9), (80, -2, 14, 4)], shoulder, degrees), SLATE, 0)
    c.stroke(turn([(40, 10), (110, 16 * s)], shoulder, degrees), 4, PAPER)


def fist(c, at, degrees):
    c.shape(turn([(-14, -12), (6, -18, 16, -6), (18, 8, 4, 14), (-12, 16, -16, 2)], at, degrees), INK)
    c.stroke(turn([(-6, -8), (8, -10)], at, degrees), 3, SLATE)
    c.stroke(turn([(-6, 0), (10, -1)], at, degrees), 3, SLATE)


def leg(c, hip, knee, foot, toes):
    """A thigh in cloth, a thin shank and three talons."""
    (hx, hy), (kx, ky), (fx, fy) = hip, knee, foot
    dx, dy = kx - hx, ky - hy
    n = math.hypot(dx, dy) or 1
    px, py = -dy / n, dx / n
    c.stroke([knee, foot], 15, INK)
    c.stroke([knee, foot], 8, LIME)
    c.shape([(hx + px * 30, hy + py * 30), (kx + px * 15, ky + py * 15), (kx + dx / n * 10, ky + dy / n * 10),
             (kx - px * 15, ky - py * 15), (hx - px * 30, hy - py * 30)], INK)
    c.stroke([(hx + px * 14, hy + py * 14), (kx + px * 5, ky + py * 5)], 6, SLATE)
    for a in (toes - 34, toes, toes + 34, toes + 180):
        r = 40 if a != toes + 180 else 24
        ex, ey = fx + r * math.cos(math.radians(a)), fy + r * math.sin(math.radians(a)) * .5
        c.stroke([(fx, fy), (ex, ey)], 12, INK)
        c.stroke([(fx, fy), (ex, ey)], 6, LIME)
        c.shape([(ex - 4, ey - 4), (ex + (ex - fx) * .3, ey + 8), (ex - 4, ey + 4)], INK, 0)


def torso(c, neck, hip, lean=0.0):
    """White breast under an open coat whose tails fly."""
    (nx, ny), (hx, hy) = neck, hip
    c.shape([(nx - 36, ny), (nx, ny - 14, nx + 40, ny + 2), (nx + 62, ny + 30, hx + 38, hy),
             (hx + 60 + lean, hy + 56, hx + 104 + lean, hy + 92), (hx + 40 + lean * .5, hy + 62),
             (hx + 36 + lean * .4, hy + 100), (hx + 4, hy + 40), (hx - 30, hy + 4),
             (nx - 56, ny + 46, nx - 36, ny)], INK)
    c.shape([(nx - 30, ny + 4), (nx - 4, ny + 4, nx + 8, ny + 14), (nx + 6, ny + 50, hx + 4, hy - 4),
             (hx - 24, hy - 4), (nx - 46, ny + 44, nx - 30, ny + 4)], PAPER, 0)
    for i, y in enumerate((30, 46, 62)):  # breast bars
        x = nx - 30 + i * 3 + (hx - nx) * y / max(1, hy - ny)
        c.stroke([(x, ny + y), (x + 10, ny + y + 8), (x + 20, ny + y)], 3, SLATE)
    c.shape([(hx - 34, hy - 10), (hx + 40, hy - 14), (hx + 42, hy + 6), (hx - 32, hy + 10)], LIME, 3)
    c.stroke([(nx + 28, ny + 10), (hx + 30, hy - 18)], 5, SLATE)


def scarf(c, neck, sweep):
    """Two ribbons streaming from the collar; sweep lifts them."""
    nx, ny = neck
    c.shape([(nx + 6, ny - 4), (nx + 80, ny - 36 - sweep, nx + 164, ny - 12 - sweep * 1.4),
             (nx + 136, ny - 4 - sweep), (nx + 158, ny + 18 - sweep), (nx + 88, ny - 2 - sweep * .5, nx + 10, ny + 24)],
            LIME, 3.5)
    c.shape([(nx + 8, ny + 14), (nx + 70, ny + 18, nx + 120, ny + 52 - sweep), (nx + 96, ny + 48 - sweep * .6),
             (nx + 98, ny + 72 - sweep * .5), (nx + 56, ny + 34, nx + 4, ny + 28)], LIME, 3.5)
    c.shape([(nx - 40, ny - 8), (nx, ny + 8, nx + 40, ny - 10), (nx + 40, ny + 16), (nx, ny + 36, nx - 40, ny + 12)],
            LIME, 3.5)
    c.stroke([(nx - 34, ny + 4), (nx - 2, ny + 20), (nx + 34, ny + 4)], 3, INK)


def ready():
    """Stands tall, the thorn across the shoulder."""
    c = Canvas()
    scarf(c, (170, 138), 26)
    wing(c, (196, 154), 58, .9)
    thorn(c, (112, 208), -28, 170, 90)
    leg(c, (162, 260), (130, 322), (112, 392), 165)
    leg(c, (198, 260), (230, 320), (232, 398), 15)
    torso(c, (170, 146), (178, 248), 10)
    head(c, (166, 98), 4, 1.12)
    scarf_knot = [(130, 130), (170, 146, 210, 128), (208, 152), (170, 170, 134, 150)]
    c.shape(scarf_knot, LIME, 3.5)
    wing(c, (148, 160), 118, .55)
    fist(c, (112, 208), -28)
    return c.done()


def lunge():
    """Low and long, the thorn driven forward."""
    c = Canvas()
    scarf(c, (186, 172), -8)
    wing(c, (214, 190), 6, 1.0)
    leg(c, (210, 290), (270, 326), (306, 396), 10)
    leg(c, (170, 292), (102, 304), (108, 396), 170)
    torso(c, (184, 180), (196, 278), 50)
    head(c, (162, 138), -10, 1.1)
    c.shape([(146, 168), (186, 188, 224, 164), (222, 188), (186, 208, 148, 188)], LIME, 3.5)
    thorn(c, (112, 238), 186, 108, 150)
    wing(c, (168, 196), 148, .5)
    fist(c, (112, 238), 6)
    return c.done()


def leap():
    """In the air, both wings spread, the thorn overhead."""
    c = Canvas()
    scarf(c, (170, 156), -44)
    wing(c, (200, 172), -24, 1.25)
    wing(c, (140, 172), 204, 1.25)
    leg(c, (154, 270), (108, 298), (132, 356), 120)
    leg(c, (192, 270), (232, 318), (262, 370), 50)
    torso(c, (170, 162), (174, 262), 26)
    head(c, (162, 120), 12, 1.1)
    c.shape([(132, 150), (172, 170, 210, 148), (208, 172), (172, 192, 134, 172)], LIME, 3.5)
    thorn(c, (176, 46), -8, 140, 140)
    c.stroke([(232, 160), (224, 88), (186, 52)], 26, INK)
    fist(c, (176, 46), -8)
    return c.done()


def call():
    """Turns and points the thorn at you: your move."""
    c = Canvas()
    scarf(c, (196, 150), 6)
    wing(c, (222, 170), 34, 1.05)
    leg(c, (188, 270), (170, 336), (150, 400), 160)
    leg(c, (224, 270), (262, 326), (272, 398), 20)
    torso(c, (196, 160), (204, 260), 22)
    head(c, (188, 112), -6, 1.18)
    c.shape([(158, 142), (198, 162, 236, 140), (234, 164), (198, 184, 160, 164)], LIME, 3.5)
    c.stroke([(176, 182), (150, 232), (112, 226)], 28, INK)
    c.stroke([(176, 182), (150, 232), (112, 226)], 8, SLATE)
    thorn(c, (110, 226), 172, 146, 46)
    c.shape([(98, 196), (130, 204, 136, 232), (128, 260, 96, 256), (74, 236, 98, 196)], INK)
    for y in (214, 228, 242):
        c.stroke([(92, y), (124, y + 3)], 3.5, SLATE)
    return c.done()


POSES = {"ready": ready, "lunge": lunge, "leap": leap, "call": call}

if __name__ == "__main__":
    sheet = Image.new("RGB", (W * len(POSES), H), LIME)
    for i, make in enumerate(POSES.values()):
        image = make()
        sheet.paste(image, (W * i, 0), image)
    sheet.save(sys.argv[1])
