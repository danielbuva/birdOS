#!/usr/bin/env python3
"""The menu on a computer, behind and in the colours of several start pictures
(docs/START_PICTURE.md). The menu is ours, run by tools/look/film.c, on demo.py's
made-up card. The pictures are drawn here.
usage: film.py OUT [PICTURE ...]   writes OUT/colors.mp4 and OUT/sheet.png.
Pictures of your own replace the drawn ones. Needs clang, ffmpeg and Pillow."""
import importlib.util
import math
import pathlib
import random
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.dont_write_bytecode = True
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"kernel/rocknix/provision"))
import themes  # noqa: E402

SIZE = themes.SCREEN
FRAME = SIZE[0]*SIZE[1]*4
# Frames of 30 a second.
INTRO, PLAIN = 60, 75


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def gradient(*stops):
    column = Image.new("RGB", (1, SIZE[1]))
    for y in range(SIZE[1]):
        at = y/(SIZE[1]-1)*(len(stops)-1)
        a, b = stops[int(at)], stops[min(int(at)+1, len(stops)-1)]
        column.putpixel((0, y), tuple(round(a[c] + (b[c]-a[c])*(at % 1)) for c in range(3)))
    return column.resize(SIZE)


def hills(image, colors, seed):
    draw, rand = ImageDraw.Draw(image), random.Random(seed)
    for n, color in enumerate(colors):
        base, phase, long = 250 + n*70, rand.random()*6, 90 + rand.random()*80
        edge = [(x, base + 34*math.sin(x/long + phase) + 14*math.sin(x/31 + phase*2)) for x in range(0, 725, 6)]
        draw.polygon(edge + [(720, 480), (0, 480)], fill=color)
    return image


