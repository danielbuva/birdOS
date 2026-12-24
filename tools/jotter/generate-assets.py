#!/usr/bin/env python3
"""Jotter's letters, icons and bird doodles, made at build time.

Every picture is 1 bit and drawn here by hand: our own, nobody's device or
system. The letters are Departure Mono (SIL Open Font License,
departure-mono-OFL.txt) at its own 11 pixel size. Writes
launcher/jotter/assets.generated.h; --check fails if it is stale."""
import argparse
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/jotter/assets.generated.h"
CODES = list(range(32, 127)) + list(range(160, 256))
CELL_W, CELL_H = 7, 14

# 12 by 12, sketched by hand.
ICONS = {
    "PLAY": """
............
............
.##########.
#..#.......#
#.###...#..#
#..#.....#.#
#......#...#
#..######..#
.##......##.
............
............
............""",
    "LISTEN": """
............
.....#####..
.....#...#..
.....#####..
.....#...#..
.....#...#..
.....#...#..
..####.###..
.#####.###..
..###.......
............
............""",
    "READ": """
............
............
.####..####.
#....##....#
#.##.##.##.#
#....##....#
#.##.##.##.#
#....##....#
#####..#####
............
............
............""",
    "WATCH": """
............
..#.....#...
...#...#....
....#.#.....
.##########.
#.........##
#.#.......##
#...#.....##
#.........##
.##########.
..#......#..
............""",
    "CREATE": """
............
.........##.
........#..#
.......#.##.
......#..#..
.....#..#...
....#..#....
...#..#.....
..##.#......
..###.......
.##.........
............""",
    "TOOLS": """
............
..##....#...
.#.....##...
.##...###...
..#####.....
....###.....
.....###....
......####..
.......##.#.
.......#..#.
........##..
............""",
    "RECENT": """
............
....####....
..##....##..
.#...#....#.
.#...#....#.
#....#.....#
#....####..#
.#........#.
.#........#.
..##....##..
....####....
............""",
    "MANAGE": """
............
..#.........
.###....#...
..#....###..
..#.....#...
..#.....#...
..#.....#...
..#....###..
.###....#...
..#.....#...
............
............""",
    "QUIT": """
............
.....##.....
..#..##..#..
.#...##...#.
#....##....#
#....##....#
#..........#
#..........#
.#........#.
..##....##..
....####....
............""",
    "FOLDER": """
............
............
.####.......
#....#......
#.....#####.
#..........#
#..........#
#..........#
#..........#
.##########.
............
............""",
    "GAME": """
............
..########..
..#......#..
..#.####.#..
..#.#..#.#..
..#.####.#..
..#......#..
..#.#..#.#..
..#......#..
..########..
............
............""",
    "SEARCH": """
............
...####.....
..#....#....
.#......#...
.#......#...
.#......#...
..#....#....
...#####....
........##..
.........##.
..........#.
............""",
    "STAR": """
............
.....#......
.....##.....
....#..#....
####....###.
.#........#.
..#......#..
...#....#...
..#..##..#..
..###..###..
............
............""",
    "PAGE": """
............
..######....
..#....##...
..#....#.#..
..#.##.####.
..#.......#.
..#.#####.#.
..#.......#.
..#.#####.#.
..#########.
............
............""",
    "SONG": """
............
......##....
......#.#...
......#..#..
......#..#..
......#.....
......#.....
...####.....
..#####.....
...###......
............
............""",
    "APP": """
............
.####..####.
.#..#..#..#.
.#..#..#..#.
.####..####.
............
.####..####.
.#..#..#..#.
.#..#..#..#.
.####..####.
............
............""",
}

# Birds, drawn as pen strokes on a 64 by 48 pad: a robin standing, a wren with
# its tail up and two swallows. A pencil line, one pixel wide.
def standing(d):
    d.arc((14, 14, 46, 38), 0, 190, 1)
    d.arc((30, 6, 48, 24), 150, 20, 1)
    d.line([(14, 27), (3, 20), (6, 27), (2, 31), (17, 32)], 1)
    d.line([(47, 13), (54, 15), (47, 18)], 1)
    d.point((41, 12), 1); d.point((42, 12), 1); d.point((41, 13), 1); d.point((42, 13), 1)
    d.line([(14, 27), (22, 20), (31, 15)], 1)
    d.arc((18, 18, 36, 32), 10, 170, 1)
    d.line([(26, 37), (25, 44), (21, 46)], 1); d.line([(25, 44), (29, 46)], 1)
    d.line([(36, 37), (36, 44), (32, 46)], 1); d.line([(36, 44), (40, 46)], 1)
    for x in range(8, 58, 7):
        d.line([(x, 47), (x + 3, 47)], 1)


