"""birdOS edition cartridges, drawn from shapes at build time (GPL-2.0-or-later).

Every cart is a few flat-coloured rounded rectangles with analytic
anti-aliased edges: no photographs, textures or gradients, so each row of a
composited cart is a handful of solid colour runs and the pack stores them as
runs instead of pixels. Silhouettes are generic (wide, tall, pocket, slim,
card, disc case, arcade box, tape, book) and carry no logos or trademarks.

faces() returns {name: (w, h, rgba, (lx, ly, lw, lh))} with the label well
painted magenta, the same contract as slot's exported faces.
"""

from __future__ import annotations

import math

MAGENTA = (255, 0, 255)


def _rrect_cov(px: float, py: float, x0: float, y0: float, x1: float, y1: float, r: float) -> float:
    """Coverage of the pixel centred at (px, py) by a rounded rectangle."""
    cx = min(max(px, x0 + r), x1 - r)
    cy = min(max(py, y0 + r), y1 - r)
    dx, dy = px - cx, py - cy
    if r > 0 and (dx or dy) and (px < x0 + r or px > x1 - r) and (py < y0 + r or py > y1 - r):
        d = math.hypot(dx, dy) - r
    else:
        d = max(x0 - px, px - x1, y0 - py, py - y1)
    return min(max(0.5 - d, 0.0), 1.0)


class Canvas:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.px = [[0.0, 0.0, 0.0, 0.0] for _ in range(w * h)]

    def paint(self, rect, r, colour, cut=False):
        x0, y0, x1, y1 = rect
        for y in range(max(0, int(y0) - 1), min(self.h, int(math.ceil(y1)) + 1)):
            for x in range(max(0, int(x0) - 1), min(self.w, int(math.ceil(x1)) + 1)):
                c = _rrect_cov(x + 0.5, y + 0.5, x0, y0, x1, y1, r)
                if c <= 0:
                    continue
                p = self.px[y * self.w + x]
                if cut:
                    p[3] *= 1 - c
                    continue
                # Paint only where the body already is (keeps silhouettes clean).
                a = c if p[3] == 0 else c * 1.0
                for i in range(3):
                    p[i] = p[i] * (1 - a) + colour[i] * a
                p[3] = p[3] + (1 - p[3]) * a

    def rgba(self) -> bytearray:
        out = bytearray(self.w * self.h * 4)
        for i, (r, g, b, a) in enumerate(self.px):
            out[i * 4 : i * 4 + 4] = bytes((round(r), round(g), round(b), round(a * 255)))
        return out


def _shade(colour, k):
    return tuple(max(0, min(255, round(c * k))) for c in colour)


def _label(c: Canvas, rect, well_colour):
    x0, y0, x1, y1 = rect
    c.paint((x0 - 5, y0 - 5, x1 + 5, y1 + 5), 6, well_colour)
    c.paint(rect, 0, MAGENTA)
    return (x0, y0, x1 - x0, y1 - y0)


def _ridges(c: Canvas, x0, x1, y0, y1, step, colour):
    y = y0
    while y + 3 <= y1:
        c.paint((x0, y, x1, y + 3), 1.5, colour)
        y += step


def wide(body):
    c = Canvas(360, 225)
    c.paint((0, 0, 360, 225), 14, body)
    c.paint((0, 196, 22, 225), 0, (0, 0, 0), cut=True)
    c.paint((338, 196, 360, 225), 0, (0, 0, 0), cut=True)
    label = _label(c, (46, 16, 314, 112), _shade(body, 0.62))
    _ridges(c, 70, 290, 138, 186, 12, _shade(body, 0.78))
    return c, label


def tall(body):
    c = Canvas(312, 328)
    c.paint((0, 0, 312, 328), 10, body)
    c.paint((0, 0, 16, 18), 0, (0, 0, 0), cut=True)
    c.paint((296, 0, 312, 18), 0, (0, 0, 0), cut=True)
    label = _label(c, (40, 30, 272, 206), _shade(body, 0.62))
    _ridges(c, 34, 278, 236, 312, 11, _shade(body, 0.78))
    return c, label


