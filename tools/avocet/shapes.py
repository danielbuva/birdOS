#!/usr/bin/env python3
"""Avocet's wire things: points in -100..100 (x right, y down, z away) and the
lines between them, written to launcher/avocet/shapes.h. usage: shapes.py [--check]"""
import math
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parents[2] / "launcher/avocet/shapes.h"


class Shape:
    def __init__(self):
        self.points, self.edges = [], []

    def point(self, x, y, z):
        p = (round(x), round(y), round(z))
        if p not in self.points:
            self.points.append(p)
        return self.points.index(p)

    def path(self, pts, closed=True):
        at = [self.point(*p) for p in pts]
        for a, b in zip(at, at[1:] + at[:1] if closed else at[1:]):
            if a != b:
                self.edges.append((a, b))

    def prism(self, outline, z0, z1):
        """A flat outline in x and y, given a depth."""
        self.path([(x, y, z0) for x, y in outline])
        self.path([(x, y, z1) for x, y in outline])
        for x, y in outline:
            self.path([(x, y, z0), (x, y, z1)], False)

    def box(self, x0, y0, z0, x1, y1, z1):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def circle(r, n, cx=0, cy=0, turn=0.0):
    return [(cx + r * math.cos(turn + i * math.tau / n), cy + r * math.sin(turn + i * math.tau / n))
            for i in range(n)]


def pad(s):
    s.prism([(-95, -35), (-50, -50), (50, -50), (95, -35), (90, 45), (55, 45), (35, 15), (-35, 15),
             (-55, 45), (-90, 45)], -18, 18)
    s.path([(-68, -15, -20), (-38, -15, -20)], False)
    s.path([(-53, -30, -20), (-53, 0, -20)], False)
    for cx, cy in ((48, -5), (68, -25)):
        s.path([(x, y, -20) for x, y in circle(9, 6, cx, cy)])


def disc(s):
    for r, n in ((90, 20), (62, 16), (22, 10)):
        s.path([(x, y, 0) for x, y in circle(r, n)])
    s.path([(100, -90, -10), (100, -50, -10), (45, 25, -10)], False)


def book(s):
    for side in (-1, 1):
        s.path([(0, -48, 20), (side * 85, -62, -20), (side * 85, 48, -20), (0, 62, 20)])
        for y in (-22, 2, 26):
            s.path([(side * 16, y + 8, 12), (side * 68, y - 2, -12)], False)


def television(s):
    s.box(-85, -45, -35, 85, 65, 35)
    s.path([(-65, -28, -37), (35, -28, -37), (35, 46, -37), (-65, 46, -37)])
    for y in (-15, 8):
        s.path([(x, v, -37) for x, v in circle(8, 6, 62, y)])
    s.path([(-45, -92, 0), (0, -45, 0), (45, -92, 0)], False)


def pencil(s):
    hexagon = circle(28, 6)
    for x, z in hexagon:
        s.path([(x, -55, z), (x, 45, z), (0, 95, 0)], False)
        s.path([(x, -55, z), (x, -80, z)], False)
    for y in (-55, -80, 45):
        s.path([(x, y, z) for x, z in hexagon])


def toolbox(s):
    s.box(-85, -25, -38, 85, 60, 38)
    s.path([(-85, 0, -40), (85, 0, -40)], False)
    s.path([(-35, -25, 0), (-35, -62, 0), (35, -62, 0), (35, -25, 0)], False)
    s.box(-14, -8, -44, 14, 14, -38)


def clock(s):
    s.prism(circle(75, 16), -18, 18)
    s.path([(0, -52, -20), (0, 0, -20), (36, 14, -20)], False)
    for side in (-1, 1):
        s.path([(side * 40, 68, 0), (side * 62, 98, 0)], False)
        s.path([(x, y, 0) for x, y in circle(20, 8, side * 68, -72)])


def gear(s):
    outline = []
    for i in range(8):
        for share, r in ((0.0, 68), (0.18, 95), (0.45, 95), (0.63, 68)):
            a = (i + share) * math.tau / 8
            outline.append((r * math.cos(a), r * math.sin(a)))
    s.prism(outline, -16, 16)
    s.path([(x, y, -16) for x, y in circle(28, 10)])


