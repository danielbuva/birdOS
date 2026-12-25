#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Courser's letters, made at build time from Overpass (SIL Open Font License,
Overpass-OFL.txt; the two files here are @fontsource/overpass's Latin subset).
Writes launcher/courser/assets.generated.h; --check fails if it is stale."""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/courser/assets.generated.h"
SIZES = (("BIG", 30, 800), ("MID", 22, 600), ("SMALL", 16, 600), ("BADGE", 19, 800))
CODES = list(range(32, 127)) + list(range(160, 256))


def font_data():
    out = ["struct cr_glyph { unsigned int at; unsigned char width, height, advance; signed char left, top; };"]
    for name, size, weight in SIZES:
        font = ImageFont.truetype(str(HERE / f"overpass-latin-{weight}-normal.woff"), size,
                                  layout_engine=ImageFont.Layout.BASIC)
        ascent = font.getmetrics()[0]
        bits, table = bytearray(), []
        for code in CODES:
            char = chr(code)
            left, top, right, bottom = font.getbbox(char)
            width, height = max(0, right - left), max(0, bottom - top)
            advance = round(font.getlength(char))
            at = len(bits)
            if width and height and char.strip():
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-left, -top), char, font=font, fill=255)
                bits += image.tobytes()
            else:
                width = height = 0
            table.append(f"{{{at},{width},{height},{advance},{left},{top}}}")
        out.append(f"#define CR_{name}_ASCENT {ascent}")
        out.append(f"static const unsigned char cr_{name.lower()}_bits[{len(bits)}] = {{")
        for start in range(0, len(bits), 24):
            out.append("    " + ",".join(map(str, bits[start:start + 24])) + ",")
        out.append("};")
        out.append(f"static const struct cr_glyph cr_{name.lower()}_glyphs[{len(table)}] = {{")
        for start in range(0, len(table), 4):
            out.append("    " + ", ".join(table[start:start + 4]) + ",")
        out.append("};")
    return "\n".join(out)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--check", action="store_true")
    check = args.parse_args().check
    text = ("/* Made by tools/courser/generate-assets.py. Do not edit. */\n"
            "/* Letters: Overpass, SIL Open Font License (tools/courser/Overpass-OFL.txt). */\n\n"
            + font_data() + "\n")
    if check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run tools/courser/generate-assets.py")
        return
    OUT.write_text(text)


if __name__ == "__main__":
    main()
