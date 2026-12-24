#!/usr/bin/env python3
"""Bowerbird's icons: our own drawings, 32x32 in sixteen colours.
usage: icons.py [SHEET.png]   writes launcher/bowerbird/icons.generated.h, and
a sheet to look at if it is named (that needs no more than Pillow, as drawing does)."""
import pathlib
import sys

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[2]
# 0 is transparent.
PALETTE = [None, 0x101018, 0xffffff, 0xdcdcdc, 0x808088, 0xd04040, 0xf0c030, 0x3050b0,
           0x70a0e0, 0x40a060, 0xc08040, 0x804820, 0x8050a0, 0x208890, 0xf8e8b0, 0x484850]
_, K, W, G, D, R, Y, B, L, N, O, U, P, T, C, S = range(16)


def box(d, xy, fill, line=K):
    d.rectangle(xy, fill=fill, outline=line)


def play(d):  # a game pad
    d.rounded_rectangle((1, 8, 30, 24), 7, fill=G, outline=K)
    d.line((4, 10, 27, 10), fill=W)
    d.line((5, 22, 26, 22), fill=D)
    d.rectangle((6, 14, 13, 16), fill=K)
    d.rectangle((8, 12, 11, 18), fill=K)
    d.rectangle((8, 14, 11, 16), fill=K)
    d.ellipse((22, 11, 26, 15), fill=R, outline=K)
    d.ellipse((18, 16, 22, 20), fill=Y, outline=K)


def listen(d):  # a cassette
    box(d, (1, 6, 30, 26), S)
    box(d, (4, 8, 27, 19), C)
    d.line((5, 10, 26, 10), fill=R)
    d.line((5, 11, 26, 11), fill=O)
    for x in (8, 19):
        d.ellipse((x, 13, x + 5, 18), fill=W, outline=K)
        d.point((x + 2, 15), fill=K)
        d.point((x + 3, 16), fill=K)
    d.line((13, 15, 18, 15), fill=D)
    d.polygon([(7, 26), (10, 21), (21, 21), (24, 26)], fill=D, outline=K)
    for x in (11, 20):
        d.point((x, 24), fill=K)


def read(d):  # an open book
    d.polygon([(1, 8), (15, 10), (16, 10), (30, 8), (30, 25), (16, 28), (15, 28), (1, 25)], fill=U, outline=K)
    d.polygon([(3, 6), (9, 5), (15, 8), (15, 25), (9, 22), (3, 23)], fill=W, outline=K)
    d.polygon([(28, 6), (22, 5), (16, 8), (16, 25), (22, 22), (28, 23)], fill=W, outline=K)
    for y in (10, 13, 16, 19):
        d.line((5, y - 1, 9, y - 1), fill=D)
        d.line((9, y - 1, 13, y), fill=D)
        d.line((18, y, 22, y - 1), fill=D)
        d.line((22, y - 1, 26, y - 1), fill=D)


def watch(d):  # a television
    d.line((10, 1, 15, 7), fill=K)
    d.line((22, 1, 17, 7), fill=K)
    box(d, (2, 7, 29, 27), O)
    d.line((3, 8, 28, 8), fill=C)
    d.rounded_rectangle((5, 10, 22, 24), 3, fill=L, outline=K)
    d.polygon([(6, 23), (12, 17), (16, 21), (19, 18), (21, 23)], fill=N)
    d.ellipse((16, 12, 19, 15), fill=Y)
    for y in (12, 17):
        d.ellipse((24, y, 27, y + 3), fill=G, outline=K)
    d.line((24, 23, 27, 23), fill=K)
    for x in (5, 24):
        box(d, (x, 28, x + 2, 30), S)


