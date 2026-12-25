# SPDX-License-Identifier: GPL-2.0-or-later
"""Finch's drawings, our own, made from plain shapes: eleven drinks and treats, a
takeaway cup and the little bird. Each is drawn on a 100 by 100 sheet with four
times as many points as asked for, then made small, so that edges are smooth."""
import math

from PIL import Image, ImageDraw

OVER = 4
INK = (112, 76, 72)
CREAM = (255, 247, 232)
MILK = (255, 252, 244)
PINK = (245, 170, 180)
ROSE = (228, 124, 142)
BERRY = (226, 88, 104)
PEACH = (250, 192, 150)
BUTTER = (252, 220, 138)
MINT = (174, 216, 190)
SAGE = (140, 180, 140)
SKY = (172, 204, 234)
LILAC = (196, 178, 230)
COCOA = (170, 112, 88)
COFFEE = (134, 88, 70)
TAN = (224, 180, 128)
CRUST = (214, 146, 86)
WHITE = (255, 255, 255)


class Pen:
    def __init__(self, size):
        self.k = size * OVER / 100.0
        self.size = size
        self.image = Image.new("RGBA", (size * OVER, size * OVER), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.image)
        self.line_width = 2.4

    def _p(self, points):
        return [(x * self.k, y * self.k) for x, y in points]

    def line(self, points, color=INK, width=None, closed=False):
        width = self.line_width if width is None else width
        points = list(points) + ([points[0]] if closed else [])
        pts = self._p(points)
        w = max(1, round(width * self.k))
        self.d.line(pts, fill=color, width=w, joint="curve")
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - w / 2, y - w / 2, x + w / 2, y + w / 2), fill=color)

    def poly(self, points, fill, outline=INK, width=None):
        self.d.polygon(self._p(points), fill=fill)
        if outline:
            self.line(points, outline, width, closed=True)

    def oval(self, x0, y0, x1, y1, fill, outline=INK, width=None):
        cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
        self.poly([(cx + rx * math.cos(a / 40 * math.pi), cy + ry * math.sin(a / 40 * math.pi))
                   for a in range(80)], fill, outline, width)

    def box(self, x0, y0, x1, y1, r, fill, outline=INK, width=None):
        points = []
        for cx, cy, start in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90),
                              (x0 + r, y0 + r, 180)):
            for i in range(9):
                a = math.radians(start + i * 90 / 8)
                points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.poly(points, fill, outline, width)

    def arc(self, cx, cy, rx, ry, a0, a1, color=INK, width=None):
        self.line([(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / 24)),
                    cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / 24))) for i in range(25)],
                  color, width)

    def done(self):
        return self.image.resize((self.size, self.size), Image.LANCZOS)


def bezier(*p, n=20):
    out = []
    for i in range(n + 1):
        t = i / n
        q = list(p)
        while len(q) > 1:
            q = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(q, q[1:])]
        out.append(q[0])
    return out


def face(p, cx, cy, gap=9, sleepy=False):
    """Two dots, a small smile and rosy cheeks."""
    for x in (cx - gap, cx + gap):
        if sleepy:
            p.arc(x, cy - 1.5, 3, 2.6, 20, 160, width=1.8)
        else:
            p.oval(x - 2, cy - 2.6, x + 2, cy + 2.2, INK, None)
            p.oval(x - .4, cy - 1.9, x + 1.1, cy - .4, WHITE, None)
    p.arc(cx, cy + .6, 3.2, 3, 25, 155, width=1.7)
    for x in (cx - gap - 5.5, cx + gap + 5.5):
        p.oval(x - 3.2, cy + .8, x + 3.2, cy + 4.8, (244, 150, 150, 255), None)


def shadow(p, cx=50, y=92, w=36):
    p.oval(cx - w, y - 4, cx + w, y + 4, (112, 76, 72, 46), None)


def heart(p, cx, cy, s, fill, outline=None, width=None):
    pts = []
    for i in range(48):
        t = i / 48 * 2 * math.pi
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * s / 16, cy + y * s / 16))
    p.poly(pts, fill, outline, width)