def drawn():
    sunset = gradient((46, 24, 84), (214, 72, 92), (255, 176, 74))
    ImageDraw.Draw(sunset).ellipse((520, 150, 640, 270), fill=(255, 226, 150))
    forest = hills(gradient((170, 214, 190), (214, 232, 204)), [(92, 150, 100), (44, 108, 70), (18, 66, 44)], 2)
    sea = hills(gradient((120, 196, 255), (206, 236, 255)), [(30, 128, 196), (16, 92, 164), (8, 60, 128)], 5)
    snow = hills(gradient((250, 252, 255), (232, 240, 250)), [(255, 255, 255), (224, 234, 248), (246, 250, 255)], 7)
    flowers = gradient((88, 148, 52), (52, 104, 36))
    draw, rand = ImageDraw.Draw(flowers), random.Random(4)
    for _ in range(170):
        x, y, r = rand.randrange(720), rand.randrange(480), rand.randrange(8, 24)
        for turn in range(6):
            dx, dy = r*math.cos(turn*math.pi/3), r*math.sin(turn*math.pi/3)
            draw.ellipse((x+dx-r*.7, y+dy-r*.7, x+dx+r*.7, y+dy+r*.7), fill=(250, 208, 30))
        draw.ellipse((x-r*.6, y-r*.6, x+r*.6, y+r*.6), fill=(150, 84, 20))
    night = gradient((6, 4, 22), (24, 8, 54))
    draw = ImageDraw.Draw(night)
    for x in range(-720, 1441, 80):
        draw.line((360 + (x-360)//6, 300, x, 480), fill=(236, 40, 190), width=3)
    for y in (300, 312, 330, 356, 394, 448):
        draw.line((0, y, 720, y), fill=(236, 40, 190), width=3)
    draw.ellipse((300, 90, 420, 210), fill=(40, 220, 236))
    grey = hills(gradient((60, 60, 60), (200, 200, 200)), [(130, 130, 130), (84, 84, 84), (36, 36, 36)], 9)
    return [("sunset", sunset), ("forest", forest), ("sea", sea), ("snow", snow),
            ("flowers", flowers), ("neon night", night), ("black and white", grey)]


def labelled(image, text):
    image = image.copy()
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(28)
    width = draw.textlength(text, font)
    draw.rectangle((0, 422, width + 40, 468), fill=(0, 0, 0))
    draw.text((20, 428), text, font=font, fill=(255, 255, 255))
    return image


def main():
    out = pathlib.Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pictures = [(pathlib.Path(p).stem, ImageOps.fit(ImageOps.exif_transpose(Image.open(p)).convert("RGB"), SIZE))
                for p in sys.argv[2:]] or drawn()
    bootlogo = load("bootlogo", ROOT/"firmware/generate-launcher-bootlogo.py")
    demo = load("demo", ROOT/"tools/look/demo.py")
    bgr = bootlogo.load_png_bgr(ROOT/"firmware/assets/bird-launcher-backdrop.png")
    ours = Image.frombytes("RGB", SIZE, bytes(bgr), "raw", "BGR")
    themes.FOOTER, footer = (0, 0, 0, 0), themes.FOOTER
    build = themes.wallpaper(ours.tobytes())  # the build's own file, byte for byte
    themes.FOOTER = footer
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        demo.make_card(tmp/"storage")
        battery = tmp/"sys/class/power_supply/battery"
        battery.mkdir(parents=True)
        (battery/"capacity").write_text("64\n")
        (battery/"status").write_text("Discharging\n")
        (tmp/"run/bird").mkdir(parents=True)
        (tmp/"run/bird/application-contract-ready").touch()
        (tmp/"base").mkdir()
        subprocess.run(["clang", "-std=gnu11", "-O2", "-w", "-DFILM_PLAIN",
                        '-DBIRD_STATIC_BASE_PATH="/base/launcher-base.xrgb"',
                        "-o", tmp/"film", ROOT/"tools/look/film.c"], check=True)
        # Open PLAY, its systems and a list of games, move, and come back.
        (tmp/"tour").write_text("900 .\n500 d\n400 u\n500 a\n700 d\n700 a\n800 a\n600 d\n500 d\n1200 p games\n"
                                "700 b\n500 b\n500 b\n700 p home\n900 .\n")
        sheet = []
        encoder = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
                                    "-s", "720x480", "-r", "30", "-i", "-", "-pix_fmt", "yuv420p", "-crf", "20",
                                    out/"colors.mp4"], stdin=subprocess.PIPE)

        def still(image, frames):
            encoder.stdin.write(image.convert("RGBX").tobytes("raw", "BGRX") * frames)

        def menu(base):
            (tmp/"base/launcher-base.xrgb").write_bytes(base)
            state = tmp/"storage/bird-data/Bird/state"
            for left in state.glob("*"):
                if left.name not in ("recent.txt", "favorites.txt") and left.is_file():
                    left.unlink()
            ran = subprocess.run([tmp/"film", tmp, tmp/"tour"], capture_output=True, check=True)
            noted = {w[2]: int(w[1]) for w in (line.split() for line in ran.stderr.decode().splitlines())
                     if w and w[0] == "frame"}
            frames = {name: Image.frombytes("RGB", SIZE, ran.stdout[n*FRAME:(n+1)*FRAME], "raw", "BGRX")
                      for name, n in noted.items()}
            return ran.stdout, frames

        video, frames = menu(build)
        still(labelled(frames["home"], "birdOS as it comes"), PLAIN)
        for name, image in pictures:
            rgb = image.tobytes()
            # The handheld draws a detailed photo more coarsely, to start as fast.
            video, frames = menu(themes.wallpaper(themes.plainer(rgb, 64, 1), themes.menu_colors(rgb)))
            still(labelled(image, "chosen picture: " + name), INTRO)
            encoder.stdin.write(video)
            sheet.append((name, image, frames["home"], frames["games"]))
        encoder.stdin.close()
        if encoder.wait():
            sys.exit("ffmpeg failed")
    board = Image.new("RGB", (1080, 244*len(sheet)), (20, 20, 20))
    for row, (name, *shots) in enumerate(sheet):
        for column, shot in enumerate(shots):
            board.paste(shot.resize((360, 240), Image.LANCZOS), (column*360, row*244))
    board.save(out/"sheet.png")


if __name__ == "__main__":
    main()
