#!/usr/bin/env python3
"""What Lyrebird's film wants on its made-up card besides: favorites (games and
a tape side by side), art for some games and none for others, and a kept photo.
Every title and picture is invented here. usage: card.py STORAGE  (run by
tools/look/demo.py). Needs Pillow."""
import os
import pathlib
import struct
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent


def load():
    # bowerbird's card.py runs main() when loaded, so only its two functions are taken.
    source = (HERE.parent / "bowerbird" / "card.py").read_text().replace("\nmain(pathlib.Path(sys.argv[1]))\n", "\n")
    space = {}
    exec(compile(source, "bowerbird-card", "exec"), space)
    return space["fnv"], space["bc1"]


fnv, bc1 = load()


def picture(sky, land, sun, hill):
    image = Image.new("RGB", (208, 208), sky)
    d = ImageDraw.Draw(image)
    for i in range(100):
        d.line((0, i, 208, i), tuple(int(a + (b - a) * i / 140) for a, b in zip(sky, sun)))
    d.ellipse((hill - 34, 40, hill + 34, 108), sun)
    d.polygon([(0, 150), (60, 82), (130, 160)], land)
    d.polygon([(70, 165), (150, 96), (208, 150), (208, 208), (70, 208), ], tuple(v * 2 // 3 for v in land))
    d.rectangle((0, 150, 208, 208), tuple(v // 2 for v in land))
    return image


def write_art(folder, system, games):
    entries, pix = [], bytearray()
    for path, image in games:
        small = image.resize((52, 52))
        at = len(pix) // 512
        blob = bc1(image) + bc1(small)
        pix += blob + bytes(-len(blob) % 512)
        entries.append((fnv(path.encode()), struct.pack("<QQIHHB3sI", fnv(path.encode()), at + 1, at,
                                                        208, 208, ord("B"), bytes(3), 0)))
    body = b"".join(e for _, e in sorted(entries))
    total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
    for word in struct.unpack(f"<{len(body) // 8}Q", body):
        total = (total ^ word) * 1099511628211 % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0)
    (folder / f"{system}.a").write_bytes(head + body)
    (folder / f"{system}.pix").write_bytes(pix)


def main(card):
    # What a theme's start archive may hold, for the test of a cold start.
    built = os.environ.get("LYREBIRD_BUILT_CHOICE")
    if built:
        theme = card.parent / "opt/bird/theme"
        theme.mkdir(parents=True)
        (theme / "choice").write_text(built + "\n")
    data = card / "bird-data"
    (data / "Bird/apps").mkdir(parents=True, exist_ok=True)
    (data / "Bird/apps/installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = data / "Bird/app-files/scraper"
    art.mkdir(parents=True)
    write_art(art, "GBA", [
        ("/storage/roms/GBA/Golden Sun.gba", picture((28, 24, 70), (90, 60, 120), (255, 150, 90), 140)),
        ("/storage/roms/GBA/Pokemon Emerald Version.gba", picture((110, 190, 200), (40, 120, 80), (255, 236, 150), 60))])
    write_art(art, "SNES", [
        ("/storage/roms/SNES/Super Mario World.sfc", picture((16, 50, 46), (50, 100, 60), (190, 255, 200), 110))])
    (data / "Bird/state/favorites.txt").write_text(
        "/storage/roms/GBA/Golden Sun.gba\n/storage/media/LISTEN/Road Trip/Toto - Africa.mp3\n"
        "/storage/roms/GBA/Pokemon Emerald Version.gba\n/storage/roms/GB/Super Mario Land 2.gb\n")
    photo = picture((250, 120, 110), (60, 40, 110), (255, 214, 120), 120).resize((720, 480))
    d = ImageDraw.Draw(photo)
    for x in range(60, 720, 130):
        d.ellipse((x, 90 + x % 70, x + 26, 122 + x % 70), (255, 240, 220))
    (data / "Bird/state/start-picture-new.rgb").write_bytes(photo.tobytes())


main(pathlib.Path(sys.argv[1]))
