#!/usr/bin/env python3
"""Cuts Shrike's figures out of the Morevna Project's published art: the white
paper goes, and each is scaled to its place on the screen and cropped there.
Run once, when the art changes; what it writes (art/*.png) is in the repository.

usage: cut.py DOWNLOADS    a folder holding the files named in FIGURES, each
fetched from https://morevnaproject.org/wp-content/uploads/<its path>.
Credits and licence: apps/shrike/README.md."""
import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
# name, path under uploads/, box in the file as fractions, height on screen,
# left edge and top on screen, how white the paper is
FIGURES = [
    ("katana", "2023/07/morevna-with-katana.png", (0.02, 0.0, 1.0, 1.0), 560, 290, 2, 249),
    ("guard", "2024/01/Morevna-01.png", (0.095, 0.165, 0.329, 0.900), 640, 392, 4, 249),
    ("turn", "2024/01/Morevna-01.png", (0.331, 0.165, 0.530, 0.900), 640, 372, 4, 249),
    ("ivan", "2026/07/ivan-tsarevich-scaled.png", (0.300, 0.210, 0.530, 0.885), 600, 374, 6, 236),
]
SCREEN_W, FOOT = 720, 436


def keep_figure(alpha):
    """Only the largest piece stays: not a neighbour's sword or a caption."""
    mask = alpha.point(lambda v: 255 if v else 0)
    pixels = mask.load()
    best, size = None, 0
    for y in range(0, mask.height, 4):
        for x in range(0, mask.width, 4):
            if pixels[x, y] != 255:
                continue
            ImageDraw.floodfill(mask, (x, y), 128)
            piece = mask.point(lambda v: 255 if v == 128 else 0)
            count = piece.histogram()[255]
            if count > size:
                best, size = piece, count
            mask.paste(64, (0, 0), piece)
            pixels = mask.load()
    alpha.paste(ImageChops.multiply(alpha, best))


def cut(source, white):
    """Alpha 0 where the paper is: large patches of pure white."""
    rgb = source.convert("RGB")
    r, g, b = rgb.split()
    least = ImageChops.darker(ImageChops.darker(r, g), b)
    paper = least.point(lambda v: 255 if v >= white else 0)
    alpha = Image.new("L", rgb.size, 255)
    width, height = rgb.size
    pixels = paper.load()
    for y in range(0, height, 6):
        for x in range(0, width, 6):
            if pixels[x, y] != 255:
                continue
            ImageDraw.floodfill(paper, (x, y), 128)
            patch = paper.point(lambda v: 255 if v == 128 else 0)
            box = patch.getbbox()
            if patch.histogram()[255] > 600 or box[0] == 0 or box[1] == 0 or box[2] == width or box[3] == height:
                alpha.paste(0, (0, 0), patch)
            paper.paste(64, (0, 0), patch)
            pixels = paper.load()
    keep_figure(alpha)
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def main():
    downloads = pathlib.Path(sys.argv[1])
    for name, path, frac, height, left, top, white in FIGURES:
        image = Image.open(downloads / pathlib.Path(path).name).convert("RGBA")
        # A see-through file gets its paper back before it is cut.
        image = Image.alpha_composite(Image.new("RGBA", image.size, (255, 255, 255, 255)), image)
        w, h = image.size
        image = cut(image.crop((int(w * frac[0]), int(h * frac[1]), int(w * frac[2]), int(h * frac[3]))), white)
        image = image.crop(image.getchannel("A").getbbox())
        width = round(image.width * height / image.height)
        image = image.convert("RGBa").resize((width, height), Image.LANCZOS).convert("RGBA")
        image = image.crop((0, 0, min(width, SCREEN_W - left), min(height, FOOT - top)))
        image.save(HERE / "art" / f"{name}.png")
        print(name, image.size)


if __name__ == "__main__":
    main()
