#!/usr/bin/env python3
"""The film's card with the Scraper installed, so the menu reads the box art that
tools/look/library.py puts on it; and beside it each game's logo and screenshot
from the same pictures project, which the menu makes a game's banner from.
usage: card.py STORAGE  (run by tools/look/demo.py)."""

import io
import os
import pathlib
import subprocess
import sys
import zlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "look"))
import library  # noqa: E402

storage = pathlib.Path(sys.argv[1])
apps = storage / "bird-data/Bird/apps"
apps.mkdir(parents=True)
(apps / "installed.tsv").write_text(
    "bird-apps 1\napp\tscraper\t1\t1.0\t1\tSCRAPER\nrow\tscraper\ttools\tSCRAPER\nend\t2\n"
)


def lettering(game):
    """If there is no publisher mark, set the catalog name in two colors."""
    from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

    name = " ".join(game["name"].split())
    if not name or len(name) > 96:
        return None
    font = ImageFont.truetype(str(pathlib.Path(__file__).with_name("Nunito.ttf")), 116)
    font.set_variation_by_name(b"Black")
    breaks = [i for i, char in enumerate(name) if char == " "]
    rows = [name]
    if breaks and font.getlength(name) > 540:
        split = min(breaks, key=lambda i: abs(font.getlength(name[:i]) - font.getlength(name[i + 1 :])))
        rows = [name[:split], name[split + 1 :]]
    # Use the same two strokes as the other sizes. Keep the full title
    # in the menu: a long catalog entry can keep its jacket picture.
    if any(font.getlength(row) > 990 for row in rows):
        return None
    colors = (("#fff9ba", "#ffad12"), ("#ffffff", "#a1eaff"))
    ink = "#1a2859"
    mark = Image.new("RGBA", (960, 472))
    for i, row in enumerate(rows):
        box = font.getbbox(row)
        glyphs = Image.new("L", (box[2] - box[0], box[3] - box[1]))
        ImageDraw.Draw(glyphs).text((-box[0], -box[1]), row, font=font, fill=255)
        glyphs = glyphs.crop(glyphs.getbbox())
        h = 175 if i == 0 else 139
        w = min(850, round(h * glyphs.width / glyphs.height))
        glyphs = glyphs.resize((w, h), Image.Resampling.LANCZOS)
        line = Image.new("L", (w + 60, h + 60))
        line.paste(glyphs, (30, 30))
        outline = line.filter(ImageFilter.MaxFilter(29))
        x = (mark.width - line.width) // 2
        y = 8 if i == 0 else 209
        mark.paste("#151b3c", (x + 3, y + 12), outline)
        mark.paste(ink, (x, y), outline)
        a, b = colors[i]
        fill = Image.new("RGB", (1, 2))
        fill.putdata([ImageColor.getrgb(a), ImageColor.getrgb(b)])
        mark.paste(fill.resize(glyphs.size, Image.Resampling.BILINEAR), (x + 30, y + 30), glyphs)
    return mark.crop(mark.getbbox()).rotate(4, Image.Resampling.BICUBIC, expand=True)