def pocket(body):
    c = Canvas(312, 337)
    c.paint((0, 0, 312, 337), 12, body)
    c.paint((288, 0, 312, 26), 6, (0, 0, 0), cut=True)
    _ridges(c, 34, 254, 14, 40, 8, _shade(body, 0.8))
    label = _label(c, (40, 66, 272, 270), _shade(body, 0.62))
    c.paint((140, 296, 172, 304), 4, _shade(body, 0.7))
    return c, label


def slim(body):
    c = Canvas(360, 212)
    c.paint((0, 0, 360, 212), 18, body)
    c.paint((0, 0, 360, 30), 14, _shade(body, 0.85))
    _ridges(c, 120, 240, 8, 24, 6, _shade(body, 0.7))
    label = _label(c, (50, 46, 310, 180), _shade(body, 0.62))
    return c, label


def card(body):
    c = Canvas(360, 218)
    c.paint((40, 0, 320, 218), 10, body)
    label = _label(c, (110, 36, 250, 166), _shade(body, 0.72))
    _ridges(c, 70, 290, 186, 206, 6, _shade(body, 0.82))
    return c, label


def disc(body):
    c = Canvas(360, 317)
    c.paint((0, 0, 360, 317), 6, body)
    c.paint((0, 0, 26, 317), 4, _shade(body, 0.7))
    label = _label(c, (40, 12, 348, 305), _shade(body, 0.6))
    return c, label


def box(body):
    c = Canvas(300, 340)
    c.paint((0, 0, 300, 340), 8, body)
    label = _label(c, (40, 30, 260, 196), _shade(body, 0.6))
    _ridges(c, 30, 270, 236, 320, 12, _shade(body, 0.76))
    return c, label


def tape(body):
    c = Canvas(360, 212)
    c.paint((0, 0, 360, 212), 6, body)
    label = _label(c, (40, 18, 320, 96), _shade(body, 0.55))
    c.paint((100, 122, 260, 188), 8, _shade(body, 0.55))
    c.paint((116, 132, 162, 178), 23, _shade(body, 1.9))
    c.paint((198, 132, 244, 178), 23, _shade(body, 1.9))
    return c, label


def book(body):
    c = Canvas(300, 340)
    c.paint((0, 0, 300, 340), 6, body)
    c.paint((0, 0, 24, 340), 4, _shade(body, 0.7))
    label = _label(c, (52, 56, 272, 236), _shade(body, 0.62))
    return c, label


SILHOUETTES = {"wide": wide, "tall": tall, "pocket": pocket, "slim": slim, "card": card,
               "disc": disc, "box": box, "tape": tape, "book": book}

COLOURS = {
    "grey": (176, 174, 170), "dark": (48, 46, 52), "plum": (96, 34, 54), "cream": (222, 214, 200),
    "blue": (44, 88, 160), "gold": (206, 170, 64), "red": (168, 42, 52), "green": (58, 118, 84),
    "indigo": (82, 70, 140), "teal": (36, 112, 118),
}


def faces(shells: dict[str, list[str]]) -> dict[str, tuple[int, int, bytearray, tuple[int, int, int, int]]]:
    """shells: {name: [silhouette, colour]} from theme.json."""
    out = {}
    for name, (silhouette, colour) in shells.items():
        canvas, label = SILHOUETTES[silhouette](COLOURS[colour])
        out[name] = (canvas.w, canvas.h, canvas.rgba(), label)
    return out


def backdrop() -> bytearray:
    """720x480: a plum vertical gradient, and the slot front band from y=422."""
    w, h = 720, 480
    out = bytearray(w * h * 4)
    top, bottom = (30, 12, 20), (52, 20, 32)
    for y in range(h):
        if y < 422:
            t = y / 421
            colour = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        elif y < 424:
            colour = (92, 44, 60)
        else:
            colour = (20, 9, 14)
        row = bytes((*colour, 255)) * w
        out[y * w * 4 : (y + 1) * w * 4] = row
    # The slot mouth: a darker recess in the middle of the band.
    for y in range(424, 446):
        for x in range(176, 544):
            out[(y * w + x) * 4 : (y * w + x) * 4 + 4] = bytes((10, 4, 7, 255))
    return out
