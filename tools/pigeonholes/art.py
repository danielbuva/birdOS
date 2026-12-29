"""The pictures on Pigeonholes' compartments, the foot's buttons and the pointer,
rendered at build time (generate-assets.py).

Everything here is our own drawing (GPL-2.0-or-later). Shapes are drawn at four
times their size, given a rounded edge, lit from the upper left like moulded
plastic, and scaled down. Coordinates are those of a 148 by 92 compartment."""

import math
import pathlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 4
W, H = 148, 92
LIGHT = np.array([-0.45, -0.65, 0.62])
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0.0, 0.0, 1.0])
HALF /= np.linalg.norm(HALF)


def rgb(value):
    return np.array([value >> 16 & 255, value >> 8 & 255, value & 255], np.float32) / 255.0


class Canvas:
    def __init__(self, w=W, h=H):
        self.w, self.h = w, h
        self.colour = np.zeros((h * S, w * S, 3), np.float32)  # premultiplied
        self.alpha = np.zeros((h * S, w * S), np.float32)

    def over(self, colour, alpha):
        a = np.clip(alpha, 0, 1)[..., None]
        self.colour = colour * a + self.colour * (1 - a)
        self.alpha = a[..., 0] + self.alpha * (1 - a[..., 0])

    def image(self, k=1, zoom=1.0, about=None):
        a = np.clip(self.alpha, 0, 1)
        c = np.where(a[..., None] > 1e-4, self.colour / np.maximum(a[..., None], 1e-4), 0)
        data = np.dstack([np.clip(c, 0, 1), a]) * 255 + 0.5
        return (
            Image.fromarray(data.astype(np.uint8), "RGBA").resize(
                (round(self.w * k * zoom), round(self.h * k * zoom)), Image.BOX
            )
            if zoom == 1.0
            else zoomed(
                Image.fromarray(data.astype(np.uint8), "RGBA"), (self.w * k, self.h * k), zoom, about, S / k
            )
        )

    # ---- shapes, as masks ----

    def mask(self, *shapes):
        image = Image.new("L", (self.w * S, self.h * S), 0)
        draw = ImageDraw.Draw(image)
        for shape in shapes:
            shape(draw)
        return image


def zoomed(full, size, zoom, about, down):
    """full (S times the compartment's size) shrunk to size, its middle
    enlarged zoom times about a point of the compartment."""
    w, h = round(full.width / down * zoom), round(full.height / down * zoom)
    big = full.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    ax, ay = about[0] * full.width / W, about[1] * full.height / H
    out.paste(big, (round(ax / down - ax / down * zoom), round(ay / down - ay / down * zoom)))
    return out


def box(x0, y0, x1, y1, r=0, fill=255):
    return lambda d: d.rounded_rectangle((x0 * S, y0 * S, x1 * S, y1 * S), r * S, fill=fill)


def disc(x, y, r, fill=255):
    return lambda d: d.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=fill)


def oval(x, y, rx, ry, fill=255):
    return lambda d: d.ellipse(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), fill=fill)


def poly(*points, fill=255):
    return lambda d: d.polygon([(x * S, y * S) for x, y in points], fill=fill)


def line(x0, y0, x1, y1, width, fill=255):
    def draw(d):
        d.line((x0 * S, y0 * S, x1 * S, y1 * S), fill=fill, width=int(width * S))
        for x, y in ((x0, y0), (x1, y1)):
            disc(x, y, width / 2, fill)(d)

    return draw


def arc(x, y, r, start, end, width):
    def draw(d):
        steps = max(8, int(abs(end - start) / 6))
        for i in range(steps):
            a = math.radians(start + (end - start) * i / steps)
            b = math.radians(start + (end - start) * (i + 1) / steps)
            line(x + r * math.cos(a), y + r * math.sin(a), x + r * math.cos(b), y + r * math.sin(b), width)(d)

    return draw


def blur(mask, radius):
    return np.asarray(mask.filter(ImageFilter.GaussianBlur(radius * S)), np.float32) / 255.0


def array(mask):
    return np.asarray(mask, np.float32) / 255.0