def create(d):  # a palette and a brush
    d.ellipse((1, 6, 27, 29), fill=C, outline=K)
    d.ellipse((17, 19, 22, 24), fill=0, outline=K)
    for x, y, c in ((5, 13, R), (10, 9, Y), (17, 9, N), (5, 20, B), (11, 23, P)):
        d.ellipse((x, y, x + 4, y + 4), fill=c, outline=K)
    d.line((15, 20, 29, 3), fill=K, width=4)
    d.line((17, 18, 29, 3), fill=O, width=2)
    d.polygon([(12, 24), (14, 18), (18, 21)], fill=D, outline=K)


def tools(d):  # a tool box
    d.rectangle((11, 4, 20, 9), outline=K)
    d.rectangle((12, 5, 19, 9), outline=D)
    box(d, (2, 9, 29, 27), R)
    d.line((3, 10, 28, 10), fill=O)
    box(d, (2, 14, 29, 18), D)
    d.line((3, 15, 28, 15), fill=G)
    for x in (7, 21):
        box(d, (x, 13, x + 3, 19), Y)
    d.line((3, 26, 28, 26), fill=U)


def recent(d):  # a clock
    d.ellipse((2, 2, 29, 29), fill=B, outline=K)
    d.ellipse((5, 5, 26, 26), fill=W, outline=K)
    for x, y in ((15, 7), (15, 23), (7, 15), (23, 15)):
        d.rectangle((x, y, x + 1, y + 1), fill=K)
    d.line((15, 16, 15, 9), fill=K, width=2)
    d.line((15, 16, 21, 19), fill=R, width=2)


def manage(d):  # a panel of sliders
    box(d, (2, 3, 29, 28), G)
    d.line((3, 4, 28, 4), fill=W)
    d.line((3, 4, 3, 27), fill=W)
    for x, y, c in ((7, 18, R), (15, 9, Y), (23, 14, N)):
        d.rectangle((x, 7, x + 1, 24), fill=S)
        box(d, (x - 3, y, x + 4, y + 3), c)


def quit_(d):  # a power button
    d.ellipse((2, 3, 29, 30), fill=D, outline=K)
    d.ellipse((2, 1, 29, 28), fill=G, outline=K)
    d.ellipse((6, 5, 25, 24), fill=R, outline=K)
    d.arc((10, 9, 21, 20), 310, 230, fill=W, width=2)
    d.rectangle((15, 7, 16, 14), fill=W)


def favorites(d):
    d.polygon([(16, 1), (20, 11), (30, 11), (22, 18), (25, 29), (16, 23), (7, 29), (10, 18), (2, 11), (12, 11)],
              fill=Y, outline=K)
    d.line((15, 6, 13, 12), fill=W)
    d.line((12, 13, 7, 13), fill=W)


def collections(d):  # three boxes
    for x, y, c in ((2, 17, B), (17, 17, N), (9, 4, R)):
        box(d, (x, y, x + 12, y + 11), c)
        box(d, (x + 3, y + 3, x + 9, y + 6), C)


def folder(d):
    d.polygon([(2, 9), (4, 6), (12, 6), (14, 9)], fill=Y, outline=K)
    box(d, (2, 9, 29, 26), Y)
    d.line((3, 10, 28, 10), fill=C)
    d.line((3, 25, 28, 25), fill=O)


def program(d):  # a small window
    box(d, (3, 5, 28, 27), W)
    box(d, (3, 5, 28, 10), B)
    d.rectangle((5, 7, 6, 8), fill=W)
    for y, x in ((14, 22), (18, 18), (22, 24)):
        d.line((6, y, x, y), fill=D, width=2)


def document(d):
    d.polygon([(6, 2), (20, 2), (26, 8), (26, 29), (6, 29)], fill=W, outline=K)
    d.polygon([(20, 2), (20, 8), (26, 8)], fill=G, outline=K)
    for y in (12, 16, 20, 24):
        d.line((9, y, 23, y), fill=D)


def game(d):  # a cartridge
    d.polygon([(5, 3), (26, 3), (26, 25), (24, 25), (24, 29), (7, 29), (7, 25), (5, 25)], fill=D, outline=K)
    box(d, (8, 6, 23, 19), L)
    d.polygon([(9, 18), (13, 12), (17, 16), (20, 13), (22, 18)], fill=N)
    d.ellipse((18, 8, 21, 11), fill=Y)
    for x in (10, 14, 18, 22):
        d.line((x, 26, x, 28), fill=Y)


