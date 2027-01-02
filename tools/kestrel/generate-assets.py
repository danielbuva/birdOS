#!/usr/bin/env python3
"""Kestrel's letters: our own stroke letters, drawn once at build time.

Every letter is a few straight lines on a grid four wide and six high, with cut
corners, as an instrument panel writes. No font file is read. Writes
launcher/kestrel/assets.generated.h; --check fails if it is stale. Needs Pillow."""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw

OUT = pathlib.Path(__file__).resolve().parents[2] / "launcher/kestrel/assets.generated.h"

# Points are "xy", y downwards; a comma lifts the pen.
STROKES = {
    "A": "06 02 20 42 46,04 44", "B": "06 00 30 41 42 33 03,33 44 45 36 06", "C": "41 30 10 01 05 16 36 45",
    "D": "00 30 41 45 36 06 00", "E": "40 00 06 46,03 33", "F": "40 00 06,03 33",
    "G": "41 30 10 01 05 16 36 45 43 23", "H": "00 06,40 46,03 43", "I": "10 30,20 26,16 36",
    "J": "40 45 36 16 05", "K": "00 06,40 04,13 46", "L": "00 06 46", "M": "06 00 23 40 46",
    "N": "06 00 46 40", "O": "10 30 41 45 36 16 05 01 10", "P": "06 00 30 41 42 33 03",
    "Q": "10 30 41 45 36 16 05 01 10,24 46", "R": "06 00 30 41 42 33 03,23 46",
    "S": "41 30 10 01 02 13 33 44 45 36 16 05", "T": "00 40,20 26", "U": "00 05 16 36 45 40",
    "V": "00 03 26 43 40", "W": "00 06 23 46 40", "X": "00 01 45 46,40 41 05 06",
    "Y": "00 01 23 41 40,23 26", "Z": "00 40 41 05 06 46",
    "0": "10 30 41 45 36 16 05 01 10,15 31", "1": "11 20 26,16 36", "2": "01 10 30 41 42 06 46",
    "3": "00 40 22 32 43 45 36 16 05", "4": "36 30 04 44", "5": "40 00 03 33 44 45 36 06",
    "6": "40 20 02 05 16 36 45 44 33 03", "7": "00 40 41 23 26",
    "8": "10 30 41 42 33 13 02 01 10,13 04 05 16 36 45 44 33", "9": "43 13 02 01 10 30 41 44 26 06",
    " ": "", "!": "20 24,26 26", '"': "10 11,30 31", "#": "11 15,31 35,02 42,04 44",
    "$": "41 11 02 13 33 44 35 05,20 26", "%": "05 41,01 11,35 45", "&": "46 12 11 20 31 04 05 16 26 44",
    "'": "20 21", "(": "30 12 14 36", ")": "10 32 34 16", "*": "21 25,02 44,42 04",
    "+": "21 25,03 43", ",": "25 26 17", "-": "13 33", ".": "26 26", "/": "05 41",
    ":": "22 22,25 25", ";": "22 22,25 16", "<": "31 13 35", "=": "02 42,04 44", ">": "11 33 15",
    "?": "01 10 30 41 42 23 24,26 26", "@": "33 23 14 24 33 31 20 11 02 05 16 36", "[": "30 10 16 36",
    "\\": "01 45", "]": "10 30 36 16", "^": "02 20 42", "_": "06 46", "`": "10 21",
    "{": "30 21 22 13 24 25 36", "|": "20 26", "}": "10 21 22 33 24 25 16", "~": "03 12 34 43",
}
# The accented capitals a to x stand for, in the launcher's order.
ACCENTS = "ÁÀÂÃÉÊÍÓÔÕÚÑÇÈÌÒÙÄÖÜËÎÏÛ"
# Marks above the letter, on a grid two units high (y -2..0 after shifting).
MARKS = {
    "́": [[(2, -.8), (3, -1.7)]], "̀": [[(1, -1.7), (2, -.8)]],
    "̂": [[(1, -.8), (2, -1.7), (3, -.8)]], "̃": [[(.6, -.9), (1.5, -1.6), (2.5, -.9), (3.4, -1.6)]],
    "̈": [[(1, -1.3), (1, -1.2)], [(3, -1.3), (3, -1.2)]],
}
CEDILLA = [[(2, 6), (2.6, 6.8), (1.6, 7.3)]]