def strawberry(p, cx, cy, s):
    body = bezier((cx - s, cy - s * .4), (cx - s * 1.1, cy + s * .5), (cx - s * .2, cy + s * 1.3), (cx, cy + s * 1.3)) + \
        bezier((cx, cy + s * 1.3), (cx + s * .2, cy + s * 1.3), (cx + s * 1.1, cy + s * .5), (cx + s, cy - s * .4)) + \
        bezier((cx + s, cy - s * .4), (cx + s * .7, cy - s), (cx - s * .7, cy - s), (cx - s, cy - s * .4))
    p.poly(body, BERRY)
    for dx, dy in ((-.45, 0), (.4, .05), (0, .55)):
        p.oval(cx + dx * s - 1, cy + dy * s - 1.3, cx + dx * s + 1, cy + dy * s + 1.3, BUTTER, None)
    p.poly([(cx - s * .7, cy - s * .75), (cx - s * .2, cy - s * .55), (cx, cy - s * 1.15),
            (cx + s * .2, cy - s * .55), (cx + s * .7, cy - s * .75), (cx + s * .35, cy - s * .35),
            (cx - s * .35, cy - s * .35)], SAGE, width=1.7)


def cake(p):
    """Play: a slice of strawberry shortcake."""
    shadow(p, 50, 88, 40)
    p.oval(8, 74, 92, 92, MILK)
    p.poly([(16, 46), (62, 58), (62, 84), (16, 72)], BUTTER)          # front
    p.poly([(62, 58), (86, 42), (86, 66), (62, 84)], (240, 200, 120))  # side
    p.poly([(16, 55), (62, 67), (62, 74), (16, 62)], MILK, None)
    p.poly([(62, 67), (86, 51), (86, 58), (62, 74)], CREAM, None)
    for x, y in ((26, 61), (42, 65), (55, 68)):
        p.oval(x - 3.5, y - 2, x + 3.5, y + 4, BERRY, None)
    p.poly([(16, 46), (48, 30), (86, 42), (62, 58)], MILK)             # top
    p.poly(bezier((16, 46), (20, 58), (26, 46), (30, 50)) + bezier((30, 50), (34, 62), (40, 52), (44, 53)) +
           bezier((44, 53), (50, 66), (56, 54), (62, 58)) + [(62, 58), (48, 50)], MILK, None)
    p.line(bezier((16, 46), (20, 58), (26, 46), (30, 50)) + bezier((30, 50), (34, 62), (40, 52), (44, 53)) +
           bezier((44, 53), (50, 66), (56, 54), (62, 58)), width=2)
    strawberry(p, 50, 33, 12)
    p.line([(16, 46), (16, 72), (62, 84), (86, 66), (86, 42)])


def boba(p):
    """Listen: milk tea with pearls, to sip through a long song."""
    shadow(p, 50, 92, 28)
    p.line([(60, 6), (52, 40)], INK, 11)
    p.line([(60, 6), (52, 40)], LILAC, 7)
    p.poly([(26, 32), (74, 32), (68, 90), (32, 90)], (238, 196, 168))
    p.poly([(28, 48), (72, 48), (68, 88), (32, 88)], (222, 164, 140), None)
    for x, y in ((37, 82), (47, 84), (57, 82), (63, 76), (42, 74), (52, 75), (34, 73)):
        p.oval(x - 4.2, y - 4.2, x + 4.2, y + 4.2, (92, 60, 60), None)
        p.oval(x - 2.2, y - 2.6, x - .4, y - 1, (170, 130, 130), None)
    p.line([(26, 32), (32, 90), (68, 90), (74, 32)])
    p.box(22, 26, 78, 35, 4.5, PINK)
    p.arc(50, 27, 22, 14, 180, 360, width=2.2)
    face(p, 50, 56, 9)
    p.line([(33, 40), (35, 62)], (255, 255, 255, 150), 3)


