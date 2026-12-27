#!/usr/bin/env python3
"""What the tour of Lorikeet wants on its made-up card besides: the scraper's
box art (drawn here) and facts for the demo card's games (apps/scraper/bird-art.h). The covers are
drawn here.
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import os
import pathlib
import shutil
import struct
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
UNIT = 512
# More consoles than demo.py's, so that more colours are seen. Free and homebrew games.
MORE = {"FC": ["Spacegulls.nes", "Streemerz.nes"], "GBC": ["Infinity.gbc"], "PS": ["Blitter Boy.chd"],
        "N64": ["Xeno Crisis.z64"], "DREAMCAST": ["Alice Dreams Tournament.chd"]}
# system folder, file, sky, ground, year, players, genre, developer, publisher
GAMES = [
    ("GBA", "Metroid Fusion.gba", (52, 120, 190), (20, 60, 90), 0, 1, "Puzzle", "", ""),
    ("GBA", "Castlevania - Aria of Sorrow.gba", (196, 140, 60), (90, 50, 30), 0, 1, "Strategy", "Evan Bowman", ""),
    ("GBA", "Golden Sun.gba", (40, 30, 80), (200, 110, 60), 0, 1, "Action", "Evan Bowman", ""),
    ("GBA", "Pokemon Emerald Version.gba", (130, 200, 190), (50, 110, 70), 0, 1, "Platform", "", ""),
    ("SNES", "Super Metroid.sfc", (30, 40, 70), (60, 40, 50), 0, 2, "Fighting", "", ""),
    ("SNES", "Super Mario World.sfc", (90, 140, 110), (30, 70, 40), 0, 4, "Action", "", ""),
    ("GB", "Super Mario Land 2.gb", (170, 190, 200), (90, 90, 80), 2017, 1, "Platform", "Tangram Games", ""),
]


def fnv(data, h=14695981039346656037):
    for b in data:
        h = (h ^ b) * 1099511628211 % 2**64
    return h


def bc1(image):
    out, px = bytearray(), image.load()
    pack = lambda c: (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3
    for y in range(0, image.height, 4):
        for x in range(0, image.width, 4):
            block = [px[min(x + i, image.width - 1), min(y + j, image.height - 1)]
                     for j in range(4) for i in range(4)]
            high, low = max(block, key=sum), min(block, key=sum)
            colors = [high, low, tuple((2 * a + b) // 3 for a, b in zip(high, low)),
                      tuple((a + 2 * b) // 3 for a, b in zip(high, low))]
            bits = 0
            for k, p in enumerate(block):
                best = min(range(4), key=lambda i: sum((a - b) ** 2 for a, b in zip(p, colors[i])))
                bits |= best << (2 * k)
            a, b = pack(high), pack(low)
            out += struct.pack("<HHI", a, b, bits if a > b else 0)
    return bytes(out)


def cover(title, sky, ground, seed):
    image = Image.new("RGB", (240, 240), sky)
    d = ImageDraw.Draw(image)
    d.ellipse((150 - seed * 9, 56, 204 - seed * 9, 110), (250, 225, 140))
    d.polygon([(0, 190), (70 + seed * 7, 96), (170, 190)], tuple(c * 3 // 4 for c in ground))
    d.polygon([(60, 195), (170 - seed * 5, 120), (240, 195)], tuple(min(255, c * 5 // 4) for c in ground))
    d.rectangle((0, 188, 240, 240), ground)
    d.rectangle((0, 0, 240, 46), (20, 20, 28))
    font = ImageFont.truetype(str(HERE / "BarlowCondensed-700.ttf"), 27)
    d.text((120, 23), title.upper(), font=font, fill=(245, 240, 225), anchor="mm")
    return image


def padded(data):
    return data + bytes(-len(data) % UNIT)


def main(card):
    for folder, names in MORE.items():
        (card / "roms" / folder).mkdir(parents=True, exist_ok=True)
        for name in names:
            (card / "roms" / folder / name).write_bytes(b"\0" * 512)
    subprocess.run([sys.executable, "-B", HERE.parents[1] / "bird-library-index.py", "--no-normalize",
                    card / "bird-data"], check=True, stdout=subprocess.DEVNULL)
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    if os.environ.get("BIRD_TEST_FIXTURES"):
        sys.path.insert(0, str(HERE.parent / "look"))
        import host_fixtures
        tables = host_fixtures.once("drawn-art", GAMES, draw)
        shutil.copytree(tables, art, dirs_exist_ok=True)
    else:
        draw(art)


def draw(art):
    art.mkdir(parents=True, exist_ok=True)
    for system in sorted({game[0] for game in GAMES}):
        entries, pix = [], bytearray()
        for seed, (folder, name, sky, ground, year, players, genre, developer, publisher) in enumerate(GAMES):
            if folder != system:
                continue
            image = cover(name.rsplit(".", 1)[0], sky, ground, seed)
            small = image.resize((60, 60))
            at = len(pix) // UNIT
            pix += padded(bc1(image) + bc1(small))
            about = len(pix) // UNIT
            pix += struct.pack("<HBB28s40s40s400s", year, players, 0, genre.encode(), developer.encode(),
                               publisher.encode(), b"")
            entries.append((fnv(f"/storage/roms/{folder}/{name}".encode()), seed + 1, at, 240, 240,
                            ord("B"), bytes(3), about))
        table = b"".join(struct.pack("<QQIHHB3sI", *entry) for entry in sorted(entries))
        total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
        for (word,) in struct.iter_unpack("<Q", table):
            total = (total ^ word) * 1099511628211 % 2**64
            total ^= total >> 32
        head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0)
        (art / f"{system}.a").write_bytes(head + table)
        # about == 0 means none, so nothing with facts may stand first.
        (art / f"{system}.pix").write_bytes(pix)


main(pathlib.Path(sys.argv[1]))
