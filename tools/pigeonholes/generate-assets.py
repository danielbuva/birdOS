#!/usr/bin/env python3
"""Pigeonholes' pictures, pointer, bar and letters, made at build time.

The pictures, buttons and pointer are our own, drawn by art.py, and the icons by
tools/xmbird/generate-assets.py (GPL-2.0-or-later). The letters are M PLUS 1p (SIL
Open Font License, MPLUS1p-OFL.txt).
Writes launcher/pigeonholes/assets.generated.h; --check fails if it is stale."""
import argparse
import importlib.util
import math
import zlib
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "launcher/pigeonholes/assets.generated.h"
ICON = 64
# name, size, weight
SIZES = (("HUGE", 40, "Bold"), ("BIG", 34, "Bold"), ("PILL", 30, "Bold"),
         ("MID", 21, "Bold"), ("TILE", 17, "Bold"), ("SMALL", 15, "Bold"))
# Set narrower than drawn, as the lettering we go by is.
NARROW = {"HUGE": 0.9, "BIG": 0.97, "PILL": 0.88, "MID": 0.9, "TILE": 0.86, "SMALL": 0.86}
DIGIT_W, DIGIT_H = 22, 36
# A compartment, and the chosen one, raised. The map reaches MARGIN round them.
SHAPES = (("TILE", 144, 92), ("LIFT", 152, 98))
MARGIN = 8
CODES = list(range(32, 127)) + list(range(160, 256))

spec = importlib.util.spec_from_file_location("icons", ROOT / "tools/xmbird/generate-assets.py")
icons = importlib.util.module_from_spec(spec)
spec.loader.exec_module(icons)


ICONS = [icon for icon in icons.ICONS if icon.__name__ in ("star", "search")]

spec = importlib.util.spec_from_file_location("art", HERE / "art.py")
art = importlib.util.module_from_spec(spec)
spec.loader.exec_module(art)

NAMES = [entry[0] for entry in art.SCENES]