# name, unit width, unit height, pen width, advance
SIZES = [("S", 1.75, 2.0, 1.5, 10), ("M", 2.25, 2.67, 1.8, 13), ("L", 3.0, 3.67, 2.3, 17),
         ("XL", 4.75, 6.0, 3.2, 26)]
SS = 4


def lines_of(code):
    char = chr(code)
    marks = []
    if ord("a") <= code < ord("a") + len(ACCENTS):
        import unicodedata
        parts = unicodedata.normalize("NFD", ACCENTS[code - ord("a")])
        char = parts[0]
        if parts[1] == "̧":
            marks = CEDILLA
        else:
            marks = MARKS[parts[1]]
    elif ord("a") <= code <= ord("z"):
        char = char.upper()
    lines = [[(int(p[0]), int(p[1])) for p in part.split()] for part in STROKES[char].split(",") if part]
    return lines + marks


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


def draw(code, ux, uy, pen):
    pad = int(pen) + 1
    above, below = int(uy * 2) + pad, int(uy * 1.4) + pad
    width, height = int(ux * 4) + 2 * pad, above + int(uy * 6 + .99) + below
    # Pillow interpolates the edges of the thick strokes in binary32.
    # Translate into one exponent interval so that rounding a half-pixel
    # crossing gives the same coverage with and without a fused multiply-add.
    offset = 1 << (width * SS).bit_length()
    image = Image.new("L", (offset + width * SS, height * SS), 0)
    d = ImageDraw.Draw(image)
    r = pen * SS / 2
    for line in lines_of(code):
        points = [(offset + (pad + x * ux) * SS, (above + y * uy) * SS) for x, y in line]
        if len(points) > 1:
            d.line(points, fill=255, width=round(pen * SS), joint="curve")
        for x, y in (points[0], points[-1]):
            d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    small = image.crop((offset, 0, image.width, image.height)).resize((width, height), Image.BOX)
    box = small.point(lambda v: 255 if v > 8 else 0).getbbox()
    if not box:
        return None
    crop = small.crop(box)
    return box[0] - pad, box[1] - above, crop.width, crop.height, [(v * 15 + 127) // 255 for v in crop.tobytes()]


def build():
    data = bytearray()
    tables = []
    for name, ux, uy, pen, advance in SIZES:
        glyphs = []
        for code in range(32, 127):
            got = draw(code, ux, uy, pen)
            if not got:
                glyphs.append((0, 0, 0, 0, 0))
                continue
            left, top, width, height, levels = got
            glyphs.append((len(data), left, top, width, height))
            data += rle(levels)
        tables.append((name, advance, round(uy * 6), glyphs))
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later */",
           "/* Generated by tools/kestrel/generate-assets.py from our own strokes. Do not edit. */", "",
           "struct kes_glyph { u16 at; signed char left, top; u8 width, height; };", ""]
    out.append("enum { " + ", ".join(f"KES_{n}" for n, *_ in tables) + ", KES_SIZES };")
    out.append("static const u8 kes_advance[KES_SIZES] = {" + ", ".join(str(a) for _, a, _, _ in tables) + "};")
    out.append("static const u8 kes_cap[KES_SIZES] = {" + ", ".join(str(c) for _, _, c, _ in tables) + "};")
    out.append("")
    out.append("static const struct kes_glyph kes_glyphs[KES_SIZES][95] = {")
    for name, _, _, glyphs in tables:
        out.append(f"    {{ /* {name} */")
        for i in range(0, len(glyphs), 4):
            out.append("        " + " ".join("{%d, %d, %d, %d, %d}," % g for g in glyphs[i:i + 4]))
        out.append("    },")
    out.append("};")
    out.append("")
    out.append("static const u8 kes_ink[] = {")
    for i in range(0, len(data), 20):
        out.append("    " + "".join(f"{b}," for b in data[i:i + 20]))
    out.append("};")
    assert len(data) < 65536, len(data)
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT} is stale; run tools/kestrel/generate-assets.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
