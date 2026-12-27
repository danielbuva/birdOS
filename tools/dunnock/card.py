#!/usr/bin/env python3
"""The film's card with box art for some games, so that picture squares are shown
beside the drawn ones. The art is invented here (apps/scraper/bird-art.h).
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import pathlib
import struct
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
# bowerbird's card.py runs main() when read whole: take its helpers only.
source = (HERE.parent / "bowerbird/card.py").read_text().rsplit("\nmain(", 1)[0]
helpers = {"__name__": "helpers"}
exec(compile(source, "bowerbird/card.py", "exec"), helpers)
fnv, bc1 = helpers["fnv"], helpers["bc1"]


def cover(sky, ground, ball, kind):
    image = Image.new("RGB", (208, 208), sky)
    d = ImageDraw.Draw(image)
    d.ellipse((128, 24, 188, 84), ball)
    if kind == 0:
        d.polygon([(0, 180), (70, 80), (150, 180)], ground)
        d.polygon([(70, 190), (150, 100), (230, 190)], tuple(c * 2 // 3 for c in ground))
    elif kind == 1:
        for x in range(12, 200, 44):
            d.rectangle((x, 120 - x % 70, x + 30, 208), ground)
    else:
        for i in range(5):
            d.ellipse((-60 + 30 * i, 120 + 18 * i, 270 - 30 * i, 320), tuple(max(0, c - 18 * i) for c in ground))
    d.rectangle((0, 182, 208, 208), tuple(c // 3 for c in ground))
    return image


def table(art, system, games):
    entries, blobs, at = [], b"", 0
    for path, image in games:
        data = bc1(image) + bc1(image.resize((52, 52)))
        data += bytes(-len(data) % 512)
        entries.append((fnv(path.encode()), at))
        blobs += data
        at += len(data) // 512
    body = b"".join(struct.pack("<QQIHHB3sI", game, 1, where, 208, 208, ord("B"), bytes(3), 0)
                    for game, where in sorted(entries))
    total = 14695981039346656037 ^ 1 ^ (len(games) << 32)
    for word in struct.unpack("<%dQ" % (len(body) // 8), body):
        total = (total ^ word) * 1099511628211 % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(games), 0)
    (art / (system + ".a")).write_bytes(head + body)
    (art / (system + ".pix")).write_bytes(blobs)


# Enough games for a second page, so the film can turn one.
MORE = ["3D SnowTank", "A Werewolf Tale", "Apothecary Larry", "Broken Link", "Entangled", "Ex Machina",
        "Fred Firefighter", "Kadu Bird", "MeteoRain", "Moonquake", "Naturette Advance",
        "Ninja Sack", "Snow Fight", "Space Twins", "Swapple"]


def main(card):
    for name in MORE:
        (card / "roms/GBA" / (name + ".gba")).write_bytes(bytes(512))
    subprocess.run([sys.executable, "-B", HERE.parents[1] / "bird-library-index.py", "--no-normalize",
                    card / "bird-data"], check=True, stdout=subprocess.DEVNULL)
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    table(art, "GBA", [
        ("/storage/roms/GBA/Metroid Fusion.gba", cover((250, 170, 110), (60, 90, 140), (255, 240, 180), 2)),
        ("/storage/roms/GBA/Golden Sun.gba", cover((40, 30, 80), (200, 110, 60), (255, 190, 90), 0)),
        ("/storage/roms/GBA/Pokemon Emerald Version.gba", cover((150, 215, 230), (70, 150, 80), (255, 225, 90), 2)),
    ])
    table(art, "SNES", [
        ("/storage/roms/SNES/Super Mario World.sfc", cover((30, 60, 70), (90, 160, 90), (220, 255, 200), 1)),
    ])


main(pathlib.Path(sys.argv[1]))