def cup_on_saucer(p, body, drink, sleepy=False):
    shadow(p, 50, 88, 42)
    p.oval(6, 72, 94, 92, body)
    p.oval(22, 74, 78, 86, (0, 0, 0, 22), None)
    p.arc(77, 56, 12, 12, -100, 100, INK, 9)
    p.arc(77, 56, 12, 12, -100, 100, body, 4.4)
    bowl = [(20, 42)] + bezier((20, 42), (20, 92), (80, 92), (80, 42))
    p.poly(bowl, body)
    p.oval(20, 34, 80, 50, MILK)
    p.oval(25, 37, 75, 48, drink, INK, 1.4)
    face(p, 50, 62, 9, sleepy)


def teacup(p):
    """Read: a cup of tea that stays warm over a chapter."""
    cup_on_saucer(p, SKY, (214, 140, 84))
    p.line(bezier((33, 41), (24, 45), (16, 52), (15, 60)), INK, 1.4)
    p.poly([(9, 58), (21, 58), (21, 72), (9, 72)], BUTTER, width=1.7)
    heart(p, 15, 65, 3.6, ROSE)


def latte(p):
    """Recent: the usual, with a heart in the foam."""
    shadow(p, 46, 91, 34)
    p.arc(74, 56, 15, 17, -100, 100, INK, 11)
    p.arc(74, 56, 15, 17, -100, 100, PEACH, 6)
    p.poly([(18, 30), (74, 30), (74, 68)] + bezier((74, 68), (72, 92), (20, 92), (18, 68)) + [(18, 68)], PEACH)
    p.oval(18, 20, 74, 40, MILK)
    p.oval(23, 23, 69, 37, (192, 132, 92), INK, 1.4)
    heart(p, 46, 30, 8, CREAM)
    face(p, 46, 58, 10)


def parfait(p):
    """Watch: a tall parfait for a film."""
    shadow(p, 50, 93, 24)
    p.oval(32, 85, 68, 94, SKY)
    p.line([(50, 76), (50, 88)], INK, 9)
    p.line([(50, 76), (50, 88)], SKY, 4.6)
    glass = [(24, 36), (76, 36)] + bezier((76, 36), (72, 70), (62, 78), (50, 78)) + \
        bezier((50, 78), (38, 78), (28, 70), (24, 36))
    p.poly(glass, (226, 242, 248))
    p.poly([(27, 40), (73, 40), (71, 52), (29, 52)], PINK, None)
    p.poly([(29, 52), (71, 52), (68, 63), (32, 63)], CREAM, None)
    p.poly([(32, 63), (68, 63)] + bezier((68, 63), (62, 76), (38, 76), (32, 63)), LILAC, None)
    p.line(glass, closed=True)
    p.oval(22, 22, 52, 42, MINT)
    p.oval(48, 22, 78, 42, PINK)
    p.oval(34, 14, 66, 38, CREAM)
    p.poly([(62, 18), (82, 6), (86, 14), (68, 26)], TAN, width=1.8)
    strawberry(p, 45, 15, 8)
    p.line([(31, 44), (34, 60)], (255, 255, 255, 190), 3)


def cupcake(p):
    """Create: a cupcake you have iced yourself."""
    shadow(p, 50, 91, 28)
    p.poly([(26, 58), (74, 58), (67, 90), (33, 90)], LILAC)
    for x in (36, 45, 55, 64):
        p.line([(x, 62), (50 + (x - 50) * .8, 87)], (150, 128, 196), 1.8)
    p.poly(bezier((22, 58), (8, 46), (24, 36), (32, 40)) + bezier((32, 40), (24, 24), (46, 20), (48, 26)) +
           bezier((48, 26), (46, 10), (66, 10), (62, 18)) + bezier((62, 18), (66, 24), (78, 24), (68, 40)) +
           bezier((68, 40), (84, 36), (92, 52), (78, 58)) + bezier((78, 58), (66, 66), (34, 66), (22, 58)), PINK)
    p.line(bezier((32, 40), (44, 46), (60, 45), (68, 40)), ROSE, 2.2)
    p.line(bezier((48, 26), (54, 30), (60, 26), (62, 18)), ROSE, 2.2)
    for x, y, a, c in ((31, 52, 30, BUTTER), (44, 36, -40, MINT), (60, 34, 50, MILK), (71, 50, -20, SKY),
                       (53, 55, 10, BUTTER), (41, 56, -60, MILK), (55, 22, 70, BUTTER)):
        dx, dy = 2.6 * math.cos(math.radians(a)), 2.6 * math.sin(math.radians(a))
        p.line([(x - dx, y - dy), (x + dx, y + dy)], c, 2.6)
    face(p, 50, 71, 8)


