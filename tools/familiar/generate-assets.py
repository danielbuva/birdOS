#!/usr/bin/env python3
"""Familiar's pictures and letters, made at build time.

Every picture is drawn here from plain shapes. None is Anbernic's or a copy of
one of theirs, and no console maker's logo is on any of them. The letters are
M PLUS 1p (SIL Open Font License, tools/xmbird/MPLUS1p-OFL.txt).
Writes launcher/familiar/assets.generated.h; --check fails if it is stale."""
import argparse
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "launcher/familiar/assets.generated.h"
FONT = ROOT / "tools/xmbird/MPLUS1p-Regular.ttf"
UP = 4
BIG = (144, 150)    # a root on the main page
CARD = (112, 80)    # a system's card
SMALL = 24          # a list row's mark
CODES = list(range(32, 127)) + list(range(160, 256))
SIZES = (("BIG", 27), ("MID", 22), ("SMALL", 18))

WHITE = (244, 242, 236)
INK = (38, 36, 42)
GREY = (128, 126, 132)
SILVER = (196, 196, 202)
DARK = (58, 56, 64)
RED = (222, 72, 66)
ORANGE = (240, 146, 52)
YELLOW = (250, 204, 62)
GREEN = (80, 178, 104)
TEAL = (44, 166, 168)
BLUE = (64, 128, 222)
PURPLE = (124, 92, 196)
PINK = (232, 106, 150)
BROWN = (150, 108, 74)


class Pen:
    def __init__(self, w, h):
        self.size = (w, h)
        self.image = Image.new("RGBA", (w * UP, h * UP), (0, 0, 0, 0))
        self.draw = ImageDraw.Draw(self.image)

    def box(self, x0, y0, x1, y1, fill, radius=0, line=None, width=0):
        self.draw.rounded_rectangle((x0 * UP, y0 * UP, x1 * UP, y1 * UP), radius * UP, fill=fill,
                                    outline=line, width=width * UP)

    def disc(self, x, y, r, fill, line=None, width=0):
        self.draw.ellipse(((x - r) * UP, (y - r) * UP, (x + r) * UP, (y + r) * UP), fill=fill,
                          outline=line, width=width * UP)

    def poly(self, fill, *points):
        self.draw.polygon([(x * UP, y * UP) for x, y in points], fill=fill)

    def line(self, fill, width, *points):
        self.draw.line([(x * UP, y * UP) for x, y in points], fill=fill, width=int(width * UP), joint="curve")
        for x, y in (points[0], points[-1]):
            self.disc(x, y, width / 2, fill)

    def done(self):
        return self.image.resize(self.size, Image.LANCZOS)


def cross(p, x, y, r, t, fill):
    p.box(x - r, y - t, x + r, y + t, fill, 2)
    p.box(x - t, y - r, x + t, y + r, fill, 2)


def star(p, x, y, r, fill):
    points = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        d = r if i % 2 == 0 else r * 0.46
        points.append((x + d * math.cos(a), y + d * math.sin(a)))
    p.poly(fill, *points)


# ---- the main page: one picture for each root ----

def play(p):  # a folding handheld, open
    p.box(24, 4, 120, 74, TEAL, 10)
    p.box(34, 12, 110, 66, INK, 3)
    p.box(38, 16, 106, 62, (118, 196, 232))
    p.poly((96, 186, 96), (38, 62), (60, 38), (78, 56), (90, 46), (106, 62))
    p.disc(90, 28, 7, YELLOW)
    p.box(32, 72, 112, 80, (30, 118, 122), 3)
    p.box(24, 78, 120, 146, TEAL, 10)
    cross(p, 48, 104, 14, 5, INK)
    for x, y, c in ((96, 92, BLUE), (108, 104, RED), (84, 104, GREEN), (96, 116, YELLOW)):
        p.disc(x, y, 6.5, c)
    p.box(56, 128, 68, 134, INK, 3)
    p.box(76, 128, 88, 134, INK, 3)


