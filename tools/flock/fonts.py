#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Letters for the looks that share launcher/flock/kit.h, made at build time from
the fonts in tools/flock/fonts (SIL Open Font License, Latin subsets from
@fontsource, unpacked from woff2). Writes launcher/NAME/assets.generated.h in the
glyph layout of the shared drawing code. usage: fonts.py [--check] [NAME...]"""
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ALL = list(range(32, 127)) + list(range(160, 256))

# look: (name, pixels, font, only these characters or None)
LOOKS = {
    "egret": (("giant", 250, "archivo-black-400", "0123456789"),
              ("head", 62, "archivo-black-400", None),
              ("title", 38, "archivo-black-400", None),
              ("text", 26, "space-grotesk-700", None),
              ("note", 19, "space-grotesk-500", None)),
    "heron": (("title", 34, "eb-garamond-500", None),
              ("text", 27, "eb-garamond-500", None),
              ("note", 21, "eb-garamond-500", None)),
    "lark": (("title", 24, "ibm-plex-mono-500", None),
             ("text", 21, "ibm-plex-mono-500", None),
             ("note", 17, "ibm-plex-mono-500", None),
             ("clock", 36, "ibm-plex-mono-500", None),
             ("tiny", 13, "ibm-plex-mono-500", None)),
    "siskin": (("title", 27, "ibm-plex-mono-500", None),
               ("text", 22, "ibm-plex-mono-500", None),
               ("note", 19, "ibm-plex-mono-500", None)),
    "toucan": (("huge", 104, "archivo-black-400", "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-&'!?.: "),
               ("title", 34, "archivo-black-400", None),
               ("text", 22, "archivo-black-400", None),
               ("note", 18, "space-grotesk-700", None)),
    "merlin": (("title", 26, "ibm-plex-mono-500", None),
               ("text", 19, "ibm-plex-mono-500", None),
               ("note", 15, "ibm-plex-mono-500", None),
               ("lcd", 22, "silkscreen-400", None)),
    "puffin": (("title", 26, "nunito-800", None),
               ("text", 21, "nunito-800", None),
               ("note", 17, "nunito-800", None)),
    "avocet": (("title", 48, "ibm-plex-mono-500", None),
               ("text", 27, "ibm-plex-mono-500", None),
               ("note", 20, "ibm-plex-mono-500", None)),
    "cormorant": (("big", 39, "silkscreen-400", None),
                  ("name", 30, "silkscreen-400", None),
                  ("text", 24, "silkscreen-400", None),
                  ("note", 18, "silkscreen-400", None)),
    "oriole": (("title", 54, "eb-garamond-500", None),
               ("name", 39, "eb-garamond-500", None),
               ("text", 21, "ibm-plex-mono-500", None),
               ("note", 27, "eb-garamond-500", None)),
    "sandpiper": (("title", 36, "eb-garamond-500", None),
                  ("text", 26, "eb-garamond-500", None),
                  ("note", 20, "eb-garamond-500", None)),
    "pipit": (("big", 30, "nunito-800", None),
              ("text", 20, "nunito-800", None)),
    "plover": (("big", 44, "nunito-800", None),
               ("title", 28, "nunito-800", None),
               ("note", 19, "nunito-800", None)),
}


def font_data(look, spec):
    out = []
    for name, size, face, only in spec:
        font = ImageFont.truetype(str(HERE / "fonts" / f"{face}.ttf"), size,
                                  layout_engine=ImageFont.Layout.BASIC)
        ascent = font.getmetrics()[0]
        bits, table = bytearray(), []
        for code in ALL:
            char = chr(code)
            left, top, right, bottom = font.getbbox(char)
            width, height = max(0, right - left), max(0, bottom - top)
            advance = min(255, round(font.getlength(char)))
            at = len(bits)
            if width and height and char.strip() and (only is None or char in only):
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-left, -top), char, font=font, fill=255)
                bits += image.tobytes()
            else:
                width = height = 0
            table.append(f"{{{at},{width},{height},{advance},{left},{min(127, top)}}}")
        tag = f"{look}_{name}"
        out.append(f"static const unsigned char {tag}_bits[{len(bits)}] = {{")
        for start in range(0, len(bits), 32):
            out.append("    " + ",".join(map(str, bits[start:start + 32])) + ",")
        out.append("};")
        out.append(f"static const struct xmb_glyph {tag}_glyphs[{len(table)}] = {{")
        for start in range(0, len(table), 4):
            out.append("    " + ", ".join(table[start:start + 4]) + ",")
        out.append("};")
        out.append(f"static const struct ink_font {tag} = {{{tag}_glyphs, {tag}_bits, {ascent}, 2}};")
    return "\n".join(out)


def main():
    check = "--check" in sys.argv
    for look in [a for a in sys.argv[1:] if a != "--check"] or LOOKS:
        spec = LOOKS[look]
        faces = sorted({face.rsplit("-", 1)[0] for _, _, face, _ in spec})
        text = ("/* Made by tools/flock/fonts.py. Do not edit. */\n"
                f"/* Letters: {', '.join(faces)}, SIL Open Font License (tools/flock/fonts). */\n\n"
                + font_data(look, spec) + "\n")
        out = ROOT / "launcher" / look / "assets.generated.h"
        if check:
            if not out.exists() or out.read_text() != text:
                sys.exit(f"{out} is stale: run tools/flock/fonts.py {look}")
            continue
        out.parent.mkdir(exist_ok=True)
        out.write_text(text)


if __name__ == "__main__":
    main()