def logo(game, kind):
    """One premade mark per size. Each read fits one turn of the card reader."""
    from PIL import Image, ImageFilter
    import art

    try:
        image = Image.open(io.BytesIO(library.fetch(game["folder"], game["cover"], kind))).convert("RGBA")
    except (OSError, SystemExit):
        image = lettering(game)
        if image is None:
            return 0, 0, b""
    area = image.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox()
    if not area:
        return 0, 0, b""
    image = image.crop(area)
    # Draw the narrow keyline and shadow at three times their final size.
    # The mark may be unusually detailed. Keep both reads bounded.
    # The miniature is a different layout. A blocky mark can afford white
    # around it. Small secondary text needs the whole width of a channel.
    multiple = " - " in game["cover"]
    alpha = image.getchannel("A")
    fill = sum(v * n for v, n in enumerate(alpha.histogram())) / (255 * image.width * image.height)
    if multiple:
        wide, high = 121, 69
    else:
        # Size the mark by how much ink it puts on the screen. Short,
        # heavy words should not crowd the edge of the glass.
        area = image.width * 2790 / (image.height * max(0.2, fill))
        wide, high = min(119, max(100, round(area**0.5))), 60
    # Two marks in the film's library have print below eight pixels at
    # this size. Keep the main word on the tile and the complete mark
    # in the opened channel. Match the exact cropped RGBA pixels before
    # adjusting the "Link's Awakening" or "Return of Samus" miniature.
    miniature = image
    if game["folder"] == "GB":
        edition = zlib.crc32(image.tobytes())
        if image.size == (373, 175) and edition == 0xDA74CF5A:
            miniature = image.copy()
            miniature.paste((0, 0, 0, 0), (130, 0, 373, 21))
            miniature.paste((0, 0, 0, 0), (130, 149, 373, 175))
            wide, high, multiple = 117, 63, False
        elif image.size == (400, 175) and edition == 0x9F786D6E:
            miniature = image.crop((0, 0, 400, 132))
            layout = Image.new("RGBA", (400, 196))
            layout.paste(miniature, (0, 0))
            layout.paste(image.crop((118, 132, 293, 175)).resize((247, 61), Image.Resampling.LANCZOS), (77, 132))
            miniature = layout
            wide, high, multiple = 118, 71, True
    while True:
        small = miniature.copy()
        scale = min(wide * 3 / small.width, high * 3 / small.height, 3)
        # Reserve the height of a second line on marks with a subtitle.
        h = min(high * 3, round(small.height * scale * 1.24)) if multiple else round(small.height * scale)
        small = small.resize((max(1, round(small.width * scale)), max(1, h)), Image.Resampling.LANCZOS)
        matte = Image.new("L", (small.width + 30, small.height + 30))
        matte.paste(small.getchannel("A"), (15, 15))
        shadow = Image.new("RGBA", matte.size, (8, 23, 52))
        shadow.putalpha(matte.filter(ImageFilter.GaussianBlur(5)).point(lambda v: round(v * 0.29)))
        tile = Image.new("RGBA", matte.size)
        tile.paste(shadow, (0, 4))
        rim = Image.new("RGBA", matte.size, "white")
        rim.putalpha(matte.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.25)))
        if not multiple or fill > 0.56:
            tile.alpha_composite(rim)
        tile.alpha_composite(small, (15, 15))
        # Spread subpixel strokes before sampling. The transparent edges
        # must never leak their RGB into the letter.
        tile = tile.convert("RGBa")
        tile = Image.merge("RGBa", [b.filter(ImageFilter.GaussianBlur(1.14)) for b in tile.split()])
        tile = tile.resize((round(tile.width / 3), round(tile.height / 3)), Image.Resampling.LANCZOS).convert(
            "RGBA"
        )
        thumb = art.qoi(tile)
        if 8 + len(thumb) > 32768:
            # The outermost pixels are a transparent shadow.
            tile = tile.crop((2, 2, tile.width - 2, tile.height - 2))
            for k in (4, 8, 12):
                thumb = art.qoi(tile.point(lambda v, k=k: min(255, (v + k // 2) // k * k)))
                if 8 + len(thumb) <= 32768:
                    break
        if 8 + len(thumb) <= 32768:
            break
        wide, high = max(1, wide * 9 // 10), max(1, high * 9 // 10)
    # When the subtitle is a separate line of ink, put the two parts
    # side by side on the wide banner. Keep the intact mark in the tile.
    if multiple:
        mask = image.getchannel("A").point(lambda a: 255 if a > 15 else 0)
        for y in range(image.height * 3 // 5, image.height * 4 // 5):
            if mask.crop((0, y, image.width, y + 1)).getbbox():
                continue
            name = image.crop((0, 0, image.width, y))
            footer = image.crop((0, y + 1, image.width, image.height))
            box = footer.getchannel("A").point(lambda a: 255 if a > 15 else 0).getbbox()
            if box and box[2] - box[0] < image.width * 0.77 and box[3] - box[1] > image.height // 8:
                footer = footer.crop(box)
                width = name.width + 14 + footer.width
                image = Image.new("RGBA", (width, name.height))
                image.paste(name, (0, 0))
                image.paste(footer, (width - footer.width, name.height - footer.height - 10))
            break
    wide, high = 448, 166
    while True:
        large = image.copy()
        large.thumbnail((wide, high), Image.Resampling.LANCZOS)
        full = art.qoi(large)
        if 8 + len(thumb) + len(full) > 128 * 1024:
            full = art.qoi(large.point(lambda v: min(255, (v + 1) // 3 * 3)))
        if 8 + len(thumb) + len(full) <= 128 * 1024:
            break
        wide, high = max(1, wide * 9 // 10), max(1, high * 9 // 10)
    info = tile.width.to_bytes(2, "little") + tile.height.to_bytes(2, "little")
    info += (len(thumb) + 8).to_bytes(4, "little")
    return large.width, large.height, info + thumb + full


def screenshot(game, kind):
    from PIL import Image

    try:
        image = Image.open(io.BytesIO(library.fetch(game["folder"], game["cover"], kind))).convert("RGB")
    except (OSError, SystemExit):
        return 0, 0, b""
    image.thumbnail((288, 272), Image.Resampling.LANCZOS)
    size = max(16, image.width // 16 * 16), max(16, image.height // 16 * 16)
    return library.blocks(image.resize(size, Image.Resampling.LANCZOS))


header = ["--header", os.environ["BIRD_LOOK_HEADER"]] if "BIRD_LOOK_HEADER" in os.environ else []
subprocess.run(
    [
        sys.executable,
        "-B",
        pathlib.Path(__file__).parent / "generate-assets.py",
        "--card",
        storage / "bird-data/Bird/app-files/pigeonholes/art.bird",
        *header,
    ],
    check=True,
)

if library.wanted() and not os.environ.get("BIRD_COVERS_MADE"):
    try:
        import PIL  # noqa: F401
    except ImportError:
        sys.exit(0)
    if "BIRD_NO_LOGOS" not in os.environ:  # to film what a game without one looks like
        library.dress(storage, "Named_Logos", ".logo", encode=logo, encoding="Q")
    library.dress(storage, "Named_Snaps", ".snap", encode=screenshot)