def croissant(p):
    """Tools: a croissant, folded with care."""
    shadow(p, 50, 86, 42)
    p.oval(7, 70, 93, 90, MILK)
    for points in (((10, 74), (14, 56), (30, 50), (32, 70), (22, 80)),
                   ((90, 74), (86, 56), (70, 50), (68, 70), (78, 80)),
                   ((22, 76), (26, 44), (46, 34), (42, 78), (30, 82)),
                   ((78, 76), (74, 44), (54, 34), (58, 78), (70, 82))):
        a, b, c, d, e = points
        p.poly(bezier(a, b, c) + bezier(c, d, e) + bezier(e, (a[0], e[1]), a), CRUST)
    p.poly(bezier((34, 76), (24, 26), (76, 26), (66, 76)) + bezier((66, 76), (60, 84), (40, 84), (34, 76)),
           (240, 180, 108))
    p.arc(50, 56, 16, 14, 200, 340, (255, 218, 160), 3.4)
    face(p, 50, 63, 8)


def teapot(p):
    """Manage: the pot that looks after the rest."""
    shadow(p, 52, 91, 32)
    p.poly(bezier((28, 60), (12, 62), (14, 40), (4, 36)) + bezier((4, 36), (14, 30), (22, 36), (30, 46)), MINT)
    p.arc(78, 62, 16, 17, -90, 90, INK, 11)
    p.arc(78, 62, 16, 17, -90, 90, MINT, 6)
    p.oval(22, 36, 80, 90, MINT)
    p.oval(32, 30, 70, 44, MINT)
    p.oval(44, 20, 58, 33, ROSE)
    for x, y in ((34, 76), (50, 82), (68, 74)):
        for i in range(5):
            a = i * 72 * math.pi / 180
            p.oval(x + 3 * math.cos(a) - 2.2, y + 3 * math.sin(a) - 2.2, x + 3 * math.cos(a) + 2.2,
                   y + 3 * math.sin(a) + 2.2, MILK, None)
        p.oval(x - 1.7, y - 1.7, x + 1.7, y + 1.7, BUTTER, None)
    face(p, 51, 60, 10)


def bedtime(p):
    """Quit: warm milk and a moon biscuit."""
    cup_on_saucer(p, LILAC, MILK, sleepy=True)
    moon = [(78 + 16 * math.cos(math.radians(a)), 72 + 16 * math.sin(math.radians(a))) for a in range(30, 301, 10)]
    moon += bezier(moon[-1], (68, 64), (74, 84), moon[0])
    p.poly(moon, BUTTER, width=2)
    for x, y in ((68, 72), (73, 82)):
        p.oval(x - 1.6, y - 1.6, x + 1.6, y + 1.6, CRUST, None)


def macaron(p):
    """Favorites: two macarons with love."""
    shadow(p, 50, 91, 34)
    for y, shell in ((66, MINT), (36, PINK)):
        p.box(20, y + 4, 80, y + 24, 9, shell)
        p.box(24, y - 1, 76, y + 8, 4, CREAM, width=1.6)
        p.poly(bezier((18, y), (20, y - 24), (80, y - 24), (82, y)) + bezier((82, y), (60, y + 4), (40, y + 4), (18, y)), shell)
    face(p, 50, 26, 9)
    heart(p, 50, 79, 7, ROSE)


