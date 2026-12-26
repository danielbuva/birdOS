#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Makes Art Book Next's art pack from a checkout of the author's theme.

usage: python3 -I make-pack.py SOURCE OUT [--artwork default] [--scheme default]
           [--systems GB,GBA,...]

SOURCE is https://github.com/anthonycaccese/art-book-next-es, at SOURCE_COMMIT.
The pack is an adaptation of that theme: CC BY-NC-SA, by Anthony Caccese and the
others its README names. It is never part of birdOS's program or repository
(apps/artbook/README.md). Writes OUT/first.abn (letters, icons and the art of the
menu's roots), OUT/systems.abn (one slice and logo per system) and
OUT/CREDITS.txt. Needs Pillow and cairosvg.
"""
import argparse
import io
import pathlib
import struct
import subprocess
import xml.etree.ElementTree as ET

import cairosvg
from PIL import Image, ImageDraw, ImageFont

SOURCE_COMMIT = "9a50ef3"
SLICE = (230, 547)          # 454x1080 in ES's 1.14 x 1.14 of 720x480
SCREEN_H = 480
ROOTS = {                   # birdOS's roots, and the theme's art each borrows
    "menu-play": "auto-allgames", "menu-listen": "music", "menu-read": "library",
    "menu-watch": "mplayer", "menu-create": "picotron", "menu-tools": "tools",
    "menu-recent": "auto-lastplayed", "menu-manage": "emulators", "menu-quit": "now-playing",
    "menu-favorites": "auto-favorites", "menu-collections": "custom-collections",
}
SYSTEMS = {                 # birdOS's ROMS folder: the theme's name for it
    "A2600": "atari2600", "A5200": "atari5200", "A7800": "atari7800", "AMIGA": "amiga",
    "ATOMISWAVE": "atomiswave", "C64": "c64", "COLECO": "colecovision", "CPC": "amstradcpc",
    "ARDUBOY": "arduboy", "ATARI800": "atari800", "CPS1": "cps1", "CPS2": "cps2", "CPS3": "cps3",
    "DOS": "pc", "DREAMCAST": "dreamcast", "FBNEO": "fbneo", "FC": "nes", "GB": "gb", "GBA": "gba",
    "GBC": "gbc", "GG": "gamegear", "GW": "gameandwatch", "HBMAME": "mame", "INTV": "intellivision",
    "LYNX": "atarilynx", "ATARIST": "atarist", "EASYRPG": "easyrpg", "SCUMMVM": "scummvm",
    "CAVESTORY": "cavestory", "CHANNELF": "channelf", "PC88": "pc88", "PC98": "pc98", "X1": "x1", "VIC20": "vic20", "PLUS4": "plus4", "C128": "c128", "PET": "pet", "3DO": "3do", "J2ME": "j2me", 
    "WOLF": "dos", "OUTRUN": "arcade", "ONSCRIPTER": "dos", "APPLE2": "apple2", "DAPHNE": "daphne", "CHIP8": "chip-8", "DOOM": "doom",
    "MAME": "mame", "MD": "megadrive", "32X": "sega32x", "MS": "mastersystem",
    "MEGADUCK": "megaduck", "MSX": "msx", "N64": "n64", "NAOMI": "naomi", "NDS": "nds",
    "NEOCD": "neogeocd", "NEOGEO": "neogeo", "NGP": "ngp", "ODYSSEY2": "odyssey2",
    "OPENBOR": "openbor", "PCE": "pcengine", "PCECD": "pce-cd", "PICO": "pico-8",
    "POKEMINI": "pokemini", "PS": "psx", "PSP": "psp", "Ports": "ports", "QUAKE": "quake",
    "SATURN": "saturn", "SEGACD": "segacd", "SEGAPICO": "pico", "SG1000": "sg-1000",
    "X68000": "x68000", "SGB": "sgb", "SNES": "snes", "SUPERGRAFX": "supergrafx",
    "SUPERVISION": "supervision", "TIC80": "tic-80", "UZEBOX": "uzebox", "VB": "virtualboy",
    "VECTREX": "vectrex", "VIRCON32": "vircon32", "WASM4": "wasm4", "WS": "wonderswan",
    "ZXS": "zxspectrum", "ZX81": "zx81",
}
# The order artbook.h reads them in.
COLORS = ("systemBackgroundColor", "systemArtColor", "systemLogoColor", "gamelistListBackgroundColor",
          "gamelistListTextlistBackgroundColor", "gamelistListLogoColor",
          "gamelistListTextlistSelectedColor", "gamelistListTextlistUnselectedColor",
          "gamelistListMetadataColor", "gamelistListMetadataIconColor", "gamelistListDescriptionColor",
          "systemIndicatorColor", "helpBackgroundColor", "helpIconColor", "helpTextColor")
ICONS = {"a": "help-button-east", "b": "help-button-south", "x": "help-button-north",
         "y": "help-button-west", "lr": "help-dpad-leftright", "ud": "help-dpad-updown",
         "bat0": "battery-icon-0", "bat25": "battery-icon-25", "bat50": "battery-icon-50",
         "bat75": "battery-icon-75", "bat100": "battery-icon-100", "batc": "battery-icon-charging",
         "date": "metadata-icon-releasedate", "players": "metadata-icon-players"}
FONTS = {"list": ("Roboto-Bold", 18), "bold": ("Roboto-Bold", 16), "text": ("Roboto-Regular", 20),
         "help": ("Roboto-Regular", 12), "logo": ("ChangaOne-Italic", 24),
         "name": ("ChangaOne-Italic", 54)}
GLYPHS = [chr(c) for c in (*range(32, 127), *range(160, 256))]


def argb(text):
    """ES's RRGGBB or RRGGBBAA."""
    r, g, b = (int(text[i:i + 2], 16) for i in (0, 2, 4))
    return (int(text[6:8], 16) if len(text) == 8 else 255) << 24 | r << 16 | g << 8 | b


def scheme(source, name):
    values = {}
    for block in ET.parse(source / "colors.xml").getroot().iter("variables"):
        if name in block.get("ifSubset", "").split(":", 1)[-1].split("|"):
            values.update({item.tag: item.text.strip() for item in block})
    if not values:
        raise SystemExit(f"no colour scheme {name}")
    return [argb(values[key]) for key in COLORS]


def indexed(image):
    """RGBA as palette and runs: u16 colours, u16 0, palette, (run, index) pairs
    that never cross a row. Index 0 is empty."""
    image = image.convert("RGBA")
    pixels = image.tobytes()
    # Quantize colour and alpha together: the theme is pixel art, few colours do.
    small = image.quantize(colors=127, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    flat = small.get_flattened_data() if hasattr(small, "get_flattened_data") else small.getdata()
    index = bytearray(flat)
    raw = small.getpalette(rawmode="RGBA")
    palette = [0] + [raw[i + 3] << 24 | raw[i] << 16 | raw[i + 1] << 8 | raw[i + 2]
                     for i in range(0, len(raw), 4)]
    for at in range(len(index)):
        index[at] = 0 if pixels[at * 4 + 3] < 8 else index[at] + 1
    out = bytearray(struct.pack("<HH", len(palette), 0))
    out += struct.pack(f"<{len(palette)}I", *palette)
    width, height = image.size
    for y in range(height):
        row, x = index[y * width:(y + 1) * width], 0
        while x < width:
            end = x + 1
            while end < width and end - x < 255 and row[end] == row[x]:
                end += 1
            out += bytes((end - x, row[x]))
            x = end
    return (width, height, bytes(out))


def svg(path, box):
    """An SVG as large as fits the box, as ES's maxSize does."""
    data = path.read_bytes()
    image = Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data, output_width=box[0] * 2)))
    scale = min(box[0] / image.width, box[1] / image.height)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    png = cairosvg.svg2png(bytestring=data, output_width=size[0], output_height=size[1])
    return Image.open(io.BytesIO(png)).convert("RGBA")