def listen(p):  # headphones
    p.draw.arc((22 * UP, 14 * UP, 122 * UP, 134 * UP), 180, 360, fill=PINK, width=13 * UP)
    p.box(18, 68, 50, 132, PINK, 14)
    p.box(94, 68, 126, 132, PINK, 14)
    p.box(44, 76, 56, 124, DARK, 5)
    p.box(88, 76, 100, 124, DARK, 5)
    p.disc(64, 108, 7, WHITE)
    p.line(WHITE, 4, (70, 108), (70, 82), (84, 86))


def read(p):  # an open book
    p.poly(ORANGE, (10, 38), (72, 52), (134, 38), (134, 128), (72, 142), (10, 128))
    p.poly(WHITE, (18, 30), (70, 46), (70, 130), (18, 116))
    p.poly((226, 222, 212), (74, 46), (126, 30), (126, 116), (74, 130))
    for i in range(4):
        p.line(GREY, 3, (28, 52 + 16 * i), (60, 61 + 16 * i))
        p.line(GREY, 3, (84, 61 + 16 * i), (116, 52 + 16 * i))
    p.poly(RED, (102, 36), (114, 33), (114, 72), (108, 64), (102, 76))


def watch(p):  # a small television
    p.line(SILVER, 4, (50, 12), (72, 40), (100, 8))
    p.box(10, 38, 134, 132, BROWN, 14)
    p.box(20, 48, 100, 122, INK, 9)
    p.box(25, 53, 95, 117, (92, 150, 214), 6)
    p.poly(WHITE, (50, 68), (50, 102), (78, 85))
    p.disc(117, 66, 8, SILVER)
    p.disc(117, 90, 8, SILVER)
    p.box(108, 106, 126, 118, (110, 76, 52), 2)
    p.line(DARK, 8, (32, 132), (26, 144))
    p.line(DARK, 8, (112, 132), (118, 144))


def create(p):  # a palette and a brush
    p.disc(66, 82, 56, (214, 172, 118))
    p.disc(88, 104, 14, (0, 0, 0, 0))
    for x, y, c in ((38, 62, RED), (64, 46, YELLOW), (92, 58, GREEN), (36, 96, BLUE), (56, 118, PURPLE)):
        p.disc(x, y, 11, c)
    p.line(DARK, 9, (78, 100), (122, 40))
    p.line(SILVER, 11, (116, 48), (122, 40))
    p.poly(ORANGE, (118, 34), (136, 10), (130, 44))


def tools(p):  # a wrench and a screwdriver
    p.line(YELLOW, 18, (34, 122), (58, 98))
    p.line(SILVER, 8, (62, 94), (112, 44))
    p.poly(SILVER, (108, 38), (124, 22), (132, 30), (118, 48))
    p.line(TEAL, 18, (104, 116), (58, 70))
    p.disc(48, 58, 28, TEAL)
    p.poly((0, 0, 0, 0), (22, 14), (66, 14), (50, 56), (38, 58), (8, 30))
    p.disc(104, 116, 6, WHITE)


def recent(p):  # a clock
    p.disc(72, 80, 62, BLUE)
    p.disc(72, 80, 50, WHITE)
    for i in range(12):
        a = i * math.pi / 6
        p.disc(72 + 42 * math.sin(a), 80 - 42 * math.cos(a), 2.5 if i % 3 else 4, GREY)
    p.line(INK, 7, (72, 80), (72, 50))
    p.line(INK, 7, (72, 80), (94, 94))
    p.disc(72, 80, 6, RED)


def manage(p):  # three sliders
    p.box(12, 18, 132, 138, PURPLE, 20)
    for y, x, c in ((48, 92, YELLOW), (78, 52, WHITE), (108, 76, ORANGE)):
        p.line((78, 56, 132), 8, (30, y), (114, y))
        p.line(SILVER, 8, (30, y), (x, y))
        p.disc(x, y, 12, c)


def quit_(p):  # the power mark
    p.disc(72, 80, 62, RED)
    p.draw.arc((36 * UP, 46 * UP, 108 * UP, 118 * UP), -55, 235, fill=WHITE, width=12 * UP)
    p.line(WHITE, 12, (72, 34), (72, 76))


def games(p):  # a gamepad, for a tile that is none of the roots
    p.box(10, 44, 134, 112, GREEN, 32)
    cross(p, 44, 78, 17, 6, WHITE)
    for x, y in ((100, 66), (114, 80), (86, 80), (100, 94)):
        p.disc(x, y, 7, WHITE)


