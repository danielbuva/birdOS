#!/usr/bin/env python3
"""Lookout's film: the shared one (tools/look/demo.py) with a longer list of
invented games, box art drawn here for two of them, so that a game's own picture
shows in the lens, and the lever click under each press. The click is only in the
film: no build plays menu sounds for a theme yet.
usage: demo.py OUT [SCRIPT]   Needs clang, ffmpeg, Pillow."""
import importlib.util
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("look_demo", ROOT / "tools/look/demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
demo.GAMES["GBA"] += ["Fern Hollow", "Glass Orchard", "Hollow Reef", "Iron Kite", "Juniper Run", "Kettle Point",
                      "Lark Valley", "Marble Tide", "North Lantern", "Owl Court", "Plum Station", "Quill Harbour",
                      "River Glass"]
M = (1 << 64) - 1


def art_hash(path):
    h = 14695981039346656037
    for byte in path.encode():
        h = ((h ^ byte) * 1099511628211) & M
    return h


def bc1(image):
    """A picture as the scraper stores it: 4x4 blocks of 8 bytes."""
    pixels, out = image.load(), bytearray()
    pack = lambda c: (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | c[2] >> 3
    for y in range(0, image.height, 4):
        for x in range(0, image.width, 4):
            block = [pixels[min(x + i, image.width - 1), min(y + j, image.height - 1)]
                     for j in range(4) for i in range(4)]
            high, low = max(block, key=sum), min(block, key=sum)
            colors = [high, low, tuple((2 * a + b) // 3 for a, b in zip(high, low)),
                      tuple((a + 2 * b) // 3 for a, b in zip(high, low))]
            bits = 0
            for i, p in enumerate(block):
                best = min(range(4), key=lambda k: sum((a - b) ** 2 for a, b in zip(p, colors[k])))
                bits |= best << (2 * i)
            out += struct.pack("<HHI", pack(high), pack(low), bits)
    return bytes(out)


def make_art(card):
    """Box art for two made-up games, and the scraper's row (docs/SCRAPER.md)."""
    apps = card / "bird-data/Bird/apps"
    apps.mkdir(parents=True)
    (apps / "installed.tsv").write_text(
        "bird-apps 1\napp\tscraper\t1\t1.0\t204800\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n")
    folder = card / "bird-data/Bird/app-files/scraper"
    folder.mkdir(parents=True)
    font = ImageFont.truetype(str(ROOT / "tools/xmbird/MPLUS1p-Regular.ttf"), 30)
    entries, pix = [], bytearray()
    for name, sky, ground in (("Anchor Bay", (40, 110, 170), (20, 60, 90)),
                              ("Brass Meridian", (200, 140, 60), (90, 50, 30))):
        image = Image.new("RGB", (192, 264), sky)
        draw = ImageDraw.Draw(image)
        draw.ellipse((56, 70, 136, 150), fill=(250, 220, 140))
        draw.polygon(((0, 210), (70, 130), (130, 200), (160, 160), (192, 200), (192, 264), (0, 264)), fill=ground)
        for i, word in enumerate(name.split()):
            draw.text((96, 26 + i * 34), word.upper(), font=font, fill=(255, 255, 255), anchor="mm")
        draw.rectangle((0, 0, 191, 263), outline=(240, 240, 240), width=4)
        entries.append((art_hash(f"/storage/roms/GBA/{name}.gba"), len(pix) // 512, image.size))
        data = bc1(image) + bc1(image.resize((48, 66)))
        pix += data + bytes(-len(data) % 512)
    (folder / "GBA.pix").write_bytes(bytes(pix))
    table = b"".join(struct.pack("<QQIHHB3sI", game, game, at, size[0], size[1], ord("B"), b"\0\0\0", 0)
                     for game, at, size in sorted(entries))
    total = 14695981039346656037 ^ 1 ^ (len(entries) << 32)
    for (word,) in struct.iter_unpack("<Q", table):
        total = ((total ^ word) * 1099511628211) & M
        total ^= total >> 32
    head = struct.pack("<QQQII", 0x3154524144524942, 1, total, len(entries), 0)
    (folder / "GBA.a").write_bytes(head + table)


def add_clicks(video, script):
    """The script says when each button is pressed (film.c counts its waits)."""
    at, presses = 0, []
    for line in script.read_text().splitlines():
        words = line.split()
        if len(words) >= 2:
            at += int(words[0])
            if words[1][0] in "udlrabxyLR":
                presses.append(at * 30 // 1000)
    with wave.open(str(ROOT / "apps/lookout/lever.wav")) as click:
        rate, sound = click.getframerate(), click.readframes(click.getnframes())
    track = bytearray(2 * rate * (at // 1000 + 3))
    for frame in presses:
        start = 2 * (frame * rate // 30)
        track[start:start + len(sound)] = sound
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        with wave.open(str(tmp / "track.wav"), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(bytes(track))
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", tmp / "track.wav", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "96k", "-shortest", tmp / "with.mp4"], check=True)
        shutil.copyfile(tmp / "with.mp4", video)


def main():
    out = pathlib.Path(sys.argv[1]).resolve()
    script = pathlib.Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else ROOT / "tools/lookout/tour.txt"
    make_card = demo.make_card

    def with_art(card):
        make_card(card)
        make_art(card)

    demo.make_card = with_art
    sys.argv = [sys.argv[0], "lookout", str(out), str(script)]
    os.environ["BIRD_FILM_VIDEO"] = "1"  # The clicks go into the video, also in a test.
    demo.main()
    add_clicks(out / "lookout.mp4", script)


if __name__ == "__main__":
    main()
