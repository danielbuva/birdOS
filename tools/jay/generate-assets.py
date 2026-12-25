#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Jay's letters, made at build time from Lora (SIL Open Font License,
OFL-Lora.txt; the three files here are @fontsource/lora's Latin subset, as
tools/linnet has them). Writes launcher/jay/assets.generated.h, in the glyph
layout of the shared drawing code; --check fails if it is stale."""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/jay/assets.generated.h"
SIZES = (("MAST", 46, "600-normal"), ("HEAD", 29, "600-normal"), ("TEXT", 21, "400-normal"),
         ("NOTE", 16, "400-italic"))
CODES = list(range(32, 127)) + list(range(160, 256))


def font_data():
    out = []
    for name, size, face in SIZES:
        font = ImageFont.truetype(str(HERE / f"lora-latin-{face}.woff"), size,
                                  layout_engine=ImageFont.Layout.BASIC)
        ascent = font.getmetrics()[0]
        bits, table = bytearray(), []
        for code in CODES:
            char = chr(code)
            left, top, right, bottom = font.getbbox(char)
            width, height = max(0, right - left), max(0, bottom - top)
            advance = round(font.getlength(char))
            at = len(bits)
            # The big size only titles English words; accents are not drawn in it.
            if width and height and char.strip() and (name != "MAST" or code < 127):
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-left, -top), char, font=font, fill=255)
                bits += image.tobytes()
            else:
                width = height = 0
            table.append(f"{{{at},{width},{height},{advance},{left},{top}}}")
        out.append(f"#define JAY_{name}_ASCENT {ascent}")
        out.append(f"static const unsigned char jay_{name.lower()}_bits[{len(bits)}] = {{")
        for start in range(0, len(bits), 24):
            out.append("    " + ",".join(map(str, bits[start:start + 24])) + ",")
        out.append("};")
        out.append(f"static const struct xmb_glyph jay_{name.lower()}_glyphs[{len(table)}] = {{")
        for start in range(0, len(table), 4):
            out.append("    " + ", ".join(table[start:start + 4]) + ",")
        out.append("};")
    return "\n".join(out)


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--check", action="store_true")
    check = args.parse_args().check
    text = ("/* Made by tools/jay/generate-assets.py. Do not edit. */\n"
            "/* Letters: Lora, SIL Open Font License (tools/jay/OFL-Lora.txt). */\n\n"
            + font_data() + "\n")
    if check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"{OUT} is stale: run tools/jay/generate-assets.py")
        return
    OUT.write_text(text)


if __name__ == "__main__":
    main()
