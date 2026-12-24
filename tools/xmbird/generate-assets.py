#!/usr/bin/env python3
"""xmbird's icons, letters and sine table, made at build time.

The icons are drawn here from plain shapes: they are our own, not Sony's and not
another set's. The letters are M PLUS 1p (SIL Open Font License, MPLUS1p-OFL.txt).
Writes launcher/xmbird/assets.generated.h; --check fails if it is stale."""
import argparse
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/xmbird/assets.generated.h"
UNIT = 4            # drawing is done on a 256 grid, then shrunk to 64
ICON = 64
SIZES = (("BIG", 25), ("MID", 20), ("SMALL", 15))
CODES = list(range(32, 127)) + list(range(160, 256))


class Pen:
    def __init__(self):
        self.image = Image.new("L", (256, 256), 0)
        self.draw = ImageDraw.Draw(self.image)

    def rect(self, x0, y0, x1, y1, radius=0, fill=255, width=0):
        if width:
            self.draw.rounded_rectangle((x0, y0, x1, y1), radius, outline=fill, width=width)
        else:
            self.draw.rounded_rectangle((x0, y0, x1, y1), radius, fill=fill)

    def disc(self, x, y, r, fill=255, width=0):
        box = (x - r, y - r, x + r, y + r)
        if width:
            self.draw.ellipse(box, outline=fill, width=width)
        else:
            self.draw.ellipse(box, fill=fill)

    def poly(self, *points, fill=255):
        self.draw.polygon(points, fill=fill)

    def line(self, *points, width=20, fill=255):
        self.draw.line(points, fill=fill, width=width, joint="curve")
        for x, y in (points[0], points[-1]):
            self.disc(x, y, width / 2, fill)

    def arc(self, x, y, r, start, end, width):
        self.draw.arc((x - r, y - r, x + r, y + r), start, end, fill=255, width=width)


def play(p):
    p.rect(20, 76, 236, 190, 56)
    p.line((78, 108), (78, 158), width=20, fill=0)
    p.line((53, 133), (103, 133), width=20, fill=0)
    p.disc(180, 115, 15, 0)
    p.disc(158, 150, 15, 0)


def listen(p):
    p.disc(72, 192, 36)
    p.disc(182, 170, 36)
    p.rect(88, 56, 108, 192)
    p.rect(198, 34, 218, 170)
    p.poly((88, 56), (218, 30), (218, 76), (88, 102))


def read(p):
    p.poly((24, 54), (122, 74), (122, 216), (24, 192))
    p.poly((232, 54), (134, 74), (134, 216), (232, 192))
    for y in (100, 132, 164):
        p.line((48, y - 12), (100, y), width=9, fill=0)
        p.line((208, y - 12), (156, y), width=9, fill=0)


def watch(p):
    p.rect(30, 56, 226, 200, 18)
    for x in range(48, 216, 36):
        p.rect(x, 68, x + 18, 86, 4, 0)
        p.rect(x, 170, x + 18, 188, 4, 0)
    p.poly((104, 102), (104, 154), (160, 128), fill=0)


def create(p):
    p.poly((168, 36), (220, 88), (106, 202), (54, 150))
    p.poly((46, 162), (94, 210), (30, 228))
    p.line((148, 58), (198, 108), width=9, fill=0)


def tools(p):
    p.rect(24, 90, 232, 208, 18)
    p.rect(86, 50, 170, 110, 14, width=18)
    p.rect(24, 134, 232, 146, 0, 0)
    p.rect(108, 122, 148, 162, 6)


def clock(p):
    p.disc(128, 128, 100, width=20)
    p.line((128, 68), (128, 130), (172, 156), width=18)


def sliders(p):
    for y, x in ((66, 164), (128, 88), (190, 146)):
        p.line((34, y), (222, y), width=16)
        p.disc(x, y, 30, 0)
        p.disc(x, y, 22)


def power(p):
    p.arc(128, 136, 90, -55, 235, 22)
    p.line((128, 30), (128, 118), width=22)


def star(p):
    points = []
    for i in range(10):
        r = 108 if not i % 2 else 46
        a = math.radians(-90 + i * 36)
        points.append((128 + r * math.cos(a), 136 + r * math.sin(a)))
    p.poly(*points)


def stack(p):
    p.rect(62, 34, 222, 168, 16, width=14)
    p.rect(30, 66, 196, 222, 16, 0)
    p.rect(38, 74, 188, 214, 14)


def folder(p):
    p.poly((28, 62), (102, 62), (124, 88), (28, 88))
    p.rect(28, 80, 228, 204, 14)
    p.rect(28, 102, 228, 110, 0, 0)


def game(p):
    p.rect(52, 30, 204, 226, 18)
    p.rect(74, 54, 182, 140, 8, 0)
    p.disc(128, 97, 20)
    for x in (84, 114, 144):
        p.rect(x, 178, x + 18, 226, 0, 0)


def song(p):
    p.disc(128, 128, 102)
    p.disc(128, 128, 34, 0)
    p.disc(128, 128, 12)
    p.arc(128, 128, 68, 200, 290, 10)


def page(p):
    p.poly((54, 26), (158, 26), (206, 74), (206, 230), (54, 230))
    p.poly((158, 26), (158, 74), (206, 74), fill=0)
    p.poly((162, 40), (162, 70), (192, 70))
    for y in (112, 144, 176):
        p.line((86, y), (174, y), width=11, fill=0)


def app(p):
    for x in (38, 138):
        for y in (38, 138):
            p.rect(x, y, x + 80, y + 80, 18)


def wrench(p):
    p.line((62, 196), (150, 108), width=44)
    p.disc(172, 84, 56)
    p.poly((172, 84), (182, 12), (244, 74), fill=0)
    p.disc(62, 196, 12, 0)