def jar(p):
    """Collections: the biscuit jar."""
    shadow(p, 50, 92, 32)
    p.box(20, 26, 80, 92, 14, (224, 240, 246))
    for x, y in ((35, 78), (55, 81), (67, 70), (44, 66), (30, 62), (63, 54)):
        p.oval(x - 11, y - 9, x + 11, y + 9, TAN, width=1.7)
        for dx, dy in ((-4, -2), (3, 2), (2, -4)):
            p.oval(x + dx - 1.5, y + dy - 1.5, x + dx + 1.5, y + dy + 1.5, COFFEE, None)
    p.box(20, 26, 80, 92, 14, None)
    p.box(24, 16, 76, 30, 6, ROSE)
    p.box(42, 9, 58, 18, 4, ROSE)
    p.box(32, 38, 68, 58, 7, CREAM, width=1.8)
    face(p, 50, 46, 7)
    p.line([(26, 40), (26, 72)], (255, 255, 255, 200), 3)


def togo(p):
    """A game without a picture: a cup to take away. The sleeve is left bare for
    the console's name."""
    shadow(p, 50, 94, 30)
    p.poly([(22, 22), (78, 22), (70, 93), (30, 93)], MILK)
    p.poly([(23, 44), (77, 44), (73, 76), (27, 76)], PEACH)
    p.box(18, 14, 82, 24, 4, ROSE)
    p.box(26, 5, 74, 15, 4, ROSE)
    heart(p, 50, 33, 6, PINK)
    face(p, 50, 84, 8)


def finch(p, asleep=False):
    """The house finch, on the sill."""
    p.poly([(24, 64), (2, 54), (6, 68), (0, 76), (28, 76)], COCOA)
    p.line([(42, 84), (40, 95)], INK, 3)
    p.line([(58, 84), (60, 95)], INK, 3)
    p.oval(14, 22, 86, 88, (214, 158, 128))
    p.oval(30, 50, 78, 87, CREAM, None)
    p.poly(bezier((44, 22), (52, 16), (80, 22), (84, 46)) + bezier((84, 46), (70, 56), (44, 46), (44, 22)),
           (226, 112, 118), None)
    p.arc(50, 55, 36, 33, 180, 360)
    p.poly(bezier((18, 56), (30, 44), (54, 50), (52, 62)) + bezier((52, 62), (48, 78), (28, 74), (18, 56)), COCOA)
    p.line(bezier((28, 62), (34, 68), (42, 68), (46, 64)), (120, 74, 62), 2)
    p.poly([(80, 42), (97, 49), (80, 56)], BUTTER, width=2)
    if asleep:
        p.arc(68, 39, 5, 3.6, 20, 160, width=2.4)
    else:
        p.oval(64, 35, 73, 45, INK, None)
        p.oval(68, 36.5, 71.5, 40, WHITE, None)
    p.oval(64, 49, 76, 56, (244, 150, 150), None)
    p.line(bezier((44, 24), (40, 14), (34, 14), (30, 17)), width=2.4)


def finch_asleep(p):
    finch(p, True)


# name: the root it stands for, in the order of the menu's node numbers, then the extras
TREATS = (cake, boba, teacup, parfait, cupcake, croissant, latte, teapot, bedtime, macaron, jar, togo)
BIRDS = (finch, finch_asleep)


def draw(fn, size):
    p = Pen(size)
    p.line_width = 2.4 if size < 140 else 2.1
    fn(p)
    return p.done()


if __name__ == "__main__":
    import sys
    sheet = Image.new("RGB", (7 * 170, 2 * 170), (252, 236, 226))
    for i, fn in enumerate(TREATS + BIRDS):
        im = draw(fn, 160)
        sheet.paste(im, ((i % 7) * 170 + 5, (i // 7) * 170 + 5), im)
    sheet.save(sys.argv[1])
