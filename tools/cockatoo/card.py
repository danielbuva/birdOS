#!/usr/bin/env python3
"""The film's card with box art for one system, so that the film shows cards with
a picture beside cards with a friend. The art is invented here.
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import pathlib
import struct
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
source = (HERE.parent / "bowerbird/card.py").read_text().replace("main(pathlib.Path(sys.argv[1]))", "")
tools = {}
exec(compile(source, "bowerbird/card.py", "exec"), tools)  # its picture format: fnv and bc1


def cover(sky, ground, thing):
    image = Image.new("RGB", (208, 176), sky)
    d = ImageDraw.Draw(image)
    d.ellipse((-60, 110, 150, 260), ground)
    d.ellipse((80, 124, 280, 250), tuple(v * 4 // 5 for v in ground))
    thing(d)
    return image


COVERS = {
    "Super Boss Gaiden": cover((40, 50, 110), (60, 90, 80), lambda d: (
        d.rectangle((78, 50, 130, 140), (190, 170, 150)), d.polygon([(70, 52), (104, 16), (138, 52)], (200, 80, 70)),
        d.rectangle((94, 74, 114, 100), (255, 214, 90)), d.ellipse((160, 18, 188, 46), (250, 240, 200)))),
    "N-Warp Daisakusen": cover((150, 215, 230), (90, 170, 80), lambda d: (
        d.rectangle((96, 80, 112, 140), (140, 100, 70)), d.ellipse((58, 28, 150, 100), (60, 140, 70)),
        d.ellipse((88, 52, 100, 64), (255, 240, 120)), d.ellipse((118, 70, 128, 80), (255, 240, 120)))),
    "Skipp and Friends": cover((30, 36, 90), (30, 90, 140), lambda d: (
        d.polygon([(40, 100), (170, 100), (150, 132), (62, 132)], (230, 100, 90)),
        d.rectangle((76, 72, 138, 100), (240, 236, 220)), d.rectangle((96, 46, 112, 72), (240, 180, 70)),
        d.ellipse((30, 20, 62, 52), (250, 240, 200)))),
    "Sydney Hunter and the Caverns of Death": cover((60, 40, 100), (110, 80, 150), lambda d: (
        d.ellipse((64, 36, 140, 112), (255, 180, 80)), d.arc((30, 52, 176, 104), 0, 360, (240, 230, 250), 7),
        d.ellipse((168, 22, 184, 38), (150, 230, 220)), d.ellipse((24, 112, 36, 124), (255, 255, 255)))),
}


def main(card):
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    pix, entries = bytearray(), []
    for name, image in COVERS.items():
        at = len(pix) // 512
        data = tools["bc1"](image) + tools["bc1"](image.resize((52, 44)))
        pix += data + bytes(-len(data) % 512)
        game = tools["fnv"](f"/storage/roms/SNES/{name}.sfc".encode())
        entries.append(struct.pack("<QQIHHB3sI", game, len(entries) + 1, at, image.width, image.height,
                                   ord("B"), bytes(3), 0))
    entries.sort(key=lambda e: struct.unpack_from("<Q", e)[0])
    table = b"".join(entries)
    total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
    for (word,) in struct.iter_unpack("<Q", table):
        total = (total ^ word) * 1099511628211 % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0)
    (art / "SNES.a").write_bytes(head + table)
    (art / "SNES.pix").write_bytes(pix)


main(pathlib.Path(sys.argv[1]))
