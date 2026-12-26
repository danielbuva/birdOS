#!/usr/bin/env python3
"""Merlin's hardware: the jacks, knob, screws, plug and lamps, drawn here at four
times their size and brought down, into launcher/merlin/parts.generated.h as
premultiplied ARGB. Light comes from the top left. usage: parts.py [--check]"""
import math
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "launcher/merlin/parts.generated.h"
K = 4


def canvas(size):
    return Image.new("RGBA", (size * K, size * K), (0, 0, 0, 0))


def disc(image, cx, cy, r, fill):
    ImageDraw.Draw(image).ellipse(((cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K), fill=fill)


def shaded(size, cx, cy, r, light, dark, shape="round", turn=0.0):
    """A disc (or hexagon) lit from the top left: a slant from `light` to `dark`."""
    ramp = Image.new("RGBA", (size * K, size * K))
    px = ramp.load()
    for y in range(size * K):
        for x in range(size * K):
            d = ((x / K - cx) + (y / K - cy)) / (2 * r) * 0.9 + 0.5
            d = min(1.0, max(0.0, d))
            px[x, y] = tuple(int(a + (b - a) * d) for a, b in zip(light, dark)) + (255,)
    mask = Image.new("L", ramp.size, 0)
    draw = ImageDraw.Draw(mask)
    if shape == "hex":
        draw.polygon([((cx + r * math.cos(turn + i * math.pi / 3)) * K,
                       (cy + r * math.sin(turn + i * math.pi / 3)) * K) for i in range(6)], fill=255)
    else:
        draw.ellipse(((cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K), fill=255)
    out = canvas(size)
    out.paste(ramp, (0, 0), mask)
    return out


def shadow(size, cx, cy, r, offset, blur, alpha):
    out = canvas(size)
    disc(out, cx + offset, cy + offset * 1.3, r, (0, 0, 0, alpha))
    return out.filter(ImageFilter.GaussianBlur(blur * K))


def stack(*layers):
    out = layers[0]
    for layer in layers[1:]:
        out = Image.alpha_composite(out, layer)
    return out


def done(image, size):
    return image.resize((size, size), Image.LANCZOS)


def jack(size):
    c, r = size / 2 - 2, size / 2 - 7
    out = stack(shadow(size, c, c, r, 3, 2.5, 120),
                shaded(size, c, c, r + 2, (250, 250, 248), (105, 104, 100)),            # washer
                shaded(size, c, c, r - 1, (150, 148, 142), (225, 223, 216)),            # its groove
                shaded(size, c, c, r - 3, (238, 236, 230), (96, 94, 90), "hex", 0.3),   # the nut
                shaded(size, c, c, r * 0.62, (70, 68, 64), (215, 212, 205)),            # collar, inward
                shaded(size, c, c, r * 0.52, (226, 224, 218), (120, 118, 112)),
                shaded(size, c, c, r * 0.40, (4, 4, 4), (38, 36, 34)))                  # the hole
    disc(out, c + r * 0.13, c + r * 0.15, r * 0.14, (84, 70, 40, 255))                   # a contact inside
    return done(out, size)


def screw(size):
    c, r = size / 2 - 1, size / 2 - 4
    out = stack(shadow(size, c, c, r + 1, 1, 1.0, 130),
                shaded(size, c, c, r + 2, (90, 88, 84), (232, 230, 224)),   # countersink
                shaded(size, c, c, r, (240, 239, 234), (98, 96, 92)),
                shaded(size, c, c, r - 2, (214, 212, 206), (132, 130, 124)))
    d = ImageDraw.Draw(out)
    for a in (0.55, 0.55 + math.pi / 2):
        dx, dy = math.cos(a) * (r - 2.5), math.sin(a) * (r - 2.5)
        d.line(((c - dx) * K, (c - dy) * K, (c + dx) * K, (c + dy) * K), fill=(52, 50, 46, 255), width=int(2.2 * K))
        d.line(((c - dx) * K, (c - dy + 1.4) * K, (c + dx) * K, (c + dy + 1.4) * K), fill=(245, 244, 240, 150),
               width=K)
    return done(out, size)


def knob(size):
    c, r = size / 2 - 3, size / 2 - 9
    out = stack(shadow(size, c, c, r, 5, 3.5, 150),
                shaded(size, c, c, r, (96, 94, 92), (14, 14, 14)))            # the skirt
    d = ImageDraw.Draw(out)
    for i in range(40):                                                        # knurling
        a = i * math.tau / 40
        d.line(((c + math.cos(a) * r * 0.80) * K, (c + math.sin(a) * r * 0.80) * K,
                (c + math.cos(a) * r * 0.98) * K, (c + math.sin(a) * r * 0.98) * K),
               fill=(120, 118, 114, 190), width=K + 1)
    out = stack(out, shaded(size, c, c, r * 0.76, (10, 10, 10), (90, 88, 86)),    # the step
                shaded(size, c, c, r * 0.72, (112, 110, 108), (22, 22, 22)),
                shaded(size, c, c, r * 0.60, (74, 72, 70), (36, 35, 34)))         # the cap
    gleam = canvas(size)
    ImageDraw.Draw(gleam).arc(((c - r * 0.68) * K, (c - r * 0.68) * K, (c + r * 0.68) * K, (c + r * 0.68) * K),
                              190, 265, fill=(255, 255, 255, 150), width=int(1.6 * K))
    return done(stack(out, gleam.filter(ImageFilter.GaussianBlur(0.7 * K))), size)


def plug(size):
    """Seen from just above: the boot of the cable's end, a metal ring and the tip."""
    c, r = size / 2 - 2, size / 2 - 6
    return done(stack(shadow(size, c, c, r, 5, 3.0, 140),
                      shaded(size, c, c, r, (255, 160, 80), (140, 52, 8)),
                      shaded(size, c, c, r * 0.72, (250, 249, 245), (100, 98, 94)),
                      shaded(size, c, c, r * 0.55, (116, 112, 104), (232, 229, 220)),
                      shaded(size, c, c, r * 0.40, (255, 140, 56), (168, 62, 10))), size)


def lamp(size, lit):
    c, r = size / 2, size / 2 - 3
    layers = [shaded(size, c, c, r + 2, (70, 68, 66), (196, 194, 188)),
              shaded(size, c, c, r, (255, 196, 150), (205, 44, 10)) if lit else
              shaded(size, c, c, r, (120, 66, 56), (44, 16, 12))]
    out = stack(*layers)
    disc(out, c - r * 0.35, c - r * 0.35, r * 0.28, (255, 255, 255, 230 if lit else 90))
    if lit:
        glow = canvas(size)
        disc(glow, c, c, r + 1, (255, 90, 30, 90))
        out = stack(glow.filter(ImageFilter.GaussianBlur(1.1 * K)), out)
    return done(out, size)


PARTS = {"jack": jack(62), "jack_small": jack(44), "screw": screw(26), "knob": knob(96),
         "plug": plug(38), "lamp_on": lamp(22, True), "lamp_off": lamp(22, False)}


def text():
    lines = ["/* Made by tools/merlin/parts.py: change it there. */"]
    for name, image in PARTS.items():
        size = image.width
        words = []
        raw = image.tobytes()
        for r, g, b, a in zip(raw[0::4], raw[1::4], raw[2::4], raw[3::4]):
            words.append(f"0x{a << 24 | (r * a // 255) << 16 | (g * a // 255) << 8 | b * a // 255:x}U")
        lines.append(f"#define ME_{name.upper()} {size}")
        lines.append(f"static const u32 me_{name}[{size * size}] = {{")
        for i in range(0, len(words), 10):
            lines.append("    " + ",".join(words[i:i + 10]) + ",")
        lines.append("};")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if OUT.exists() and OUT.read_text() == text() else "parts.generated.h is not as parts.py draws it")
    OUT.write_text(text())
