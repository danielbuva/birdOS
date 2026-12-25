#!/usr/bin/env python3
"""Stopover's letters, made at build time: the faces printed on the flaps and the
small print around the board. The letters are Barlow Condensed (SIL Open Font
License, Barlow-OFL.txt); the two birds are drawn here and are our own.
Writes launcher/stopover/assets.generated.h; --check fails if it is stale."""
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/stopover/assets.generated.h"
CELL_W, CELL_H = 22, 38
SEAM = 19
# The drum: a space, ASCII, Latin-1, then what is not a letter.
CHARS = [chr(c) for c in range(32, 127)] + [chr(c) for c in range(160, 256)]
PERCHED, FLYING, ELLIPSIS = len(CHARS), len(CHARS) + 1, len(CHARS) + 2
SMALL = 17
UNIT = 8


def face(font, text):
    """One flap face: the letter's capitals sit across the seam."""
    cap = font.getbbox("H", anchor="ls")
    image = Image.new("L", (CELL_W * 3, CELL_H), 0)
    draw = ImageDraw.Draw(image)
    width = draw.textlength(text, font=font)
    baseline = SEAM - cap[1] // 2
    draw.text(((CELL_W * 3 - width) / 2, baseline), text, font=font, fill=255, anchor="ls")
    box = image.getbbox()
    if box and box[2] - box[0] > CELL_W - 2:  # too wide: narrow it
        ink = image.crop((box[0], 0, box[2], CELL_H)).resize((CELL_W - 2, CELL_H), Image.LANCZOS)
        out = Image.new("L", (CELL_W, CELL_H), 0)
        out.paste(ink, (1, 0))
        return out
    return image.crop((CELL_W, 0, CELL_W * 2, CELL_H))


def bird(flying):
    big = Image.new("L", (CELL_W * UNIT, CELL_H * UNIT), 0)
    draw = ImageDraw.Draw(big)

    def poly(*points):
        draw.polygon([(x * UNIT, y * UNIT) for x, y in points], fill=255)

    def oval(x0, y0, x1, y1, fill=255):
        draw.ellipse((x0 * UNIT, y0 * UNIT, x1 * UNIT, y1 * UNIT), fill=fill)

    if flying:  # two swept wings
        poly((1, 14), (6, 12), (10, 17), (11, 20), (8, 18), (4, 16))
        poly((21, 14), (16, 12), (12, 17), (11, 20), (14, 18), (18, 16))
        oval(9, 17, 13, 25)
        poly((10, 24), (8, 28), (11, 27), (14, 28), (12, 24))
    else:  # side on, on a wire
        oval(4, 14, 17, 25)
        oval(12, 9, 20, 17)
        poly((19, 11), (22, 13), (19, 14))
        poly((7, 17), (0, 26), (4, 27), (10, 23))
        oval(16, 11, 18, 13, fill=0)
        for x in (9, 13):
            poly((x, 24), (x + 1.4, 24), (x + 1.4, 30), (x, 30))
        poly((2, 30), (21, 30), (21, 31.4), (2, 31.4))
    return big.resize((CELL_W, CELL_H), Image.LANCZOS)


def table(name, data):
    lines = [f"static const u8 {name}[] = {{"]
    for i in range(0, len(data), 24):
        lines.append("    " + "".join(f"{b}," for b in data[i:i + 24]))
    lines.append("};")
    return "\n".join(lines)


def generate():
    flap = ImageFont.truetype(str(HERE / "BarlowCondensed-700.ttf"), 31)
    small = ImageFont.truetype(str(HERE / "BarlowCondensed-600.ttf"), SMALL)
    faces = bytearray()
    for char in CHARS:
        faces += face(flap, char if char.isprintable() else " ").tobytes()
    for image in (bird(False), bird(True), face(flap, "\u2026")):
        faces += image.tobytes()
    bits, glyphs = bytearray(), []
    ascent = small.getbbox("H", anchor="ls")[1]
    for char in CHARS:
        text = char if char.isprintable() else " "
        box = small.getbbox(text, anchor="ls")
        width, height = box[2] - box[0], box[3] - box[1]
        advance = round(small.getlength(text))
        if width <= 0 or height <= 0 or text.isspace():
            glyphs.append((0, 0, 0, 0, 0, advance))
            continue
        image = Image.new("L", (width, height), 0)
        ImageDraw.Draw(image).text((-box[0], -box[1]), text, font=small, fill=255, anchor="ls")
        glyphs.append((len(bits), width, height, box[0], box[1] - ascent, advance))
        bits += image.tobytes()
    out = ["/* SPDX-License-Identifier: OFL-1.1 */",
           "/* Made by tools/stopover/generate-assets.py. Do not edit. */",
           f"#define SP_CELL_W {CELL_W}", f"#define SP_CELL_H {CELL_H}", f"#define SP_SEAM {SEAM}",
           f"#define SP_PERCHED {PERCHED}U", f"#define SP_FLYING {FLYING}U",
           f"#define SP_ELLIPSIS {ELLIPSIS}U", f"#define SP_FACES {ELLIPSIS + 1}U",
           table("sp_faces", faces),
           "struct sp_glyph { u32 at; u8 width, height; signed char left, top; u8 advance; };",
           "static const struct sp_glyph sp_glyphs[] = {"]
    out += ["    {%d, %d, %d, %d, %d, %d}," % g for g in glyphs]
    out += ["};", table("sp_small_bits", bits), ""]
    return "\n".join(out)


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
