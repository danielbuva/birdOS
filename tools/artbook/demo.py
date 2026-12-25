#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/look/demo.py for Art Book Next: the made-up card with more systems, one
game's box art and details, and the art pack where the start archive puts it.
usage: demo.py PACK OUT [SCRIPT]   PACK is make-pack.py's folder."""
import os
import pathlib
import runpy
import shutil
import struct
import subprocess
import sys

from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
demo = runpy.run_path(str(HERE.parent / "look/demo.py"), run_name="demo")
PACK = pathlib.Path(sys.argv[1]).resolve()
GAMES = dict(demo["GAMES"])
GAMES.pop("PSX")
for folder, names in {
        "PS": ["The Very Long Voyage of the Paper Lighthouse and Its Keeper (Disc 1)", "Cinder Road"],
        "FC": ["Acorn Run", "Blue Kite"], "GBC": ["Salt Marsh"], "GG": ["Harbour Lights"],
        "N64": ["Far Field"]}.items():
    GAMES[folder] = names
EXT = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PS": "chd", "FC": "nes",
       "GBC": "gbc", "GG": "gg", "N64": "z64"}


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


def shared_card(card):
    """tools/look/demo.py's card, with these systems."""
    state = card / "bird-data/Bird/state"
    state.mkdir(parents=True)
    for folder, names in GAMES.items():
        (card / "roms" / folder).mkdir(parents=True)
        for name in names:
            (card / "roms" / folder / f"{name}.{EXT[folder]}").write_bytes(b"\0" * 512)
    for folder, names in demo["MEDIA"].items():
        (card / "media" / folder).mkdir(parents=True)
        for name in names:
            (card / "media" / folder / name).write_bytes(b"\0")
    for name, target in (("ROMS", "../roms"), ("MEDIA", "../media")):
        (card / "bird-data" / name).symlink_to(target)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize",
                    card / "bird-data"], check=True, stdout=subprocess.DEVNULL)
    (state / "recent.txt").write_text(
        "/storage/roms/GB/Pebble Quest.gb\n/storage/roms/SNES/Mosslight.sfc\n")
    (state / "favorites.txt").write_text("")
    clock = card / ".config/bird-apps/clock"
    clock.mkdir(parents=True)
    (clock / "clock.tsv").write_text("bird-clock 1\nzone\tEurope/Madrid\n")


def make_card(card):
    shared_card(card)
    root = card.parent
    theme = root / "opt/bird/theme"
    theme.mkdir(parents=True)
    # A file the pack folder lacks is left out: none at all gives the plain menu.
    # SYSTEMS_ON_CARD=1 puts the systems' art on the card instead.
    on_card = card / "bird-data/Bird/app-files/artbook"
    on_card.mkdir(parents=True)
    for name in ("first.abn", "systems.abn"):
        where = on_card if name == "systems.abn" and os.environ.get("SYSTEMS_ON_CARD") else theme
        if (PACK / name).is_file():
            shutil.copy(PACK / name, where / name)
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    # apps/scraper/bird-art.h: one game with a picture and its details.
    picture = bc1(cover())
    picture += bytes(-len(picture) % 512)
    about = struct.pack("<HBB28s40s40s400s", 1994, 2, 0, b"Platform", b"Invented", b"", b"")
    entry = struct.pack("<QQIHHB3sI", fnv(b"/storage/roms/GB/Pebble Quest.gb"), 1, 0, 208,
                        208, ord("B"), bytes(3), len(picture) // 512)
    total = 14695981039346656037 ^ 1 ^ (1 << 32)
    for word in struct.unpack("<4Q", entry):
        total = (total ^ word) * 1099511628211 % 2**64
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, 1, 0)
    (art / "GB.a").write_bytes(head + entry)
    (art / "GB.pix").write_bytes(picture + about)


demo["main"].__globals__["make_card"] = make_card
script = sys.argv[3] if len(sys.argv) > 3 else str(HERE / "tour.txt")
sys.argv = [sys.argv[0], "artbook", sys.argv[2], script]
demo["main"]()