def solid(c, shapes, colour, bevel=3.0, shine=0.55, shadow=0.30, lift=2.2, holes=()):
    """One moulded part: its shadow, then its lit face."""
    bevel, shine, shadow = bevel * 0.65, shine * 0.75, shadow * 0.55  # a little gloss
    mask = c.mask(*shapes, *[_cut(h) for h in holes])
    a = array(mask)
    if shadow:
        cast = blur(mask, 1.8)
        dy = int(lift * S)
        cast = np.roll(cast, (dy, dy // 2), (0, 1))
        cast[:dy] = 0
        c.over(np.zeros_like(c.colour) + rgb(0x10203A), cast * shadow)
    soft = blur(mask, bevel * 0.55)
    height = np.clip((soft - 0.5) * 2, 0, 1)
    height = np.sqrt(np.clip(1 - (1 - height) ** 2, 0, 1))  # a round edge
    gy, gx = np.gradient(height * bevel * S * 0.9)
    normal = np.dstack([-gx, -gy, np.ones_like(gx)])
    normal /= np.linalg.norm(normal, axis=2)[..., None]
    diffuse = np.clip(normal @ LIGHT, 0, 1)
    spec = np.clip(normal @ HALF, 0, 1) ** 28
    ys = np.nonzero(a > 0.5)[0]
    if not len(ys):
        return mask
    top, bottom = ys.min(), ys.max() + 1
    fall = np.clip((np.arange(c.h * S) - top) / max(1, bottom - top), 0, 1)[:, None]
    base = rgb(colour) if isinstance(colour, int) else colour
    face = base * (0.74 + 0.42 * diffuse[..., None])
    face = face * (1.10 - 0.22 * fall[..., None])  # brighter above
    gloss = np.clip(1 - fall / 0.48, 0, 1) * 0.30 * shine  # sky in the plastic
    face = face + (1 - face) * gloss[..., None]
    face = face + (1 - face) * (spec * shine)[..., None]
    c.over(np.clip(face, 0, 1).astype(np.float32), a)
    return mask


def _cut(shape):
    def draw(d):
        class Zero:
            def __getattr__(self, name):
                return lambda *a, **k: getattr(d, name)(*a, **{**k, "fill": 0})

        shape(Zero())

    return draw


def flat(c, shapes, colour, alpha=1.0, soft=0.0):
    mask = c.mask(*shapes)
    a = blur(mask, soft) if soft else array(mask)
    c.over(np.zeros_like(c.colour) + rgb(colour), a * alpha)


def gradient(c, shapes, top, bottom, alpha=1.0, y0=0, y1=None):
    a = array(c.mask(*shapes))
    y1 = c.h if y1 is None else y1
    t = np.clip((np.arange(c.h * S) / S - y0) / max(1, y1 - y0), 0, 1)[:, None, None]
    colour = rgb(top) * (1 - t) + rgb(bottom) * t
    c.over(np.broadcast_to(colour, c.colour.shape).astype(np.float32), a * alpha)


def letters(c, x, y, text, size, colour, font):
    face = ImageFont.truetype(str(font), int(size * S))
    mask = Image.new("L", (c.w * S, c.h * S), 0)
    ImageDraw.Draw(mask).text((x * S, y * S), text, font=face, fill=255, anchor="mm")
    c.over(np.zeros_like(c.colour) + rgb(colour), array(mask))


# ---- the objects ----
# Each draws about the middle (cx, cy), some 56 wide and 46 high.


def gamepad(c, x, y, shell=0xF4F6F9, accent=0x2FA8E6):
    solid(c, [box(x - 30, y - 17, x + 30, y + 17, 15)], shell, 6)
    solid(
        c,
        [box(x - 23, y - 4, x - 9, y + 1, 1.5), box(x - 18.5, y - 9, x - 13.5, y + 6, 1.5)],
        0x4A525E,
        1.5,
        0.3,
        0.15,
        1,
    )
    solid(c, [disc(x + 14, y - 6, 4.6)], accent, 3, 0.9, 0.2, 1)
    solid(c, [disc(x + 21, y + 2, 4.6)], 0xFFA024, 3, 0.9, 0.2, 1)
    solid(c, [box(x - 6, y + 6, x - 1, y + 9, 1.5), box(x + 2, y + 6, x + 7, y + 9, 1.5)], 0x8A929E, 1, 0.3, 0)


def note(c, x, y, colour, k=1.0):
    solid(
        c,
        [
            line(x + 4.6 * k, y + 6 * k, x + 4.6 * k, y - 14 * k, 3 * k),
            line(x + 4.6 * k, y - 14 * k, x + 12 * k, y - 9 * k, 3.6 * k),
            oval(x, y + 7 * k, 6.2 * k, 4.8 * k),
        ],
        colour,
        2.4 * k,
        0.9,
        0.2,
        1.4,
    )


def record(c, x, y):
    solid(c, [disc(x, y, 23)], 0x2A2F38, 4, 0.7)
    for r in (19.5, 16.5, 13.5):
        flat(c, [arc(x, y, r, 0, 360, 0.5)], 0x6B7482, 0.7)
    flat(c, [poly((x, y), (x - 18, y - 13), (x - 8, y - 21))], 0xFFFFFF, 0.16, 1.5)
    flat(c, [poly((x, y), (x + 18, y + 13), (x + 8, y + 21))], 0xFFFFFF, 0.12, 1.5)
    solid(c, [disc(x, y, 8.5)], 0xFF8A1E, 3, 0.8, 0.15, 1)
    solid(c, [disc(x, y, 2.2)], 0xF6F7F9, 1.5, 0.5, 0)


def book(c, x, y, cover=0xC8502A):
    solid(
        c,
        [poly((x - 30, y - 14), (x, y - 8), (x + 30, y - 14), (x + 30, y + 17), (x, y + 23), (x - 30, y + 17))],
        cover,
        2.5,
        0.4,
    )
    for side in (-1, 1):
        solid(
            c,
            [
                poly(
                    (x, y - 10),
                    (x + side * 8, y - 15),
                    (x + side * 26, y - 17),
                    (x + side * 27, y + 13),
                    (x + side * 9, y + 14),
                    (x, y + 19),
                )
            ],
            0xFDFBF4,
            2.5,
            0.25,
            0.12,
            1,
        )
        for i in range(5):
            flat(c, [line(x + side * 5, y - 7 + i * 4.6, x + side * 22, y - 10.5 + i * 4.6, 1.1)], 0x9AA2AE, 0.8)
    solid(
        c,
        [poly((x + 9, y - 15), (x + 15, y - 16), (x + 15, y + 2), (x + 12, y - 2), (x + 9, y + 3))],
        0x2F9BE0,
        1.5,
        0.5,
        0.15,
        1,
    )


def brightness(c, x, y):
    for i in range(8):
        a = math.pi * i / 4
        u, v = math.cos(a), math.sin(a)
        flat(c, [line(x + 17 * u, y + 17 * v, x + 21 * u, y + 21 * v, 4)], 0xF8AE24)
    solid(c, [disc(x, y, 13)], 0xFFB523, 6, 0.9)
    gradient(c, [disc(x, y, 11)], 0xFFF686, 0xFFAB0A, y0=y - 9, y1=y + 11)
    flat(c, [arc(x, y, 9, 202, 267, 1.9)], 0xFFFCDE, 0.76)


def volume(c, x, y):
    solid(
        c,
        [
            box(x - 23, y - 9, x - 11, y + 9, 3),
            poly((x - 16, y - 8), (x - 2, y - 18), (x - 2, y + 18), (x - 16, y + 8)),
        ],
        0x268CE1,
        3.5,
    )
    gradient(c, [oval(x - 2, y, 4, 17)], 0x74D4FA, 0x1773C3, y0=y - 11, y1=y + 16)
    for i, color in enumerate((0x187ED3, 0x29ADEC, 0x65CEF4)):
        flat(c, [arc(x, y, 8 + i * 8, -43, 43, 3.8)], color)


def step_size(c, x, y):
    for i, color in enumerate((0x9BE6F1, 0x54C8EB, 0x199EDE, 0x1B6FC9)):
        left = x - 25 + i * 13
        solid(c, [box(left, y + 8 - i * 9, left + 10, y + 17, 2.2)], color, 2.5)
    flat(
        c,
        [line(x - 24, y - 6, x - 1, y - 21, 2.8), poly((x - 10, y - 22), (x + 2, y - 24), (x - 3, y - 13))],
        0x0A92D3,
    )


def screen(c, x, y, face=0x2F7FD8, glyph="play"):
    solid(c, [box(x - 29, y - 21, x + 29, y + 15, 6)], 0xE8EBF0, 3, 0.7)
    solid(c, [box(x - 25, y - 17, x + 25, y + 11, 3)], face, 2, 0.9, 0)
    solid(
        c, [line(x - 11, y + 21, x + 11, y + 21, 4), box(x - 4, y + 14, x + 4, y + 21, 1)], 0xB9C0CA, 2, 0.6, 0.15
    )
    if glyph == "play":
        solid(c, [poly((x - 6, y - 12), (x + 11, y - 3), (x - 6, y + 6))], 0xFFFFFF, 2, 0.4, 0.25, 1)
    elif glyph == "bars":
        for i, colour in enumerate((0xF2F2F2, 0xF0E03C, 0x3CD8E0, 0x4CC84C, 0xD85CC8, 0xE84A40)):
            flat(c, [box(x - 23 + i * 7.7, y - 15, x - 23 + (i + 1) * 7.7, y + 9)], colour)
        flat(c, [poly((x - 25, y - 17), (x + 8, y - 17), (x - 25, y + 6))], 0xFFFFFF, 0.22, 0.5)


def gear(c, x, y, r, colour, teeth=8, turn=0.0):
    shapes = [disc(x, y, r * 0.78)]
    for i in range(teeth):
        a = turn + i * 2 * math.pi / teeth
        shapes.append(line(x, y, x + r * 0.9 * math.cos(a), y + r * 0.9 * math.sin(a), r * 0.38))
    solid(c, shapes, colour, 2.8, 0.8, holes=[disc(x, y, r * 0.3)])


def clockface(c, x, y, r):
    solid(c, [disc(x, y, r)], 0x2FA8E6, 4, 0.9)
    solid(c, [disc(x, y, r - 4)], 0xFBFCFE, 2, 0.2, 0)
    for i in range(12):
        a = i * math.pi / 6
        flat(c, [disc(x + (r - 7.5) * math.cos(a), y + (r - 7.5) * math.sin(a), 0.9 if i % 3 else 1.6)], 0x7A8494)
    solid(c, [line(x, y, x + (r - 9) * 0.82, y - (r - 9) * 0.5, 2.6)], 0x2C3644, 1, 0.3, 0.2, 1)
    solid(c, [line(x, y, x - 3, y - (r - 12), 3.2)], 0x2C3644, 1, 0.3, 0.2, 1)
    solid(c, [disc(x, y, 2.6)], 0xFF8A1E, 1.5, 0.8, 0)


def magnifier(c, x, y):
    solid(c, [line(x + 9, y + 9, x + 21, y + 21, 8)], 0xFF9420, 4, 0.8)
    solid(c, [disc(x - 4, y - 4, 19)], 0xC9D0DA, 4, 0.9, holes=[disc(x - 4, y - 4, 13.5)])
    gradient(c, [disc(x - 4, y - 4, 14)], 0xD8F2FF, 0x6CC4F0, 0.92, y - 18, y + 10)
    flat(c, [arc(x - 4, y - 4, 9.5, 185, 255, 2.6)], 0xFFFFFF, 0.95)


def vector(c, x, y):
    solid(c, [box(x - 29, y - 22, x + 29, y + 17, 7)], 0x3A4252, 3.5, 0.8)
    solid(c, [box(x - 24, y - 17, x + 24, y + 12, 3)], 0x081028, 2, 0.7, 0)
    pts = [(x, y - 14), (x + 14, y + 7), (x, y + 2), (x - 14, y + 7)]
    for i in range(4):
        flat(c, [line(*pts[i], *pts[(i + 1) % 4], 1.6)], 0x8AF0FF)
    for px, py in ((x - 17, y - 9), (x + 16, y - 10), (x + 19, y + 3), (x - 19, y - 1)):
        flat(c, [disc(px, py, 1)], 0xFFFFFF)
    solid(
        c, [line(x - 12, y + 23, x + 12, y + 23, 4), box(x - 4, y + 16, x + 4, y + 23, 1)], 0xB9C0CA, 2, 0.6, 0.15
    )


def cartridge(c, x, y, shell, label):
    solid(c, [box(x - 15, y - 19, x + 15, y + 19, 4)], shell, 4)
    solid(c, [box(x - 10.5, y - 13, x + 10.5, y + 4, 2)], label, 1.6, 0.7, 0.15, 0.8)
    flat(c, [poly((x - 10.5, y - 13), (x + 3, y - 13), (x - 10.5, y + 1))], 0xFFFFFF, 0.3, 0.4)
    if label == 0xFFD23A:
        # A little landscape printed on the center cartridge.
        flat(c, [disc(x + 4, y - 8, 3)], 0xFFF9CB)
        flat(
            c,
            [
                poly(
                    (x - 10, y + 1),
                    (x - 3, y - 6),
                    (x + 1, y - 2),
                    (x + 7, y - 5),
                    (x + 10, y - 2),
                    (x + 10, y + 3),
                    (x - 10, y + 3),
                )
            ],
            0xEB6934,
        )
        flat(
            c, [poly((x - 10, y + 1), (x + 3, y - 3), (x + 10, y + 1), (x + 10, y + 3), (x - 10, y + 3))], 0x92294A
        )
    elif label == 0xE8568C:
        flat(c, [arc(x - 1, y - 4, 5, 0, 360, 3.15)], 0xFFF3E8)
    elif label == 0x35B25A:
        flat(c, [poly((x - 6, y), (x - 1, y - 9), (x + 4, y - 4), (x + 7, y))], 0xF8FFBE)
    for i in range(3):
        flat(c, [line(x - 7, y + 9 + i * 3, x + 7, y + 9 + i * 3, 1)], 0x000000, 0.28)


def folder(c, x, y, colour=0xF5B231, paper=True):
    solid(c, [box(x - 27, y - 18, x - 2, y - 4, 3), box(x - 27, y - 12, x + 27, y + 19, 4)], 0xD8941C, 2, 0.4)
    if paper:
        solid(
            c,
            [poly((x - 19, y - 17), (x + 19, y - 13), (x + 16, y + 8), (x - 22, y + 4))],
            0xFFFFFF,
            1.5,
            0.2,
            0.2,
            1,
        )
        for i in range(3):
            flat(c, [line(x - 13, y - 10 + i * 4.5, x + 11, y - 7.5 + i * 4.5, 1.2)], 0x9AA2AE)
    solid(c, [poly((x - 29, y - 3), (x + 29, y - 3), (x + 25, y + 20), (x - 25, y + 20))], colour, 3.5, 0.7)


def star(c, x, y, r, colour=0xFFC81E):
    points = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        k = r if i % 2 == 0 else r * 0.48
        points.append((x + k * math.cos(a), y + k * math.sin(a)))
    solid(c, [poly(*points)], colour, r * 0.28, 0.9)


def cards(c, x, y):
    solid(c, [poly((x - 27, y - 9), (x - 4, y - 17), (x + 7, y + 14), (x - 16, y + 21))], 0xE85A48, 2.5)
    solid(c, [poly((x + 27, y - 9), (x + 4, y - 17), (x - 7, y + 14), (x + 16, y + 21))], 0x35A5E0, 2.5)
    solid(c, [box(x - 14, y - 21, x + 14, y + 17, 4)], 0xFFFFFF, 3)
    star(c, x, y - 2, 10)


def memory(c, x, y, colour=0x3A94E0):
    solid(
        c,
        [poly((x - 17, y - 21), (x + 9, y - 21), (x + 18, y - 12), (x + 18, y + 22), (x - 17, y + 22))],
        colour,
        3.5,
    )
    for i in range(4):
        solid(c, [box(x - 12 + i * 6.6, y - 17, x - 8.5 + i * 6.6, y - 8, 1)], 0xF5C84A, 1, 0.7, 0)
    solid(c, [box(x - 11, y - 1, x + 12, y + 15, 3)], 0xFBFCFE, 1.5, 0.2, 0.12, 0.8)


def tiles(c, x, y):
    for i, colour in enumerate((0xFF9420, 0x2FA8E6, 0x52C463, 0xE8568C, 0xF2F4F7, 0x8A6AD8)):
        px, py = x - 26 + (i % 3) * 18, y - 18 + (i // 3) * 19
        solid(c, [box(px, py, px + 15, py + 15, 4.5)], colour, 3.5, 0.9, 0.28, 1.6)


def arrow_down(c, x, y):
    solid(
        c,
        [box(x - 7, y - 22, x + 7, y, 2), poly((x - 18, y - 3), (x + 18, y - 3), (x, y + 14))],
        0x35B25A,
        4.5,
        0.9,
    )
    solid(
        c,
        [
            line(x - 24, y + 12, x - 24, y + 21, 5),
            line(x - 24, y + 21, x + 24, y + 21, 5),
            line(x + 24, y + 21, x + 24, y + 12, 5),
        ],
        0xAAB2BE,
        2.5,
        0.8,
        0.2,
    )


def palette_(c, x, y):
    solid(c, [oval(x, y, 29, 22)], 0xE9C48C, 5, 0.6, holes=[disc(x + 14, y + 8, 6)])
    for i, colour in enumerate((0xE8433A, 0xFF9A22, 0xF6D02C, 0x3FAE52, 0x2F86E0)):
        a = math.radians(150 + i * 38)
        solid(c, [disc(x + 18 * math.cos(a), y + 13 * math.sin(a), 5.2)], colour, 3.5, 1.0, 0.18, 1)


def battery(c, x, y):
    solid(c, [box(x - 27, y - 14, x + 22, y + 14, 7)], 0xDFE4EA, 4, 0.8)
    solid(c, [box(x + 22, y - 6, x + 28, y + 6, 2)], 0xB9C0CA, 2)
    for i in range(3):
        solid(c, [box(x - 22 + i * 14, y - 9, x - 10 + i * 14, y + 9, 3)], 0x45C25C, 3.5, 1.0, 0.1, 0.6)


def moon(c, x, y, snore=0xFFFFFF):
    solid(c, [disc(x - 2, y, 21)], 0xFFD95E, 6, 0.6, holes=[disc(x + 9, y - 8, 17)])
    for i, (dx, dy, k) in enumerate(((10, -4, 5), (20, -13, 7))):
        solid(
            c,
            [
                line(x + dx - k, y + dy - k * 0.8, x + dx + k * 0.6, y + dy - k * 0.8, 2),
                line(x + dx + k * 0.6, y + dy - k * 0.8, x + dx - k, y + dy + k * 0.6, 2),
                line(x + dx - k, y + dy + k * 0.6, x + dx + k * 0.6, y + dy + k * 0.6, 2),
            ],
            snore,
            1,
            0.4,
            0.2,
            1,
        )


def chip(c, x, y):
    for i in range(4):
        for a, b in (
            ((x - 13 + i * 8.6, y - 24), (x - 13 + i * 8.6, y + 24)),
            ((x - 24, y - 13 + i * 8.6), (x + 24, y - 13 + i * 8.6)),
        ):
            solid(c, [line(*a, *b, 3)], 0xD9B25A, 1.5, 0.8, 0.12, 1)
    solid(c, [box(x - 18, y - 18, x + 18, y + 18, 5)], 0x2F3846, 4, 0.6)
    solid(c, [box(x - 9, y - 9, x + 9, y + 9, 2.5)], 0x2FA8E6, 2, 1.0, 0, 0)


def wifi(c, x, y):
    for i, r in enumerate((30, 20.5, 11)):
        solid(c, [arc(x, y + 18, r, 225, 315, 6)], 0x2FA8E6, 3, 0.9, 0.22, 1.4)
    solid(c, [disc(x, y + 17, 5)], 0xFF9420, 3, 0.9, 0.2, 1)


def bluetooth(c, x, y):
    solid(c, [box(x - 17, y - 23, x + 17, y + 23, 17)], 0x2A6FD6, 7, 0.9)
    pts = [(x - 9, y - 9), (x + 8, y + 8), (x, y + 16), (x, y - 16), (x + 8, y - 8), (x - 9, y + 9)]
    solid(c, [line(*pts[i], *pts[i + 1], 3.2) for i in range(len(pts) - 1)], 0xFFFFFF, 1.4, 0.3, 0.2, 0.8)


def globe(c, x, y):
    """The arc of a relay around the globe, rising toward the title."""
    t = (-17, x, y)
    yy, xx = np.mgrid[: c.h * S, : c.w * S] / S
    u = (xx - x) * 0.9563 - (yy - y) * 0.2924
    v = (xx - x) * 0.2924 + (yy - y) * 0.9563
    r = np.hypot(u, v)
    orbit = np.clip(1.2 - np.abs(np.hypot(u * 0.29, v) - 11), 0, 1)
    c.over(rgb(0x78DEFF), orbit * 0.71)
    flat(c, [disc(x + 1, y + 1, 23)], 0x0E193A, 0.67, 2.07)
    gradient(c, [disc(x, y, 23.1)], 0xC0F4FF, 0x3CB1EF, y0=y - 20, y1=y + 20)
    gradient(c, [disc(x, y, 22)], 0x25BCF9, 0x063687, y0=y - 20, y1=y + 22)
    glow(c, x - 9, y - 11, 27, 32, 0x7DF8EF, 0.92)
    # Circles of longitude meet at the tilted poles.
    waist = np.sqrt(np.maximum(0, 22**2 - v * v))
    lines = np.minimum(np.abs(u), np.abs(np.abs(u) - waist * 0.56))
    lines = np.minimum(lines, np.minimum(np.abs(v), np.abs(np.abs(v) - 11)))
    c.over(rgb(0xD7FCFF), np.clip(1.05 - lines, 0, 1) * (r <= 22) * 0.67)
    flat(c, [oval(x - 3, y - 12, 14, 7)], 0xF8FFFF, 0.32, 1.45)
    c.over(rgb(0xE5FFFF), orbit * (v > 0) * 0.94)
    px, py = turned(*t, (29, 7))[0]
    solid(c, [disc(px, py, 4.1)], 0xFFBC2E, 2.6)


def person(c, x, y, colour, k=1.0):
    """Three little players. Their portraits share the same scale and eye line."""
    style = 1 if colour in (0xE8503C, 0xE8568C) else 2 if colour == 0x35B25A else 0
    face = (0xFFD5AA, 0xCF8956, 0xF1B78E)[style]
    hair = (0x64422E, 0x40293B, 0xCC6927)[style]

    def bead(dx, dy, r):
        return disc(x + dx * k, y + dy * k, r * k)

    def shape(x0, y0, x1, y1, r):
        return box(x + x0 * k, y + y0 * k, x + x1 * k, y + y1 * k, r * k)

    if style == 1:
        solid(c, [shape(-11, -18, 11, 3, 9), bead(4, -19, 4.5)], hair, 3 * k)
    # Matching collars and a soft highlight on the shoulder.
    solid(c, [shape(-10, 1, 10, 21, 8)], colour, 4 * k)
    flat(c, [bead(0, 2.75, 3.4)], 0xFFFFFF, 0.85)
    flat(c, [shape(-6.5, 10, 6.5, 12, 1)], 0xFFFFFF, 0.2)
    solid(c, [bead(-9, -6, 2.4), bead(9, -6, 2.4), bead(0, -7, 10)], face, 4 * k, 0.42, 0.23, k)
    if style == 1:
        fringe = [bead(-6, -13, 4.9), bead(-2, -15, 4.6), bead(6, -14, 4.5)]
    elif style == 2:
        fringe = [bead(-7, -13.7, 4.2), bead(-3, -16.5, 4.4), bead(2, -16.7, 4.6), bead(6, -14, 4.8)]
    else:
        fringe = [bead(-6, -13.5, 4.2), bead(5, -14.5, 4.5), oval(x - k, y - 15 * k, 8.1 * k, 4.5 * k)]
    solid(c, fringe, hair, 2.8 * k, 0.41, 0.11, 0.7 * k)
    for side in (-1, 1):
        flat(c, [oval(x + side * 3.7 * k, y - 6.5 * k, 1.28 * k, 1.76 * k)], 0x36212A)
        flat(c, [bead(side * 5.8, -3.8, 1.66)], 0xF36655, 0.53, 0.74)
    flat(c, [arc(x, y - 5 * k, 3.5 * k, 45, 135, 1.02 * k)], 0x743638)


def bubble(c, x0, y0, x1, y1, colour, tail):
    solid(c, [box(x0, y0, x1, y1, 11), poly((tail, y1 - 4), (tail + 10, y1 - 4), (tail, y1 + 8))], colour, 4, 0.8)
    for i in range(3):
        flat(
            c,
            [disc((x0 + x1) / 2 + (i - 1) * 9, (y0 + y1) / 2, 2.6)],
            0xFFFFFF if colour != 0xF7F9FB else 0x4A5A78,
        )


def padlock(c, x, y):
    solid(
        c,
        [
            arc(x, y - 7, 11, 180, 360, 6),
            line(x - 11, y - 7, x - 11, y + 2, 6),
            line(x + 11, y - 7, x + 11, y + 2, 6),
        ],
        0xBFC6D0,
        3,
        0.9,
    )
    solid(c, [box(x - 19, y - 2, x + 19, y + 24, 6)], 0xF5B231, 5, 0.8)
    solid(
        c,
        [disc(x, y + 8, 4), poly((x - 2.4, y + 8), (x + 2.4, y + 8), (x + 3.6, y + 18), (x - 3.6, y + 18))],
        0x6A4A10,
        1.2,
        0.2,
        0,
    )


def info(c, x, y):
    solid(c, [disc(x, y, 23)], 0x2FA8E6, 8, 1.0)
    solid(c, [disc(x, y - 11, 4.4), box(x - 4, y - 3, x + 4, y + 16, 3)], 0xFFFFFF, 2, 0.3, 0.2, 1)


def cycle(c, x, y):
    solid(
        c,
        [arc(x, y, 18, -20, 270, 7.5), poly((x - 2, y - 29), (x + 14, y - 18), (x - 2, y - 7))],
        0x35B25A,
        3.6,
        0.9,
    )


def power(c, x, y):
    solid(c, [disc(x, y, 23)], 0xE8503C, 8, 1.0)
    solid(c, [arc(x, y + 1, 11, -55, 235, 4.4), line(x, y - 13, x, y - 1, 4.4)], 0xFFFFFF, 2, 0.3, 0.25, 1)


def parcel(c, x, y):
    solid(c, [poly((x, y - 21), (x + 27, y - 9), (x, y + 2), (x - 27, y - 9))], 0xE7BD82, 1.6, 0.4)
    solid(c, [poly((x - 27, y - 9), (x, y + 2), (x, y + 25), (x - 27, y + 12))], 0xC89456, 1.6, 0.3, 0)
    solid(c, [poly((x + 27, y - 9), (x, y + 2), (x, y + 25), (x + 27, y + 12))], 0xA87840, 1.6, 0.3, 0)
    solid(c, [poly((x - 14, y - 15), (x - 7, y - 18), (x + 20, y - 6), (x + 13, y - 3))], 0xF7EEDB, 0.8, 0.2, 0)


# handhelds and consoles of our own design


def handheld(c, x, y, shell, glass, wide=False, buttons=(0xE8568C, 0x8A3FB0)):
    if wide:
        solid(c, [box(x - 33, y - 17, x + 33, y + 18, 11)], shell, 5)
        solid(c, [box(x - 17, y - 12, x + 17, y + 12, 2.5)], 0x39424F, 1.5, 0.3, 0)
        solid(c, [box(x - 13.5, y - 9, x + 13.5, y + 9, 1)], glass, 1, 1.0, 0, 0)
        solid(
            c,
            [box(x - 28.5, y - 2, x - 20, y + 2, 1), box(x - 26.2, y - 4.5, x - 22.2, y + 4.5, 1)],
            0x2C3440,
            1,
            0.2,
            0,
        )
        solid(c, [disc(x + 22, y + 2, 3)], buttons[0], 2, 0.9, 0)
        solid(c, [disc(x + 28, y - 3, 3)], buttons[1], 2, 0.9, 0)
    else:
        solid(c, [box(x - 19, y - 26, x + 19, y + 27, 6)], shell, 4.5)
        solid(c, [box(x - 15, y - 21, x + 15, y + 3, 3)], 0x4A5260, 1.5, 0.3, 0)
        solid(c, [box(x - 11, y - 18, x + 11, y, 1)], glass, 1, 1.0, 0, 0)
        solid(
            c,
            [box(x - 14, y + 11, x - 4, y + 14.5, 1), box(x - 10.7, y + 7.7, x - 7.3, y + 17.7, 1)],
            0x2C3440,
            1,
            0.2,
            0,
        )
        solid(c, [disc(x + 6, y + 14.5, 3.1)], buttons[0], 2, 0.9, 0.2, 0.8)
        solid(c, [disc(x + 13, y + 9.5, 3.1)], buttons[1], 2, 0.9, 0.2, 0.8)
    flat(c, [poly((x - 11, y - 18), (x + 2, y - 18), (x - 11, y - 3))], 0xFFFFFF, 0.28, 0.4)


def discs(c, x, y):
    solid(c, [disc(x - 5, y - 1, 23)], 0xD8DDE6, 3, 1.0, holes=[disc(x - 5, y - 1, 5)])
    for a, colour in ((0, 0x8AD8FF), (1, 0xFFB8E0), (2, 0xFFF0A0)):
        flat(
            c,
            [
                poly(
                    (x - 5, y - 1),
                    (x - 5 + 21 * math.cos(3.6 + a * 0.3), y - 1 + 21 * math.sin(3.6 + a * 0.3)),
                    (x - 5 + 21 * math.cos(3.9 + a * 0.3), y - 1 + 21 * math.sin(3.9 + a * 0.3)),
                )
            ],
            colour,
            0.55,
            0.6,
        )
    flat(c, [arc(x - 5, y - 1, 7, 0, 360, 1)], 0x9AA2B0)
    solid(c, [box(x + 7, y + 6, x + 31, y + 21, 7)], 0x596273, 3.5)
    solid(c, [disc(x + 24, y + 13.5, 2.6)], 0x2FA8E6, 1.5, 0.9, 0)
    solid(c, [box(x + 11, y + 12, x + 18, y + 15, 1)], 0xE8EBF0, 1, 0.2, 0)


def pad(c, x, y, shell, button):
    """A small flat controller."""
    solid(c, [box(x - 17, y - 8, x + 17, y + 8, 3.5)], shell, 3)
    solid(c, [box(x - 13, y - 1.5, x - 5, y + 1.5), box(x - 10.5, y - 4, x - 7.5, y + 4)], 0x2C3440, 1, 0.2, 0)
    solid(c, [disc(x + 6, y + 1.5, 2.8)], button, 2, 0.8, 0)
    solid(c, [disc(x + 12.5, y - 1.5, 2.8)], button, 2, 0.8, 0)


def deck(c, x, y):
    """A black machine with a round lid."""
    solid(c, [box(x - 29, y - 9, x + 29, y + 16, 9)], 0x2C323E, 6)
    solid(c, [oval(x - 2, y - 5, 21, 10.5)], 0x5A6274, 4, 0.8)
    solid(c, [oval(x - 2, y - 5, 14, 6.5)], 0x252A34, 2, 0.6, 0)
    flat(c, [box(x - 11, y - 7, x + 7, y - 4, 1)], 0x05070A)
    flat(c, [box(x - 23, y + 9, x + 2, y + 11.5, 1)], 0xE8433A)
    solid(c, [disc(x + 20, y + 8, 3.2)], 0xC4C8D0, 2, 0.8, 0)


def cross(c, x, y, r, arm, colour=0x23252B):
    flat(c, [box(x - r, y - arm, x + r, y + arm, 0.8), box(x - arm, y - r, x + arm, y + r, 0.8)], colour)


def pocket(c, x, y):
    """The first grey handheld: square top, one wide round corner below."""
    y -= 3  # its foot clear of the rim
    l, t, r, b = x - 17.5, y - 29, x + 17.5, y + 29
    body = [box(l, t, r, b - 11, 3), box(l, b - 16, r - 11, b, 3), disc(r - 11, b - 11, 11)]
    solid(c, body, 0xC9CAC6, 2.6)
    flat(c, [line(l + 2, t + 3.2, r - 2, t + 3.2, 0.7)], 0x8D8F8B)
    flat(c, [box(l + 4, t + 6, r - 4, t + 30, 2.2), disc(r - 9, t + 25, 5)], 0x555A62)
    flat(c, [line(l + 6, t + 8.4, r - 6, t + 8.4, 0.8)], 0x8E3556)
    flat(c, [line(l + 6, t + 10, r - 6, t + 10, 0.8)], 0x32407A)
    gradient(c, [box(l + 9, t + 12, r - 9, t + 27, 0.6)], 0x9AAB35, 0x7F9128, y0=t + 12, y1=t + 27)
    flat(c, [poly((l + 9, t + 12), (l + 22, t + 12), (l + 9, t + 25))], 0xF2FFAE, 0.17)
    flat(c, [disc(l + 6.6, t + 17, 0.9)], 0xD8343A)
    cross(c, l + 9.5, y + 10, 5.6, 1.9)
    flat(c, [line(r - 14, y + 13.6, r - 6, y + 9.8, 7)], 0xB4B5B1)
    flat(c, [disc(r - 13.4, y + 13.4, 2.7), disc(r - 6.6, y + 10.2, 2.7)], 0x8C1F4A)
    flat(c, [line(x - 6.5, y + 21, x - 3, y + 19, 2), line(x + 0.5, y + 21, x + 4, y + 19, 2)], 0x767873)
    for i in range(4):
        flat(c, [line(r - 14 + i * 3, b - 3.5, r - 10 + i * 3, b - 10.5, 1)], 0x8D8F8B)


def colour_pocket(c, x, y):
    """The colour handheld: narrower at the shoulders, its foot one long curve."""
    y -= 3  # its foot clear of the rim
    l, t, r, b = x - 17, y - 29, x + 17, y + 29
    solid(c, [box(l, t, r, b - 7, 4.5), oval(x, b - 8, 17, 8.5)], 0x11A196, 4.3)
    flat(c, [line(l + 1.25, t + 5, l + 1.25, b - 10, 0.88), line(l + 5, t + 1, r - 6, t + 1, 0.8)], 0x6CE1CA, 0.77)
    flat(c, [line(r - 1.0, t + 6, r - 1.0, b - 9, 1.18)], 0x064C4A, 0.76)
    flat(c, [oval(x, t + 27.9, 13.5, 4)], 0x7BDFD6, 0.74)
    gradient(
        c,
        [box(l + 3.5, t + 3.5, r - 3.5, t + 29, 3.2), oval(x, t + 27, 13.5, 4)],
        0x434552,
        0x22252F,
        y0=t + 3,
        y1=t + 31,
    )
    gradient(c, [box(l + 8, t + 8, r - 8, t + 26, 0.8)], 0xD9E4D0, 0xAEBDA8, y0=t + 8, y1=t + 26)
    flat(c, [poly((l + 8, t + 8), (l + 25, t + 8), (l + 8, t + 25))], 0xFFFFFF, 0.32)
    flat(c, [disc(l + 5.6, t + 14, 0.9)], 0xE8433A)
    for i, tint in enumerate((0xE8433A, 0x9A58C8, 0x6CC04A, 0xF0C020, 0x38A8E8)):
        flat(c, [box(x - 6 + i * 2.6, t + 27.6, x - 4 + i * 2.6, t + 30, 0.4)], tint)
    flat(c, [disc(l + 8.5, y + 11, 6.34)], 0x064D4B, 0.49)
    flat(c, [disc(r - 11.6, y + 13.87, 3.43), disc(r - 5.6, y + 10.07, 3.43)], 0x073E3A, 0.89)
    cross(c, l + 8.5, y + 11, 5.4, 1.8)
    solid(c, [disc(r - 11.6, y + 13.4, 2.8), disc(r - 5.6, y + 9.6, 2.8)], 0x383B46, 2.3, 0.84, 0.29, 1.0)
    flat(
        c, [line(x - 6, y + 21.5, x - 2.5, y + 21.5, 1.9), line(x + 0.5, y + 21.5, x + 4, y + 21.5, 1.9)], 0x2C2E36
    )
    for i in range(3):
        for j in range(3):
            flat(c, [disc(x + 6 + i * 2.5, y + 22.5 + j * 2.2 - i * 0.4, 0.6)], 0x0B5C55)


def smooth(*points):
    """A closed curve through the points."""
    out = []
    for i in range(len(points)):
        p0, p1, p2, p3 = (points[(i + k - 1) % len(points)] for k in range(4))
        for n in range(8):
            t = n / 8
            out.append(
                tuple(
                    0.5
                    * (
                        2 * p1[j]
                        + (p2[j] - p0[j]) * t
                        + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                        + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t**3
                    )
                    for j in (0, 1)
                )
            )
    return poly(*out)


def advance(c, x, y):
    """The wide handheld, in its own outline: a flat top, round shoulders, full
    sides and one long curve below."""
    half = ((12, -22), (26, -21.5), (36, -19), (40, -11), (41, 1), (38.5, 13), (31, 18), (17, 21), (0, 22.5))
    whole = [(0, -22)] + list(half) + [(-px, py) for px, py in reversed(half[:-1])]
    case = smooth(*[(x + px, y + py) for px, py in whole])
    solid(c, [case], 0x6663AC, 5)
    flat(c, [line(x - 17, y - 21, x + 17, y - 21, 0.89)], 0xD6D5FE, 0.6, 0.26)

    # A thin seam around the display, then its graphite frame.
    def bezel(dy):
        return poly((x - 21, y - 18 + dy), (x + 21, y - 18 + dy), (x + 18, y + 14 + dy), (x - 18, y + 14 + dy))

    flat(c, [bezel(0.85)], 0xACA7DC)
    gradient(c, [bezel(0)], 0x424451, 0x262833, y0=y - 17, y1=y + 8)
    flat(c, [box(x - 17, y - 15, x + 17, y + 9, 0.9)], 0x111827)
    gradient(c, [box(x - 16.25, y - 14, x + 16.25, y + 8, 0.8)], 0xC2D2D2, 0x61737A, y0=y - 14, y1=y + 8)
    # Two windows reflected in the dark glass.
    flat(c, [poly((x - 16, y - 14), (x + 5, y - 14), (x - 16, y + 5))], 0xFFFFFF, 0.24)
    flat(c, [poly((x + 9, y - 14), (x + 14, y - 14), (x - 10, y + 8), (x - 14, y + 8))], 0xFFFFFF, 0.14)
    flat(c, [line(x - 16, y + 8, x + 16, y + 8, 0.7)], 0xF0F9FF, 0.64)
    flat(c, [disc(x - 30, y - 3.5, 7.9), disc(x + 26.5, y, 4.3), disc(x + 34.5, y - 4.5, 4.3)], 0x37305D, 0.72)
    cross(c, x - 30, y - 4, 6, 2, 0xDEDFEB)
    for u, v in ((26.5, -0.4), (34.5, -4.9)):
        solid(c, [disc(x + u, y + v, 3.35)], 0xDADCE3, 2.3, 0.83, 0.25, 1)
    flat(c, [line(x - 32, y + 7.5, x - 27, y + 9, 2.4), line(x - 32, y + 12, x - 27, y + 13.5, 2.4)], 0x35346A)
    for i in range(3):
        flat(c, [line(x + 26, y + 9 + i * 2.6, x + 34, y + 7 + i * 2.6, 0.9)], 0x35346A)
    flat(c, [disc(x + 22, y - 14, 1)], 0x54E07A)


def eight_pad(c, x, y):
    solid(c, [box(x - 19, y - 8.5, x + 19, y + 8.5, 1.6)], 0xDFE0E3, 1.6)
    flat(c, [box(x - 17, y - 5.5, x + 17, y + 6.6, 0.8)], 0x26272C)
    for i in range(3):
        flat(c, [box(x - 5, y - 4.4 + i * 2.6, x + 4, y - 2.8 + i * 2.6, 0.5)], 0x8D8F95)
    flat(c, [box(x - 5, y + 2.6, x + 4, y + 6, 1.2)], 0xC4C5C8)
    flat(
        c, [line(x - 3.6, y + 4.3, x - 1.8, y + 4.3, 1.2), line(x + 0.8, y + 4.3, x + 2.6, y + 4.3, 1.2)], 0x26272C
    )
    cross(c, x - 11.5, y + 1, 4.6, 1.5, 0x55575E)
    flat(
        c, [box(x + 6, y + 1.2, x + 10.4, y + 5.6, 0.6), box(x + 11.4, y + 1.2, x + 15.8, y + 5.6, 0.6)], 0xC4C5C8
    )
    flat(c, [disc(x + 8.2, y + 3.4, 1.8), disc(x + 13.6, y + 3.4, 1.8)], 0xC4262E)


def eight(c, x, y):
    """The front-loading grey machine seen from the front and a little above:
    its top running back to a narrower edge, the slats on it, the wide flap on
    its face and the dark foot set in underneath."""
    solid(c, [poly((x - 35, y - 27), (x + 19, y - 27), (x + 24, y - 2), (x - 40, y - 2))], 0xD6D7DA, 2)
    flat(c, [line(x - 34, y - 26, x + 18, y - 26, 0.83)], 0xFFFFFF, 0.65)
    flat(c, [line(x - 38, y - 4, x + 21, y - 4, 1.25)], 0x747982, 0.43, 0.69)
    flat(c, [poly((x + 3, y - 27), (x + 15, y - 27), (x + 18, y - 2), (x + 4, y - 2))], 0x45474E)
    for i in range(7):
        gradient(
            c,
            [
                poly(
                    (x + 3.2, y - 23 + i * 3.1),
                    (x + 15.8 + i * 0.3, y - 23 + i * 3.1),
                    (x + 16 + i * 0.3, y - 21.6 + i * 3.1),
                    (x + 3.4, y - 21.6 + i * 3.1),
                )
            ],
            0x90919C,
            0xBABCC1,
            y0=y - 26,
            y1=y - 3,
        )
    solid(c, [box(x - 40, y - 2, x + 24, y + 10, 1.2)], 0xBCBEC3, 1.6)
    flat(c, [box(x - 29, y + 0.4, x + 1, y + 7.6, 1)], 0x7B7E85)
    gradient(c, [box(x - 28, y + 1.3, x, y + 6.6, 0.8)], 0xD3D3D9, 0xA2A3AE, y0=y + 1, y1=y + 6)
    flat(c, [line(x - 27, y + 1.6, x - 1, y + 1.6, 0.6)], 0xFFFFFF, 0.8)
    solid(c, [box(x - 37, y + 10, x + 21, y + 21, 1.2)], 0x3A3C43, 1.6)
    flat(c, [box(x - 32, y + 13.5, x - 25, y + 17.5, 0.8), box(x - 22, y + 13.5, x - 15, y + 17.5, 0.8)], 0xC4262E)
    flat(c, [box(x - 4, y + 13, x + 5, y + 18, 1.4), box(x + 8, y + 13, x + 17, y + 18, 1.4)], 0x101115)
    flat(c, [box(x + 6, y - 6, x + 47, y + 11, 2.2)], 0x161B30, 0.54, 1.85)
    eight_pad(c, x + 26, y)


def sixteen(c, x, y):
    """The sixteen-bit machine with the grey deck, from above."""
    # The slot sits in a recessed well. The front sliders, center eject
    # key and four little lamps sit above the bottom of the picture.
    l, t, r, b = x - 37, y - 29, x + 15, y + 26
    solid(c, [box(l, t, r, b, 6.5)], 0xCDCCD2, 3.5)
    flat(c, [line(l + 5, t + 1, r - 5, t + 1, 0.85)], 0xFFFFFF, 0.84)
    flat(c, [box(l + 4, t + 5, r - 4, b - 7, 3)], 0x767780)
    gradient(c, [box(l + 4, t + 5, r - 4, t + 24, 3)], 0xB4B3BC, 0x91919A, y0=t + 5, y1=t + 24)
    for dx, dy, ink in ((0, -2.1, 0x435EA8), (-2.1, 0, 0x318466), (2.1, 0, 0xC44A41), (0, 2.1, 0xF3C562)):
        flat(c, [disc(r - 10 + dx, t + 10 + dy, 1.34)], ink)
    flat(c, [box(l + 7, t + 14, r - 7, t + 22, 4)], 0x656672)
    flat(c, [box(l + 9.5, t + 16.1, r - 9.5, t + 19.6, 1.4)], 0x292835)
    flat(c, [line(l + 12, t + 20, r - 12, t + 20, 0.65)], 0xB3B2BE)
    gradient(c, [box(l + 4, t + 25, r - 4, b - 7, 2)], 0xE2E0DF, 0xA8A9B0, y0=t + 25, y1=b - 7)
    for left in (l + 6, r - 14):
        flat(c, [box(left, t + 27, left + 8, t + 39, 2)], 0x464651)
        gradient(c, [box(left + 0.7, t + 27.4, left + 7.3, t + 35, 1.8)], 0x9596A1, 0x61616A, y0=t + 28, y1=t + 35)
        flat(c, [line(left + 1.8, t + 31, left + 6.2, t + 31, 1.5)], 0xCDCED6)
    solid(c, [box(l + 17, t + 27, r - 17, t + 38, 1.9)], 0xADADB4, 1.5)
    flat(c, [poly((x - 13, t + 31), (x - 9, t + 31), (x - 11, t + 33))], 0x6C6C74)
    flat(c, [disc(l + 9, t + 42, 1.2)], 0xC4262E)
    flat(c, [poly((l + 2, t + 9), (l + 9, t + 2), (r - 4, t + 2), (l + 3, t + 45))], 0xFFFFFF, 0.105)
    # its pad: two rounds joined, four coloured keys
    px, py = x + 31, y + 3
    flat(c, [disc(px - 10, py + 1, 12)], 0x161929, 0.66, 1.26)
    solid(
        c, [disc(px - 9, py, 11), disc(px + 10, py, 11.5), box(px - 9, py - 11, px + 10, py + 6, 2)], 0xE5E6ED, 3.3
    )
    flat(c, [disc(px + 10, py, 8.6)], 0x8E8F95)
    cross(c, px - 9, py, 5.4, 1.8)
    for dx, dy, tint in ((0, -4.6, 0x3A55B0), (-4.6, 0, 0x2F8A58), (4.6, 0, 0xC4303A), (0, 4.6, 0xD8A020)):
        flat(c, [disc(px + 10 + dx, py + dy + 0.6, 2.59)], 0x404352)
        gradient(c, [disc(px + 10 + dx, py + dy, 2.46)], tint, 0x28303B, y0=py + dy, y1=py + dy + 4)
        flat(c, [disc(px + 9.5 + dx, py + dy - 1, 0.74)], 0xFFFFFF, 0.54)
    flat(
        c,
        [line(px - 2.6, py + 3, px - 0.4, py + 0.8, 1.5), line(px + 0.4, py + 3, px + 2.6, py + 0.8, 1.5)],
        0x34363C,
    )


def speed(c, x, y):
    """The black machine with the round deck and its red mark, from above."""
    l, t, r, b = x - 43, y - 25, x + 23, y + 23
    solid(
        c,
        [poly((l + 7, t), (r - 7, t), (r, t + 7), (r, b - 7), (r - 7, b), (l + 7, b), (l, b - 7), (l, t + 7))],
        0x30323B,
        2.4,
    )
    for i in range(9):
        flat(c, [box(l + 3, t + 8 + i * 2.8, l + 13, t + 9.2 + i * 2.8)], 0x717781)
    flat(c, [disc(x - 4, y - 3, 21.5)], 0x626673)
    flat(c, [disc(x - 4, y - 3, 19.8)], 0x454854)
    flat(c, [box(x - 18, y - 13, x + 10, y - 7, 2.4)], 0x16171B)
    flat(c, [box(x - 14, y - 11, x + 6, y - 9, 0.8)], 0x5A5D66)
    flat(c, [box(x - 11.5, y + 2, x + 3.5, y + 16, 1.6)], 0x1C1D22)
    flat(c, [arc(x - 4, y - 3, 17.4, 62, 118, 2.6)], 0xC4262E)
    flat(c, [box(l + 4, b - 11, l + 10, b - 3, 0.8), box(l + 13, b - 11, l + 21, b - 3, 0.8)], 0x15161A)
    flat(c, [box(l + 6, b - 9.5, l + 8, b - 6), box(l + 15, b - 8.5, l + 18, b - 7)], 0xC4262E)
    flat(c, [arc(x - 4, y - 3, 20.5, 181, 304, 0.82)], 0x808493, 0.65)
    # its pad: a wide crescent with three keys
    px, py = x + 30, y + 7
    solid(c, [oval(px, py - 2, 18, 10), disc(px - 11, py + 3, 7.5), disc(px + 11, py + 3, 7.5)], 0x252933, 2.9)
    flat(c, [disc(px - 9, py, 6.4)], 0x0F1013)
    cross(c, px - 9, py, 4.8, 1.6, 0xA4A9B5)
    for i, (dx, dy) in enumerate(((3.6, 3.4), (8.4, 1.4), (13, -0.8))):
        flat(c, [disc(px + dx, py + dy, 2.2)], 0xA4A9B5)


def polygon(c, x, y):
    """The first grey disc machine, from above: a round lid between two wings."""
    l, t, r, b = x - 42, y - 25, x + 24, y + 23
    solid(
        c,
        [box(l, t, l + 17, b, 2.4), box(r - 17, t, r, b, 2.4), box(l + 9, t + 2.5, r - 9, b - 2.5, 1.6)],
        0xBFC0C4,
        2,
    )
    for i in range(12):
        flat(
            c,
            [
                box(l, t + 5 + i * 3.2, l + 2.6, t + 6.4 + i * 3.2),
                box(r - 2.6, t + 5 + i * 3.2, r, t + 6.4 + i * 3.2),
            ],
            0x83858C,
        )
    flat(c, [line(l + 2, t + 1, l + 15, t + 1, 0.87), line(r - 15, t + 1, r - 2, t + 1, 0.87)], 0xFFFFFF, 0.71)
    flat(c, [disc(x - 8, y - 1.2, 20)], 0x474B58, 0.74, 1.46)
    flat(c, [disc(x - 9, y - 3, 19.5)], 0x888B94)
    gradient(c, [disc(x - 9, y - 3, 18.3)], 0xE1E2E6, 0xB1B4BD, y0=y - 21, y1=y + 15)
    for bx, by, radius in ((l + 8, b - 9, 5.4), (r - 8, b - 9, 5.4), (l + 8, b - 21, 2.8)):
        flat(c, [disc(bx, by, radius + 1)], 0x8A8C93)
        gradient(c, [disc(bx, by, radius)], 0xD7D8DF, 0x9EA1AC, y0=by - radius, y1=by + radius)
        flat(c, [arc(bx, by, radius - 0.8, 183, 297, 0.8)], 0xF1F4FF, 0.74)
    flat(c, [box(l + 7, b - 3.4, l + 9, b - 0.6)], 0x3AD06A)
    # The polished lid catches light along one side.
    flat(c, [arc(x - 9, y - 3, 18.3, 195, 313, 1.25)], 0xFFFFFF, 0.70)
    flat(c, [arc(x - 9, y - 3, 17.8, 23, 125, 1.4)], 0x757A83, 0.44)
    flat(
        c,
        [
            poly(
                (x - 27, y - 6),
                (x - 23, y - 14),
                (x - 14, y - 20),
                (x - 6, y - 20),
                (x + 1, y - 18),
                (x - 23, y + 7),
            )
        ],
        0xFFFFFF,
        0.15,
    )
    # its pad: two round ends on two handles
    px, py = x + 29, y + 6
    flat(c, [disc(px - 13.5, py + 1.75, 11), box(px - 13, py - 5, px + 12, py + 6, 2)], 0x151726, 0.75, 1.8)
    flat(c, [arc(px - 12, py, 9.6, 95, 275, 1.1)], 0x656977, 0.94)
    solid(
        c,
        [
            disc(px - 12, py, 9),
            disc(px + 12, py, 9),
            box(px - 12, py - 7, px + 12, py + 4, 1.5),
            line(px - 15, py + 3, px - 18, py + 14, 8.5),
            line(px + 15, py + 3, px + 18, py + 14, 8.5),
        ],
        0xF0F1F2,
        3.05,
    )
    cross(c, px - 12, py, 5.2, 1.7, 0x565961)
    for dx, dy, tint in ((0, -5.2, 0x2F9A6A), (5.2, 0, 0xC4303A), (0, 5.2, 0x3A68C0), (-5.2, 0, 0xC060A0)):
        flat(c, [disc(px + 12 + dx, py + dy, 2.52)], 0x34363C)
        flat(c, [disc(px + 12 + dx, py + dy, 1.73)], tint)
    flat(c, [line(px - 4.4, py + 1, px - 1, py + 1, 1.4), line(px + 1, py + 1, px + 4.4, py + 1, 1.4)], 0x565961)


def cabinet(c, x, y):
    solid(
        c,
        [
            poly(
                (x - 18, y - 25),
                (x + 18, y - 25),
                (x + 18, y - 6),
                (x + 23, y + 3),
                (x + 18, y + 7),
                (x + 18, y + 27),
                (x - 18, y + 27),
                (x - 18, y + 7),
                (x - 23, y + 3),
                (x - 18, y - 6),
            )
        ],
        0x7A3FC0,
        3.5,
    )
    solid(c, [box(x - 14, y - 22, x + 14, y - 16, 2)], 0xFFD23A, 2, 0.8, 0)
    solid(c, [box(x - 13, y - 13, x + 13, y - 1, 2)], 0x1D2440, 1.5, 0.9, 0)
    flat(c, [box(x - 6, y - 10, x - 1, y - 6), box(x + 2, y - 8, x + 7, y - 4)], 0x5AE0C0)
    solid(c, [line(x - 9, y + 3, x - 9, y - 1, 2)], 0xD0D6DE, 1, 0.8, 0)
    solid(c, [disc(x - 9, y - 1, 3)], 0xE8433A, 2, 1.0, 0.2, 0.8)
    solid(c, [disc(x + 3, y + 3, 2.4)], 0x35B25A, 1.6, 1.0, 0)
    solid(c, [disc(x + 11, y + 3, 2.4)], 0x2FA8E6, 1.6, 1.0, 0)


def computer(c, x, y):
    solid(c, [box(x - 24, y - 24, x + 24, y + 7, 5)], 0xE4DCCB, 4)
    solid(c, [box(x - 19, y - 19, x + 19, y + 2, 3)], 0x12301C, 2, 0.8, 0)
    for i, w in enumerate((22, 14, 27)):
        flat(c, [line(x - 14, y - 13 + i * 5, x - 14 + w, y - 13 + i * 5, 1.8)], 0x6CF08A)
    solid(c, [poly((x - 27, y + 12), (x + 27, y + 12), (x + 32, y + 24), (x - 32, y + 24))], 0xD8CFBC, 2.5)
    for r in range(2):
        for i in range(9):
            solid(
                c,
                [box(x - 25 + i * 5.7, y + 14 + r * 4.4, x - 21.4 + i * 5.7, y + 17 + r * 4.4, 0.8)],
                0xF8F4EA,
                0.8,
                0.2,
                0.15,
                0.5,
            )


# ---- the whole-picture compartments ----


def photos(c, x, y):
    """The last few things, pinned up."""
    for px, py, turn, shades in (
        (36, 56, -11, (0x2F7FD8, 0xBFE4FF)),
        (112, 58, 10, (0xE8702C, 0xFFE29A)),
        (74, 54, -2, (0x2F9A50, 0xC8F0A0)),
    ):
        a = math.radians(turn)

        def at(dx, dy, px=px, py=py, a=a):
            return (px + dx * math.cos(a) - dy * math.sin(a), py + dx * math.sin(a) + dy * math.cos(a))

        solid(c, [poly(at(-25, -21), at(25, -21), at(25, 24), at(-25, 24))], 0xFBFBF8, 0.8, 0.1, 0.4, 2.6)
        gradient(
            c,
            [poly(at(-21, -17), at(21, -17), at(21, 15), at(-21, 15))],
            shades[0],
            shades[1],
            y0=py - 18,
            y1=py + 16,
        )
        flat(c, [poly(at(-21, 15), at(-9, 0), at(2, 10), at(9, 3), at(21, 15))], 0x24583A, 0.85)
        flat(c, [disc(*at(9, -8), 4.5)], 0xFFF6C0, 0.95, 0.4)
        solid(c, [disc(*at(0, -20), 3.4)], 0xE8433A, 2.5, 1.0, 0.35, 1.4)


def vertical(c, top, bottom):
    gradient(c, [box(0, 0, c.w, c.h)], top, bottom)


def lattice(c, one, two, size=17, alpha=0.5):
    """Squares on their corners, two colours, as on wrapping paper."""
    for j in range(-1, int(c.h / size * 2) + 2):
        for i in range(-1, int(c.w / size) + 2):
            x, y = i * size + (j % 2) * size / 2, j * size / 2
            h = size / 2 - 0.8
            flat(
                c, [poly((x, y - h), (x + h, y), (x, y + h), (x - h, y))], one if (i + j // 2) % 3 else two, alpha
            )


def rings(c, x, y, colour, alpha, step=13, width=4):
    for r in range(step, 190, step):
        flat(c, [arc(x, y, r, 0, 360, width)], colour, alpha)


def rays(c, x, y, colour, alpha, count=16):
    for i in range(count):
        a, b = 2 * math.pi * i / count, 2 * math.pi * (i + 0.5) / count
        flat(
            c,
            [
                poly(
                    (x, y),
                    (x + 200 * math.cos(a), y + 200 * math.sin(a)),
                    (x + 200 * math.cos(b), y + 200 * math.sin(b)),
                )
            ],
            colour,
            alpha,
        )


def bubbles(c, colour, alpha, seed):
    random = np.random.default_rng(seed)
    for _ in range(16):
        x, y, r = random.random() * c.w, random.random() * c.h, 4 + random.random() * 17
        flat(c, [disc(x, y, r)], colour, alpha * 0.6)
        flat(c, [arc(x, y, r, 0, 360, 1)], colour, alpha)


def waves(c, colour, alpha):
    for row in range(5):
        y = 14 + row * 18
        top = [(i, y + 7 * math.sin(i / 19 + row)) for i in range(0, c.w + 8, 4)]
        flat(c, [poly(*top, *[(px, py + 6) for px, py in reversed(top)])], colour, alpha)


def mosaic(c, colours, size, alpha):
    random = np.random.default_rng(5)
    for j in range(c.h // size + 1):
        for i in range(c.w // size + 1):
            flat(
                c,
                [box(i * size + 1, j * size + 1, i * size + size - 1, j * size + size - 1, 1.5)],
                colours[random.integers(len(colours))],
                alpha * float(random.random()),
            )


def pale(motif):
    """A white compartment with a faint motif, fading in toward the foot."""

    def draw(c):
        vertical(c, 0xFFFFFF, 0xFFFFFF)
        under = Canvas(c.w, c.h)
        motif(under)
        fade = np.clip((np.arange(c.h * S) / S / c.h - 0.15) * 1.5, 0, 1)[:, None]
        alpha = under.alpha * fade
        colour = np.where(
            under.alpha[..., None] > 1e-4, under.colour / np.maximum(under.alpha[..., None], 1e-4), 0
        )
        c.over(colour.astype(np.float32), alpha)

    return draw


def rich(top, bottom, motif):
    def draw(c):
        vertical(c, top, bottom)
        motif(c)

    return draw


# name, ground, its colours (or the drawing of it), the title's place (0 under, 1 on top), its colour,
# and the drawing of the thing in front
WHITE, DEEP, PICTURE = 0, 1, 2
BLUE, INK = 0x2A9FE0, 0x5A6472
SKY = (0xBFE6FA, 0xD8F0D0, 0xFDE6C0, 0xDCD6F6)

# Each white compartment's own faint motif.
MOTIF = {
    "WATCH": lambda c: rays(c, 74, 40, 0x7CC4EE, 0.35),
    "CREATE": lambda c: bubbles(c, 0xF08A5A, 0.4, 3),
    "TOOLS": lambda c: lattice(c, 0xFFC878, 0x9ED2F0, 18, 0.45),
    "SEARCH": lambda c: rings(c, 70, 33, 0x86D4C8, 0.4, 14, 5),
    "SYSTEMS": lambda c: mosaic(c, SKY, 13, 1.0),
}


def glow(c, x, y, rx, ry, colour, alpha):
    xs = (np.arange(c.w * S) / S - x) / rx
    ys = (np.arange(c.h * S) / S - y) / ry
    away = np.sqrt(xs[None, :] ** 2 + ys[:, None] ** 2)
    c.over(np.zeros_like(c.colour) + rgb(colour), np.clip(1 - away, 0, 1) ** 1.3 * alpha)


TINTS = (0x8FE0F0, 0xA8D4FA, 0xA0E8D0, 0xC8D4FA)


def white(name, draw, *args, tone=BLUE):
    tint = TINTS[sum(map(ord, name)) % 4]

    def behind(c):
        vertical(c, 0xFFFFFF, 0xFFFFFF)
        glow(c, 74, 104, 130, 62, tint, 0.95)
        if name in MOTIF:
            MOTIF[name](c)
        under = Canvas(c.w, c.h)  # the thing again in the glass below it
        draw(under, 74, 57, *args)
        layer = under.image(S, 1.1, (74, 57))
        data = np.asarray(layer, np.float32) / 255
        solid_rows = np.nonzero(data[..., 3].max(axis=1) > 0.6)[0]
        if len(solid_rows):
            foot = solid_rows.max()
            flipped = np.zeros_like(data)
            rows = min(foot, data.shape[0] - foot - 1)
            flipped[foot + 1 : foot + 1 + rows] = data[foot - rows : foot][::-1]
            fade = np.clip(1 - (np.arange(data.shape[0]) - foot) / (22 * S), 0, 1)[:, None]
            c.over(flipped[..., :3], flipped[..., 3] * fade * 0.3)

    return (name, WHITE, behind, None, 1, tone, lambda c, x, y: draw(c, x, y, *args))


OUTLINE = 0x37BAE6  # the blue of the line round what the hand is on


def turned(angle, x, y, *points):
    """Points given round (0, 0), turned by angle degrees and set at x, y."""
    a = math.radians(angle)
    return [
        (x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a)) for px, py in points
    ]


def slab(angle, x, y, x0, y0, x1, y1, r):
    """A rounded box in that turned frame."""
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        pts += [
            (cx + r * math.cos(math.radians(a0 + i * 10)), cy + r * math.sin(math.radians(a0 + i * 10)))
            for i in range(10)
        ]
    return poly(*turned(angle, x, y, *pts))


def spot(angle, x, y, px, py, r):
    return disc(*turned(angle, x, y, (px, py))[0], r)


# Home. These are complete illustrations. Leave space for the translated
# name, which the launcher sets after the picture is on the screen.
SKY_BLUE, SEA = 0x31B8EE, 0x078AC9


def enamel(c, *shapes, color=SKY_BLUE, bevel=5, holes=()):
    """A raised edge, a broad softbox across the face and a blue cast shadow."""
    mask = c.mask(*shapes, *map(_cut, holes))
    cast = np.roll(blur(mask, 2.4), 3 * S, axis=0)
    cast[: 3 * S] = 0
    c.over(rgb(0x05609B), cast * 0.30)
    solid(c, shapes, color, bevel, 0.82, 0, holes=holes)
    reflection = array(c.mask(oval(48, -33, 146, 92)))
    c.over(rgb(0xFFFFFF), array(mask) * reflection * 0.19)


def light(c):
    vertical(c, 0xFFFFFF, 0xE6F8FF)
    glow(c, 92, 84, 100, 70, 0x76D6F9, 0.55)


def h_create(c, x, y):
    light(c)
    enamel(c, oval(63, 81, 47, 41), holes=(disc(71, 81, 10),))
    for u, v in ((32, 71), (47, 56), (68, 52), (87, 60)):
        enamel(c, disc(u, v, 7), color=0xFFFFFF)
    enamel(c, line(98, 77, 131, 36, 10), color=0x8FDDFA)
    enamel(c, smooth((102, 74), (100, 86), (82, 91), (87, 85), (91, 74)), color=SEA)
    word(c, "Create", 63, 22, 68, 18, 0x009ADB, "N-Bold")


# Printed channel names. The color and the placement belong to each picture.
def word(c, text, x, y, w, h, ink=0x009FE4, weight="Bold", edge=0, echo=0, cast=0, angle=0):
    if not hasattr(c, "paper"):
        c.paper = c.image().convert("RGB")
        c.label = text, round(x), round(y), w
    path = pathlib.Path(__file__).parent
    if weight.startswith("N-"):
        f = ImageFont.truetype(str(path / "Nunito.ttf"), 96 * S)
        f.set_variation_by_name(weight[2:].encode())
    else:
        f = ImageFont.truetype(str(path / f"MPLUS1p-{weight}.ttf"), 96 * S)
    box = f.getbbox(text)
    glyph = Image.new("L", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(glyph).text((-box[0], -box[1]), text, fill=255, font=f)
    glyph = glyph.crop(glyph.getbbox()).resize((w * S, h * S), Image.LANCZOS)
    m = Image.new("L", (W * S, H * S))
    left, top = round((x - w / 2) * S), round((y - h / 2) * S)
    if echo:
        flip = glyph.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        m.paste(flip, (left, top + glyph.height + S))
        down = np.arange(H * S)[:, None] / S - y - h / 2 - 1
        c.over(rgb(ink), array(m) * np.clip(1 - down / echo, 0, 1) * 0.235)
        m.paste(0, (0, 0, m.width, m.height))
    m.paste(glyph, (left, top))
    if text == "Play":
        pen = ImageDraw.Draw(m)
        pen.rectangle((left + 4 * S, top + 3 * S, left + 14 * S, top + 9 * S), fill=255)
        pen.polygon(
            [(left + 5.5 * S, top + 2.5 * S), (left + 5.5 * S, top + 9.5 * S), (left + 13 * S, top + 6 * S)],
            fill=0,
        )
    if angle:
        m = m.rotate(angle, Image.BICUBIC, center=(x * S, y * S))
    outside = m.filter(ImageFilter.MaxFilter(2 * round(edge * S) + 1)) if edge else m
    if cast:
        shade = np.roll(blur(outside, cast), (int(1.25 * S), int(0.35 * S)), axis=(0, 1))
        c.over(rgb(0x4482A3 if edge else 0x95562F), shade * (0.61 if edge else 0.68))
    if edge:
        c.over(rgb(0xFFFFFF), array(outside))
    c.over(rgb(ink), array(m))


def h_play(c, _x, _y):
    # Two pads behind the one with the name on it.
    vertical(c, 0xEAF8F9, 0xFAFDEC)
    for x, y, a, tint, shade in ((33, 21, 14, 0xBDEBF3, 0x73D4E3), (113, 19, -8, 0xDAF0AC, 0xA1CC65)):
        t = a, x, y
        flat(c, [slab(a, x + 1.5, y + 3, -45, -23, 45, 23, 22)], 0x283040, 0.59, 2.25)
        gradient(c, [slab(*t, -45, -23, 45, 23, 22)], tint, shade, y0=y - 17, y1=y + 19)
        flat(c, [slab(*t, -44, -22, 44, 22, 21), _cut(slab(*t, -43, -21, 43, 21, 20))], 0xFFFFFF, 0.42, 0.46)
        if x < 74:
            gradient(c, [spot(*t, -10.5, -3.5, 14)], 0x89CDDA, 0xD9F8FF, y0=2, y1=32)
            flat(c, [spot(*t, -10.5, -3.5, 13)], 0x99DFEA)
            flat(
                c,
                [slab(a, x, y + 1.85, -14, -14, -7, 7, 1.3), slab(a, x, y + 1.85, -21, -7, 0, 0, 1.3)],
                0x487B91,
                0.53,
                0.57,
            )
            flat(c, [slab(*t, -14, -14, -7, 7, 1.3), slab(*t, -21, -7, 0, 0, 1.3)], 0xFAFDFF)
        else:
            for i, j in ((-2, 1), (17, -5)):
                px, py = turned(*t, (i, j))[0]
                gradient(c, [disc(px, py, 8.95)], 0x93BE5C, 0xE1F4B2, y0=py - 8, y1=py + 7)
                flat(c, [disc(px, py + 1, 7.4)], 0x39798C, 0.51, 0.64)
                gradient(c, [disc(px, py, 6.6)], 0xFFFFFF, 0xE3F0F2, y0=py - 4, y1=py + 6)
    # Only the foreground is in focus.
    far = c.image(S).filter(ImageFilter.GaussianBlur(0.61 * S))
    c.over(np.asarray(far.convert("RGB"), np.float32) / 255, np.ones_like(c.alpha))
    flat(c, [box(0, 0, W, H)], 0xF3FDFF, 0.11)
    # A larger controller, bearing the name.
    t = (-4, 74, 69)

    def body(size, r):
        return slab(*t, -82 + size, -35 + size, 82 - size, 35 - size, r)

    flat(c, [body(-1, 37)], 0x163040, 0.62, 3.1)
    flat(c, [body(-0.37, 36)], 0x7897A4, 0.28, 1.66)
    flat(c, [body(0, 36)], 0xB7CCCF)
    flat(c, [body(0.8, 35)], 0xFFFFFF)
    gradient(c, [body(3, 32)], 0xFFFFFF, 0xC8D3DC, y0=48, y1=98)
    gradient(c, [body(5, 30)], 0xF9FAFB, 0xD3E2EE, y0=63, y1=94)
    flat(c, [spot(*t, -54, -2, 18.5)], 0xFFFFFF, 0.94, 1)
    gradient(c, [spot(*t, -54, -3, 18)], 0xB0C2CD, 0xF7FDFF, y0=51, y1=81)
    key = [slab(*t, -58, -17, -50, 11, 2), slab(*t, -68, -7, -40, 1, 2)]
    flat(
        c, [slab(-4, 74.5, 71, -58, -17, -50, 11, 2), slab(-4, 74.5, 71, -68, -7, -40, 1, 2)], 0x2A3B47, 0.74, 0.7
    )
    gradient(c, key, 0x617585, 0x243644, y0=52, y1=90)
    flat(c, [spot(*t, -54, -3, 3)], 0x2F4050, 0.93, 1)
    for angle in range(0, 360, 90):
        tt = (angle - 4, *turned(*t, (-54, -3))[0])
        flat(c, [poly(*turned(*tt, (-2, -7), (0, -10), (2, -7)))], 0xA8C0DE, 0.56)
    for x, y, ink, tint in ((45, -1, 0x6BD7FF, 0x0781C1), (61, -11, 0xFF7363, 0xD23337)):
        px, py = turned(*t, (x, y))[0]
        flat(c, [disc(px + 0.5, py + 2, 9.12)], 0x34435B, 0.59, 1.35)
        flat(c, [disc(px, py, 8.92)], 0x197FA8 if x == 45 else 0xBC5028)
        gradient(c, [disc(px, py, 7.85)], ink, tint, y0=py - 8, y1=py + 8)
        flat(c, [oval(px, py - 3, 5.3, 2.35)], 0xFFFFFF, 0.38, 0.9)
        flat(c, [oval(px - 1.9, py - 4.75, 2.84, 0.89)], 0xFFFFFF, 0.71, 0.55)
    for dx in (-8, 8):
        flat(c, [slab(*t, dx - 5, 10, dx + 4, 15, 2.3)], 0xFFFFFF)
        flat(c, [slab(*t, dx - 5, 9, dx + 4, 14, 2.3)], 0x8A9BA8)
    word(c, "Play", 73, 56, 59, 24, 0x00A1E2, "N-Black", angle=4)


def h_listen(c, x, y):
    # A disc hardly thicker than its edge, oblique in its own shadow.
    vertical(c, 0xFFFFFF, 0xFFFFFF)
    yy, xx = np.mgrid[: H * S, : W * S] / S
    x, y = xx - 53, yy - 6
    u, v = (0.96 * x + 0.28 * y), (-0.28 * x + 0.96 * y) * 1.28
    r = np.hypot(u, v)
    angle = np.arctan2(v, u)
    light = np.clip(
        0.18
        + 0.22 * np.cos(3 * angle - 0.36) ** 2
        + 0.68 * np.cos(4 * angle + 1.1) ** 10
        + 0.03 * np.sin(2.68 * r),
        0,
        1,
    )
    c.over(rgb(0xC1DAE4), np.clip((65 - np.hypot(u, v - 2)) / 4, 0, 1) * 0.46)
    c.over(rgb(0x85B4C6), (r < 63) * 1.0)
    c.over(rgb(0xFFFFFF), (r < 62) * 1.0)
    c.over(rgb(0x989FAF) + (rgb(0xFDFEFF) - rgb(0x989FAF)) * light[..., None], (r < 60.5) * 1.0)
    for n, ink in enumerate((0x5DD7ED, 0xFFBDF7, 0xFFE2AC, 0xA0FFD0)):
        c.over(rgb(ink), np.clip(np.cos(angle - 1.57 * n - 0.4), 0, 1) ** 8 * (r < 60.5) * 0.58)
    for rr, ink in ((21, 0xD8EDF3), (20, 0xFBFDFC), (19, 0xDCEFF7), (12, 0x95B7C4), (11, 0xFFFFFF)):
        c.over(rgb(ink), (r < rr) * 1.0)
    note = [
        oval(97, 42, 8.6, 6.3),
        oval(123, 37, 8.6, 6.3),
        box(100, 21, 105.6, 42, 1.2),
        box(126, 15, 131.6, 37, 1.2),
        poly((100, 20.5), (131.6, 14), (131.6, 23), (100, 29.5)),
    ]
    # Let the paper show through the space between the stems.
    flat(c, [poly((105, 25), (127, 20), (127, 28), (105, 33))], 0xFFFFFF, 0.68, 0.48)
    c.over(rgb(0x5798BA), np.roll(blur(c.mask(*note), 1.05), (8, 4), axis=(0, 1)) * 0.36)
    c.over(rgb(0xFFFFFF), array(c.mask(*note).filter(ImageFilter.MaxFilter(17))))
    gradient(c, note, 0x00B8E7, 0x0096CC, y0=12, y1=49)
    word(c, "Listen", 74, 72, 68, 19, 0x009EDF, "N-ExtraBold")


def h_read(c, x, y):
    # The title is printed on the cloth binding, down to the foil rules.
    vertical(c, 0xFFF7E1, 0xF8DABA)
    glow(c, 15, 85, 112, 71, 0xFFFFFF, 0.43)
    t = (-14, 88, 72)

    def cover(w, h, r, dx=0, dy=0):
        return slab(*t, dx - w / 2, dy - h / 2, dx + w / 2, dy + h / 2, r)

    flat(c, [cover(126, 132, 6, -9, 9)], 0x6A3825, 0.38, 4)
    flat(c, [cover(125, 124, 6, -10, 6)], 0x793623)
    flat(c, [cover(122, 126, 6, -9, 5)], 0xF3DFC0)
    for left in (-69, -66):
        flat(c, [poly(*turned(*t, (left, -58), (left + 1, -43), (left, 56)))], 0xB47B50, 0.86)
    gradient(c, [cover(126, 132, 6)], 0xBC4739, 0x5D1024, y0=10, y1=100)
    flat(c, [slab(*t, -63, -66, -49, 70, 4)], 0x80292E)
    flat(c, [slab(*t, -61, -65, -57, 70, 2)], 0xF69380, 0.79, 0.53)
    flat(c, [slab(*t, -49, -66, -46.8, 62, 1)], 0x772B29, 0.7)
    flat(c, [slab(*t, -46, -66, -44, 62, 1)], 0xFFA783, 0.55)
    flat(c, [slab(*t, -39, -55, 47, 55, 2), _cut(slab(*t, -38, -54, 46, 53.65, 1))], 0xF7CA7E, 0.95, 0.315)
    # Fine threads in a dark cloth cover.
    yy, xx = np.mgrid[: H * S, : W * S] / S
    fabric = (np.cos((xx + yy) * 1.63) + np.sin((xx - yy) * 2.34)) * 0.015 + 0.085
    c.over(rgb(0xFAD09C), array(c.mask(cover(126, 132, 6))) * fabric)
    flecks = np.sin(np.floor(xx) * 12.71 + np.floor(yy) * 7.15) * 32813.52
    c.over(rgb(0x641D0C), array(c.mask(cover(126, 132, 6))) * (flecks % 1) * 0.036)
    # Satin tape at the page head.
    flat(c, [poly(*turned(*t, (12, -66), (25, -66), (25, -46), (18.5, -53), (12, -46)))], 0x993B0B, 0.87, 0.59)
    flat(c, [poly(*turned(*t, (11, -66), (24, -66), (24, -47), (17.5, -54), (11, -47)))], 0xE39B2E)
    flat(c, [slab(*t, 11, -66, 12.5, -48, 0.5)], 0xFFDD83)
    # A small printer's ornament, inset in foil.
    flat(c, [poly(*turned(*t, (-0.5, -1), (5, -6.5), (10.5, -1), (5, 4.5)))], 0xFDE3A8)
    flat(c, [spot(*t, 5, -1, 1.7)], 0x8A3918)
    flat(c, [slab(*t, -14, -1.75, -4, -0.25, 0.65), slab(*t, 14, -1.75, 24, -0.25, 0.65)], 0xF8CB84)
    glow(c, 65, 9, 83, 31, 0xFFD88E, 0.17)
    center = turned(*t, (7, -24))[0]
    word(c, "Read", round(center[0]), round(center[1]), 62, 19, 0xFFF1D0, "N-ExtraBold", cast=0.54, angle=13)


def h_watch(c, _x, _y):
    # Sunset in a frame of film. Distant hills dissolve into warm air.
    yy, xx = np.mgrid[: H * S, : W * S] / S
    top, rose, light = rgb(0x252A52), rgb(0xDB8E73), rgb(0xFFDF8A)
    t = np.clip((yy - 4) / 28, 0, 1)[..., None]
    u = np.clip((yy - 32) / 17, 0, 1)[..., None]
    sky = top + (rose - top) * t + (light - rose) * u
    c.over(sky, np.ones_like(xx))
    haze = np.exp(-((xx - 119) ** 2 + (yy - 37) ** 2) / 967)
    c.over(rgb(0xFFD07B), haze * 0.73)
    # The sun and thin streaks of high cloud.
    cirrus = (np.cos(yy * 2.9 + 0.43 * np.sin(xx * 0.08)) * 0.5 + 0.5) ** 5
    c.over(rgb(0xFFDBA2), cirrus * 0.12 * np.exp(-(((yy - 35) / 6) ** 2)))
    gradient(c, [disc(119, 38, 17)], 0xFFFDE6, 0xFFDFA0, y0=27, y1=54)
    # The drift of thin clouds picks up streaks of warm light.
    clouds = (
        np.sin(xx * 0.016 + yy * 0.31)
        + np.sin(xx * 0.091 + yy * 2.36) * 0.26
        + np.cos(xx * 0.26 - yy * 3.62) * 0.18
    )
    c.over(rgb(0xFFBD79), np.clip(clouds - 0.43, 0, 1) * 0.29 * np.exp(-(((yy - 39) / 13) ** 2)))
    for n, ink in enumerate((0xD79B85, 0xB47C79, 0x764762)):
        wave = xx * (n + 3) * 0.021
        ridge = (
            48
            + n * 2.7
            + np.sin(wave) * 3
            + np.sin(wave * 2.9) * 1.4
            + np.cos(wave * 5.3) * 0.5
            - np.exp(-(((xx - 40 * n - 18) / 22) ** 2)) * 6.8
            + np.sin(wave * 11) * 0.23
            + np.sin(wave * 4.57) * 0.69
        )
        c.over(rgb(ink), (np.tanh((yy - ridge) / (3.16 - n * 0.89)) * 0.5 + 0.5))
    warm = np.exp(-((xx - 119) ** 2 / 2400 + (yy - 52) ** 2 / 23))
    c.over(rgb(0xF9C587), warm * 0.47)
    y = yy - 54
    ripples = np.sin(
        y * 3.19 + 0.43 * np.cos(xx * 0.317) + xx * 0.095 + 0.57 * np.sin(y * 1.37 - xx * 0.19)
    ) + 0.69 * np.sin(y * 8.7 - xx * 0.11)
    water = (0.23 + np.exp(-y.clip(0) / 12) * 0.68 + ripples * 0.05)[..., None]
    c.over(rgb(0x2C2460) + (rgb(0xFFAE75) - rgb(0x2C2460)) * water, np.clip(y, 0, 1))
    ray = np.exp(-(((xx - 121 + y * 0.2 - ripples * 4.9) / (9 + y.clip(0) * 0.56)) ** 2)) * (0.56 + ripples * 0.29)
    c.over(rgb(0xFFE0A0), ray * (y > 0))
    # Glints grow and scatter as the waves draw closer.
    for x, y, size, alpha in (
        (116, 56, 8, 0.66),
        (123, 57, 4, 0.47),
        (110, 58, 6, 0.77),
        (118, 59, 7, 0.65),
        (121, 61, 9, 0.83),
        (112, 62, 5, 0.94),
        (111, 65, 11, 0.85),
        (126, 66, 5, 0.71),
        (117, 67, 9, 0.77),
        (106, 69, 4, 0.63),
        (113, 70, 6, 0.75),
        (105, 72, 10, 0.64),
        (119, 73, 5, 0.51),
        (110, 75, 9, 0.47),
    ):
        flat(
            c,
            [
                poly(
                    (x - 2, y),
                    (x - 2 + 0.76 * size, y - 0.57),
                    (x - 2 + 1.26 * size, y),
                    (x - 2 + 0.4 * size, y + 0.58),
                )
            ],
            0xFFEBB5,
            alpha,
            0.3,
        )
    for close, ink in ((False, 0x533961), (True, 0x272043)):
        bank = (
            61
            + close * 9
            + 0.155 * xx
            + 2.65 * np.sin(xx * 0.115)
            + 0.84 * np.cos(xx * 0.31)
            + 0.26 * np.sin(xx * 0.77)
            - 10 * np.exp(-xx / 33)
        )
        c.over(rgb(ink), np.clip((yy - bank) * 0.55 + 0.5, 0, 1) * np.clip(105 - 23 * close - xx, 0, 1))
    bank = 73 + (148 - xx) * 0.21 + 1.32 * np.sin(xx * 0.119) + 0.56 * np.cos(xx * 0.38)
    c.over(rgb(0x272043), np.clip((yy - bank) * 0.55 + 0.5, 0, 1))
    # Three heads of coastal pines on the near ridge.
    for px, py, rise in ((17, 64, 21), (25, 69, 14), (9, 60, 11), (33, 71, 10), (41, 73, 7)):
        flat(c, [line(px, py + 2, px, py - rise, 1.3)], 0x272043, 0.9, 0.4)
        dist = np.clip(py - yy, 0, rise) / rise
        bough = (1 - dist) * rise * (0.234 + 0.051 * np.sin(yy * 2.1) + 0.06 * np.cos(yy * 5.95 - xx * 0.57))
        c.over(rgb(0x272043), np.clip(bough - abs(xx - px), 0, 1) * (yy <= py))
    # Three stills from a coast at dusk, on coarse ocher paper.
    shore = c.image(S).convert("RGB")
    fiber = np.sin(np.floor(xx * 1.15) * 7.27 + np.floor(yy * 1.15) * 17.33) * 2771.8
    stain = np.sin(np.floor(xx * 0.39) * 9.81 + np.floor(yy * 0.39) * 4.35) * 33811.3
    tone = 0.44 * (fiber % 1) + 0.28 * (stain % 1) + 0.18 * np.cos(yy * 0.031) + 0.16
    c.over(rgb(0x9D5421) + (rgb(0xE5983E) - rgb(0x9D5421)) * tone[..., None], np.ones_like(xx))

    def still(photo, cx, cy, angle, wide, film=False):
        high = round(wide * H / W)
        w, h = wide * S, high * S
        frame = Image.new("RGBA", ((wide + 6) * S, (high + 6) * S), "#fffefa")
        frame.paste(photo.resize((w, h), Image.Resampling.LANCZOS), (3 * S, 3 * S))
        if film:
            draw = ImageDraw.Draw(frame)
            for start in (0, h):
                draw.rectangle((0, start, w + 6 * S, start + 6 * S), fill="#282339")
                for x in range(2, wide, 9):
                    draw.rectangle((x * S, start + 2 * S, (x + 4) * S, start + 4 * S), fill="#f5e9d6")
        frame = frame.rotate(angle, Image.Resampling.BICUBIC, expand=True)
        mat = Image.new("RGBA", shore.size)
        mat.paste(frame, (cx * S - frame.width // 2, cy * S - frame.height // 2))
        alpha = mat.getchannel("A")
        shadow = np.roll(blur(alpha, 1.55), (2 * S, S), axis=(0, 1))
        shadow[: 2 * S] = 0
        shadow[:, :S] = 0
        c.over(rgb(0x1E1722), shadow * 0.76)
        c.over(np.asarray(mat.convert("RGB"), np.float32) / 255, array(alpha))

    # Clouds over the sea to the west, sunlit leaves to the east.
    v = np.clip(yy / 98, 0, 1)
    blue = rgb(0x0953B5) + (rgb(0x75DAFF) - rgb(0x0953B5)) * v[..., None]
    white = 0
    for x, y, r in (
        (23, 43, 12),
        (56, 21, 19),
        (75, 34, 27),
        (79, 14, 10),
        (90, 28, 11),
        (46, 31, 17),
        (28, 35, 9),
    ):
        edge = (
            r
            - np.hypot(xx - x, (yy - y) * 1.3)
            + np.cos(xx * 0.56 + np.sin(yy * 0.19)) * 1.8
            + np.sin(yy * 0.62 - xx * 0.23)
        )
        white = np.maximum(white, np.clip(edge / 5 + 0.6, 0, 1))
    white *= np.clip((55 - yy) / 16, 0, 1)
    clouds = Image.fromarray((255 * (blue + (1 - blue) * white[..., None])).astype("uint8"))
    still(clouds, 15, 65, 14, 81)
    light = np.clip(0.8 - 0.006 * xx + 0.14 * np.cos(xx * 0.12) + 0.14 * np.sin(yy * 0.23), 0, 1)
    sun = rgb(0xEB7121) + (rgb(0xFFDE34) - rgb(0xEB7121)) * light[..., None]
    for x, y, a, r in (
        (40, 28, -1, 19),
        (54, 46, 1.5, 24),
        (70, 36, 0.4, 18),
        (95, 22, -0.56, 19),
        (64, 14, 1, 16),
        (55, 38, -0.62, 17),
        (88, 46, 1.2, 22),
        (71, 56, 0.2, 17),
    ):
        u = (xx - x) * math.cos(a) + (yy - y) * math.sin(a)
        v = (yy - y) * math.cos(a) - (xx - x) * math.sin(a)
        w = np.clip(0.47 - abs(v) / 13 + u / 66 + (v > 0) * 0.37, 0, 1)
        tone = rgb(0x216519) + (rgb(0xD5EA40) - rgb(0x216519)) * w[..., None]
        sun += (tone - sun) * np.clip(r - np.hypot(u, 2.3 * v), 0, 1)[..., None]
    still(Image.fromarray((sun * 255).astype("uint8")), 135, 66, -6, 92)
    still(shore, 73, 62, -5, 82, True)
    word(c, "Watch", 74, 17, 61, 16, 0x412423, "Medium")
    word(c, "Watch", 74, 15, 61, 16, 0xFFFEFA, "Medium")


def h_tools(c, x, y):
    # A blueprint on drafting paper.
    vertical(c, 0x187622, 0x165412)
    yy, xx = np.mgrid[: H * S, : W * S] / S
    u, v = xx - 0.21 * yy, yy + 0.21 * xx
    c.over(rgb(0xFFFFFF), (((u + 28) % 18 < 0.65) | ((v + 22) % 18 < 0.65)) * 0.018)
    glow(c, 102, 97, 152, 69, 0x123607, 0.77)
    for j in range(0, 92, 4):
        flat(c, [box(0, j, 148, j + 1)], 0xFFFE94, 0.055)
    # The open jaw and the ring lie on either side of the grip.
    x, y = 26, 59
    t = (-84, x, y)
    flat(c, [disc(x, y, 32.3), disc(x, y, 31.6, 0)], 0x82BA65, 0.09, 0.21)
    grip = poly(*turned(*t, (-11, 19), (-7.9, 33), (-7, 88), (-10, 102), (10, 102), (7, 88), (7.9, 33), (11, 19)))
    head = [disc(x, y, 26), grip, spot(*t, 0, 114, 20)]
    cut = poly(*turned(-56, x, y, (-13, -39), (13, -39), (13, 0), (0, 8), (-13, 0)))
    socket = poly(
        *turned(*t, *[(13 * math.sin(i * math.pi / 3), 114 + 13 * math.cos(i * math.pi / 3)) for i in range(6)])
    )
    steel = c.mask(*head, _cut(cut), _cut(socket))
    edge = array(steel) - array(steel.filter(ImageFilter.MinFilter(9)))
    c.over(rgb(0x286E2A), array(steel) * 0.57)
    c.over(rgb(0x43863B), edge * 0.71)
    glow(c, 74, 18, 95, 30, 0x146212, 0.76)
    word(c, "Tools", 74, 19, 47, 16, 0x123E20, "Medium")
    word(c, "Tools", 74, 18, 47, 16, 0xF7FFF4, "Medium")


def h_recent(c, _x, _y):
    # A sweep of light across the face reveals only the hour marks.
    yy, xx = np.mgrid[: H * S, : W * S] / S
    r = np.hypot(xx + 6, yy + 15)
    v = np.clip((r - 6) / 163, 0, 1) ** 1.26
    c.over(rgb(0x03ABF8) + (rgb(0x020B72) - rgb(0x03ABF8)) * v[..., None], np.ones_like(v))
    for y in range(0, 92, 3):
        flat(c, [box(0, y, 148, y + 1)], 0xACDFFA, 0.027)
    x, y = 103, 82
    r = 50
    flat(c, [disc(x, y, r), disc(x, y, r - 1.5, 0)], 0x4287C4, 0.22, 0.27)
    for i in range(0, 360, 30):
        long = i % 90 == 0
        flat(
            c, [slab(i, x, y, -1.28, -49, 1.28, -41 if long else -44, 0.45)], 0x3685C0 if long else 0x2569AD, 0.58
        )
    flat(c, [line(x, y, 69, 55, 2.86), line(x, y, 124, 48, 2.4), disc(x, y, 4.45)], 0x4CACE2, 0.27, 0.46)
    flat(c, [disc(x, y, 2)], 0x093671)
    glow(c, 78, 25, 44, 21, 0x03589A, 0.24)
    word(c, "Recent", 74, 20, 61, 16, 0x0A2D64, "Medium")
    word(c, "Recent", 74, 19, 61, 16, 0xFFFFFF, "Medium")


def h_settings(c, x, y):
    # A light watermark runs behind the name and its reflection.
    vertical(c, 0xFFFFFF, 0xF9FFFF)
    # White gear relief in an icicle-blue pane.
    x, y = 121, 1
    gear = [disc(x, y, 25), *[slab(i * 45 + 2, x, y, -6, -31, 6, -21, 2) for i in range(8)], disc(x, y, 10, 0)]
    gradient(c, gear, 0x88D8E9, 0xC7EFF4, y0=0, y1=29)
    flat(c, [disc(x, y, 8.5), disc(x, y, 7, 0)], 0xD7F3FC, 0.96)
    glow(c, 76, 106, 140, 51, 0x57EEE4, 0.91)
    word(c, "Settings", 74, 48, 99, 21, 0x08A9E4, "N-Black", echo=12)


def h_quit(c, x, y):
    # A single white power sign set into aqua enamel.
    yy, xx = np.mgrid[: H * S, : W * S] / S
    u, v = (xx - 74) / 70, (yy - 46) / 58
    haze = np.clip(np.sqrt(u * u + v * v) - 0.34, 0, 1) ** 2
    c.over(rgb(0xFFFFFF) + (rgb(0x5BCFD6) - rgb(0xFFFFFF)) * haze[..., None], np.ones_like(u))
    shape = [slab(45, 74, 13, -27.4, -27.4, 27.4, 27.4, 4)]
    gradient(c, shape, 0x8CDDE1, 0x37BEC5, y0=1, y1=51)
    x, y = 74, 25
    flat(c, [arc(x, y, 13, -58, 238, 4), line(x, y - 15, x, y - 5, 4.25)], 0xFFFFFF)
    word(c, "Quit", 74, 68, 51, 21, 0x0BAAB7, "N-ExtraBold")


def native(name, draw, ink=0x088FCE):
    return (name, PICTURE, None, None, 1, ink, draw)


def deep(name, draw, top, bottom, *args, motif=None, ink=0xFFFFFF):
    motif = motif or (
        lambda c: (glow(c, 40, 0, 130, 80, 0xFFFFFF, 0.34), glow(c, 120, 92, 100, 60, 0xFFFFFF, 0.16))
    )
    return (name, DEEP, rich(top, bottom, motif), None, 1, ink, lambda c, x, y: draw(c, x, y, *args))


SCENES = (
    native("PLAY", h_play),
    native("LISTEN", h_listen),
    native("READ", h_read, 0xFFFFFF),
    native("WATCH", h_watch, 0xFFFFFF),
    native("CREATE", h_create),
    native("TOOLS", h_tools, 0xFFFFFF),
    native("RECENT", h_recent, 0xFFFFFF),
    native("MANAGE", h_settings),
    native("QUIT", h_quit),
    white("SEARCH", magnifier),
    white(
        "SYSTEMS",
        lambda c, x, y: (
            cartridge(c, x - 24, y + 2, 0x8A929E, 0xE8568C),
            cartridge(c, x + 24, y + 2, 0x3A4252, 0x35B25A),
            cartridge(c, x, y - 1, 0xE8503C, 0xFFD23A),
        ),
    ),
    white("PORTS", parcel),
    deep(
        "TOGETHER",
        lambda c, x, y: (person(c, x - 17, y, 0x2F86E0), person(c, x + 17, y, 0xE8503C)),
        0xE7672C,
        0xFA9B2D,
        motif=lambda c: rays(c, 76, 78, 0xFFF1C3, 0.105),
    ),
    deep(
        "STAR",
        lambda c, x, y: (star(c, x, y + 2, 25), star(c, x - 34, y - 6, 8), star(c, x + 35, y + 10, 10)),
        0x6631A5,
        0x220859,
        motif=lambda c: glow(c, 78, 57, 86, 56, 0xEC7FFC, 0.76),
    ),
    white("STACK", cards),
    white("FOLDER", folder),
    white("SAVES", memory),
    white("STORAGE", memory, 0x4A5466),
    white("SOFTWARE", tiles),
    white("UPDATES", arrow_down),
    white("LOOKS", palette_),
    white("BRIGHTNESS", brightness),
    white("VOLUME", volume),
    white("STEPS", step_size),
    white("DISPLAY", screen, 0x202838, "bars"),
    white("TESTER", gamepad, 0xDFE4EA),
    white("BATTERY", battery),
    deep("SLEEP", moon, 0x3A4AA8, 0x0E1440),
    white("HARDWARE", gamepad, 0x596273, 0x2FA8E6),
    white("WIFI", wifi),
    white("BLUETOOTH", bluetooth),
    deep("NETWORK", globe, 0x2A6FD0, 0x0C2C68),
    white(
        "PLAYERS",
        lambda c, x, y: (
            person(c, x - 22, y + 2, 0x35B25A, 0.85),
            person(c, x + 22, y + 2, 0xE8568C, 0.85),
            person(c, x, y, 0x2F86E0),
        ),
    ),
    white(
        "LANGUAGE",
        lambda c, x, y: (
            bubble(c, x - 31, y - 20, x + 8, y + 5, 0xF7F9FB, x - 22),
            bubble(c, x - 6, y - 6, x + 31, y + 18, 0x2FA8E6, x + 14),
        ),
    ),
    white("LOCK", padlock),
    white("INFO", info),
    deep("SYSTEM", chip, 0x5A6A86, 0x1E2638),
    white("RESTART", cycle),
    white("POWER", power),
    white(
        "APP",
        lambda c, x, y: (
            solid(c, [box(x - 23, y - 23, x + 23, y + 23, 12)], 0x2FA8E6, 7, 0.9),
            star(c, x, y, 14, 0xFFFFFF),
        ),
    ),
    # one for each kind of game system
    deep(
        "POCKET",
        pocket,
        0xFFFFFF,
        0xCCEDA2,
        motif=lambda c: lattice(c, 0xFFFFFF, 0x7BAD3D, 22, 0.071),
        ink=0x47862A,
    ),
    deep("HANDHELD", advance, 0x2B6DC5, 0x162C71, motif=lambda c: rays(c, 73, 82, 0xFFFFFF, 0.085)),
    deep(
        "COLOUR",
        colour_pocket,
        0xE5710B,
        0xCC5711,
        motif=lambda c: (rings(c, 108, 64, 0xFFFFFF, 0.092, 19, 8), glow(c, 38, 46, 80, 60, 0x9F3300, 0.47)),
    ),
    deep("EIGHT", eight, 0xD64638, 0xAD1419, motif=lambda c: rays(c, 70, 70, 0xFFD88C, 0.14, 12)),
    deep(
        "SIXTEEN",
        sixteen,
        0xFFFFFF,
        0xC4ACFC,
        motif=lambda c: rings(c, 107, 82, 0xA399D2, 0.19, 21, 4),
        ink=0x624B97,
    ),
    deep(
        "SPEED",
        speed,
        0x138BCE,
        0x2EB8F8,
        motif=lambda c: (lattice(c, 0xDFEFFF, 0x195ABE, 24, 0.085), glow(c, 76, 19, 100, 35, 0x085CB3, 0.55)),
    ),
    deep("POLYGON", polygon, 0x3E5BA1, 0x172039),
    deep("ARCADE", cabinet, 0xE85AA8, 0x6E1260),
    deep("COMPUTER", computer, 0x3AB0A0, 0x0C5456),
    deep("VECTOR", vector, 0x24305C, 0x05081A),
    deep("FANTASY", gamepad, 0x44C8E8, 0x1466A8, 0xFFD23A, 0xE8568C),
)


ZOOM = 1.22  # how much larger than drawn a thing stands on its compartment


MACHINES = ("POCKET", "HANDHELD", "COLOUR", "EIGHT", "SIXTEEN", "SPEED", "POLYGON")


def peeking(c, k, name):
    """A machine close up, looking in from the bottom edge: under the name,
    as wide as the compartment allows, and the rest of it cut away."""
    fine = S
    whole = c.image(fine)
    thing = whole.crop(whole.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    wide, high = thing.width / fine, thing.height / fine
    # Leave the handhelds' buttons and the console pads above the lip.
    z = {
        "POCKET": 1.61,
        "COLOUR": 1.55,
        "HANDHELD": 1.56,
        "EIGHT": 1.36,
        "SIXTEEN": 1.38,
        "SPEED": 1.24,
        "POLYGON": 1.29,
    }[name]
    top = max(30, c.h - 0.925 * high * z)
    thing = thing.resize((round(wide * z * k), round(high * z * k)), Image.LANCZOS)
    if name in ("POCKET", "COLOUR"):
        thing = thing.rotate(10 if name == "POCKET" else -11, Image.BICUBIC, expand=True)
        top = 11
    elif name == "HANDHELD":
        top += 2
    elif name == "EIGHT":
        top -= 3
    elif name == "SPEED":
        thing = thing.rotate(-6, Image.BICUBIC, expand=True)
        top -= 5
    out = Image.new("RGBA", (c.w * k, c.h * k), (0, 0, 0, 0))
    center = {"POCKET": 38, "COLOUR": 115, "EIGHT": 71}.get(name, 74)
    left = round(center * k) - thing.width // 2
    ground = Image.new("L", out.size)
    ground.paste(thing.getchannel("A"), (left + 2 * k, round(top * k) + 3 * k))
    out.putalpha(ground.filter(ImageFilter.GaussianBlur(2.48 * k)).point(lambda a: a // 6))
    out.alpha_composite(thing, (left, round(top * k)))
    return out


def home(entry):
    """A signed picture, and the paper under the letters for other names."""
    c = Canvas()
    entry[-1](c, 74, 59)

    def finish(image):
        # Optical spread within the picture, only a fraction of a dot.
        return image.filter(ImageFilter.GaussianBlur(0.39))

    return finish(c.image().convert("RGB")), finish(c.paper), c.label


def scene(entry, k=1):
    """The thing in front, on nothing, k times a compartment's size."""
    _, _, _, _, title, _, draw = entry
    c = Canvas()
    y = 36 if title == 0 else 59  # under the title, or over it
    draw(c, 74, y)
    if entry[0] in MACHINES:
        return peeking(c, k, entry[0])
    if entry[1] == PICTURE:
        return c.image(k)  # already where it belongs
    return c.image(k, ZOOM if title == 0 else 1.08, (74, y))


def ground(entry, k=1):
    """The picture behind, for a compartment that has one of its own."""
    c = Canvas()
    if entry[2]:
        entry[2](c)
    return c.image(k)


# ---- the pointer ----


def hand():
    """A white glove, the first finger up, at twice its size on a canvas whose
    fingertip is HAND_TIP (in final pixels)."""
    c = Canvas(48, 68)
    x, y = 13, 8.5  # the fingertip
    every = [
        line(x, y + 1.3, x, y + 28, 9.4),  # first finger
        line(x + 8.2, y + 21.5, x + 8.2, y + 32, 8),
        line(x + 14.6, y + 25.1, x + 14.6, y + 34, 7.4),
        line(x + 20.2, y + 29, x + 20.2, y + 36, 6.6),
        box(x - 5.5, y + 26, x + 23.5, y + 43, 7.2),  # palm
        line(x - 5.7, y + 29.4, x - 2.3, y + 37.3, 9.2),  # thumb
        poly((x - 5, y + 36), (x + 23.5, y + 36), (x + 20.1, y + 46), (x - 0.5, y + 46)),
        box(x - 2.2, y + 41, x + 21.3, y + 49.5, 3.6),
    ]
    shadow = c.mask(*every)
    cast = np.roll(blur(shadow, 1.88), (5 * S, 4 * S), (0, 1))
    cast[: 5 * S] = 0  # what rolled round from the far sides
    cast[:, : 5 * S] = 0
    c.over(np.zeros_like(c.colour) + rgb(0x040914), cast * 0.297)
    rim = array(shadow.filter(ImageFilter.MaxFilter(int(2 * 2.0 * S) + 1)))
    rim = (
        np.asarray(Image.fromarray((rim * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6)), np.float32)
        / 255
    )
    c.over(np.zeros_like(c.colour) + rgb(0x07090E), np.clip((rim - 0.5) * 1.4 + 0.5, 0, 1))
    face = np.zeros_like(c.colour)
    t = np.clip((np.arange(c.h * S) / S - (y + 20)) / 22, 0, 1)[:, None, None]
    face += rgb(0xFFFFFF) + (rgb(0xBFDEFA) - rgb(0xFFFFFF)) * t
    inside = array(shadow)
    c.over(face.astype(np.float32), inside)
    # where one finger meets the next, the outline dips in
    for dx, top, width in ((8.2, 21.5, 8), (14.6, 25.1, 7.4), (20.2, 29, 6.6)):
        flat(
            c,
            [
                arc(x + dx, y + top, width / 2, 180, 360, 1.43),
                line(x + dx - width / 2, y + top, x + dx - width / 2, y + 27.7, 1.37),
            ],
            0x07090E,
            1.0,
        )
    flat(
        c,
        [arc(x - 5.8, y + 29.4, 4.65, 239, 327, 1.68), line(x - 2.0, y + 26.6, x - 0.66, y + 29, 1.42)],
        0x080B0F,
    )
    # an upright "1" with its flag
    flat(
        c,
        [line(x + 10.1, y + 33.7, x + 10.1, y + 44, 4.05), line(x + 10.1, y + 33.9, x + 6.1, y + 36.2, 3.25)],
        0x0096E3,
    )
    alpha = np.clip(c.alpha, 0, 1)
    data = np.dstack([np.minimum(np.clip(c.colour, 0, 1), alpha[..., None]), alpha]) * 255 + 0.5
    # premultiplied, at twice the size
    full = Image.frombytes("RGBa", (c.w * S, c.h * S), data.astype(np.uint8).tobytes())
    full = Image.merge("RGBa", [band.filter(ImageFilter.GaussianBlur(0.36 * S)) for band in full.split()])
    narrow = full.resize((round(c.w * 2 * 0.928), round(c.h * 2 * 0.977)), Image.LANCZOS)
    whole = Image.new("RGBa", (c.w * 2, c.h * 2))
    whole.paste(narrow, (round(x * 2 * 0.072), 1))  # the fingertip stays where it was
    return whole


HAND_TIP = (13, 4)


# ---- the foot's buttons ----


def glass(c, x, y):
    """The arc catches light only on the crown, inside the bevel."""
    highlight = c.mask(oval(x - 28, y - 28, 47.5, 41.5))
    return blur(highlight, 0.76) * blur(c.mask(disc(x - 1, y - 1, 33.1)), 2.25)


def button():
    """Round glass, with a narrow blue seal and a soft, rolled outer rim."""
    c = Canvas(96, 96)
    x = y = 48
    flat(c, [disc(x + 4, y + 5, 39)], 0x565963, 0.218, 1.52)
    flat(c, [disc(x, y, 40.5)], 0x74C7DB, 0.45, 0.87)
    gradient(c, [disc(x, y, 39)], 0x64C9E5, 0x389FC8, y0=17, y1=83)
    gradient(c, [disc(x, y, 36.8)], 0xD6D7DA, 0xCDCED1, y0=12, y1=84)
    face = array(c.mask(disc(x, y, 36.8)))
    under = c.mask(disc(x, y, 40), disc(x - 3.1, y - 4.5, 33.9, 0))
    c.over(rgb(0x6C727E), blur(under, 5.2) * 0.41 * face)
    c.over(rgb(0xFFFFFF), glass(c, x, y) * np.linspace(0.451, 0.246, c.h * S)[:, None])
    return c.image()


def button_mark(kind):
    """Only the marks differ. The glass is shared by all four buttons."""
    c = Canvas(40, 40)
    x, y = 20, 21
    if kind == "gear":
        shapes = [disc(x, y, 12)]
        for i in range(8):
            a = i * math.pi / 4
            shapes.append(line(x, y, x + 14.5 * math.cos(a), y + 14.5 * math.sin(a), 6))
        shapes.append(disc(x, y, 5.5, 0))
    elif kind == "clock":
        shapes = [disc(x, y, 16), disc(x, y, 12, 0), line(x, y, x, y - 7.5, 3.5), line(x, y, x + 7, y + 3, 3.5)]
    else:
        shapes = [
            line(x - 11, y - 4, x + 9, y - 4, 5.5),
            poly((x - 17, y - 4), (x - 5, y - 14), (x - 5, y + 6)),
            arc(x + 6, y + 4, 8.5, -90, 90, 5.5),
            line(x - 5, y + 12.5, x + 6, y + 12.5, 5.5),
        ]
    reflection = glass(c, 20, 20)
    alpha = array(c.mask(*shapes)) * (1 - (0.14 if kind == "back" else 0.37) * reflection)
    return Image.fromarray((alpha * 255).astype("uint8")).resize((c.w, c.h), Image.LANCZOS)


def band():
    """A watermark of controllers and cartridges in the opened game."""
    width, high = 360, 92
    paper = Image.new("L", (width * S, high * S))
    # Three rows recede in the white paper above the name.
    shapes = (
        pocket,
        lambda c, x, y: cartridge(c, x, y, 0x5F7583, 0xBCC9DA),
        lambda c, x, y: gamepad(c, x, y, 0x8396A1, 0x4A5A71),
        advance,
        lambda c, x, y: star(c, x, y, 22, 0x9CABB5),
        eight_pad,
        discs,
    )
    for j, (middle, pitch, scale) in enumerate(((8, 42, 0.82), (36, 36, 0.59), (59, 32, 0.39))):
        for i in range(12):
            shape = Canvas(84, 84)
            shapes[(5 * i + 4 * j) % len(shapes)](shape, 42, 42)
            obj = shape.image(S)
            obj = obj.crop(obj.getchannel("A").getbbox())
            shade = np.asarray(obj.convert("L"), np.float32)
            alpha = np.asarray(obj.getchannel("A"), np.float32)
            mark = Image.fromarray(((1 - shade / 320) * alpha).astype("uint8"))
            size = scale * (1 + ((i * 3 + j) % 5 - 2) * 0.08)
            mark = mark.resize((round(mark.width * size), round(mark.height * size)), Image.LANCZOS)
            mark = mark.filter(ImageFilter.GaussianBlur(S * (0.21 + j * 0.29)))
            mark = mark.rotate((i * 37 + j * 29) % 39 - 19, Image.BICUBIC, expand=True)
            x, y = i * pitch + (3 if j % 2 else 21), middle + (5 * i % 9 - 4)
            paper.paste(255, (round(x * S - mark.width / 2), round(y * S - mark.height / 2)), mark)
    fall = np.clip(1.19 - np.arange(high * S)[:, None] / (high * S) * 1.36, 0, 1)
    shade = np.asarray(paper.filter(ImageFilter.GaussianBlur(S * 0.28)), np.float32)
    return Image.fromarray(((shade * 0.28 + 11) * fall).astype("uint8")).resize((width, high), Image.LANCZOS)


def card_button():
    c = Canvas(40, 48)
    outline = [(4, 2), (28, 2), (36, 10), (36, 44), (4, 44)]
    flat(c, [poly(*[(px + 1.2, py + 1.2) for px, py in outline])], 0x6A6C74, 0.29, 1.46)
    gradient(c, [poly(*outline)], 0x60C4EE, 0x249ACD)
    gradient(c, [poly((7, 5), (27, 5), (33, 11), (33, 41), (7, 41))], 0xE6EBEF, 0xFFFFFF, y1=22)
    flat(c, [box(7, 11, 33, 34, 1.7)], 0xFCFEFF)
    flat(c, [poly((7, 5), (27, 5), (33, 11), (7, 11))], 0x9BD8EE, 0.68)
    # Play is the shortcut on the little card.
    gradient(c, [box(7, 35, 33, 41)], 0x95DEF6, 0x50BDE4, y0=35, y1=42)
    flat(c, [poly((15, 15), (15, 30), (28, 22.5))], 0x55BBDF)
    return c.image(S).filter(ImageFilter.GaussianBlur(1.55)).resize((c.w, c.h), Image.Resampling.BILINEAR)


def arrow(side):
    """A scroll arrow, 34 by 56: a glossy pale cyan wedge, its back hollowed,
    in a thin dark blue line."""
    c = Canvas(34, 56)

    def wedge(k, dx=0.0):
        back = [
            (6 * (1 - t) ** 2 + 2 * t * (1 - t) * 13 + 6 * t**2, 5.5 + 45 * t) for t in (i / 16 for i in range(17))
        ]
        pts = [(29, 28)] + back[::-1]
        cx, cy = 17, 28
        out = [(cx + (px - cx) * k + dx, cy + (py - cy) * k) for px, py in pts]
        return out if side > 0 else [(34 - px, py) for px, py in out]

    flat(c, [poly(*wedge(1.04, 1.0))], 0x20304A, 0.20, 1.1)
    flat(c, [poly(*wedge(1.0))], 0x116EBC)
    gradient(c, [poly(*wedge(0.83))], 0xCEF7FF, 0x4CBDFA, y0=10, y1=46)
    gradient(c, [poly(*wedge(0.6))], 0xFFFFFF, 0x9FE2FA, alpha=0.6, y0=14, y1=34)
    return c.image(S).filter(ImageFilter.GaussianBlur(1.55)).resize((c.w, c.h), Image.Resampling.BILINEAR)


def qoi(image):
    """The "Quite OK Image" chunk stream (qoiformat.org), without its header."""
    data = image.tobytes()
    out = bytearray()
    index = [(0, 0, 0, 0)] * 64
    last = (0, 0, 0, 255)
    run = 0
    for i in range(0, len(data), 4):
        p = (data[i], data[i + 1], data[i + 2], data[i + 3])
        if p == last:
            run += 1
            if run == 62:
                out.append(0xC0 | 61)
                run = 0
            continue
        if run:
            out.append(0xC0 | (run - 1))
            run = 0
        r, g, b, a = p
        at = (r * 3 + g * 5 + b * 7 + a * 11) % 64
        if index[at] == p:
            out.append(at)
        else:
            index[at] = p
            if a != last[3]:
                out += bytes((0xFF, r, g, b, a))
            else:
                dr, dg, db = (
                    (r - last[0] + 128) % 256 - 128,
                    (g - last[1] + 128) % 256 - 128,
                    (b - last[2] + 128) % 256 - 128,
                )
                if -2 <= dr <= 1 and -2 <= dg <= 1 and -2 <= db <= 1:
                    out.append(0x40 | (dr + 2) << 4 | (dg + 2) << 2 | (db + 2))
                elif -32 <= dg <= 31 and -8 <= dr - dg <= 7 and -8 <= db - dg <= 7:
                    out += bytes((0x80 | (dg + 32), (dr - dg + 8) << 4 | (db - dg + 8)))
                else:
                    out += bytes((0xFE, r, g, b))
        last = p
    if run:
        out.append(0xC0 | (run - 1))
    return bytes(out)


if __name__ == "__main__":
    # A contact sheet to look at: python3 art.py OUT.png
    import sys

    here = pathlib.Path(__file__).resolve().parent
    face = ImageFont.truetype(str(here / "Nunito.ttf"), 45)
    face.set_variation_by_name(b"ExtraBold")
    sheet = Image.new("RGB", (6 * 158 * 3, ((len(SCENES) + 5) // 6) * 102 * 3), (225, 227, 232))
    for i, entry in enumerate(SCENES):
        name, kind, top, bottom, title, tone, _ = entry
        if kind == PICTURE:
            tile = home(entry)[0].resize((W * 3, H * 3), Image.LANCZOS)
        else:
            tile = ground(entry).convert("RGB")
            layer = scene(entry)
            tile.paste(layer, (0, 0), layer)
            tile = tile.resize((W * 3, H * 3), Image.LANCZOS)
            ImageDraw.Draw(tile).text(
                (W * 3 / 2, (76 if title == 0 else 14) * 3),
                name.title(),
                font=face,
                anchor="mm",
                fill=(tone >> 16, tone >> 8 & 255, tone & 255),
            )
        sheet.paste(tile, ((i % 6) * 158 * 3, (i // 6) * 102 * 3))
    sheet.save(sys.argv[1])
