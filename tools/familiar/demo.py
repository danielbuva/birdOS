#!/usr/bin/env python3
"""tools/look/demo.py for Familiar, on a card where some games have box art, so
that the film shows it beside the list. The art is invented here.
usage: demo.py OUT. Needs clang, ffmpeg and Pillow."""
import pathlib
import runpy
import struct
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
demo = runpy.run_path(str(HERE.parent / "look/demo.py"), run_name="demo")
shared_card = demo["make_card"]
MASK = 2**64 - 1
SEED = 14695981039346656037
PRIME = 1099511628211
GAMES = [("Anchor Bay", (70, 140, 190)), ("Brass Meridian", (170, 120, 50)), ("Copper Comet", (110, 70, 130)),
         ("Drift Garden", (60, 130, 90)), ("Ember Trail", (170, 70, 60))]


def fnv(data, h=SEED):
    for b in data:
        h = (h ^ b) * PRIME & MASK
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


def cover(number, sky):
    image = Image.new("RGB", (208, 208), sky)
    d = ImageDraw.Draw(image)
    d.ellipse((130, 20 + 8 * number, 180, 70 + 8 * number), (250, 220, 130))
    d.polygon([(0, 170), (60 + 14 * number, 80), (170, 170)], (60, 60, 80))
    d.rectangle((0, 164, 208, 208), (40, 90, 66))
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
    # apps/scraper/bird-art.h: a table sorted by the path's hash, and its pictures.
    entries, pixels = [], b""
    for number, (name, sky) in enumerate(GAMES):
        entries.append((fnv(f"/storage/roms/GBA/{name}.gba".encode()), len(pixels) // 512))
        pixels += bc1(cover(number, sky))
        pixels += bytes(-len(pixels) % 512)  # pictures start on a card sector
    table = b"".join(struct.pack("<QQIHHB3sI", key, 1, at, 208, 208, ord("B"), bytes(3), 0)
                     for key, at in sorted(entries))
    total = SEED ^ 1 ^ (len(entries) << 32)
    for word in struct.unpack(f"<{len(table) // 8}Q", table):
        total = (total ^ word) * PRIME & MASK
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0)
    (art / "GBA.a").write_bytes(head + table)
    (art / "GBA.pix").write_bytes(pixels)


demo["main"].__globals__["make_card"] = make_card
sys.argv = [sys.argv[0], "familiar", sys.argv[1], str(HERE / "tour.txt")]
demo["main"]()
