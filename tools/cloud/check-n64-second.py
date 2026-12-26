#!/usr/bin/env python3
"""Letters a game puts together in a second picture, a byte for each point, come out as the console makes them.

    python3 tools/cloud/check-n64-second.py TREE CORE.so --witness CORE.so [--renderers gln64,...] [--pictures FOLDER] [--seed N]

Yoshi's Story builds texts out of single letters in a picture nobody sees, and lays that on the screen
as one texture. Each row here is such a text of our own, made another way: kind of letter, how it was
loaded, how it was drawn, where it goes to. What is right is asked of Angrylion, which works the chip
out bit by bit. No game is needed.

TREE and how to build it: tools/cloud/check-n64-microcodes.py. --witness names a core built with Angrylion.
"""
import argparse
import importlib.util
import os
import random
import sys
import tempfile
from pathlib import Path

WIDE, HIGH, LETTERS, ROWS = 8, 12, 14, 8
COPY, ONE = 2 << 20, 0
I8, CI8, I4, IA8, PAIRS = 4 << 21 | 1 << 19, 2 << 21 | 1 << 19, 4 << 21, 3 << 21 | 1 << 19, 2 << 19
# name: kind of letter, loaded as a "block" or out of a "sheet" of letters, drawing, first place, steps between letters
WAYS = {
    "copied, two points as one colour": (PAIRS, "block", COPY, 0, 8),
    "copied so out of a sheet": (PAIRS, "sheet", COPY, 0, 8),
    "copied so to every fourth": (PAIRS, "block", COPY, 4, 12),
    "drawn to every eighth": (I8, "block", ONE, 0, 8),
    "drawn out of a sheet": (I8, "sheet", ONE, 0, 8),
    "drawn to any point": (I8, "block", ONE, 3, 9),
    "drawn out of a sheet to any point": (I8, "sheet", ONE, 5, 11),
    "of four bits, drawn to every eighth": (I4, "block", ONE, 0, 8),
    "of four bits, drawn to any point": (I4, "block", ONE, 3, 9),
    "of four bits, out of a sheet": (I4, "sheet", ONE, 0, 8),
    "of four bits, out of a sheet to any point": (I4, "sheet", ONE, 5, 11),
    "brightness and alpha, drawn": (IA8, "block", ONE, 0, 8),
    "brightness and alpha, to any point": (IA8, "sheet", ONE, 3, 9),
}


