#!/usr/bin/env python3
"""Bellbird's letters, made at build time: the dots of the scoreboard's light
bulbs, drawn here and our own, and the slanted letters of the broadcast graphics,
which are Barlow Condensed (SIL Open Font License, Barlow-OFL.txt) leaned over.
Writes launcher/bellbird/assets.generated.h; --check fails if it is stale."""
import pathlib
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/bellbird/assets.generated.h"
# ASCII, then Latin-1.
CHARS = [chr(c) for c in range(32, 127)] + [chr(c) for c in range(160, 256)]

# Five bulbs wide, seven high. '#' is lit.
BULBS = """
A .###. #...# #...# ##### #...# #...# #...#
B ####. #...# #...# ####. #...# #...# ####.
C .###. #...# #.... #.... #.... #...# .###.
D ###.. #..#. #...# #...# #...# #..#. ###..
E ##### #.... #.... ####. #.... #.... #####
F ##### #.... #.... ####. #.... #.... #....
G .###. #...# #.... #.### #...# #...# .####
H #...# #...# #...# ##### #...# #...# #...#
I .###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.
J ..### ...#. ...#. ...#. ...#. #..#. .##..
K #...# #..#. #.#.. ##... #.#.. #..#. #...#
L #.... #.... #.... #.... #.... #.... #####
M #...# ##.## #.#.# #.#.# #...# #...# #...#
N #...# #...# ##..# #.#.# #..## #...# #...#
O .###. #...# #...# #...# #...# #...# .###.
P ####. #...# #...# ####. #.... #.... #....
Q .###. #...# #...# #...# #.#.# #..#. .##.#
R ####. #...# #...# ####. #.#.. #..#. #...#
S .#### #.... #.... .###. ....# ....# ####.
T ##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
U #...# #...# #...# #...# #...# #...# .###.
V #...# #...# #...# #...# #...# .#.#. ..#..
W #...# #...# #...# #.#.# #.#.# #.#.# .#.#.
X #...# #...# .#.#. ..#.. .#.#. #...# #...#
Y #...# #...# .#.#. ..#.. ..#.. ..#.. ..#..
Z ##### ....# ...#. ..#.. .#... #.... #####
0 .###. #...# #..## #.#.# ##..# #...# .###.
1 ..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.
2 .###. #...# ....# ...#. ..#.. .#... #####
3 ##### ...#. ..#.. ...#. ....# #...# .###.
4 ...#. ..##. .#.#. #..#. ##### ...#. ...#.
5 ##### #.... ####. ....# ....# #...# .###.
6 ..##. .#... #.... ####. #...# #...# .###.
7 ##### ....# ...#. ..#.. .#... .#... .#...
8 .###. #...# #...# .###. #...# #...# .###.
9 .###. #...# #...# .#### ....# ...#. .##..
! ..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..
" .#.#. .#.#. .#.#. ..... ..... ..... .....
# .#.#. .#.#. ##### .#.#. ##### .#.#. .#.#.
$ ..#.. .#### #.#.. .###. ..#.# ####. ..#..
% ##... ##..# ...#. ..#.. .#... #..## ...##
& .##.. #..#. #.#.. .#... #.#.# #..#. .##.#
' ..#.. ..#.. .#... ..... ..... ..... .....
( ...#. ..#.. .#... .#... .#... ..#.. ...#.
) .#... ..#.. ...#. ...#. ...#. ..#.. .#...
* ..... ..#.. #.#.# .###. #.#.# ..#.. .....
+ ..... ..#.. ..#.. ##### ..#.. ..#.. .....
, ..... ..... ..... ..... .##.. ..#.. .#...
- ..... ..... ..... ##### ..... ..... .....
. ..... ..... ..... ..... ..... .##.. .##..
/ ..... ....# ...#. ..#.. .#... #.... .....
: ..... .##.. .##.. ..... .##.. .##.. .....
; ..... .##.. .##.. ..... .##.. ..#.. .#...
< ...#. ..#.. .#... #.... .#... ..#.. ...#.
= ..... ..... ##### ..... ##### ..... .....
> .#... ..#.. ...#. ....# ...#. ..#.. .#...
? .###. #...# ....# ...#. ..#.. ..... ..#..
@ .###. #...# #.### #.#.# #.### #.... .###.
[ .###. .#... .#... .#... .#... .#... .###.
\\ ..... #.... .#... ..#.. ...#. ....# .....
] .###. ...#. ...#. ...#. ...#. ...#. .###.
^ ..#.. .#.#. #...# ..... ..... ..... .....
_ ..... ..... ..... ..... ..... ..... #####
` .#... ..#.. ..... ..... ..... ..... .....
{ ...## ..#.. ..#.. .#... ..#.. ..#.. ...##
| ..#.. ..#.. ..#.. ..#.. ..#.. ..#.. ..#..
} ##... ..#.. ..#.. ...#. ..#.. ..#.. ##...
~ ..... ..... .#... #.#.# ...#. ..... .....
ß .##.. #..#. #..#. #.#.. #..#. #...# #.##.
Ø .###. #..## #..## #.#.# ##..# ##..# .###.
Æ .#### #.#.. #.#.. ##### #.#.. #.#.. #.###
Ð .##.. .#.#. .#..# ###.# .#..# .#.#. .##..
· ..... ..... ..... .##.. .##.. ..... .....
° .##.. #..#. .##.. ..... ..... ..... .....
¿ ..#.. ..... ..#.. .#... #.... #...# .###.
¡ ..#.. ..... ..#.. ..#.. ..#.. ..#.. ..#..
» ..... #.#.. .#.#. ..#.# .#.#. #.#.. .....
« ..... ..#.# .#.#. #.#.. .#.#. ..#.# .....
"""
# Marks, two rows above the letter, by their combining character.
MARKS = {"\u0300": [".#...", "..#.."], "\u0301": ["...#.", "..#.."], "\u0302": ["..#..", ".#.#."],
         "\u0303": [".#.#.", "#.#.."], "\u0308": [".....", ".#.#."], "\u030a": ["..#..", ".#.#."]}