def favorite(p):
    star(p, 72, 82, 66, YELLOW)
    star(p, 72, 82, 42, (255, 224, 120))


def folder(p):
    p.box(14, 34, 68, 62, (214, 160, 36), 8)
    p.box(14, 46, 130, 128, YELLOW, 10)
    p.box(14, 62, 130, 128, (255, 218, 92), 10)


ROOTS = (play, listen, read, watch, create, tools, recent, manage, quit_, games, favorite, folder)


# ---- a card for each system: the shape of the thing, with no maker's marks ----

def wide_handheld(body, screen=(130, 190, 150)):
    def draw(p):
        p.box(4, 18, 108, 66, body, 20)
        p.box(34, 23, 78, 57, INK, 3)
        p.box(38, 27, 74, 53, screen)
        cross(p, 19, 39, 9, 3, INK)
        p.disc(96, 34, 4.5, WHITE)
        p.disc(87, 43, 4.5, WHITE)
    return draw


def tall_handheld(body, screen=(138, 168, 96)):
    def draw(p):
        p.box(32, 2, 80, 78, body, 7)
        p.box(37, 7, 75, 40, INK, 3)
        p.box(42, 11, 70, 36, screen)
        cross(p, 44, 54, 8, 3, INK)
        p.disc(70, 50, 4, RED)
        p.disc(61, 56, 4, RED)
        p.line(GREY, 3, (50, 68), (56, 66))
        p.line(GREY, 3, (60, 68), (66, 66))
    return draw


def brick_pad(body, plate, button):
    def draw(p):
        p.box(8, 22, 104, 62, body, 5)
        p.box(12, 27, 100, 57, plate, 3)
        cross(p, 28, 42, 11, 4, INK)
        p.line(INK, 4, (46, 49), (54, 49))
        p.line(INK, 4, (59, 49), (67, 49))
        p.disc(76, 45, 6, button)
        p.disc(91, 45, 6, button)
    return draw


def round_pad(body, colors):
    def draw(p):
        p.box(6, 24, 106, 62, body, 19)
        cross(p, 27, 43, 11, 4, DARK)
        p.line(DARK, 4, (46, 49), (52, 45))
        p.line(DARK, 4, (56, 49), (62, 45))
        for (x, y), c in zip(((84, 33), (95, 43), (84, 53), (73, 43)), colors):
            p.disc(x, y, 5, c)
    return draw