def wren(d):
    d.ellipse((16, 18, 44, 40), outline=1)
    d.ellipse((34, 11, 50, 27), fill=0, outline=1)
    d.line([(19, 23), (8, 4), (14, 6), (26, 19)], 1)
    d.line([(49, 16), (60, 13), (49, 21)], 1)
    d.ellipse((42, 15, 44, 17), fill=1)
    d.arc((20, 24, 36, 36), 0, 180, 1)
    d.line([(27, 40), (24, 46), (20, 46)], 1)
    d.line([(34, 40), (35, 46), (39, 46)], 1)


def swallows(d):
    for x, y, s in ((2, 20, 1.0), (36, 4, 0.6)):
        at = lambda *p: [(x + p[i] * s, y + p[i + 1] * s) for i in range(0, len(p), 2)]
        # wings swept back, a small body and a forked tail
        d.line(at(0, 16, 6, 8, 13, 6, 20, 10, 24, 14), 1)
        d.line(at(0, 16, 7, 13, 14, 14, 20, 18), 1)
        d.line(at(24, 14, 27, 6, 33, 2, 41, 1), 1)
        d.line(at(41, 1, 35, 7, 32, 13, 31, 18), 1)
        d.line(at(20, 18, 22, 22, 27, 23, 31, 18), 1)
        d.line(at(23, 22, 18, 27, 24, 25, 25, 31, 28, 23), 1)
        d.point(at(27, 19), 1)


BIRDS = (standing, wren, swallows)


def bits(image):
    w, h = image.size
    stride = (w + 7) // 8
    out = bytearray(stride * h)
    px = image.load()
    for y in range(h):
        for x in range(w):
            if px[x, y]:
                out[y * stride + x // 8] |= 0x80 >> (x % 8)
    return out


def array(name, data):
    lines = [f"static const u8 {name}[{len(data)}] = {{"]
    for i in range(0, len(data), 20):
        lines.append("    " + ",".join(str(b) for b in data[i:i + 20]) + ",")
    lines.append("};")
    return "\n".join(lines)


def build():
    font = ImageFont.truetype(str(HERE / "departure-mono.woff2"), 11)
    letters = bytearray()
    for code in CODES:
        cell = Image.new("1", (CELL_W, CELL_H), 0)
        draw = ImageDraw.Draw(cell)
        draw.fontmode = "1"
        draw.text((0, 0), chr(code), font=font, fill=1)
        for y in range(CELL_H):
            row = 0
            for x in range(CELL_W):
                if cell.getpixel((x, y)):
                    row |= 0x80 >> x
            letters.append(row)
    icons = bytearray()
    names = list(ICONS)
    for name in names:
        rows = ICONS[name].strip("\n").split("\n")
        assert len(rows) == 12 and all(len(r) == 12 for r in rows), name
        image = Image.new("1", (12, 12), 0)
        for y, row in enumerate(rows):
            for x, c in enumerate(row):
                if c == "#":
                    image.putpixel((x, y), 1)
        icons += bits(image)
    birds = bytearray()
    for draw_bird in BIRDS:
        image = Image.new("1", (64, 48), 0)
        draw_bird(ImageDraw.Draw(image))
        birds += bits(image)
    enum = ", ".join(f"JI_{n}" for n in names)
    return "\n".join([
        "/* Made by tools/jotter/generate-assets.py. Letters: Departure Mono, SIL OFL 1.1. */",
        f"#define JOT_CELL_W {CELL_W}", f"#define JOT_CELL_H {CELL_H}",
        f"#define JOT_BIRDS {len(BIRDS)}", f"enum {{ {enum}, JI_COUNT }};",
        array("jot_letters", letters), array("jot_icons", icons), array("jot_birds", birds), "",
    ])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit("launcher/jotter/assets.generated.h is stale: run tools/jotter/generate-assets.py")
        return
    OUT.write_text(text)


if __name__ == "__main__":
    main()
