#!/usr/bin/env python3
"""Make launcher.woff, the handheld's own 5x7 letters as a web font. Needs fontTools.

    python3 -B site-new/publish.py OUT && python3 -B site-new/make-font.py OUT/menu-data.json

Run it again only when the letters in launcher/bird-launcher.c change. The file it writes is committed.
"""
import json
import sys
from pathlib import Path

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

DOT = 100


def sides(c, rows):
    """The first column used and how many. Digits keep all five, so that numbers don't jump."""
    if c.isdigit():
        return 0, 5
    used = [col for col in range(5) if any(bits & 16 >> col for bits in rows)]
    return used[0], used[-1] - used[0] + 1


def glyph(rows, first=0):
    pen = TTGlyphPen(None)
    for i, bits in enumerate(rows):
        row = -1 if i == 7 else i   # the eighth is the accent, above the letter
        top, col = (7 - row) * DOT, 0
        while col < 5:
            if not bits & 16 >> col:
                col += 1
                continue
            start = col
            while col < 5 and bits & 16 >> col:
                col += 1
            left, right, low = (start - first) * DOT, (col - first) * DOT, top - DOT - 1
            for n, p in enumerate(((left, low), (left, top), (right, top), (right, low))):
                (pen.lineTo if n else pen.moveTo)(p)
            pen.closePath()
    return pen.glyph()


letters = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["font"]
names, cmap, shapes, wide = [".notdef", "space"], {32: "space"}, {".notdef": glyph([]), "space": glyph([])}, {}
for c, rows in letters.items():
    name = f"uni{ord(c):04X}"
    names.append(name)
    first, count = sides(c, rows)
    shapes[name] = glyph(rows, first)
    wide[name] = (count + 1) * DOT
    cmap[ord(c)] = cmap[ord(c.lower())] = name
cmap[0x2019] = cmap[ord("'")]
b = FontBuilder(1000, isTTF=True)
b.setupGlyphOrder(names)
b.setupCharacterMap(cmap)
b.setupGlyf(shapes)
b.setupHorizontalMetrics({n: (wide.get(n, 400), 0) for n in names})
b.setupHorizontalHeader(ascent=850, descent=-150)
b.setupNameTable({"familyName": "Launcher", "styleName": "Regular"})
b.setupOS2(sTypoAscender=850, sTypoDescender=-150, usWinAscent=850, usWinDescent=150)
b.setupPost()
b.font.flavor = "woff"
b.save(Path(__file__).resolve().parent / "launcher.woff")