def arc_pad(body, buttons):
    def draw(p):
        p.box(8, 20, 104, 60, body, 20)
        p.disc(28, 52, 16, body)
        p.disc(84, 52, 16, body)
        cross(p, 30, 39, 11, 4, SILVER)
        for i in range(3):
            for j in range(buttons // 3):
                p.disc(68 + 11 * i, 44 - 10 * j - 3 * i, 4.5, SILVER)
    return draw


def twin_pad(body):
    def draw(p):
        p.box(14, 20, 98, 52, body, 15)
        p.line(body, 20, (22, 40), (14, 68))
        p.line(body, 20, (90, 40), (98, 68))
        cross(p, 28, 34, 9, 3, DARK)
        for (x, y), c in zip(((84, 27), (92, 35), (84, 43), (76, 35)), (GREEN, RED, BLUE, PINK)):
            p.disc(x, y, 4, c)
        p.disc(44, 52, 8, DARK)
        p.disc(68, 52, 8, DARK)
    return draw


def arcade(p):
    p.box(32, 2, 80, 78, (176, 60, 60), 5)
    p.box(37, 7, 75, 17, YELLOW, 2)
    p.box(39, 21, 73, 45, INK, 2)
    p.box(43, 25, 69, 41, (90, 170, 220))
    p.poly(SILVER, (32, 50), (80, 50), (84, 60), (28, 60))
    p.line(INK, 3, (44, 55), (44, 48))
    p.disc(44, 47, 3.5, RED)
    p.disc(61, 55, 3, BLUE)
    p.disc(70, 55, 3, GREEN)


def computer(p):
    p.box(24, 4, 88, 50, SILVER, 5)
    p.box(30, 10, 82, 44, (44, 70, 150), 2)
    p.line(WHITE, 3, (36, 18), (56, 18))
    p.line(WHITE, 3, (36, 26), (48, 26))
    p.box(12, 56, 100, 74, (214, 208, 196), 4)
    for y in (60, 66):
        for x in range(18, 92, 8):
            p.box(x, y, x + 5, y + 4, GREY, 1)


def disc(p):
    p.disc(56, 40, 36, SILVER)
    p.disc(56, 40, 27, (170, 190, 224))
    p.disc(56, 40, 17, (214, 190, 220))
    p.disc(56, 40, 9, WHITE)
    p.disc(56, 40, 4, DARK)


def cartridge(p):
    p.box(26, 6, 86, 74, GREY, 5)
    p.box(34, 14, 78, 46, (90, 150, 214), 3)
    p.poly(GREEN, (34, 46), (50, 28), (62, 38), (68, 32), (78, 46))
    for x in range(34, 78, 8):
        p.box(x, 62, x + 4, 74, DARK)


def ports(p):
    p.box(24, 56, 88, 74, DARK, 6)
    p.line(SILVER, 8, (56, 58), (56, 22))
    p.disc(56, 18, 13, RED)
    p.disc(76, 60, 6, YELLOW)


CARDS = (
    ("GBA", wide_handheld(PURPLE)),
    ("GB", tall_handheld(SILVER)),
    ("GBC", tall_handheld(TEAL, (150, 190, 220))),
    ("FC", brick_pad((168, 46, 52), (222, 214, 190), RED)),
    ("SFC", round_pad((198, 196, 200), (BLUE, RED, YELLOW, GREEN))),
    ("MD", arc_pad((36, 34, 40), 6)),
    ("SMS", brick_pad((34, 32, 38), (60, 58, 66), RED)),
    ("GG", wide_handheld((44, 42, 50), (120, 170, 226))),
    ("PS", twin_pad((168, 168, 176))),
    ("N64", arc_pad((110, 110, 122), 6)),
    ("ARCADE", arcade),
    ("COMPUTER", computer),
    ("DISC", disc),
    ("CARTRIDGE", cartridge),
    ("PORTS", ports),
)


# ---- the small marks of a list row, one colour each ----

def m_folder(p):
    p.box(2, 4, 11, 9, 255, 2)
    p.box(2, 6, 22, 20, 255, 2)


def m_game(p):
    p.box(1, 6, 23, 18, 255, 6)
    cross(p, 7, 12, 4, 1.4, 0)
    p.disc(17, 10, 1.8, 0)
    p.disc(19, 14, 1.8, 0)


def m_song(p):
    p.disc(7, 18, 4, 255)
    p.disc(18, 16, 4, 255)
    p.line(255, 2, (10, 17), (10, 5), (21, 3), (21, 15))


def m_page(p):
    p.box(5, 2, 19, 22, 255, 2)
    for y in (8, 12, 16):
        p.line(0, 1.6, (8, y), (16, y))


def m_film(p):
    p.box(2, 5, 22, 19, 255, 3)
    p.poly(0, (9, 8), (9, 16), (17, 12))


def m_heart(p):
    p.disc(8, 9, 5.5, 255)
    p.disc(16, 9, 5.5, 255)
    p.poly(255, (3, 11), (21, 11), (12, 21))


def m_gear(p):
    for i in range(8):
        a = i * math.pi / 4
        p.line(255, 4, (12, 12), (12 + 9 * math.cos(a), 12 + 9 * math.sin(a)))
    p.disc(12, 12, 7, 255)
    p.disc(12, 12, 3, 0)


def m_app(p):
    for x in (3, 13):
        for y in (3, 13):
            p.box(x, y, x + 8, y + 8, 255, 2)


MARKS = (m_folder, m_game, m_song, m_page, m_film, m_heart, m_gear, m_app)


class Mask(Pen):
    def __init__(self):
        self.size = (SMALL, SMALL)
        self.image = Image.new("L", (SMALL * UP, SMALL * UP), 0)
        self.draw = ImageDraw.Draw(self.image)


def render():
    out = ["/* Generated by tools/familiar/generate-assets.py. Do not edit.",
           " * Pictures: our own, GPL-2.0-or-later. Letters: M PLUS 1p, SIL OFL 1.1. */",
           "#ifndef FAMILIAR_ASSETS_H", "#define FAMILIAR_ASSETS_H", ""]

    def array(kind, name, values, per=24):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    pictures = []
    for index, draw in enumerate(ROOTS):
        out.append(f"#define FA_{draw.__name__.upper().rstrip('_')} {index}U")
        pen = Pen(*BIG)
        draw(pen)
        pictures.append(pen.done())
    for index, (name, draw) in enumerate(CARDS):
        out.append(f"#define FC_{name} {index}U")
        pen = Pen(*CARD)
        draw(pen)
        pictures.append(pen.done())
    # One palette of 255 colours with their transparency for all of them; 0 is nothing.
    atlas = Image.new("RGBA", (sum(i.width for i in pictures), max(i.height for i in pictures)))
    x = 0
    for image in pictures:
        atlas.paste(image, (x, 0))
        x += image.width
    indexed = atlas.quantize(255, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    raw = indexed.palette.getdata()[1]
    palette = [tuple(raw[i:i + 4]) for i in range(0, len(raw), 4)]
    colors = [0] + [(a << 24 | r << 16 | g << 8 | b) for r, g, b, a in palette]
    colors += [0] * (256 - len(colors))
    big, card, x = [], [], 0
    for number, image in enumerate(pictures):
        part = indexed.crop((x, 0, x + image.width, image.height)).tobytes()
        alpha = image.getchannel("A").tobytes()
        data = [0 if not a else v + 1 for v, a in zip(part, alpha)]
        (big if number < len(ROOTS) else card).extend(data)
        x += image.width
    out += [f"#define FAM_BIG_W {BIG[0]}", f"#define FAM_BIG_H {BIG[1]}",
            f"#define FAM_CARD_W {CARD[0]}", f"#define FAM_CARD_H {CARD[1]}",
            f"#define FAM_MARK {SMALL}"]
    array("unsigned int", "fam_palette", colors, 8)
    array("unsigned char", "fam_big", big)
    array("unsigned char", "fam_card", card)
    marks = []
    for index, draw in enumerate(MARKS):
        out.append(f"#define F{draw.__name__.upper()} {index}U")
        pen = Mask()
        draw(pen)
        marks += pen.done().tobytes()
    array("unsigned char", "fam_marks", marks)
    out.append("")
    out.append("struct fam_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    for name, size in SIZES:
        font = ImageFont.truetype(str(FONT), size)
        glyphs, bits = [], []
        for code in CODES:
            char = chr(code)
            box = font.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            pixels = b""
            if width and height:
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-box[0], -box[1]), char, font=font, fill=255)
                pixels = image.tobytes()
            glyphs.append("{%d,%d,%d,%d,%d,%d}" % (len(bits), width, height,
                                                   round(font.getlength(char)), box[0], box[1]))
            bits += pixels
        # From the line's middle up to where the glyphs' offsets start from.
        middle = font.getbbox("H")
        out.append(f"#define FAM_{name}_MIDDLE {(middle[1] + middle[3]) // 2}")
        array("unsigned char", f"fam_{name.lower()}_bits", bits)
        array("struct fam_glyph", f"fam_{name.lower()}_glyphs", glyphs, 8)
    out += ["", "#endif", ""]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--sheet", help="write every picture to this PNG and stop")
    args = parser.parse_args()
    if args.sheet:
        sheet = Image.new("RGBA", (6 * 160, 6 * 160), (20, 20, 24, 255))
        drawn = [(BIG, d) for d in ROOTS] + [(CARD, d) for _, d in CARDS]
        for i, (size, draw) in enumerate(drawn):
            pen = Pen(*size)
            draw(pen)
            sheet.alpha_composite(pen.done(), (i % 6 * 160 + 8, i // 6 * 160 + 4))
        sheet.save(args.sheet)
        return
    text = render()
    if args.check:
        sys.exit(0 if OUT.is_file() and OUT.read_text() == text else "stale: " + str(OUT))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)


if __name__ == "__main__":
    main()
