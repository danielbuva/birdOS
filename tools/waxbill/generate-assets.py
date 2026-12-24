#!/usr/bin/env python3
"""Waxbill's icons and letters, drawn once at build time.

Eight icons come from GamePal by vacarotti (CC0, art/LICENSE-CC0.txt), cut out
of the theme's pictures as they are: art/*.png, plum-black ink with crimson
accents on the theme's grey. Three that GamePal has no row for (listen, watch,
create) are drawn here in the same manner. The letters are Quicksand Bold (SIL
Open Font License, ../tanager/Quicksand-OFL.txt). Writes
launcher/waxbill/assets.generated.h; --check fails if it is stale. Needs Pillow."""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/waxbill/assets.generated.h"
FACE = str(HERE.parent / "tanager/Quicksand-Bold.ttf")
ACCENTS = "ÁÀÂÃÉÊÍÓÔÕÚÑÇÈÌÒÙÄÖÜËÎÏÛ"
SIZES = [("L", 24), ("M", 20), ("S", 15)]  # name, cap height in pixels
ICONS = ["play", "listen", "read", "watch", "create", "tools", "recent", "manage", "sleep", "restart", "star"]
SIDE = 96
PAPER, INK, ACCENT = (216, 211, 213), (35, 0, 18), (181, 11, 80)


def char_of(code):
    if ord("a") <= code < ord("a") + len(ACCENTS):
        return ACCENTS[code - ord("a")]
    return chr(code)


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


def split(image):
    """A picture on the theme's paper, as how much ink and how much accent."""
    layers = ([0] * (SIDE * SIDE), [0] * (SIDE * SIDE))
    rgb = image.tobytes()
    for at in range(SIDE * SIDE):
        pixel = rgb[at * 3:at * 3 + 3]
        best = None
        for which, colour in enumerate((INK, ACCENT)):
            way = [PAPER[i] - colour[i] for i in range(3)]
            seen = [PAPER[i] - pixel[i] for i in range(3)]
            share = max(0.0, min(1.0, sum(a * b for a, b in zip(seen, way)) / sum(a * a for a in way)))
            miss = sum((seen[i] - share * way[i]) ** 2 for i in range(3))
            if best is None or miss < best[0]:
                best = (miss, which, share)
        layers[best[1]][at] = int(best[2] * 15 + 0.5)
    return layers


def drawn(name):
    """Listen, watch and create, four times too large and then shrunk."""
    k = 4
    image = Image.new("RGB", (SIDE * k, SIDE * k), PAPER)
    d = ImageDraw.Draw(image)
    w = 7 * k

    def line(points, fill=INK, width=w):
        points = [(x * k, y * k) for x, y in points]
        d.line(points, fill=fill, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            d.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=fill)

    def box(x0, y0, x1, y1, radius):
        d.rounded_rectangle((x0 * k - w / 2, y0 * k - w / 2, x1 * k + w / 2, y1 * k + w / 2),
                            radius * k + w / 2, outline=INK, width=w)

    def dot(x, y, r, fill=ACCENT):
        d.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=fill)

    def smile(x, y):
        d.arc(((x - 9) * k, (y - 10) * k, (x + 9) * k, (y + 6) * k), 30, 150, fill=ACCENT, width=5 * k)

    if name == "listen":  # headphones round a face
        d.arc((13 * k, 10 * k, 83 * k, 90 * k), 180, 360, fill=INK, width=w)
        line([(16.5, 50), (16.5, 58)])
        line([(79.5, 50), (79.5, 58)])
        box(14, 58, 25, 78, 5)
        box(71, 58, 82, 78, 5)
        dot(39, 50, 4.2)
        dot(57, 50, 4.2)
        smile(48, 62)
    elif name == "watch":  # a small television
        line([(34, 10), (48, 25), (62, 10)])
        box(12, 29, 84, 80, 9)
        dot(37, 49, 4.2)
        dot(59, 49, 4.2)
        smile(48, 62)
    else:  # create: a pencil and a spark
        line([(20, 76), (23, 61), (62, 22), (74, 34), (35, 73), (20, 76)])
        line([(53, 31), (65, 43)])
        line([(26, 63), (33, 70)], ACCENT, 5 * k)
        line([(73, 60), (73, 76)], ACCENT, 5 * k)
        line([(65, 68), (81, 68)], ACCENT, 5 * k)
    return image.resize((SIDE, SIDE), Image.LANCZOS)


