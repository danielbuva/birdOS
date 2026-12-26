#!/usr/bin/env python3
"""The smooth Wi-Fi and Bluetooth marks of the top bar (docs/MENU.md, The top bar).

Writes launcher/bird-mark-icons.generated.h: how much of each point the shape
covers, 0 to 15, so that a look only blends. Looks with pixel text keep the
blocks in bird-marks.h. --check says whether the file is current.
"""
import math
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "launcher/bird-mark-icons.generated.h"
SAMPLES = 8
# name, size of a mark against the 18 point row, width of its strokes
STYLES = (("REGULAR", 1.0, 1.7), ("BOLD", 1.0, 2.5), ("LARGE", 1.3, 2.8))
SPREAD = math.radians(47)


def near_line(px, py, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    share = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - share * dx, py - ay - share * dy)


def fan(strength, scale, stroke):
    cx, cy = 10.0 * scale, 14.8 * scale
    radii = [4.6 * scale, 8.2 * scale, 11.8 * scale][:strength]

    def inside(x, y):
        dx, dy = x - cx, y - cy
        if math.hypot(dx, dy + 0.4 * scale) <= 1.1 * scale + stroke / 3:
            return True
        for r in radii:
            if dy < 0 and abs(math.atan2(dx, -dy)) <= SPREAD:
                if abs(math.hypot(dx, dy) - r) <= stroke / 2:
                    return True
            else:  # round ends
                for side in (-SPREAD, SPREAD):
                    if math.hypot(dx - r * math.sin(side), dy + r * math.cos(side)) <= stroke / 2:
                        return True
        return False

    return inside


def rune(scale, stroke):
    points = [(x * scale, y * scale) for x, y in
              ((1.6, 5.6), (8.2, 12.4), (5.0, 15.6), (5.0, 2.4), (8.2, 5.6), (1.6, 12.4))]

    def inside(x, y):
        return any(near_line(x, y, a, b) <= stroke / 2 for a, b in zip(points, points[1:]))

    return inside


def cover(inside, wide, high):
    cells = []
    for y in range(high):
        for x in range(wide):
            hit = sum(inside(x + (i + 0.5) / SAMPLES, y + (j + 0.5) / SAMPLES)
                      for i in range(SAMPLES) for j in range(SAMPLES))
            cells.append(round(hit * 15 / (SAMPLES * SAMPLES)))
    return cells


def text():
    lines = ["/* Made by tools/mark-icons.py. Do not edit. */"]
    table = []
    for name, scale, stroke in STYLES:
        wide, high, narrow = round(20 * scale), round(18 * scale), round(10 * scale)
        masks = [("fan%d" % n, fan(n, scale, stroke), wide) for n in (1, 2, 3)]
        masks.append(("rune", rune(scale, stroke), narrow))
        for part, shape, across in masks:
            cells = cover(shape, across, high)
            lines.append("static const u8 bar_%s_%s[%d] = {" % (name.lower(), part, len(cells)))
            for row in range(high):
                lines.append("    " + "".join("%d," % c for c in cells[row * across:(row + 1) * across]))
            lines.append("};")
        table.append("    {%d, %d, %d, {bar_%s_fan1, bar_%s_fan2, bar_%s_fan3}, bar_%s_rune}," %
                     ((wide, narrow, high) + (name.lower(),) * 4))
    for i, (name, _, _) in enumerate(STYLES):
        lines.append("#define BAR_%s %dU" % (name, i))
    lines.append("static const struct { u8 wide, narrow, high; const u8 *fan[3], *rune; } bar_icons[%d] = {" % len(STYLES))
    lines += table + ["};"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text() == text() else "%s is old; run tools/mark-icons.py" % OUT.name)
    OUT.write_text(text())
