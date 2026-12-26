#!/usr/bin/env python3
"""What Peacock's tour wants on the made-up card: the scraper installed, and
pictures for some of the games, painted here (every title and picture is
invented). The other games have none, to show the drawn cards beside them.
usage: card.py STORAGE (tools/look/demo.py runs it)."""
import math
import pathlib
import random
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

FONT = pathlib.Path(__file__).resolve().parents[1] / "xmbird/MPLUS1p-Regular.ttf"
# system: (file ending, picture size, games with a picture)
PICTURES = {
    "GBA": ("gba", (272, 272), ["Metroid Fusion", "Castlevania - Aria of Sorrow", "Golden Sun", "The Legend of Zelda - The Minish Cap"]),
    "SNES": ("sfc", (288, 208), ["Super Metroid", "Chrono Trigger", "Donkey Kong Country"]),
    "MD": ("md", (196, 272), ["Streets of Rage 2"]),
}


def mix(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def cover(title, size):
    """A landscape of its own for each title."""
    w, h = size
    r = random.Random(title)
    skies = [((24, 32, 88), (242, 132, 92)), ((10, 60, 90), (150, 226, 214)), ((70, 20, 70), (255, 184, 108)),
             ((12, 18, 40), (84, 96, 180)), ((200, 70, 50), (255, 222, 140)), ((20, 90, 70), (210, 240, 160))]
    top, low = r.choice(skies)
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(h):
        draw.line((0, y, w, y), fill=mix(top, low, y / h))
    for _ in range(50):
        x, y = r.randrange(w), r.randrange(h // 2)
        draw.point((x, y), fill=mix(top, (255, 255, 255), r.random()))
    sx, sy, sr = r.randrange(w // 4, 3 * w // 4), r.randrange(h // 3, h // 2), r.randrange(w // 8, w // 5)
    draw.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=mix(low, (255, 250, 220), .7))
    for layer in range(3):
        base = h * (0.56 + 0.13 * layer)
        phase, step = r.random() * 9, r.uniform(1.2, 2.6)
        ridge = [(x, base - abs(math.sin(x / w * math.pi * step + phase)) * h * (0.22 - 0.05 * layer)
                  - r.random() * 3) for x in range(0, w + 8, 8)]
        draw.polygon(ridge + [(w, h), (0, h)], fill=mix(mix(top, (0, 0, 0), .25 * layer), low, .35 - .12 * layer))
    words = title.upper().split()
    big = ImageFont.truetype(str(FONT), min(46, int(w * 1.5 / max(map(len, words)))))
    for i, word in enumerate(words):
        at = (w // 2, 14 + i * big.size + big.size // 2)
        draw.text((at[0] + 2, at[1] + 3), word, font=big, anchor="mm", fill=(0, 0, 0))
        draw.text(at, word, font=big, anchor="mm", fill=(255, 248, 230), stroke_width=1, stroke_fill=(255, 248, 230))
    draw.rectangle((3, 3, w - 4, h - 4), outline=(255, 248, 230), width=2)
    return image


def bc1(image):
    """4x4 blocks of two colours and the two between (apps/scraper/bird-art.h)."""
    w, h = image.size
    pixels = image.load()
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            block = [pixels[min(bx + x, w - 1), min(by + y, h - 1)] for y in range(4) for x in range(4)]
            light = sorted(block, key=lambda c: 2 * c[0] + 5 * c[1] + c[2])
            ends = [(c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3 for c in (light[-1], light[0])]
            a, b = light[-1], light[0]
            colours = [a, b, mix(a, b, 1 / 3), mix(a, b, 2 / 3)]
            bits = 0
            for i, c in enumerate(block):
                best = min(range(4), key=lambda n: sum((c[k] - colours[n][k]) ** 2 for k in range(3)))
                bits |= best << (2 * i)
            out += struct.pack("<HHI", ends[0], ends[1], bits)
    return bytes(out)


def fnv(text):
    value = 14695981039346656037
    for byte in text.encode():
        value = (value ^ byte) * 1099511628211 % 2**64
    return value


def main():
    card = pathlib.Path(sys.argv[1])
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True, exist_ok=True)
    for system, (ending, size, titles) in PICTURES.items():
        pix, entries = bytearray(), []
        for number, title in enumerate(titles):
            image = cover(title, size)
            small = image.resize(((size[0] + 3) // 4, (size[1] + 3) // 4))
            at = len(pix) // 512
            data = bc1(image) + bc1(small)
            pix += data + bytes(-len(data) % 512)
            game = fnv(f"/storage/roms/{system}/{title}.{ending}")
            entries.append((game, struct.pack("<QQIHHB3sI", game, number + 1, at, *size, ord("B"), bytes(3), 0)))
        table = b"".join(entry for _, entry in sorted(entries))
        total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
        for (word,) in struct.iter_unpack("<Q", table):
            total = (total ^ word) * 1099511628211 % 2**64
            total ^= total >> 32
        (art / f"{system}.a").write_bytes(struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0) + table)
        (art / f"{system}.pix").write_bytes(pix)


if __name__ == "__main__":
    main()