def info(p):
    p.disc(128, 128, 104)
    p.disc(128, 76, 17, 0)
    p.line((128, 116), (128, 188), width=30, fill=0)


def moon(p):
    p.disc(128, 128, 98)
    p.disc(174, 92, 80, 0)


def restart(p):
    p.arc(128, 132, 88, -20, 280, 22)
    p.poly((134, 6), (200, 50), (130, 90))


def search(p):
    p.disc(108, 108, 70, width=24)
    p.line((162, 162), (214, 214), width=30)


def wifi(p):
    for r in (150, 104, 58):
        p.arc(128, 200, r, 225, 315, 20)
    p.disc(128, 196, 18)


def bluetooth(p):
    p.line((72, 82), (180, 176), (128, 224), (128, 32), (180, 80), (72, 174), width=18)


def users(p):
    for x, y, s in ((162, 86, .8), (100, 100, 1.0)):
        p.disc(x, y - 6 * s, 40 * s + 8, 0)
        p.disc(x, y - 6 * s, 40 * s)
        p.rect(x - 66 * s, y + 46 * s, x + 66 * s, y + 122 * s, 36 * s)


def battery(p):
    p.rect(26, 80, 212, 176, 16, width=16)
    p.rect(214, 108, 236, 148, 6)
    p.rect(52, 104, 148, 152, 4)


def screen(p):
    p.rect(24, 48, 232, 180, 14, width=18)
    p.rect(84, 204, 172, 222, 8)
    p.rect(116, 180, 140, 208)


def globe(p):
    p.disc(128, 128, 100, width=15)
    p.draw.ellipse((80, 28, 176, 228), outline=255, width=13)
    p.line((30, 128), (226, 128), width=13)
    p.line((50, 74), (206, 74), width=11)
    p.line((50, 182), (206, 182), width=11)


def lock(p):
    p.arc(128, 100, 58, 180, 360, 22)
    p.rect(70, 100, 92, 130)
    p.rect(164, 100, 186, 130)
    p.rect(48, 118, 208, 224, 16)
    p.disc(128, 162, 15, 0)
    p.rect(121, 162, 135, 196, 0, 0)


def system(p):
    p.rect(62, 22, 194, 234, 22)
    p.rect(80, 42, 176, 124, 6, 0)
    p.line((102, 154), (102, 190), width=12, fill=0)
    p.line((84, 172), (120, 172), width=12, fill=0)
    p.disc(164, 162, 11, 0)
    p.disc(146, 190, 11, 0)


def card(p):
    p.poly((62, 26), (162, 26), (204, 70), (204, 230), (62, 230))
    for x in (82, 108, 134):
        p.rect(x, 44, x + 14, 92, 0, 0)


def download(p):
    p.line((128, 32), (128, 148), width=26)
    p.poly((70, 104), (186, 104), (128, 172))
    p.line((44, 180), (44, 214), (212, 214), (212, 180), width=20)


def palette(p):
    p.disc(128, 128, 102)
    for x, y in ((80, 100), (120, 68), (170, 84), (82, 156)):
        p.disc(x, y, 17, 0)
    p.disc(178, 176, 38, 0)


ICONS = (play, listen, read, watch, create, tools, clock, sliders, power, star, stack, folder,
         game, song, page, app, wrench, info, moon, restart, search, wifi, bluetooth, users,
         battery, screen, globe, lock, system, card, download, palette)


def render():
    out = ["/* Generated by tools/xmbird/generate-assets.py. Do not edit.",
           " * Icons: our own, GPL-2.0-or-later. Letters: M PLUS 1p, SIL OFL 1.1. */",
           "#ifndef XMBIRD_ASSETS_H", "#define XMBIRD_ASSETS_H", ""]

    def array(kind, name, values, per=24):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    for i, icon in enumerate(ICONS):
        out.append(f"#define XI_{icon.__name__.upper()} {i}U")
    out.append(f"#define XMB_ICON_SIZE {ICON}")
    data = []
    for icon in ICONS:
        pen = Pen()
        icon(pen)
        data += pen.image.resize((ICON, ICON), Image.LANCZOS).tobytes()
    array("unsigned char", "xmb_icons", data)
    half = []
    for i in range(len(ICONS)):
        image = Image.frombytes("L", (ICON, ICON), bytes(data[i * ICON * ICON:(i + 1) * ICON * ICON]))
        half += image.resize((ICON // 2, ICON // 2), Image.BOX).tobytes()
    array("unsigned char", "xmb_icons_half", half)
    out.append("")
    out.append("struct xmb_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, size in SIZES:
        font = ImageFont.truetype(str(HERE / "MPLUS1p-Regular.ttf"), size)
        glyphs, bits = [], []
        ascent = font.getmetrics()[0]
        for code in CODES:
            char = chr(code)
            box = font.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            if width and height:
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-box[0], -box[1]), char, font=font, fill=255)
                pixels = image.tobytes()
            else:
                pixels = b""
            glyphs.append("{%d,%d,%d,%d,%d,%d}" % (len(bits), width, height,
                                                   round(font.getlength(char)), box[0], box[1]))
            bits += pixels
        out.append(f"#define XMB_{name}_ASCENT {ascent}")
        array("unsigned char", f"xmb_{name.lower()}_bits", bits)
        array("struct xmb_glyph", f"xmb_{name.lower()}_glyphs", glyphs, 8)
    array("short", "xmb_sine", [round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(1024)], 16)
    out += ["", "#endif", ""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    text = render()
    if parser.parse_args().check:
        sys.exit(0 if OUT.is_file() and OUT.read_text() == text else "stale: " + str(OUT))
    OUT.write_text(text)


if __name__ == "__main__":
    main()
