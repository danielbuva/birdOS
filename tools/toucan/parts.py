#!/usr/bin/env python3
"""Toucan's stickers, drawn here at three times their size and brought down, into
launcher/toucan/parts.generated.h (tools/flock/sprites.py): bold flat shapes with
a white die-cut edge, a black line and a hard shadow.
usage: parts.py [--check] [--sheet OUT.png]"""
import importlib.util
import math
import pathlib
import random
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/toucan/parts.generated.h"
spec = importlib.util.spec_from_file_location("sprites", ROOT / "tools/flock/sprites.py")
sprites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sprites)
K, SIZE = 3, 150

INK = (17, 17, 17)
WHITE = (255, 253, 246)
RED, YEL, TEAL, BLUE, PINK, LIME, ORANGE, VIOLET, SKY = (
    (255, 93, 58), (255, 210, 63), (59, 206, 172), (91, 124, 250), (255, 143, 199),
    (182, 224, 74), (255, 166, 43), (183, 156, 255), (111, 211, 255))
FONT = str(ROOT / "tools/flock/fonts/archivo-black-400.ttf")


def p(pts):
    return [(x * K, y * K) for x, y in pts]


def box(x0, y0, x1, y1):
    return (x0 * K, y0 * K, x1 * K, y1 * K)


def star(d, cx, cy, n, r0, r1, fill, turn=0.0, **kw):
    d.polygon(p([(cx + math.cos(turn + i * math.pi / n) * (r0 if i % 2 else r1),
                  cy + math.sin(turn + i * math.pi / n) * (r0 if i % 2 else r1)) for i in range(2 * n)]),
              fill=fill, **kw)


def word(d, cx, cy, text, size, fill):
    font = ImageFont.truetype(FONT, size * K)
    d.text((cx * K, cy * K), text, font=font, fill=fill, anchor="mm")


