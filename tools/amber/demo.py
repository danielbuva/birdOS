#!/usr/bin/env python3
"""tools/look/demo.py for Amber, on a card that also has one game's box art and
one very long name, so that the film shows a picture and a name that walks. The
art is invented here. usage: demo.py OUT. Needs clang, ffmpeg and Pillow."""
import pathlib
import runpy
import struct
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
demo = runpy.run_path(str(HERE.parent / "look/demo.py"), run_name="demo")
shared_card = demo["make_card"]
demo["main"].__globals__["GAMES"]["GB"].append(
    "Thousand Lanterns of the Northern Shore and the Keeper Who Counted Them (Europe) (Rev A)")


def fnv(data, h=14695981039346656037):
    for b in data:
        h = (h ^ b) * 1099511628211 % 2**64
    return h


def bc1(image):
    out, px = bytearray(), image.load()
    pack = lambda c: (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3
    for y in range(0, image.height, 4):
        for x in range(0, image.width, 4):
            block = [px[x + i, y + j] for j in range(4) for i in range(4)]
            high, low = max(block, key=sum), min(block, key=sum)
            colors = [high, low, tuple((2 * a + b) // 3 for a, b in zip(high, low)),
                      tuple((a + 2 * b) // 3 for a, b in zip(high, low))]
            bits = 0
            for k, p in enumerate(block):
                best = min(range(4), key=lambda i: sum((a - b) ** 2 for a, b in zip(p, colors[i])))
                bits |= best << (2 * k)
            out += struct.pack("<HHI", pack(high), pack(low), bits)
    return bytes(out)


def cover():
    image = Image.new("RGB", (208, 208), (120, 170, 230))
    d = ImageDraw.Draw(image)
    d.rectangle((0, 130, 208, 208), (40, 100, 60))
    d.ellipse((140, 18, 184, 62), (250, 220, 120))
    d.polygon([(10, 140), (80, 50), (150, 140)], (90, 80, 100))
    for i, (x, y, r) in enumerate([(50, 160, 26), (100, 172, 18), (150, 164, 22), (178, 184, 12)]):
        d.ellipse((x - r, y - r * 2 // 3, x + r, y + r * 2 // 3), (170 - 20 * i, 160 - 15 * i, 150 - 10 * i))
    d.rectangle((0, 0, 208, 14), (30, 30, 40))
    return image


def make_card(card):
    shared_card(card)
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    # apps/scraper/bird-art.h: one table of one entry, and its picture.
    entry = struct.pack("<QQIHHB3sI", fnv(b"/storage/roms/GB/Pebble Quest.gb"), 1, 0, 208, 208,
                        ord("B"), bytes(3), 0)
    total = 14695981039346656037 ^ 1 ^ (1 << 32)
    for word in struct.unpack("<4Q", entry):
        total = (total ^ word) * 1099511628211 % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, 1, 0)
    (art / "GB.a").write_bytes(head + entry)
    (art / "GB.pix").write_bytes(bc1(cover()))


demo["main"].__globals__["make_card"] = make_card
sys.argv = [sys.argv[0], "amber", sys.argv[1], str(HERE / "tour.txt")]
demo["main"]()
