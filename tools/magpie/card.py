#!/usr/bin/env python3
"""Made-up box art on the tour's card, so that the film shows what a list with
pictures looks like. usage: card.py STORAGE (tools/look/demo.py runs it)."""
import pathlib
import struct
import sys

MASK = (1 << 64) - 1
WIDTH, HEIGHT = 168, 232


def fnv(value, data):
    for byte in data:
        value = ((value ^ byte) * 1099511628211) & MASK
    return value


def box(n):
    """A plain invented cover: a sky, a hill and a sun, in another colour each."""
    sky = [(58, 108, 150), (150, 90, 112), (66, 128, 96)][n % 3]
    blocks = bytearray()
    for y in range(0, HEIGHT, 4):  # one colour to each 4x4 block, as the card keeps them
        for x in range(0, WIDTH, 4):
            r, g, b = (c + y // 3 for c in sky)
            if (x - 120) ** 2 + (y - 60) ** 2 < 26 ** 2:
                r, g, b = 246, 206, 120
            if y > 150 + ((x - 50 - 30 * n) ** 2) // 260:
                r, g, b = 22, 44, 52
            if x < 6 or x >= WIDTH - 6 or y < 6 or y >= HEIGHT - 6:
                r, g, b = 232, 228, 214
            c = (r & 255) >> 3 << 11 | (g & 255) >> 2 << 5 | (b & 255) >> 3
            blocks += struct.pack("<HHI", c, c, 0)
    return bytes(blocks) + bytes(len(blocks))  # and room where the small one would be


def main():
    card = pathlib.Path(sys.argv[1])
    data = card / "bird-data/Bird"
    art = data / "app-files/scraper"
    art.mkdir(parents=True)
    (data / "apps").mkdir()
    (data / "apps/installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t4096\tSCRAPER\nrow\tscraper\tmanage.content\tSCRAPER\nend\t2\n")
    games = ["Pebble Quest", "Quiet Harbour", "Reed Runner"]
    pix, entries = bytearray(), []
    for n, name in enumerate(games):
        path = f"/storage/roms/GB/{name}.gb"
        picture = box(n)
        entries.append((fnv(14695981039346656037, path.encode()), n + 1, len(pix) // 512, WIDTH, HEIGHT))
        pix += picture + b"\0" * (-len(picture) % 512)
    body = b"".join(struct.pack("<QQIHHB3sI", game, picture, at, w, h, ord("B"), b"\0\0\0", 0)
                    for game, picture, at, w, h in sorted(entries))
    serial, count = 1, len(entries)
    total = 14695981039346656037 ^ serial ^ (count << 32)
    for (word,) in struct.iter_unpack("<Q", body):
        total = ((total ^ word) * 1099511628211) & MASK
        total ^= total >> 32
    (art / "GB.a").write_bytes(struct.pack("<8sQQII", b"BIRDART1", serial, total, count, 0) + body)
    (art / "GB.pix").write_bytes(bytes(pix))
    for extra in ("Lantern Fields", "A Very Long Name For A Game About A Lighthouse And Its Keeper"):
        (card / f"roms/GB/{extra}.gb").write_bytes(b"\0" * 512)
    import subprocess, os
    subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[2] / "bird-library-index.py",
                    "--no-normalize", card / "bird-data"], check=True, stdout=subprocess.DEVNULL)
    if os.environ.get("LANGX"):
        (card / "bird-data/Bird/state/language").write_text(os.environ["LANGX"] + "\n")
        (card / "bird-data/Bird/languages").mkdir()
        import shutil
    if os.environ.get("KIDS"):
        (card / "bird-data/Bird/state/lock").write_text("kids\n")


if __name__ == "__main__":
    main()