def line(d, pts, width=4, fill=INK):
    d.line(p(pts), fill=fill, width=width * K, joint="curve")
    for x, y in (pts[0], pts[-1]):
        d.ellipse(box(x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill=fill)


def shape(d, pts, fill, width=4):
    d.polygon(p(pts), fill=fill)
    line(d, pts + [pts[0], pts[1]], width)


def ring(d, x0, y0, x1, y1, fill, width=4):
    d.ellipse(box(x0, y0, x1, y1), fill=fill, outline=INK, width=width * K)


def pad(d):                                   # Play
    d.rounded_rectangle(box(20, 48, 130, 106), 28 * K, fill=RED, outline=INK, width=5 * K)
    ring(d, 14, 70, 58, 120, RED)
    ring(d, 92, 70, 136, 120, RED)
    d.rounded_rectangle(box(24, 52, 126, 102), 24 * K, fill=RED)
    d.rounded_rectangle(box(36, 68, 62, 78), 2 * K, fill=INK)
    d.rounded_rectangle(box(44, 60, 54, 86), 2 * K, fill=INK)
    ring(d, 92, 60, 108, 76, YEL)
    ring(d, 104, 76, 120, 92, TEAL)
    line(d, [(62, 30), (66, 40)], 5)
    line(d, [(76, 24), (76, 38)], 5)
    line(d, [(90, 30), (86, 40)], 5)


def note(d):                                  # Listen
    ring(d, 20, 20, 130, 130, INK)
    for r in (46, 38):
        d.ellipse(box(75 - r, 75 - r, 75 + r, 75 + r), outline=(80, 80, 80), width=2 * K)
    ring(d, 50, 50, 100, 100, YEL)
    ring(d, 70, 70, 80, 80, WHITE, 3)
    d.arc(box(28, 28, 122, 122), 200, 250, fill=WHITE, width=5 * K)
    ring(d, 98, 104, 124, 124, PINK)
    line(d, [(121, 112), (121, 58), (138, 66)], 7)


def open_book(d):                             # Read
    shape(d, [(14, 44), (75, 56), (136, 44), (136, 114), (75, 128), (14, 114)], BLUE)
    shape(d, [(22, 34), (75, 50), (75, 116), (22, 102)], WHITE)
    shape(d, [(128, 34), (75, 50), (75, 116), (128, 102)], WHITE)
    for i in range(5):
        line(d, [(32, 52 + i * 11), (64, 61 + i * 11)], 3)
    shape(d, [(88, 58), (116, 50), (116, 74), (88, 82)], ORANGE, 3)
    shape(d, [(98, 30), (112, 26), (112, 52), (105, 45), (98, 56)], RED, 3)


def film(d):                                  # Watch
    d.rounded_rectangle(box(18, 56, 132, 126), 8 * K, fill=VIOLET, outline=INK, width=5 * K)
    shape(d, [(16, 36), (126, 20), (130, 42), (20, 58)], WHITE)
    for i in range(4):
        d.polygon(p([(34 + i * 26, 34), (48 + i * 26, 32), (38 + i * 26, 54), (24 + i * 26, 56)]), fill=INK)
    shape(d, [(62, 74), (98, 92), (62, 110)], YEL)


def pencil(d):                                # Create
    for x, c in ((30, TEAL), (66, PINK)):
        d.ellipse(box(x - 16, 88, x + 36, 130), fill=c)
    shape(d, [(34, 92), (100, 20), (126, 44), (60, 116)], YEL, 5)
    shape(d, [(34, 92), (60, 116), (22, 130)], WHITE, 5)
    d.polygon(p([(28, 112), (41, 123), (22, 130)]), fill=INK)
    shape(d, [(88, 33), (100, 20), (126, 44), (114, 57)], PINK, 5)
    line(d, [(48, 104), (112, 34)], 3)


def wrench(d):                                # Tools
    star(d, 84, 66, 10, 36, 48, INK)
    star(d, 84, 66, 10, 30, 42, LIME)
    ring(d, 68, 50, 100, 82, WHITE, 5)
    line(d, [(28, 126), (72, 82)], 24)
    line(d, [(28, 126), (72, 82)], 14, ORANGE)
    ring(d, 20, 118, 36, 134, WHITE, 3)


def clock(d):                                 # Recent
    ring(d, 28, 16, 62, 50, RED, 5)
    ring(d, 88, 16, 122, 50, RED, 5)
    line(d, [(46, 120), (36, 136)], 9)
    line(d, [(104, 120), (114, 136)], 9)
    ring(d, 24, 30, 126, 132, ORANGE, 5)
    ring(d, 36, 42, 114, 120, WHITE, 4)
    for i in range(12):
        t = i * math.tau / 12
        line(d, [(75 + math.cos(t) * 31, 81 + math.sin(t) * 31), (75 + math.cos(t) * 34, 81 + math.sin(t) * 34)], 3)
    line(d, [(75, 81), (75, 56)], 6)
    line(d, [(75, 81), (94, 90)], 6)
    ring(d, 70, 76, 80, 86, RED, 3)


def sliders(d):                               # Manage
    d.rounded_rectangle(box(18, 26, 132, 124), 14 * K, fill=SKY, outline=INK, width=5 * K)
    for x, at, c in ((44, 56, RED), (75, 92, YEL), (106, 70, PINK)):
        line(d, [(x, 42), (x, 108)], 6)
        d.rounded_rectangle(box(x - 13, at - 10, x + 13, at + 10), 4 * K, fill=c, outline=INK, width=4 * K)


def moon(d):                                  # Quit
    ring(d, 22, 22, 128, 128, BLUE, 5)
    d.ellipse(box(42, 38, 108, 104), fill=YEL)
    d.ellipse(box(60, 28, 122, 90), fill=BLUE)
    for x, y, r in ((96, 80, 9), (38, 96, 6), (106, 46, 5)):
        star(d, x, y, 4, r * 0.34, r, WHITE, -math.pi / 2)
    word(d, 86, 106, "zz", 18, WHITE)


def burst(d):                                 # a game
    star(d, 75, 75, 14, 52, 68, INK)
    star(d, 75, 75, 14, 47, 62, YEL)
    word(d, 75, 64, "PLAY", 29, INK)
    word(d, 75, 94, "ME!", 29, RED)


def smiley(d):
    ring(d, 24, 24, 126, 126, YEL, 5)
    for x in (58, 92):
        d.ellipse(box(x - 7, 52, x + 7, 74), fill=INK)
        d.ellipse(box(x - 3, 56, x + 2, 62), fill=WHITE)
    d.chord(box(44, 56, 106, 112), 15, 165, fill=INK)
    d.chord(box(56, 88, 94, 110), 10, 170, fill=PINK)


def bolt(d):
    shape(d, [(88, 10), (32, 86), (66, 86), (56, 140), (118, 56), (82, 56)], YEL, 6)


def heart(d):
    pts = []
    for i in range(48):
        t = i * math.tau / 48
        pts.append((75 + 54 * math.sin(t) ** 3,
                    70 - 3.5 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    shape(d, pts, PINK, 6)
    d.arc(box(36, 40, 70, 74), 180, 260, fill=WHITE, width=7 * K)


def folder(d):
    shape(d, [(18, 40), (62, 40), (74, 54), (132, 54), (132, 120), (18, 120)], ORANGE, 5)
    shape(d, [(30, 46), (118, 34), (122, 80), (34, 90)], WHITE, 4)
    shape(d, [(12, 66), (138, 66), (130, 122), (20, 122)], YEL, 5)
    word(d, 75, 95, "★", 30, INK)


def cart(d):
    shape(d, [(34, 18), (116, 18), (116, 34), (126, 34), (126, 132), (24, 132), (24, 34), (34, 34)], VIOLET, 5)
    shape(d, [(38, 46), (112, 46), (112, 96), (38, 96)], WHITE, 4)
    star(d, 75, 71, 5, 9, 21, RED, -math.pi / 2)
    for x in range(40, 112, 14):
        d.rectangle(box(x, 110, x + 7, 128), fill=INK)


STICKERS = [pad, note, open_book, film, pencil, wrench, clock, sliders, moon, burst, smiley, bolt, heart, folder, cart]


def sticker(make):
    art = Image.new("RGBA", (SIZE * K, SIZE * K), (0, 0, 0, 0))
    make(ImageDraw.Draw(art))
    # Smaller inside its canvas, to leave room for the edge and the shadow.
    small = art.resize((SIZE * K * 84 // 100,) * 2, Image.LANCZOS)
    art = Image.new("RGBA", art.size, (0, 0, 0, 0))
    art.alpha_composite(small, (SIZE * K * 6 // 100,) * 2)
    mask = art.getchannel("A").point(lambda a: 255 if a > 100 else 0)
    edge = mask.filter(ImageFilter.GaussianBlur(5 * K)).point(lambda a: 255 if a > 8 else 0)
    rim = edge.filter(ImageFilter.MaxFilter(2 * K + 1))
    out = Image.new("RGBA", art.size, (0, 0, 0, 0))
    out.paste(Image.new("RGBA", art.size, INK + (255,)), (6 * K, 7 * K), rim)
    out.paste(Image.new("RGBA", art.size, INK + (255,)), (0, 0), rim)
    out.paste(Image.new("RGBA", art.size, WHITE + (255,)), (0, 0), edge)
    out.alpha_composite(art)
    return out.resize((SIZE, SIZE), Image.LANCZOS)


def text():
    made = [(m.__name__, sticker(m)) for m in STICKERS]
    body = sprites.header("tools/toucan/parts.py", "to", made, f"#define TO_STICKER {SIZE}",
                          {m.__name__: 48 for m in STICKERS})
    body += "static const struct fk_sprite *const to_stickers[] = {\n    " + ", ".join(
        f"&to_{m.__name__}" for m in STICKERS) + ",\n};\n"
    body += "enum { " + ", ".join(f"TO_{m.__name__.upper()}" for m in STICKERS) + " };\n"
    return body


if __name__ == "__main__":
    if "--sheet" in sys.argv:
        sheet = Image.new("RGBA", (5 * SIZE * 2, 3 * SIZE * 2), (91, 124, 250, 255))
        for i, m in enumerate(STICKERS):
            sheet.alpha_composite(sticker(m).resize((SIZE * 2, SIZE * 2)), (i % 5 * SIZE * 2, i // 5 * SIZE * 2))
        sheet.save(sys.argv[sys.argv.index("--sheet") + 1])
    elif "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    else:
        OUT.write_text(text())