CEDILLA = "\u0327"


def bulbs():
    """Ten rows for every character: two for a mark, seven, one below."""
    drawn = {}
    for line in BULBS.strip().splitlines():
        char, *rows = line.split(" ")
        assert len(rows) == 7 and all(len(r) == 5 for r in rows), line
        drawn[char] = rows
    drawn[" "] = ["....."] * 7
    out = []
    for char in CHARS:
        above, below = [".....", "....."], "....."
        upper = char.upper() if len(char.upper()) == 1 else char
        base = drawn.get(upper)
        if base is None:
            parts = unicodedata.normalize("NFD", upper)
            base = drawn.get(parts[0])
            for mark in parts[1:]:
                if mark == CEDILLA:
                    below = "..#.."
                elif mark in MARKS:
                    above = MARKS[mark]
                else:
                    base = None
        if char == "\xa0":
            base = drawn[" "]
        if base is None:
            base, above, below = drawn["?"], [".....", "....."], "....."
        out.append([sum(1 << (4 - i) for i, c in enumerate(row) if c == "#") for row in above + base + [below]])
    return out


def leaned(font, text, lean=0.2):
    """A glyph pushed over to the right about its baseline: the pixels, where
    they sit from the pen and the baseline, and how far the pen moves."""
    size = font.size
    image = Image.new("L", (size * 4, size * 3), 0)
    base = size * 2
    ImageDraw.Draw(image).text((size, base), text, font=font, fill=255, anchor="ls")
    image = image.transform(image.size, Image.AFFINE, (1, lean, -lean * base, 0, 1, 0), Image.BICUBIC)
    box = image.getbbox()
    advance = round(font.getlength(text))
    if not box:
        return Image.new("L", (0, 0)), 0, 0, advance
    return image.crop(box), box[0] - size, box[1] - base, advance


def face(name, size, chars):
    """Four bits a pixel, two pixels a byte, rows starting on a byte."""
    font = ImageFont.truetype(str(HERE / "BarlowCondensed-700.ttf"), size)
    bits, glyphs = bytearray(), []
    for char in chars:
        image, left, top, advance = leaned(font, char if char.isprintable() else " ")
        glyphs.append((len(bits), image.width, image.height, left, top, advance))
        px = image.load()
        for y in range(image.height):
            row = [(px[x, y] + 8) // 17 for x in range(image.width)] + [0]
            bits += bytes(row[x] | row[x + 1] << 4 for x in range(0, image.width, 2))
    lines = [table(f"bb_{name}_bits", bits), f"static const struct bb_glyph bb_{name}_glyphs[] = {{"]
    lines += ["    {%d, %d, %d, %d, %d, %d}," % g for g in glyphs]
    lines += ["};", f"static const struct bb_font bb_{name} = {{bb_{name}_glyphs, bb_{name}_bits}};"]
    return lines


def table(name, data):
    lines = [f"static const u8 {name}[] = {{"]
    for i in range(0, len(data), 24):
        lines.append("    " + "".join(f"{b}," for b in data[i:i + 24]))
    lines.append("};")
    return "\n".join(lines)


def generate():
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later AND OFL-1.1 */",
           "/* Made by tools/bellbird/generate-assets.py. Do not edit.",
           " * The bulb letters are ours; the slanted ones are Barlow Condensed (OFL-1.1). */",
           f"static const u8 bb_bulbs[{len(CHARS)}][10] = {{"]
    out += ["    {" + ",".join(str(v) for v in rows) + "}," for rows in bulbs()]
    out += ["};",
            "struct bb_glyph { u32 at; u8 width, height; signed char left, top; u8 advance; };",
            "struct bb_font { const struct bb_glyph *glyph; const u8 *bits; };"]
    out += face("small", 18, CHARS)
    out += face("name", 25, CHARS)
    out += face("jersey", 104, "0123456789")
    return "\n".join(out) + "\n"


def main():
    text = generate()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run {pathlib.Path(__file__).name}")
        return
    OUT.write_text(text)
    print(OUT, len(text))


if __name__ == "__main__":
    main()
