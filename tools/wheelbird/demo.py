#!/usr/bin/env python3
"""The looks' demo (tools/look/demo.py) with made-up box pictures on its card and
longer lists, for wheelbird's covers. Every title and picture is invented.
usage: demo.py OUT [SCRIPT]   writes OUT/wheelbird.mp4 and a PNG for each "p NAME" line.
Needs clang, ffmpeg and Pillow."""
import importlib.util
import pathlib
import random
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("look_demo", HERE.parent / "look/demo.py")
look = importlib.util.module_from_spec(spec)
spec.loader.exec_module(look)
GAMES = {
    "GBA": ["Anchor Bay", "Brass Meridian", "Copper Comet", "Drift Garden", "Ember Trail", "Fable Orchard",
            "Glass Summit", "Hollow Tide", "Iron Sparrow", "Juniper Run", "Kite Season", "Lumen Falls",
            "Marble Fleet"],
    "SNES": ["Lantern Keep", "Mosslight", "Night Ferry", "Orbit Parade"],
    "GB": ["Pebble Quest", "Quiet Harbour", "Reed Runner"],
    "MD": ["Signal Peak", "Tin Falcon"],
}
SHAPES = {"GBA": (256, 256), "SNES": (280, 200), "GB": (240, 244), "MD": (200, 272)}
NO_PICTURE = {"Ember Trail"}
def box_art(name, width, height):
    """An invented cover: a sky, hills, a sun and the title."""
    seed = random.Random(name)
    hue = seed.randrange(256)
    sky = Image.new("HSV", (width, height))
    draw = ImageDraw.Draw(sky)
    for y in range(height):
        draw.line((0, y, width, y), fill=((hue + y // 6) % 256, 170, 255 - y * 120 // height))
    r = width // seed.randrange(5, 8)
    x, y = seed.randrange(r, width - r), seed.randrange(height // 4, height // 2)
    draw.ellipse((x - r, y - r, x + r, y + r), fill=((hue + 128) % 256, 120, 255))
    for layer in range(3):
        base = height * (6 + layer) // 10
        points = [(0, height)]
        points += [(i * width // 6, base + seed.randrange(-height // 8, height // 10)) for i in range(7)]
        points.append((width, height))
        draw.polygon(points, fill=((hue + 60) % 256, 180, 170 - layer * 50))
    image = sky.convert("RGB")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(HERE / "Inter-SemiBold.otf"), width // 9)
    for i, word in enumerate(name.upper().split()):
        draw.text((width // 2, 16 + i * (width // 8)), word, font=font, fill="white", anchor="ma",
                  stroke_width=2, stroke_fill=(20, 20, 30))
    draw.rectangle((0, 0, width - 1, height - 1), outline=(30, 30, 30), width=3)
    return image


def bc1(image):
    """4x4 blocks of two 5-6-5 ends and two-bit picks, as the scraper stores them."""
    width, height = image.size
    pixels = image.load()
    out = bytearray()
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            block = [pixels[min(x + i, width - 1), min(y + j, height - 1)] for j in range(4) for i in range(4)]
            light = lambda c: 2 * c[0] + 5 * c[1] + c[2]
            ends = [max(block, key=light), min(block, key=light)]
            a, b = [(c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3 for c in ends]
            if a < b:
                a, b, ends = b, a, ends[::-1]
            colors = [ends[0], ends[1],
                      tuple((2 * p + q) // 3 for p, q in zip(*ends)),
                      tuple((p + 2 * q) // 3 for p, q in zip(*ends))]
            bits = 0
            for n, c in enumerate(block):
                best = min(range(4), key=lambda k: sum((p - q) ** 2 for p, q in zip(c, colors[k])))
                bits |= best << (2 * n)
            out += struct.pack("<HHI", a, b, bits)
    return bytes(out)


def art_hash(path):
    h = 14695981039346656037
    for byte in path.encode():
        h = ((h ^ byte) * 1099511628211) % 2**64
    return h


def make_art(folder, system, files):
    """SYSTEM.a and SYSTEM.pix, as apps/scraper/bird-art.h reads them."""
    entries, pix = [], bytearray(512)
    for name, file in files:
        if name in NO_PICTURE:
            continue
        width, height = SHAPES[system]
        picture = box_art(name, width, height)
        at = len(pix) // 512
        pix += bc1(picture) + bc1(picture.resize(((width + 3) // 4, (height + 3) // 4)))
        pix += bytes(-len(pix) % 512)
        game = art_hash(f"/storage/roms/{system}/{file}")
        entries.append(struct.pack("<QQIHHB3sI", game, game, at, width, height, ord("B"), b"\0\0\0", 0))
    entries.sort(key=lambda e: struct.unpack_from("<Q", e)[0])
    body = b"".join(entries)
    serial, count = 1, len(entries)
    total = 14695981039346656037 ^ serial ^ (count << 32)
    for (word,) in struct.iter_unpack("<Q", body):
        total = ((total ^ word) * 1099511628211) % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, serial, total, count, 0)
    (folder / f"{system}.a").write_bytes(head + body)
    (folder / f"{system}.pix").write_bytes(bytes(pix))


def make_card(card):
    base_card(card)
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    ext = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md"}
    for folder, names in GAMES.items():
        make_art(art, folder, [(name, f"{name}.{ext[folder]}") for name in names])
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text("bird-apps 1\nrow\tscraper\tmanage.content\tSCRAPER\nend\t1\n")


if __name__ == "__main__":
    base_card, look.make_card, look.GAMES = look.make_card, make_card, GAMES
    sys.argv[1:1] = ["wheelbird"]
    look.main()