def setting(d):  # one switch
    d.rounded_rectangle((3, 10, 28, 22), 6, fill=N, outline=K)
    d.ellipse((17, 9, 30, 23), fill=W, outline=K)
    d.arc((19, 11, 28, 21), 20, 160, fill=D)


def note(d):  # a plain fact
    d.ellipse((4, 4, 27, 27), fill=W, outline=K)
    d.rectangle((14, 9, 17, 12), fill=B)
    d.rectangle((14, 15, 17, 23), fill=B)


def search(d):  # a magnifier
    d.line((19, 19, 28, 28), fill=K, width=6)
    d.line((19, 19, 27, 27), fill=U, width=4)
    d.ellipse((3, 3, 22, 22), fill=G, outline=K)
    d.ellipse((6, 6, 19, 19), fill=L, outline=K)
    d.arc((8, 8, 17, 17), 180, 270, fill=W, width=2)


def bird(d):  # a bowerbird with a blue find in its beak
    d.polygon([(3, 27), (9, 17), (15, 20), (9, 26)], fill=S, outline=K)
    d.ellipse((8, 11, 24, 25), fill=B, outline=K)
    d.ellipse((15, 4, 27, 16), fill=B, outline=K)
    d.ellipse((10, 14, 20, 21), fill=P, outline=K)
    d.rectangle((21, 8, 22, 9), fill=W)
    d.point((22, 9), fill=K)
    d.polygon([(26, 10), (31, 12), (26, 13)], fill=Y, outline=K)
    d.line((13, 25, 12, 30), fill=O)
    d.line((18, 25, 19, 30), fill=O)


ICONS = [play, listen, read, watch, create, tools, recent, manage, quit_, favorites, collections,
         folder, program, document, game, setting, note, search, bird]


def draw(fn):
    image = Image.new("P", (32, 32), 0)
    fn(ImageDraw.Draw(image))
    return image


def main():
    rows = []
    for fn in ICONS:
        px = draw(fn).tobytes()
        rows.append([px[i] | px[i + 1] << 4 for i in range(0, 1024, 2)])
    names = [fn.__name__.rstrip("_").upper() for fn in ICONS]
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later */",
           "/* Generated by tools/bowerbird/icons.py. Our own drawings. */",
           "enum { " + ", ".join(f"BW_ICON_{n}" for n in names) + ", BW_ICONS };",
           "static const u32 bw_icon_colour[16] = {",
           "    " + ", ".join("0" if c is None else f"0x{c:06x}" for c in PALETTE) + ",", "};",
           "static const u8 bw_icon_bits[BW_ICONS][512] = {"]
    for name, row in zip(names, rows):
        out.append(f"    [BW_ICON_{name}] = {{")
        out += ["        " + " ".join(f"{v}," for v in row[i:i + 32]) for i in range(0, 512, 32)]
        out.append("    },")
    out.append("};")
    (ROOT / "launcher/bowerbird/icons.generated.h").write_text("\n".join(out) + "\n")
    if len(sys.argv) > 1:
        sheet = Image.new("RGB", (6 * 160, 3 * 160), (0, 128, 128))
        for i, fn in enumerate(ICONS):
            image = draw(fn)
            rgb = Image.new("RGB", (32, 32), (0, 128, 128))
            for y in range(32):
                for x in range(32):
                    c = PALETTE[image.getpixel((x, y))]
                    if c is not None:
                        rgb.putpixel((x, y), (c >> 16, c >> 8 & 255, c & 255))
            sheet.paste(rgb.resize((128, 128), Image.NEAREST), (i % 6 * 160 + 16, i // 6 * 160 + 16))
        sheet.save(sys.argv[1])


if __name__ == "__main__":
    main()
