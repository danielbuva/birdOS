#!/usr/bin/env python3
"""The sample library: the games of the demo card (library.tsv), their details and their covers.

usage: library.py CARD      writes the pictures and details into CARD as the Scraper would (docs/SCRAPER.md)
       library.py --png DIR writes the covers as DIR/FOLDER/NAME.png

Covers come from the libretro-thumbnails project and are kept in BIRD_COVERS (~/.cache/bird-covers), never in this
repository. Game names and artwork belong to their owners. Needs Pillow."""
import io
import os
import pathlib
import struct
import sys
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPOS = {"GBA": "Nintendo_-_Game_Boy_Advance", "SNES": "Nintendo_-_Super_Nintendo_Entertainment_System",
         "GB": "Nintendo_-_Game_Boy", "GBC": "Nintendo_-_Game_Boy_Color",
         "FC": "Nintendo_-_Nintendo_Entertainment_System", "MD": "Sega_-_Mega_Drive_-_Genesis",
         "PS": "Sony_-_PlayStation"}
EXT = {"GBA": "gba", "SNES": "sfc", "GB": "gb", "MD": "md", "PS": "chd", "FC": "nes", "GBC": "gbc"}
# The room a cover is fitted into. The Scraper's own is 288x272 (bird-art.h).
BOX = tuple(map(int, os.environ.get("BIRD_COVERS_BOX", "208x208").split("x")))


def games():
    rows = [line.split("\t") for line in (HERE / "library.tsv").read_text().splitlines()
            if line and not line.startswith("#")]
    return [dict(zip(("folder", "name", "cover", "year", "players", "genre", "maker"), row)) for row in rows]


def fetch(folder, cover, kind="Named_Boxarts"):
    """The cover's bytes, from the cache or the project. Some of its files are links: a name in place of a picture."""
    cache = pathlib.Path(os.environ.get("BIRD_COVERS") or pathlib.Path.home() / ".cache/bird-covers")
    at = cache / folder / (f"{cover}.png" if kind == "Named_Boxarts" else f"{kind}/{cover}.png")
    if at.exists():
        return at.read_bytes()
    name = cover + ".png"
    for _ in range(3):
        url = (f"https://raw.githubusercontent.com/libretro-thumbnails/{REPOS[folder]}/master/{kind}/"
               + urllib.parse.quote(name.replace("&", "_")))
        with urllib.request.urlopen(url, timeout=60) as reply:
            data = reply.read()
        if data.startswith(b"\x89PNG"):
            at.parent.mkdir(parents=True, exist_ok=True)
            at.write_bytes(data)
            return data
        name = data.decode().strip().removesuffix(".png") + ".png"
    raise SystemExit(f"library: no picture for {folder} {cover}")


# What the real covers above come to in the Scraper's 288x272 room.
MADE_SIZE = {"SNES": (288, 192), "FC": (176, 272), "MD": (192, 272)}