def hand():
    """The pointer upright at twice its size, premultiplied 0xAARRGGBB."""
    image = art.hand()
    # Quantize the premultiplied channels alike so no color exceeds alpha.
    data = bytes((v + 4) // 8 * 8 if v < 252 else 255 for v in image.tobytes())
    out = [data[i + 3] << 24 | data[i] << 16 | data[i + 1] << 8 | data[i + 2]
           for i in range(0, len(data), 4)]
    return image.size, out


def bar_curve():
    """The bar's blue line down each column: the middle of it and half its
    height there (more on a slope, so it stays as thick), in 16ths of a pixel."""
    def at(x):
        t = min(1.0, max(0.0, (252 - abs(x - 360)) / 142))
        return 348 + 50 * t * t * (3 - 2 * t)
    middle, half = [], []
    for x in range(720):
        slope = at(x + 1.0) - at(x)
        middle.append(round(16 * at(x + 0.5)))
        half.append(round(16 * 1.35 * math.sqrt(1 + slope * slope)))
    return middle, half


def shape(w, h):
    """How far each pixel is outside a compartment whose sides bow out: 128 on
    the edge, 16 a pixel."""
    out = []
    hw, hh, radius = w / 2, h / 2, 11.5
    for y in range(-MARGIN, h + MARGIN):
        for x in range(-MARGIN, w + MARGIN):
            px, py = x + 0.5 - hw, y + 0.5 - hh
            wide = hw - 2.6 * min(1.0, (py / hh) ** 2)
            high = hh - 3.2 * min(1.0, (px / hw) ** 2)
            qx, qy = abs(px) - (wide - radius), abs(py) - (high - radius)
            d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - radius
            out.append(max(0, min(255, round(128 + 16 * d))))
    return out


def digit(value):
    """A clock figure of seven beveled strokes with small gaps, as coverage."""
    on = (0x3f, 0x06, 0x5b, 0x4f, 0x66, 0x6d, 0x7d, 0x07, 0x7f, 0x6f)[value]
    k, t = 8, 5.4
    image = Image.new("L", (DIGIT_W * k, DIGIT_H * k), 0)
    draw = ImageDraw.Draw(image)
    left, right, top, middle, bottom = t / 2, DIGIT_W - t / 2, t / 2, DIGIT_H / 2, DIGIT_H - t / 2
    ends = ((left, top, right, top), (right, top, right, middle), (right, middle, right, bottom),
            (left, bottom, right, bottom), (left, middle, left, bottom), (left, top, left, middle),
            (left, middle, right, middle))
    for i, (x0, y0, x1, y1) in enumerate(ends):
        if not on >> i & 1:
            continue
        if value == 1:
            x0 = x1 = DIGIT_W / 2
            if i == 1:
                y0 = 0
            else:
                y1 = DIGIT_H
        # Cut both ends on a diagonal, leaving daylight at each joint.
        length = math.hypot(x1 - x0, y1 - y0)
        dx, dy = (x1 - x0) / length, (y1 - y0) / length
        r, gap = t / 2, 0.72
        points = ((gap, 0), (gap + r, -r), (length - gap - r, -r),
                  (length - gap, 0), (length - gap - r, r), (gap + r, r))
        draw.polygon([((x0 + dx * u - dy * v) * k, (y0 + dy * u + dx * v) * k)
                      for u, v in points], fill=255)
    return image.resize((DIGIT_W, DIGIT_H), Image.LANCZOS).tobytes()


LATER = {"HUGE", "PILL"}  # letters no first screen uses
HOME = 9  # the first pictures of art.SCENES are Home's


def surround(length, margin, bow):
    """An edge of the dark frame round an opened channel, its corners not yet
    rounded: how far in it comes along one side, in 16ths of a pixel."""
    return [round(16 * (margin + bow * ((i + 0.5 - length / 2) / (length / 2)) ** 2))
            for i in range(length)]


def render():
    out = ["/* Generated by tools/pigeonholes/generate-assets.py. Do not edit.",
           " * Icons: our own, GPL-2.0-or-later. Letters: M PLUS 1p, SIL OFL 1.1. */",
           "#ifndef PIGEONHOLES_ASSETS_H", "#define PIGEONHOLES_ASSETS_H", ""]

    def array(kind, name, values, per=24):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        for i in range(0, len(values), per):
            out.append("    " + ",".join(map(str, values[i:i + per])) + ",")
        out.append("};")

    for i, icon in enumerate(ICONS):
        out.append(f"#define PI_{icon.__name__.upper()} {i}U")
    out.append(f"#define PG_ICON_SIZE {ICON}")
    data = []
    for icon in ICONS:
        pen = icons.Pen()
        icon(pen)
        data += pen.image.resize((ICON, ICON), Image.LANCZOS).tobytes()
    icon_bytes = data
    out.append("")
    out.append("struct pg_glyph { unsigned int at; unsigned char width, height, advance; "
               "signed char left, top; };")
    card = bytearray()  # the card's file: what the first picture has no need of
    for name, size, weight in SIZES:
        font = ImageFont.truetype(str(HERE / f"MPLUS1p-{weight}.ttf"), size)
        glyphs, bits = [], []
        ascent = font.getmetrics()[0]
        codes = CODES
        for code in codes:
            char = chr(code)
            box = font.getbbox(char)
            width, height = max(0, box[2] - box[0]), max(0, box[3] - box[1])
            if char.isspace() or code == 173:
                width = height = 0
            if width and height:
                image = Image.new("L", (width, height), 0)
                ImageDraw.Draw(image).text((-box[0], -box[1]), char, font=font, fill=255)
                narrow = max(1, round(width * NARROW[name]))
                image = image.resize((narrow, height), Image.LANCZOS)
                width = narrow
                pixels = image.tobytes()
            else:
                pixels = b""
            glyphs.append("{%d,%d,%d,%d,%d,%d}" % (len(bits), width, height,
                                                   round(font.getlength(char) * NARROW[name]),
                                                   round(box[0] * NARROW[name]), box[1]))
            bits += bytes((v + 8) // 17 * 17 for v in pixels)  # 16 shades pack to half
        out.append(f"#define PG_{name}_ASCENT {ascent}")
        out.append(f"#define PG_{name}_COUNT {len(codes)}U")
        if name in LATER:
            out.append(f"#define PG_{name}_BITS {len(card)}U")
            card.extend(bits)
        else:
            array("unsigned char", f"pg_{name.lower()}_bits", bits)
        array("struct pg_glyph", f"pg_{name.lower()}_glyphs", glyphs, 8)
    # The compartments' pictures, packed; art.py draws them.
    packed = bytearray()

    def keep(image, glass=False):
        # At most 64 colors and one byte per point. The first picture uses
        # these directly, with no card read.
        if glass:
            # Separate the close shades on the face from the clear edge.
            edge = image.quantize(32, method=Image.FASTOCTREE)
            face = image.convert("RGB").quantize(32, method=Image.MEDIANCUT)
            colours = bytes(edge.getpalette("RGBA")) + bytes(face.getpalette("RGBA"))
            pixels = bytes(b + 32 if a == 255 else f for a, b, f in
                           zip(image.getchannel("A").tobytes(), face.tobytes(), edge.tobytes()))
        else:
            few = (image.quantize(64, method=Image.FASTOCTREE) if image.mode == "RGBA"
                   else image.quantize(36, method=Image.MEDIANCUT))
            colours = bytes(few.getpalette("RGBA"))
            pixels = few.tobytes()
        at = len(packed)
        packed.extend(colours + bytes(256 - len(colours)) + pixels)
        return "{%d,%d}" % (at, len(packed) - at)

    for i, name in enumerate(NAMES):
        out.append(f"#define SC_{name} {i}U")
    out.append(f"#define SC_COUNT {len(NAMES)}U")
    out.append("struct pg_stored { unsigned int at, size; };")
    out.append("struct pg_scene_art { struct pg_stored front, ground; "
               "unsigned int tone; unsigned char above; };")
    # Home's pictures are in the program, at the size a compartment shows them.
    # Only the other scenes need separate layers on the card.
    rows, home = [], []

    def keep_card(image):
        at = len(card)
        card.extend(art.qoi(image.point(lambda v: min(255, (v + 2) // 4 * 4))))
        return "{%d,%d}" % (at, len(card) - at)

    for i, entry in enumerate(art.SCENES):
        _, _, _, _, above, tone, _ = entry
        if i < HOME:
            assert entry[1] == art.PICTURE
            home.append(keep(art.scene(entry).convert("RGB")))
            rows.append("{{0,0},{0,0},0x%06xU,%d}" % (tone, above))
        else:
            rows.append("{%s,%s,0x%06xU,%d}" % (keep_card(art.scene(entry, 2)),
                                                 keep_card(art.ground(entry)), tone, above))
    array("struct pg_scene_art", "pg_art", rows, 1)
    out.append(f"#define PG_HOME_ART {HOME}U")
    array("struct pg_stored", "pg_home", home, 1)
    out.append(f"#define PG_ICONS_AT {len(card)}U")
    card.extend(icon_bytes)
    # The file says which program it was drawn for.
    tag = zlib.crc32(bytes(card))
    out.append(f"#define PG_CARD_TAG 0x{tag:08x}U")
    out.append(f"#define PG_CARD_BYTES {len(card) + 8}U")
    pieces = [("GEAR", art.button("gear")), ("CLOCK", art.button("clock")), ("BACK", art.button("back")),
              ("CARD", art.card_button()), ("LEFT", art.arrow(-1)), ("RIGHT", art.arrow(1))]
    for i, (name, _) in enumerate(pieces):
        out.append(f"#define PB_{name} {i}U")
    array("struct pg_stored", "pg_pieces",
          [keep(image, name in ("GEAR", "CLOCK", "BACK")) for name, image in pieces], 6)
    for name, image in (("BUTTON", pieces[0][1]), ("CARD", pieces[3][1]), ("ARROW", pieces[4][1])):
        out.append(f"#define PB_{name}_W {image.width}")
        out.append(f"#define PB_{name}_H {image.height}")
    array("unsigned char", "pg_packed", packed)
    (width, height), pixels = hand()
    out.append(f"#define PG_HAND_W {width}")
    out.append(f"#define PG_HAND_H {height}")
    out.append(f"#define PG_HAND_TIP_X {art.HAND_TIP[0] * 2}")
    out.append(f"#define PG_HAND_TIP_Y {art.HAND_TIP[1] * 2}")
    array("unsigned int", "pg_hand_art", pixels, 12)
    # sines of -90 to 90 degrees in quarter degrees, in 16384ths
    array("short", "pg_turn", [round(16384 * math.sin(math.radians(i / 4 - 90))) for i in range(721)], 16)
    middle, half = bar_curve()
    array("short", "pg_curve", middle, 20)
    array("unsigned char", "pg_curve_half", half)
    out.append(f"#define PG_SHAPE_MARGIN {MARGIN}")
    for name, w, h in SHAPES:
        out.append(f"#define PG_{name}_W {w}")
        out.append(f"#define PG_{name}_H {h}")
        array("unsigned char", f"pg_shape_{name.lower()}", shape(w, h))
    out.append(f"#define PG_DIGIT_W {DIGIT_W}")
    out.append(f"#define PG_DIGIT_H {DIGIT_H}")
    array("unsigned char", "pg_digits", [b for i in range(10) for b in digit(i)])
    array("unsigned short", "pg_frame_side", surround(480, 9, 6), 20)
    array("unsigned short", "pg_frame_end", surround(720, 12, 5), 20)
    array("short", "pg_sine", [round(256 * math.sin(2 * math.pi * i / 256)) for i in range(256)], 16)
    out += ["", "#endif", ""]
    return "\n".join(out), b"PGA1" + tag.to_bytes(4, "little") + bytes(card)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--card", type=pathlib.Path, help="write only the card's art file here")
    parser.add_argument("--header", type=pathlib.Path, help="also write the matching header here")
    args = parser.parse_args()
    if args.header and not args.card:
        parser.error("--header needs --card")
    check = args.check
    text, card = render()
    if args.card:
        args.card.parent.mkdir(parents=True, exist_ok=True)
        args.card.write_bytes(card)
        if args.header:
            args.header.write_text(text)
        return
    if check:
        sys.exit(0 if OUT.is_file() and OUT.read_text() == text else "stale: " + str(OUT))
    OUT.write_text(text)


if __name__ == "__main__":
    main()
