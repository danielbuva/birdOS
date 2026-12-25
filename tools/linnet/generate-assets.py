#!/usr/bin/env python3
"""Linnet's pages as the menu reads them, made at build time: the pressed plants
(flowers.py) with their tape and labels, the paper, two watercolour washes and
the letters. The letters are Caveat and Lora (SIL Open Font License, fonts/).
Writes launcher/linnet/assets.generated.h; --check fails if it is stale."""
import argparse
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import flowers  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE.parents[1] / "launcher/linnet/assets.generated.h"
FACES = (("HEAD", "caveat-latin-700-normal", 46), ("HAND", "caveat-latin-500-normal", 26),
         ("TAB", "caveat-latin-700-normal", 23), ("TITLE", "lora-latin-600-normal", 22),
         ("BODY", "lora-latin-400-normal", 21), ("NOTE", "lora-latin-400-italic", 17))
CODES = list(range(32, 127)) + list(range(160, 256))
PANEL_W, PANEL_H = 300, 424
# The 90 characters a picture is written in: no quote, backslash or question mark.
ALPHABET = "".join(chr(c) for c in range(35, 127) if chr(c) not in "?\\")
TAPES = ((214, 170, 160), (172, 188, 206), (196, 182, 208), (222, 192, 140), (182, 196, 164),
         (210, 180, 168), (168, 190, 214), (200, 180, 205), (228, 204, 138), (170, 192, 218), (192, 198, 160))


def font(name, size):
    return ImageFont.truetype(str(HERE / "fonts" / f"{name}.woff"), size)


def over(rgb, a, top_rgb, top_a, x=0, y=0):
    h, w = top_a.shape
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, a.shape[1]), min(y + h, a.shape[0])
    t = top_a[y0 - y:y1 - y, x0 - x:x1 - x]
    c = top_rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    under = a[y0:y1, x0:x1]
    total = t + under * (1 - t)
    rgb[y0:y1, x0:x1] = (c * t[..., None] + rgb[y0:y1, x0:x1] * (under * (1 - t))[..., None]) \
        / np.maximum(total, 1e-4)[..., None]
    a[y0:y1, x0:x1] = total


