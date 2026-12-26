#!/usr/bin/env python3
"""tools/look/demo.py for converted themes: the made-up card has box art for each
game, and the theme's two files where a handheld has them.
usage: demo.py PACK OUT [SCRIPT]   PACK is a folder convert.mjs wrote, or one without its files.
Every title, maker and picture is invented. Needs clang, ffmpeg and Pillow."""
import hashlib
import math
import os
import pathlib
import random
import runpy
import shutil
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
demo = runpy.run_path(str(HERE.parent / "look/demo.py"), run_name="demo")
card_of = runpy.run_path(str(HERE.parent / "look/demo.py"), run_name="demo")["make_card"]
MASK = 2**64 - 1
MORE = {"FC": ["Acorn Dash", "Bell Tower", "Cloud Kiln"], "N64": ["Harbour 64", "Skylark"], "GBC": ["Tidepool", "Wren & Co"],
        "PSP": ["Long Way Down"], "ARCADE": []}


def fnv(data, h=14695981039346656037):
    for b in data:
        h = (h ^ b) * 1099511628211 & MASK
    return h


def bc1(image):
    small, out = image.load(), bytearray()
    pack = lambda c: (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3
    for y in range(0, image.height, 4):
        for x in range(0, image.width, 4):
            block = [small[x + i, y + j] for j in range(4) for i in range(4)]
            high, low = max(block), min(block)
            if high == low:
                out += struct.pack("<HHI", pack(high), pack(low), 0)
                continue
            line = [a - b for a, b in zip(high, low)]
            size = sum(v * v for v in line)
            bits = 0
            for k, p in enumerate(block):
                t = sum((a - b) * v for a, b, v in zip(p, low, line)) / size
                bits |= (1 if t < 1 / 6 else 3 if t < .5 else 2 if t < 5 / 6 else 0) << 2 * k
            a, b = pack(high), pack(low)
            if a < b:  # the format wants the larger one first
                a, b, bits = b, a, bits ^ 0x55555555
            out += struct.pack("<HHI", a, b, 0 if a == b else bits)
    return bytes(out)


def cover(name, tall):
    """An invented box: a sky, hills, a sun and the title."""
    seed = random.Random(name)
    w, h = (200, 272) if tall else (272, 200)
    hue = seed.random()
    tone = lambda shift, light: tuple(int(255 * light * (.55 + .45 * math.cos(6.283 * (hue + shift + k / 3)))) for k in range(3))
    image = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(image)
    top, low = tone(0, 1), tone(.25, .75)
    for y in range(h):
        d.line((0, y, w, y), tuple((a * (h - y) + b * y) // h for a, b in zip(top, low)))
    r, x, y = seed.randint(24, 48), seed.randint(40, w - 40), seed.randint(90, 130)
    d.ellipse((x - r, y - r, x + r, y + r), tone(.5, 1))
    for layer in range(3):
        phase, base = seed.random() * 6, h * (.62 + .12 * layer)
        d.polygon([(0, h)] + [(i, base + 16 * math.sin(i / (30 + 9 * layer) + phase)) for i in range(0, w + 4, 4)] + [(w, h)], tone(.3 + layer * .06, .5 - .13 * layer))
    font = ImageFont.truetype(str(HERE.parent / "chorus/JosefinSans-700.ttf"), 30)
    words, lines = name.split(" (")[0].split(), [""]
    for word in words:
        if lines[-1] and d.textlength(f"{lines[-1]} {word}", font) > w - 24:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    for i, line in enumerate(lines[:3]):
        for off, tint in ((2, (0, 0, 0)), (0, (255, 255, 255))):
            d.text((w / 2 + off, 18 + i * 32 + off), line, tint, font, anchor="ma")
    return image


def write_art(storage, games, ext, root="/storage/roms"):
    """The scraper's art for every game, invented; games are {system: [name]}, ext {system: file ending}."""
    kept = pathlib.Path(os.environ.get("PLUMAGE_ART", "/tmp/plumage-art"))
    kept.mkdir(exist_ok=True)
    art = storage / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True)
    for system, names in games.items():
        entries, pix = [], bytearray(512)
        for name in names:
            image = cover(name, system in ("PS", "GB", "GBA", "GBC", "PSP", "FC"))
            file = kept / hashlib.sha1(f"2{name}{image.size}".encode()).hexdigest()
            if not file.exists():
                part = file.with_suffix(f".{os.getpid()}.{id(image)}")  # others may be making the same one
                part.write_bytes(bc1(image) + bc1(image.resize(((image.width + 3) // 4 + 3 & ~3, (image.height + 3) // 4 + 3 & ~3))))
                part.replace(file)
            at = len(pix) // 512
            pix += file.read_bytes()
            pix += bytes(-len(pix) % 512)
            about = len(pix) // 512
            seed = random.Random(name)
            text = lambda s, n: s.encode()[:n - 1].ljust(n, b"\0")
            pix += struct.pack("<HBB28s40s40s400s", seed.randint(1986, 2004), seed.randint(1, 2), 0, text(seed.choice(["Platform", "Puzzle", "Adventure", "Racing"]), 28), text(seed.choice(["Tern Works", "Studio Heron", "Little Auk"]), 40), text("Fieldfare", 40),
                               text("An invented game for this film. Cross the valley before the tide comes in, find the three lamps and bring everyone home.", 400))
            entries.append((fnv(f"{root}/{system}/{name}.{ext[system]}".encode()), at, image.width, image.height, about))
        entries.sort()
        body = b"".join(struct.pack("<QQIHHB3sI", g, g, at, w, h, ord("B"), bytes(3), about) for g, at, w, h, about in entries)
        total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
        for word in struct.unpack(f"<{len(body) // 8}Q", body):
            total = (total ^ word) * 1099511628211 & MASK
            total ^= total >> 32
        (art / f"{system}.a").write_bytes(struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0) + body)
        (art / f"{system}.pix").write_bytes(pix)


def write_played(storage):
    """Minutes invented for every game, as the Playtime app keeps them, so a theme that grows can be seen to."""
    lines = ["bird-playtime 1"]
    for file in sorted((storage / "roms").glob("*/*")):
        seconds = random.Random(file.stem).randrange(0, 40000)
        lines.append(f"t {seconds} 3 1750000000 /storage/roms/{file.parent.name}/{file.name}")
    at = storage / ".config/bird-apps/playtime"
    at.mkdir(parents=True, exist_ok=True)
    (at / "playtime-totals").write_text("\n".join(lines) + "\n")


def make_card(card):
    games = demo["GAMES"]
    games.update({k: v for k, v in MORE.items() if v})
    scope = card_of.__globals__
    scope["GAMES"] = games
    ext = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PSX": "chd", "FC": "nes", "N64": "z64", "GBC": "gbc", "PSP": "iso"}
    # The shared card knows five endings; ours has more systems.
    source = pathlib.Path(scope["__file__"]).read_text().replace('ext = {"GBA": "gba"', 'ext = {"FC": "nes", "N64": "z64", "GBC": "gbc", "PSP": "iso", "GBA": "gba"').replace('"PSX": ["', '"PS": ["').replace('"PSX": "chd"', '"PS": "chd"')
    space = {"__name__": "demo", "__file__": scope["__file__"]}
    exec(compile(source, scope["__file__"], "exec"), space)
    if globals().get("SMALL"):  # hostile.py draws many packs against a time limit: a few of each are enough
        kept = {"GBA": 5, "SNES": 4, "GB": 3, "MD": 2, "PS": 1}
        space["GAMES"] = {folder: names[:kept[folder]] for folder, names in space["GAMES"].items() if folder in kept}
        space["MEDIA"] = {folder: names[:2] for folder, names in space["MEDIA"].items() if folder in
                          ("LISTEN/Quiet Piano", "READ/To read", "WATCH/Shorts")}
        space["RECENT"] = ["roms/GBA/%s.gba" % n for n in space["GAMES"]["GBA"][:2]]
        space["FAVORITES"], space["COLLECTIONS"] = [], {}
    space["GAMES"].update({k: v for k, v in MORE.items() if v})
    space["make_card"](card)
    ext["PS"] = "chd"
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text("bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    write_art(card, space["GAMES"], ext)
    write_played(card)
    files = card / "bird-data/Bird/app-files/plumage"
    files.mkdir(parents=True)
    if (PACK / "theme.bird").exists():
        shutil.copy(PACK / "theme.bird", files / "theme.bird")
    early = card.parent / "opt/bird/theme"
    early.mkdir(parents=True)
    if (PACK / "start.bird").exists():  # without one: a package that brings no theme
        shutil.copy(PACK / "start.bird", early / "start.bird")


PACK = pathlib.Path(sys.argv[1]).resolve()
if __name__ == "__main__":
    demo["main"].__globals__["make_card"] = make_card
    script = sys.argv[3] if len(sys.argv) > 3 else str(HERE / "tour.txt")
    sys.argv = [sys.argv[0], "plumage", sys.argv[2], script]
    demo["main"]()