def door(s):
    s.path([(-55, 92, 0), (-55, -92, 0), (55, -92, 0), (55, 92, 0)], False)
    s.path([(-55, 92, 0), (25, 72, -62), (25, -72, -62), (-55, -92, 0)], False)
    s.path([(x, y, -62) for x, y in circle(8, 6, 12, 4)])
    s.path([(-95, 92, 0), (95, 92, 0)], False)


def lens(s):
    s.prism(circle(55, 14, -20, -22), -10, 10)
    s.prism([(12, 24), (28, 8), (90, 72), (72, 90)], -10, 10)


def star(s):
    s.prism([(math.sin(i * math.pi / 5) * (42 if i % 2 else 95),
              -math.cos(i * math.pi / 5) * (42 if i % 2 else 95)) for i in range(10)], -20, 20)


def console(s):
    s.box(-90, 5, -55, 90, 55, 55)
    s.box(-45, -55, -12, 45, 5, 12)
    s.path([(-30, -42, -14), (30, -42, -14), (30, -10, -14), (-30, -10, -14)])
    for x in (52, 70):
        s.path([(a, 3, b) for a, b in circle(7, 6, x, -30)])


def cartridge(s):
    s.prism([(-60, -90), (60, -90), (60, -60), (72, -60), (72, 90), (-72, 90), (-72, -60), (-60, -60)],
            -15, 15)
    s.path([(-48, -38, -17), (48, -38, -17), (48, 38, -17), (-48, 38, -17)])
    for x in (-40, -14, 12, 38):
        s.path([(x, 62, -17), (x, 90, -17)], False)


def folder(s):
    s.prism([(-90, -45), (-90, -68), (-30, -68), (-12, -45), (90, -45), (90, 68), (-90, 68)], -16, 16)


def gem(s):
    ring = circle(70, 6)
    for x, z in ring:
        s.path([(0, -95, 0), (x, 0, z), (0, 95, 0)], False)
    s.path([(x, 0, z) for x, z in ring])


SHAPES = [pad, disc, book, television, pencil, toolbox, clock, gear, door, lens, star, console,
          cartridge, folder, gem]


def text():
    made = []
    for make in SHAPES:
        shape = Shape()
        make(shape)
        assert len(shape.points) <= 128, make.__name__
        made.append((make.__name__, shape))
    lines = ["/* Made by tools/avocet/shapes.py: change it there. The order is the script's. */",
             f"#define AV_POINTS_MAX {max(len(s.points) for _, s in made)}"]
    for name, s in made:
        lines.append(f"static const signed char av_{name}_point[][3] = {{")
        lines.append("    " + ",".join(f"{{{x},{y},{z}}}" for x, y, z in s.points) + ",")
        lines.append(f"}};\nstatic const u8 av_{name}_edge[][2] = {{")
        lines.append("    " + ",".join(f"{{{a},{b}}}" for a, b in s.edges) + ",")
        lines.append("};")
    lines.append("static const struct av_shape {\n    const signed char (*point)[3];\n"
                 "    const u8 (*edge)[2];\n    u8 points, edges;\n} av_shapes[] = {")
    for name, s in made:
        lines.append(f"    {{av_{name}_point, av_{name}_edge, {len(s.points)}, {len(s.edges)}}},")
    lines.append("};")
    order = {name: i for i, (name, _) in enumerate(made)}
    cases = {"pad": ("PLAY",), "disc": ("LISTEN", "SONG"), "book": ("READ", "PAGE"),
             "television": ("WATCH", "SCREEN"), "pencil": ("CREATE", "PALETTE"),
             "toolbox": ("TOOLS", "WRENCH"), "clock": ("CLOCK",), "gear": ("SLIDERS",),
             "door": ("POWER", "MOON", "RESTART"), "lens": ("SEARCH",), "star": ("STAR",),
             "console": ("SYSTEM",), "cartridge": ("GAME",), "folder": ("FOLDER", "STACK", "CARD")}
    lines.append("static u32 av_shape_of(u32 icon) {\n    switch (icon) {")
    for name, icons in cases.items():
        lines.append("    " + " ".join(f"case XI_{i}:" for i in icons) + f" return {order[name]}U;")
    lines.append(f"    default: return {order['gem']}U;\n    }}\n}}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "shapes.h is not as shapes.py draws it")
    OUT.write_text(text())
