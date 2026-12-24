#!/usr/bin/env python3
"""The plates of Lifelist, from the page scans to the small pictures in plates/.

All are from John Gould, The Birds of Great Britain (London, 1862-1873), the
Smithsonian Libraries' copy as the Biodiversity Heritage Library serves it from
its open data store. Run only to remake plates/; a build needs no network.
usage: prepare-plates.py [CACHE]   needs Pillow with JPEG 2000 and numpy."""
import pathlib
import sys
import urllib.request

import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
STORE = "https://bhl-open-data.s3.amazonaws.com/images/{0}/{0}_{1:04}.jp2"
PAGE = (240, 232, 214)
BOX = (336, 372)
COLOURS = 63
# name: volume, image in the volume, crop as parts of the page, turned
PLATES = {
    "goldfinch": (3, 150, (.15, .08, .84, .875), False),
    "nightingale": (2, 228, (.06, .06, .95, .865), False),
    "barnowl": (1, 264, (.05, .10, .97, .86), False),
    "kingfisher": (2, 46, (.14, .17, .92, .80), False),
    "longtit": (2, 118, (.07, .08, .96, .905), False),
    "woodpecker": (3, 278, (.07, .05, .94, .85), False),
    "swallow": (2, 28, (.05, .11, .85, .85), False),
    "jay": (3, 256, (.12, .11, .99, .81), False),
    "nightjar": (2, 12, (.24, .17, .80, .915), True),
    "puffin": (5, 212, (.11, .06, .93, .93), True),
    "swan": (5, 40, (.14, .05, .85, .93), True),
}


def scan(cache, name):
    volume, image = PLATES[name][:2]
    path = cache / f"{name}.jp2"
    if not path.exists():
        urllib.request.urlretrieve(STORE.format(f"birdsgreatbrita{volume}goul", image), path)
    return Image.open(path).convert("RGB")


def plate(cache, name):
    (x0, y0, x1, y1), turned = PLATES[name][2:]
    image = scan(cache, name)
    width, height = image.size
    image = image.crop((int(x0 * width), int(y0 * height), int(x1 * width), int(y1 * height)))
    if turned:
        image = image.transpose(Image.Transpose.ROTATE_270)
    scale = min(BOX[0] / image.width, BOX[1] / image.height)
    image = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    a = np.asarray(image).astype(np.float32)
    # The scan's own paper becomes the page's, so no rectangle shows.
    edge = np.concatenate([a[:6].reshape(-1, 3), a[-6:].reshape(-1, 3), a[:, :6].reshape(-1, 3), a[:, -6:].reshape(-1, 3)])
    light = edge.sum(1)
    paper = np.median(edge[light > np.percentile(light, 50)], axis=0)
    page = np.array(PAGE, np.float32)
    a = np.clip(a * (page / paper), 0, 255)
    far = np.sqrt(((a - page) ** 2).sum(2))
    a = page + (a - page) * np.clip((far - 12) / 14, 0, 1)[..., None]
    h, w, _ = a.shape
    y, x = np.mgrid[0:h, 0:w]
    a = page + (a - page) * np.clip(np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y)) / 14, 0, 1)[..., None]
    flat = Image.fromarray(a.round().astype(np.uint8))
    colours = flat.quantize(COLOURS - 1, method=Image.Quantize.MEDIANCUT).getpalette()[: (COLOURS - 1) * 3]
    key = Image.new("P", (1, 1))
    key.putpalette(colours + list(PAGE))
    index = np.array(flat.quantize(palette=key, dither=Image.Dither.FLOYDSTEINBERG))
    # Bare paper stays bare: dithering would speckle it and show the rectangle.
    near = np.sqrt(((np.asarray(flat).astype(np.float32) - page) ** 2).sum(2)) < 7
    index[near] = COLOURS - 1
    out = Image.fromarray(index, "P")
    out.putpalette(colours + list(PAGE))
    return out


def main():
    cache = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/lifelist-scans")
    cache.mkdir(parents=True, exist_ok=True)
    for name in PLATES:
        plate(cache, name).save(HERE / "plates" / f"{name}.png", optimize=True)
        print(name)


if __name__ == "__main__":
    main()