def beside(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def draw(scene, ways, seed):
    line, raw = scene.list, scene.list.raw
    halves = 0xE1000000, 0xF1000000
    pick = random.Random(seed)

    def rectangle(x, y, w, h, copy, from_s=0, from_t=0):
        less = 1 if copy else 0
        raw(0xE4000000 | (x + w - less) << 14 | (y + h - less) << 2, x << 14 | y << 2)
        raw(halves[0], from_s << 21 | from_t << 5)
        raw(halves[1], (4 if copy else 1) << 26 | 1 << 10)

    for row, (kind, load, mode, first, step) in enumerate(ways):
        four = not kind >> 19 & 3
        fmt = kind & 7 << 21
        # Points of the picture the letters come from. A row takes eight bytes at least.
        across = 128 if load == "sheet" else WIDE * 2 if four else WIDE
        bits = [[pick.choice((0, 40, 90, 140, 200, 255)) for _ in range(across * HIGH)] for _ in range(1 if load == "sheet" else LETTERS)]
        if four:
            images = [scene.keep(bytes(a & 0xF0 | b >> 4 for a, b in zip(part[::2], part[1::2]))) for part in bits]
        else:
            images = [scene.keep(bytes(part)) for part in bits]
        second = scene.keep(bytes(160 * 16))
        raw(0xE7000000)
        raw(0xFF000000 | 4 << 21 | 1 << 19 | 159, second)
        raw(0xED000000, 160 << 14 | 16 << 2)
        line.mode(mode)
        for letter in range(LETTERS):
            left = letter * 8 % across if load == "sheet" else 0
            raw(0xE7000000)
            if load == "sheet":                             # one letter out of a row of them; four bits are loaded as eight
                scale, points = (1, across // 2) if four else (0, across)
                raw(0xFD000000 | fmt | 1 << 19 | points - 1, images[0])
                raw(0xF5000000 | fmt | 1 << 19 | 1 << 9, 7 << 24)
                raw(0xE6000000)
                raw(0xF4000000 | (left >> scale) << 14, 7 << 24 | (left + WIDE - 1 >> scale) << 14 | (HIGH - 1) << 2)
            else:
                raw(0xFD000000 | fmt | 2 << 19, images[letter])
                raw(0xF5000000 | fmt | 2 << 19, 7 << 24)
                raw(0xE6000000)
                raw(0xF3000000, 7 << 24 | WIDE * HIGH // 2 - 1 << 12 | 2048)
            raw(0xE7000000)
            raw(0xF5000000 | kind | 1 << 9, 0)
            half = kind == PAIRS                            # the tile's points are twice as wide then
            raw(0xF2000000 | (left >> half) << 14, (left >> half) + (WIDE >> half) - 1 << 14 | (HIGH - 1) << 2)
            x = first + letter * step
            if x + WIDE <= 160:
                rectangle(x, 0, WIDE, HIGH, mode == COPY, left >> half)
        # The whole text at once
        raw(0xE7000000)
        raw(0xFF000000 | 2 << 19 | 319, scene.at.FB)
        raw(0xED000000, 320 << 14 | 240 << 2)
        line.mode(ONE)
        raw(0xFD000000 | 4 << 21 | 1 << 19 | 159, second)
        raw(0xF5000000 | 4 << 21 | 1 << 19 | 20 << 9, 7 << 24)
        raw(0xE6000000)
        raw(0xF4000000, 7 << 24 | 159 << 14 | (HIGH - 1) << 2)
        raw(0xE7000000)
        raw(0xF5000000 | I8 | 20 << 9, 0)
        raw(0xF2000000, 159 << 14 | (HIGH - 1) << 2)
        rectangle(16, 16 + row * 24, 160, HIGH, False)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--witness", type=Path, required=True)
    options.add_argument("--renderers", default="gln64")
    options.add_argument("--pictures", type=Path)
    options.add_argument("--seed", type=int, default=1)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    # Out of the way of the long lists drawn here
    at.UCODE, at.UDATA = 0x3C0000, 0x3C1000
    at.VTX, at.MTX, at.VP, at.TEX, at.PAL = 0x3B0000, 0x3B1000, 0x3B2000, 0x3B3000, 0x3B3C00
    drawing = beside("drawing")
    host, wrong, names = str((word.tree / "lrhost_gl").resolve()), 0, list(WAYS)
    with tempfile.TemporaryDirectory() as temporary:
        os.mkdir(f"{temporary}/sys")
        for part in range(0, len(names), ROWS):
            frames, cartridge = {}, f"{temporary}/scene.z64"
            scene = drawing.commands.Scene(at)
            draw(scene, [WAYS[name] for name in names[part:part + ROWS]], word.seed)
            at.cartridge(cartridge, False, "YOSHI STORY", areas=scene.finish())
            for renderer in ["angrylion"] + word.renderers.split(","):
                exact = renderer == "angrylion"
                frame = at.run(host, str((word.witness if exact else word.core).resolve()), cartridge, temporary, "opengl", renderer,
                               options=["parallel-n64-angrylion-vioverlay=Unfiltered","parallel-n64-angrylion-sync=High","parallel-n64-angrylion-multithread=off"])
                frames[renderer] = drawing.doubled(frame) if exact else frame
                if word.pictures:
                    drawing.commands.microcodes.save(frames[renderer], word.pictures / f"second-{renderer}-{part}.png")
            for renderer in word.renderers.split(","):
                for row, name in enumerate(names[part:part + ROWS]):
                    off = all_ = lit = 0
                    for y in range((16 + row * 24) * 2, (16 + row * 24 + HIGH) * 2, 2):
                        for x in range(16 * 2, (16 + 160) * 2, 2):
                            at_ = (y * 640 + x) * 4
                            one, two = frames["angrylion"][at_:at_ + 3], frames[renderer][at_:at_ + 3]
                            all_ += 1
                            lit += max(one) > 60
                            off += max(abs(a - b) for a, b in zip(one, two)) > 24
                    bad = off > all_ * .01
                    wrong += bad
                    print(f"{'WRONG' if bad else 'ok   '} {renderer}, letters {name}: {off} of {all_} points differ" + ("" if lit > 100 else ", BUT THE WITNESS IS EMPTY"))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