def font_for(cap):
    size = cap
    while True:
        font = ImageFont.truetype(FACE, size)
        if -font.getbbox("H", anchor="ls")[1] >= cap:
            return font
        size += 1


def table(name, data, width=20):
    out = [f"static const u8 {name}[] = {{"]
    for i in range(0, len(data), width):
        out.append("    " + "".join(f"{b}," for b in data[i:i + width]))
    return out + ["};"]


def build():
    data = bytearray()
    tables = []
    for name, cap in SIZES:
        font = font_for(cap)
        glyphs = []
        for code in range(32, 127):
            if code == 96 or ord("a") + len(ACCENTS) <= code < 123:
                glyphs.append((0, 0, 0, 0, 0, 0))
                continue
            char = char_of(code)
            advance = round(font.getlength(char))
            left, top, right, bottom = font.getbbox(char, anchor="ls")
            width, height = right - left, bottom - top
            if width <= 0 or height <= 0:
                glyphs.append((0, advance, 0, 0, 0, 0))
                continue
            image = Image.new("L", (width, height), 0)
            ImageDraw.Draw(image).text((-left, -top), char, font=font, fill=255, anchor="ls")
            levels = [(v * 3 + 127) // 255 * 5 for v in image.tobytes()]
            glyphs.append((len(data), advance, left, top + cap, width, height))
            data += rle(levels)
        tables.append((name, cap, glyphs))
    ink = bytearray()
    at = []
    for name in ICONS:
        path = HERE / "art" / (name + ".png")
        image = Image.open(path).convert("RGB") if path.exists() else drawn(name)
        where = []
        for layer in split(image):
            where.append(len(ink))
            ink += rle(layer)
        at.append(where)
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later */",
           "/* Generated by tools/waxbill/generate-assets.py. Icons: GamePal by vacarotti (CC0),",
           " * and ours. Letters: Quicksand Bold (SIL Open Font License 1.1). Do not edit. */", "",
           "struct wx_glyph { u32 at; u16 advance; short left, top; u16 width, height; };", ""]
    out.append("enum { " + ", ".join(f"WX_{n}" for n, _, _ in tables) + ", WX_SIZES };")
    out.append("static const u8 wx_cap[WX_SIZES] = {" + ", ".join(str(c) for _, c, _ in tables) + "};")
    out.append("enum { " + ", ".join(f"WX_ICON_{n.upper()}" for n in ICONS) + ", WX_ICONS };")
    out.append(f"#define WX_ICON {SIDE}")
    out.append("")
    out.append("static const struct wx_glyph wx_glyphs[WX_SIZES][95] = {")
    for name, _, glyphs in tables:
        out.append(f"    {{ /* {name} */")
        for i in range(0, len(glyphs), 3):
            out.append("        " + " ".join("{%d, %d, %d, %d, %d, %d}," % g for g in glyphs[i:i + 3]))
        out.append("    },")
    out.append("};")
    out.append("")
    out += table("wx_ink", data)
    out.append("")
    out.append("/* Each icon's ink, then its accent: where in wx_icon_ink they start. */")
    out.append("static const u16 wx_icon_at[WX_ICONS][2] = {")
    out += ["    {%d, %d}," % (a, b) for a, b in at]
    out.append("};")
    out += table("wx_icon_ink", ink)
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            print(f"{OUT} is stale; run tools/waxbill/generate-assets.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT} ({len(text)} characters)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