def tape(seed, tone, width, height, angle):
    """A strip of thin paper tape with torn ends, a faint stripe in it."""
    rng = np.random.default_rng(seed)
    w, h = width * 3, height * 3
    image = Image.new("L", (w + 30, h + 12), 0)
    left = [(15 + rng.uniform(-9, 9), 6 + h * i / 9) for i in range(10)]
    right = [(15 + w + rng.uniform(-9, 9), 6 + h * i / 9) for i in range(10)]
    ImageDraw.Draw(image).polygon(left + right[::-1], fill=255)
    m = np.asarray(image, np.float32) / 255
    ys, xs = np.mgrid[0:m.shape[0], 0:m.shape[1]]
    stripe = ((xs + ys) // 12 % 3 == 0).astype(np.float32)
    fleck = rng.random(m.shape).astype(np.float32)
    colour = np.ones(m.shape + (3,), np.float32) * (np.array(tone, np.float32) / 255)
    colour *= (1 + 0.09 * stripe + 0.08 * (fleck - 0.5))[..., None]
    rgba = np.dstack([np.clip(colour, 0, 1), m * (0.62 + 0.06 * fleck)])
    out = Image.fromarray((rgba * 255).astype(np.uint8), "RGBA").rotate(angle, Image.BICUBIC, expand=True)
    out = out.resize((out.width // 3, out.height // 3), Image.LANCZOS)
    a = np.asarray(out, np.float32) / 255
    return a[..., :3], a[..., 3]


def label(name, note, angle):
    """The specimen's card, written by hand, lying a little askew."""
    s = 3
    big, small = font("caveat-latin-700-normal", 27 * s), font("caveat-latin-500-normal", 20 * s)
    w = int(max(big.getlength(name), small.getlength(note))) + 34 * s
    h = 60 * s
    image = Image.new("RGBA", (w + 24, h + 24), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 12 + w, 12 + h), fill=(252, 249, 240, 255), outline=(206, 192, 164, 255), width=2)
    draw.ellipse((12 + 8 * s, 12 + h // 2 - 3 * s, 12 + 14 * s, 12 + h // 2 + 3 * s),
                 fill=(231, 222, 204, 255), outline=(170, 152, 120, 255), width=2)
    draw.text((12 + w // 2 + 5 * s, 12 + 26 * s), name, font=big, fill=(62, 46, 40, 255), anchor="ms")
    draw.text((12 + w // 2 + 5 * s, 12 + 49 * s), note, font=small, fill=(122, 100, 84, 255), anchor="ms")
    image = image.rotate(angle, Image.BICUBIC, expand=True)
    image = image.resize((image.width // s, image.height // s), Image.LANCZOS)
    a = np.asarray(image, np.float32) / 255
    rgb, alpha = a[..., :3], a[..., 3]
    shadow = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))
    pad = np.zeros((alpha.shape[0] + 6, alpha.shape[1] + 6), np.float32)
    colour = np.zeros(pad.shape + (3,), np.float32) + np.array([0.30, 0.22, 0.14], np.float32)
    pad[3:3 + alpha.shape[0], 2:2 + alpha.shape[1]] = np.asarray(shadow, np.float32) / 255 * 0.22
    over(colour, pad, rgb, alpha)
    return colour, pad


def panel(index):
    """One root's right-hand side: plant, tape and label."""
    _, _, name, note = flowers.PLANTS[index]
    plant_rgb, plant_a = flowers.plant(index)
    rgb = np.zeros((PANEL_H, PANEL_W, 3), np.float32)
    a = np.zeros((PANEL_H, PANEL_W), np.float32)
    over(rgb, a, plant_rgb, plant_a, 0, 0)
    # tape over the stem, where the stem is at that height
    y = 318
    covered = np.nonzero(plant_a[y, 100:210] > 0.5)[0]
    x = 100 + int(np.median(covered)) if len(covered) else 148
    t_rgb, t_a = tape(500 + index, TAPES[index], 78, 22, (-11, 8, -6, 10)[index % 4])
    over(rgb, a, t_rgb, t_a, x - t_a.shape[1] // 2, y - t_a.shape[0] // 2)
    l_rgb, l_a = label(name, note, (-2.6, 2.0, -1.4, 2.8)[index % 4])
    over(rgb, a, l_rgb, l_a, min(max((PANEL_W - l_a.shape[1]) // 2 + (10, -8, 4)[index % 3], 0),
                                 PANEL_W - l_a.shape[1]), PANEL_H - l_a.shape[0] - 2)
    return rgb, a


def text_of(value):
    return ALPHABET[value]


def picture(lines, symbol, rgb, a, colours=64):
    """Runs of clear pixels are skipped; a covered pixel is a colour and a cover."""
    h, w = a.shape
    cover = np.round(a * 15).astype(np.int32)
    inked = cover > 0
    pixels = (rgb[inked] * 255 + 0.5).astype(np.uint8)
    strip = Image.fromarray(pixels.reshape(1, -1, 3), "RGB").quantize(colours, Image.MEDIANCUT,
                                                                     dither=Image.NONE)
    index = np.asarray(strip).reshape(-1)
    palette = strip.getpalette()[: (int(index.max()) + 1) * 3]
    lines.append(f"static const u32 {symbol}_colours[] = {{" + ",".join(
        f"0x{palette[i] << 16 | palette[i + 1] << 8 | palette[i + 2]:06x}" for i in range(0, len(palette), 3)) + "};")
    flat, flat_cover = inked.reshape(-1), cover.reshape(-1)
    out, at, used, pos = [], 0, 0, 0
    total = w * h
    while at < total:
        start = at
        while at < total and not flat[at]:
            at += 1
        if at == total:
            break
        skip = at - pos
        while skip > 90 * 90 - 1:
            out.append(text_of(89) + text_of(89) + text_of(0))
            skip -= 90 * 90 - 1
        first = at
        while at < total and flat[at] and at - first < 89:
            at += 1
        out.append(text_of(skip // 90) + text_of(skip % 90) + text_of(at - first))
        for i in range(first, at):
            out.append(text_of(int(index[used])) + text_of(int(flat_cover[i])))
            used += 1
        pos = at
    text = "".join(out)
    lines.append(f"static const char {symbol}_data[] =")
    lines += [f'    "{text[i:i + 112]}"' for i in range(0, len(text), 112)]
    lines.append('    "";')
    return f"{{{w}, {h}, {symbol}_colours, {symbol}_data}}"


def crop(rgb, a):
    ys, xs = np.nonzero(a > 1 / 30)
    return rgb[ys.min():ys.max() + 1, xs.min():xs.max() + 1], a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def noise(rng, w, h, cell):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    image = Image.fromarray(small, "F").resize(((w // cell + 3) * cell, (h // cell + 3) * cell), Image.BICUBIC)
    return np.asarray(image, np.float32)[:h, :w]


def wash(seed, w=180, h=240):
    """Watercolour: a ragged pool, darker where it dried at the edge."""
    rng = np.random.default_rng(seed)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    far = np.hypot((xs - w / 2) / (w * 0.40), (ys - h / 2) / (h * 0.40))
    far += (noise(rng, w, h, 40) - 0.5) * 0.75 + (noise(rng, w, h, 11) - 0.5) * 0.22
    inside = np.clip((1.0 - far) * 14, 0, 1)
    rim = np.clip(1 - np.abs(far - 0.94) * 13, 0, 1) * inside
    body = 0.42 + 0.55 * noise(rng, w, h, 46) + 0.18 * (noise(rng, w, h, 8) - 0.5)
    density = np.clip(inside * body + rim * 0.38, 0, 1)
    density *= np.clip((np.minimum.reduce([xs, ys, w - 1 - xs, h - 1 - ys])) / 8, 0, 1)
    return (density * 31).astype(np.uint8) * 8


def grain():
    """The tooth of cold-pressed paper, 128 x 128 and seamless: 128 is level."""
    rng = np.random.default_rng(7)
    base = rng.random((128, 128)).astype(np.float32)
    wide = np.tile(base, (3, 3))
    soft = np.asarray(Image.fromarray((wide * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.1)),
                      np.float32)[128:256, 128:256]
    soft = (soft - soft.mean()) / soft.std()
    lit = soft - np.roll(np.roll(soft, 2, 0), 2, 1)
    return (np.clip(128 + lit * 2.4 + soft * 1.1, 0, 252).astype(np.uint8) + 2) & 0xfc


def bytes_array(lines, name, data):
    flat = data.reshape(-1).tolist()
    lines.append(f"static const u8 {name}[] = {{")
    lines += ["    " + ",".join(map(str, flat[i:i + 32])) + "," for i in range(0, len(flat), 32)]
    lines.append("};")


def font_header(lines):
    lines.append("struct ln_glyph { u32 at; u8 width, height; signed char left, top; u8 advance; };")
    for name, face, size in FACES:
        face_font = font(face, size)
        bits, glyphs = bytearray(), []
        for code in CODES:
            char = chr(code)
            left, top, right, bottom = face_font.getbbox(char, anchor="ls")
            width, height = max(right - left, 0), max(bottom - top, 0)
            image = Image.new("L", (max(width, 1), max(height, 1)), 0)
            ImageDraw.Draw(image).text((-left, -top), char, font=face_font, fill=255, anchor="ls")
            glyphs.append((len(bits), width, height, left, top, round(face_font.getlength(char))))
            if width and height:
                # sixteen levels, so the letters pack small
                bits += bytes((v >> 4) * 17 for v in image.tobytes())
        lines.append(f"static const struct ln_glyph ln_{name.lower()}_glyphs[] = {{")
        lines += ["    {%d, %d, %d, %d, %d, %d}," % g for g in glyphs]
        lines.append("};")
        bytes_array(lines, f"ln_{name.lower()}_bits", np.frombuffer(bytes(bits), np.uint8))


def build():
    lines = ["/* Generated by tools/linnet/generate-assets.py. Do not edit. */"]
    font_header(lines)
    lines.append("struct ln_picture { u16 width, height; const u32 *colours; const char *data; };")
    table = [picture(lines, f"ln_{key}", *panel(i)) for i, (key, *_) in enumerate(flowers.PLANTS)]
    lines.append("static const struct ln_picture ln_panels[] = {")
    lines += [f"    {row}," for row in table]
    lines.append("};")
    sprigs = [picture(lines, f"ln_sprig{i}", *flowers.sprig(i), colours=48) for i in range(len(flowers.SPRIGS))]
    lines.append("static const struct ln_picture ln_sprigs[] = {")
    lines += [f"    {row}," for row in sprigs]
    lines.append("};")
    bytes_array(lines, "ln_grain", grain())
    for i in range(2):
        bytes_array(lines, f"ln_wash{i}", wash(40 + i))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = build()
    if args.check:
        if not OUT.exists() or OUT.read_text() != text:
            sys.exit(f"stale: {OUT}")
        return
    OUT.write_text(text)
    print(OUT, len(text) // 1024, "KB")


if __name__ == "__main__":
    main()