def made(game):
    """A cover of our own, the size of the real one: bands and blocks in colors
    taken from the name. The stored form (BC1) has one size for any picture of
    these dimensions, so a timing is the same as with box art."""
    from PIL import Image, ImageDraw
    width, height = MADE_SIZE.get(game["folder"], (272, 272))
    seed = fnv(game["name"].encode())
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(0, height, 4):
        draw.rectangle((0, y, width, y + 3), tuple((seed >> s & 127) + y * 100 // height for s in (0, 8, 16)))
    for n in range(24):
        bits = fnv(f"{game['name']}{n}".encode())
        x, y = bits % width, (bits >> 16) % height
        draw.rectangle((x, y, x + 8 + (bits >> 32) % 60, y + 8 + (bits >> 40) % 60),
                       tuple(bits >> s & 255 for s in (40, 48, 56)))
    return image


def picture(game, kind="Named_Boxarts"):
    from PIL import Image
    if os.environ.get("BIRD_COVERS_MADE"):
        image = made(game)
    else:
        image = Image.open(io.BytesIO(fetch(game["folder"], game["cover"], kind))).convert("RGB")
        image.thumbnail(BOX, Image.Resampling.LANCZOS)
    if os.environ.get("BIRD_COVERS_MARK"):  # pictures.py: find where a film shows covers
        image = Image.new("RGB", image.size, (255, 0, 255))
    # BC1 takes whole blocks of four, and the small copy is a quarter.
    return image.resize((max(16, image.width // 16 * 16), max(16, image.height // 16 * 16)), Image.Resampling.LANCZOS)


def fnv(data):
    h = 14695981039346656037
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
            if pack(high) < pack(low):
                high, low = low, high
            colors = [high, low, tuple((2 * a + b) // 3 for a, b in zip(high, low)),
                      tuple((a + 2 * b) // 3 for a, b in zip(high, low))]
            bits = 0
            for k, p in enumerate(block):
                best = min(range(4), key=lambda i: sum((a - b) ** 2 for a, b in zip(p, colors[i])))
                bits |= best << (2 * k)
            out += struct.pack("<HHI", pack(high), pack(low), bits)
    return bytes(out)


def about(game):
    """apps/scraper/bird-art.h, struct art_about: one sector."""
    text = lambda s, n: s.encode("ascii")[:n - 1].ljust(n, b"\0")
    return (struct.pack("<HBB", int(game["year"]), int(game["players"]), 0) + text(game["genre"], 28)
            + text(game["maker"], 40) + text("", 40) + text("", 400))


def wanted():
    """Not when BIRD_NO_COVERS is set: a test, or a film made with no network."""
    return not os.environ.get("BIRD_NO_COVERS")


def blocks(image):
    """An ordinary Scraper picture and its quarter-size copy."""
    width, height = image.size
    return width, height, bc1(image) + bc1(image.resize((width // 4, height // 4)))


def dress(card, kind="Named_Boxarts", store="", *, encode=None, encoding="B"):
    """CARD is what demo.make_card made. One table a system, as the Scraper writes them.
    A card with Bird/want-snaps gets the pictures of games in play too, as the Scraper's Screenshots.
    A look can supply a separate store with another encoding. Its encoder takes
    a game and a picture kind and returns the width, height and packed bytes."""
    if not store and (card / "bird-data/Bird/want-snaps").exists():
        dress(card, "Named_Snaps", ".snap")
    art = card / "bird-data/Bird/app-files/scraper"
    art.mkdir(parents=True, exist_ok=True)
    systems = {}
    for game in games():
        systems.setdefault(game["folder"], []).append(game)
    for folder, rows in systems.items():
        entries, blobs, at = [], b"", 0
        for game in rows:
            path = f"/storage/roms/{folder}/{game['name']}.{EXT[folder]}"
            width = height = 0
            data = b""
            if game["cover"] != "-":
                width, height, data = encode(game, kind) if encode else blocks(picture(game, kind))
                data += bytes(-len(data) % 512)
            sectors = len(data) // 512
            entries.append((fnv(path.encode()), fnv(data) or 1, at, width, height, at + sectors))
            blobs += data + about(game)
            at += sectors + 1
        body = b"".join(struct.pack("<QQIHHB3sI", game, which, where, w, h, ord(encoding), bytes(3), facts)
                        for game, which, where, w, h, facts in sorted(entries))
        total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
        for word in struct.unpack("<%dQ" % (len(body) // 8), body):
            total = (total ^ word) * 1099511628211 % 2**64
            total ^= total >> 32
        (art / f"{folder}{store}.a").write_bytes(struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0) + body)
        (art / f"{folder}{store}.pix").write_bytes(blobs)
        (art / f"{folder}{store}.b").unlink(missing_ok=True)


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--png":
        for game in games():
            if game["cover"] != "-":
                out = pathlib.Path(sys.argv[2]) / game["folder"]
                out.mkdir(parents=True, exist_ok=True)
                picture(game).save(out / f"{game['name']}.png")
    elif len(sys.argv) == 2:
        dress(pathlib.Path(sys.argv[1]))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