def nibbles(mask):
    """8 bits of coverage as 4, two to a byte, the first one high."""
    data = [(v * 15 + 127) // 255 for v in mask]
    data += [0] * (len(data) % 2)
    return bytes(data[i] << 4 | data[i + 1] for i in range(0, len(data), 2))


def art(path):
    """A slice, cut to the rows a screen shows of it."""
    image = Image.open(path).convert("RGBA").resize(SLICE, Image.Resampling.NEAREST)
    top = (SLICE[1] - SCREEN_H) // 2
    return image.crop((0, top, SLICE[0], top + SCREEN_H))


def font(path, size, chars=GLYPHS):
    face = ImageFont.truetype(str(path), size)
    ascent, descent = face.getmetrics()
    records, pixels = bytearray(), bytearray()
    for char in GLYPHS:
        left, top, right, bottom = face.getbbox(char) if char in chars else (0, 0, 0, 0)
        w, h = max(0, right - left), max(0, bottom - top)
        mask = Image.new("L", (w, h))
        if w and h:
            ImageDraw.Draw(mask).text((-left, -top), char, font=face, fill=255)
        records += struct.pack("<IbbBBBxxx", len(pixels), left, max(-128, top), w, h,
                               round(face.getlength(char)))
        pixels += nibbles(mask.tobytes())
    return (size, ascent + descent, struct.pack("<BBBx", size, ascent + descent, ascent)
            + bytes(records) + bytes(pixels))


def pack(entries):
    """"ABN1", count, the table, the data. Each entry 36 bytes."""
    table, data = bytearray(), bytearray()
    start = 8 + 36 * len(entries)
    for name, (w, h, body) in sorted(entries.items()):
        assert len(name) < 24, name
        table += struct.pack("<24sIIHH", name.encode(), start + len(data), len(body), w, h)
        data += body + bytes(-len(body) % 4)
    return b"ABN1" + struct.pack("<I", len(entries)) + bytes(table) + bytes(data)


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("source", type=pathlib.Path)
    a.add_argument("out", type=pathlib.Path)
    a.add_argument("--artwork", default="default",
                   help="default, noir, nintendont, circuit or outline")
    a.add_argument("--scheme", default="default",
                   help="default, light, steam-os, snes, famicom or oled")
    a.add_argument("--systems", help="only these ROMS folders, comma separated: a smaller pack")
    args = a.parse_args()
    head = subprocess.run(["git", "-C", str(args.source), "rev-parse", "HEAD"], capture_output=True,
                          text=True).stdout
    if not head.startswith(SOURCE_COMMIT):
        print(f"warning: the source is {head[:7] or 'unknown'}, this was made for {SOURCE_COMMIT}")
    inc = args.source / "_inc"
    systems = inc / "systems"
    slices = systems / f"artwork-{args.artwork}"

    def slice_of(name):
        for path in (slices / f"{name}.png", systems / "artwork-default" / f"{name}.png",
                     slices / "_default.png", systems / "artwork-default/_default.png"):
            if path.is_file():
                return indexed(art(path))
        raise SystemExit(f"no art for {name}")

    colors = scheme(args.source, args.scheme)
    first = {"colors": (len(colors), 1, struct.pack(f"<{len(colors)}I", *colors))}
    for name, (file, size) in FONTS.items():
        # The big names are written in capitals, as the theme forces them.
        chars = [c for c in GLYPHS if name != "name" or c == c.upper()]
        first[f"f/{name}"] = font(inc / "fonts" / f"{file}.ttf", size, chars)
    for name, file in ICONS.items():
        side = (26, 20) if name.startswith("bat") else (14, 14) if name in "a b x y lr ud".split() else (22, 22)
        first[f"i/{name}"] = indexed(svg(inc / "images" / f"{file}.svg", side))
    for key, name in ROOTS.items():
        first[f"r/{key}"] = slice_of(name)
    more = {}
    wanted = args.systems.split(",") if args.systems else list(SYSTEMS)
    if unknown := [f for f in wanted if f not in SYSTEMS]:
        raise SystemExit(f"no such folder: {', '.join(unknown)}")
    for folder in wanted:
        name = SYSTEMS[folder]
        more[f"s/{folder}"] = slice_of(name)
        logo = systems / "logos" / f"{name}.svg"
        if logo.is_file():
            more[f"L/{folder}"] = indexed(svg(logo, (432, 144)))
            more[f"l/{folder}"] = indexed(svg(logo, (230, 50)))
    largest = max(len(body) for _, _, body in more.values())
    if largest > 192 * 1024:
        raise SystemExit(f"a picture of {largest} bytes does not fit artbook.h's ABN_SLOT_MAX")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "first.abn").write_bytes(pack(first))
    (args.out / "systems.abn").write_bytes(pack(more))
    readme = (args.source / "README.md").read_text()
    (args.out / "CREDITS.txt").write_text(
        "Art Book Next by Anthony Caccese\n"
        f"https://github.com/anthonycaccese/art-book-next-es at {head[:7]}\n\n"
        "Changes made for birdOS: resized to 720x480, cut to the screen, reduced to 127\n"
        "colours, vector images and fonts drawn to bitmaps, art given to birdOS's menu\n"
        "roots. This pack is under the same terms as the theme.\n\n"
        "The theme's own words:\n\n" + readme[readme.index("### **Acknowledgments**"):])
    for name in ("first.abn", "systems.abn"):
        print(name, (args.out / name).stat().st_size)


if __name__ == "__main__":
    main()
