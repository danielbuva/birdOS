"""The pictures on Pigeonholes' compartments, the foot's buttons and the pointer,
rendered at build time (generate-assets.py).

Everything here is our own drawing (GPL-2.0-or-later). Shapes are drawn at four
times their size, given a rounded edge, lit from the upper left like moulded
plastic, and scaled down. Coordinates are those of a 148 by 92 compartment."""
import math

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
        return Image.fromarray(data.astype(np.uint8), "RGBA").resize((round(self.w * k * zoom), round(self.h * k * zoom)), Image.BOX) if zoom == 1.0 else \
            zoomed(Image.fromarray(data.astype(np.uint8), "RGBA"), (self.w * k, self.h * k), zoom, about, S / k)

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
        c.over(np.zeros_like(c.colour) + rgb(0x10203a), cast * shadow)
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
    face = face * (1.10 - 0.22 * fall[..., None])            # brighter above
    gloss = np.clip(1 - fall / 0.48, 0, 1) * 0.30 * shine    # sky in the plastic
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

def gamepad(c, x, y, shell=0xf4f6f9, accent=0x2fa8e6):
    solid(c, [box(x - 30, y - 17, x + 30, y + 17, 15)], shell, 6)
    solid(c, [box(x - 23, y - 4, x - 9, y + 1, 1.5), box(x - 18.5, y - 9, x - 13.5, y + 6, 1.5)], 0x4a525e, 1.5, 0.3, 0.15, 1)
    solid(c, [disc(x + 14, y - 6, 4.6)], accent, 3, 0.9, 0.2, 1)
    solid(c, [disc(x + 21, y + 2, 4.6)], 0xffa024, 3, 0.9, 0.2, 1)
    solid(c, [box(x - 6, y + 6, x - 1, y + 9, 1.5), box(x + 2, y + 6, x + 7, y + 9, 1.5)], 0x8a929e, 1, 0.3, 0)


def note(c, x, y, colour, k=1.0):
    solid(c, [line(x + 4.6 * k, y + 6 * k, x + 4.6 * k, y - 14 * k, 3 * k),
              line(x + 4.6 * k, y - 14 * k, x + 12 * k, y - 9 * k, 3.6 * k),
              oval(x, y + 7 * k, 6.2 * k, 4.8 * k)], colour, 2.4 * k, 0.9, 0.2, 1.4)


def record(c, x, y):
    solid(c, [disc(x, y, 23)], 0x2a2f38, 4, 0.7)
    for r in (19.5, 16.5, 13.5):
        flat(c, [arc(x, y, r, 0, 360, 0.5)], 0x6b7482, 0.7)
    flat(c, [poly((x, y), (x - 18, y - 13), (x - 8, y - 21))], 0xffffff, 0.16, 1.5)
    flat(c, [poly((x, y), (x + 18, y + 13), (x + 8, y + 21))], 0xffffff, 0.12, 1.5)
    solid(c, [disc(x, y, 8.5)], 0xff8a1e, 3, 0.8, 0.15, 1)
    solid(c, [disc(x, y, 2.2)], 0xf6f7f9, 1.5, 0.5, 0)


def book(c, x, y, cover=0xc8502a):
    solid(c, [poly((x - 30, y - 14), (x, y - 8), (x + 30, y - 14), (x + 30, y + 17), (x, y + 23), (x - 30, y + 17))], cover, 2.5, 0.4)
    for side in (-1, 1):
        solid(c, [poly((x, y - 10), (x + side * 8, y - 15), (x + side * 26, y - 17), (x + side * 27, y + 13),
                       (x + side * 9, y + 14), (x, y + 19))], 0xfdfbf4, 2.5, 0.25, 0.12, 1)
        for i in range(5):
            flat(c, [line(x + side * 5, y - 7 + i * 4.6, x + side * 22, y - 10.5 + i * 4.6, 1.1)], 0x9aa2ae, 0.8)
    solid(c, [poly((x + 9, y - 15), (x + 15, y - 16), (x + 15, y + 2), (x + 12, y - 2), (x + 9, y + 3))], 0x2f9be0, 1.5, 0.5, 0.15, 1)


def screen(c, x, y, face=0x2f7fd8, glyph="play"):
    solid(c, [box(x - 29, y - 21, x + 29, y + 15, 6)], 0xe8ebf0, 3, 0.7)
    solid(c, [box(x - 25, y - 17, x + 25, y + 11, 3)], face, 2, 0.9, 0)
    solid(c, [line(x - 11, y + 21, x + 11, y + 21, 4), box(x - 4, y + 14, x + 4, y + 21, 1)], 0xb9c0ca, 2, 0.6, 0.15)
    if glyph == "play":
        solid(c, [poly((x - 6, y - 12), (x + 11, y - 3), (x - 6, y + 6))], 0xffffff, 2, 0.4, 0.25, 1)
    elif glyph == "bars":
        for i, colour in enumerate((0xf2f2f2, 0xf0e03c, 0x3cd8e0, 0x4cc84c, 0xd85cc8, 0xe84a40)):
            flat(c, [box(x - 23 + i * 7.7, y - 15, x - 23 + (i + 1) * 7.7, y + 9)], colour)
        flat(c, [poly((x - 25, y - 17), (x + 8, y - 17), (x - 25, y + 6))], 0xffffff, 0.22, 0.5)


def gear(c, x, y, r, colour, teeth=8, turn=0.0):
    shapes = [disc(x, y, r * 0.78)]
    for i in range(teeth):
        a = turn + i * 2 * math.pi / teeth
        shapes.append(line(x, y, x + r * 0.9 * math.cos(a), y + r * 0.9 * math.sin(a), r * 0.34))
    solid(c, shapes, colour, 2.8, 0.8, holes=[disc(x, y, r * 0.3)])


def clockface(c, x, y, r):
    solid(c, [disc(x, y, r)], 0x2fa8e6, 4, 0.9)
    solid(c, [disc(x, y, r - 4)], 0xfbfcfe, 2, 0.2, 0)
    for i in range(12):
        a = i * math.pi / 6
        flat(c, [disc(x + (r - 7.5) * math.cos(a), y + (r - 7.5) * math.sin(a), 0.9 if i % 3 else 1.6)], 0x7a8494)
    solid(c, [line(x, y, x + (r - 9) * 0.82, y - (r - 9) * 0.5, 2.6)], 0x2c3644, 1, 0.3, 0.2, 1)
    solid(c, [line(x, y, x - 3, y - (r - 12), 3.2)], 0x2c3644, 1, 0.3, 0.2, 1)
    solid(c, [disc(x, y, 2.6)], 0xff8a1e, 1.5, 0.8, 0)


def magnifier(c, x, y):
    solid(c, [line(x + 9, y + 9, x + 21, y + 21, 8)], 0xff9420, 4, 0.8)
    solid(c, [disc(x - 4, y - 4, 19)], 0xc9d0da, 4, 0.9, holes=[disc(x - 4, y - 4, 13.5)])
    gradient(c, [disc(x - 4, y - 4, 14)], 0xd8f2ff, 0x6cc4f0, 0.92, y - 18, y + 10)
    flat(c, [arc(x - 4, y - 4, 9.5, 185, 255, 2.6)], 0xffffff, 0.95)


def vector(c, x, y):
    solid(c, [box(x - 29, y - 22, x + 29, y + 17, 7)], 0x3a4252, 3.5, 0.8)
    solid(c, [box(x - 24, y - 17, x + 24, y + 12, 3)], 0x081028, 2, 0.7, 0)
    pts = [(x, y - 14), (x + 14, y + 7), (x, y + 2), (x - 14, y + 7)]
    for i in range(4):
        flat(c, [line(*pts[i], *pts[(i + 1) % 4], 1.6)], 0x8af0ff)
    for px, py in ((x - 17, y - 9), (x + 16, y - 10), (x + 19, y + 3), (x - 19, y - 1)):
        flat(c, [disc(px, py, 1)], 0xffffff)
    solid(c, [line(x - 12, y + 23, x + 12, y + 23, 4), box(x - 4, y + 16, x + 4, y + 23, 1)], 0xb9c0ca, 2, 0.6, 0.15)


def cartridge(c, x, y, shell, label):
    solid(c, [box(x - 15, y - 19, x + 15, y + 19, 4)], shell, 4)
    solid(c, [box(x - 10.5, y - 13, x + 10.5, y + 4, 2)], label, 1.6, 0.7, 0.15, 0.8)
    flat(c, [poly((x - 10.5, y - 13), (x + 3, y - 13), (x - 10.5, y + 1))], 0xffffff, 0.3, 0.4)
    for i in range(3):
        flat(c, [line(x - 7, y + 9 + i * 3, x + 7, y + 9 + i * 3, 1)], 0x000000, 0.28)


def folder(c, x, y, colour=0xf5b231, paper=True):
    solid(c, [box(x - 27, y - 18, x - 2, y - 4, 3), box(x - 27, y - 12, x + 27, y + 19, 4)], 0xd8941c, 2, 0.4)
    if paper:
        solid(c, [poly((x - 19, y - 17), (x + 19, y - 13), (x + 16, y + 8), (x - 22, y + 4))], 0xffffff, 1.5, 0.2, 0.2, 1)
        for i in range(3):
            flat(c, [line(x - 13, y - 10 + i * 4.5, x + 11, y - 7.5 + i * 4.5, 1.2)], 0x9aa2ae)
    solid(c, [poly((x - 29, y - 3), (x + 29, y - 3), (x + 25, y + 20), (x - 25, y + 20))], colour, 3.5, 0.7)


def star(c, x, y, r, colour=0xffc81e):
    points = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        k = r if i % 2 == 0 else r * 0.48
        points.append((x + k * math.cos(a), y + k * math.sin(a)))
    solid(c, [poly(*points)], colour, r * 0.28, 0.9)


def cards(c, x, y):
    solid(c, [poly((x - 27, y - 9), (x - 4, y - 17), (x + 7, y + 14), (x - 16, y + 21))], 0xe85a48, 2.5)
    solid(c, [poly((x + 27, y - 9), (x + 4, y - 17), (x - 7, y + 14), (x + 16, y + 21))], 0x35a5e0, 2.5)
    solid(c, [box(x - 14, y - 21, x + 14, y + 17, 4)], 0xffffff, 3)
    star(c, x, y - 2, 10)


def memory(c, x, y, colour=0x3a94e0):
    solid(c, [poly((x - 17, y - 21), (x + 9, y - 21), (x + 18, y - 12), (x + 18, y + 22), (x - 17, y + 22))], colour, 3.5)
    for i in range(4):
        solid(c, [box(x - 12 + i * 6.6, y - 17, x - 8.5 + i * 6.6, y - 8, 1)], 0xf5c84a, 1, 0.7, 0)
    solid(c, [box(x - 11, y - 1, x + 12, y + 15, 3)], 0xfbfcfe, 1.5, 0.2, 0.12, 0.8)


def tiles(c, x, y):
    for i, colour in enumerate((0xff9420, 0x2fa8e6, 0x52c463, 0xe8568c, 0xf2f4f7, 0x8a6ad8)):
        px, py = x - 26 + (i % 3) * 18, y - 18 + (i // 3) * 19
        solid(c, [box(px, py, px + 15, py + 15, 4.5)], colour, 3.5, 0.9, 0.28, 1.6)


def arrow_down(c, x, y):
    solid(c, [box(x - 7, y - 22, x + 7, y, 2), poly((x - 18, y - 3), (x + 18, y - 3), (x, y + 14))], 0x35b25a, 4.5, 0.9)
    solid(c, [line(x - 24, y + 12, x - 24, y + 21, 5), line(x - 24, y + 21, x + 24, y + 21, 5),
              line(x + 24, y + 21, x + 24, y + 12, 5)], 0xaab2be, 2.5, 0.8, 0.2)


def palette_(c, x, y):
    solid(c, [oval(x, y, 29, 22)], 0xe9c48c, 5, 0.6, holes=[disc(x + 14, y + 8, 6)])
    for i, colour in enumerate((0xe8433a, 0xff9a22, 0xf6d02c, 0x3fae52, 0x2f86e0)):
        a = math.radians(150 + i * 38)
        solid(c, [disc(x + 18 * math.cos(a), y + 13 * math.sin(a), 5.2)], colour, 3.5, 1.0, 0.18, 1)


def battery(c, x, y):
    solid(c, [box(x - 27, y - 14, x + 22, y + 14, 7)], 0xdfe4ea, 4, 0.8)
    solid(c, [box(x + 22, y - 6, x + 28, y + 6, 2)], 0xb9c0ca, 2)
    for i in range(3):
        solid(c, [box(x - 22 + i * 14, y - 9, x - 10 + i * 14, y + 9, 3)], 0x45c25c, 3.5, 1.0, 0.1, 0.6)


def moon(c, x, y, snore=0xffffff):
    solid(c, [disc(x - 2, y, 21)], 0xffd95e, 6, 0.6, holes=[disc(x + 9, y - 8, 17)])
    for i, (dx, dy, k) in enumerate(((10, -4, 5), (20, -13, 7))):
        solid(c, [line(x + dx - k, y + dy - k * 0.8, x + dx + k * 0.6, y + dy - k * 0.8, 2),
                  line(x + dx + k * 0.6, y + dy - k * 0.8, x + dx - k, y + dy + k * 0.6, 2),
                  line(x + dx - k, y + dy + k * 0.6, x + dx + k * 0.6, y + dy + k * 0.6, 2)], snore, 1, 0.4, 0.2, 1)


def chip(c, x, y):
    for i in range(4):
        for a, b in (((x - 13 + i * 8.6, y - 24), (x - 13 + i * 8.6, y + 24)), ((x - 24, y - 13 + i * 8.6), (x + 24, y - 13 + i * 8.6))):
            solid(c, [line(*a, *b, 3)], 0xd9b25a, 1.5, 0.8, 0.12, 1)
    solid(c, [box(x - 18, y - 18, x + 18, y + 18, 5)], 0x2f3846, 4, 0.6)
    solid(c, [box(x - 9, y - 9, x + 9, y + 9, 2.5)], 0x2fa8e6, 2, 1.0, 0, 0)


def wifi(c, x, y):
    for i, r in enumerate((30, 20.5, 11)):
        solid(c, [arc(x, y + 18, r, 225, 315, 6)], 0x2fa8e6, 3, 0.9, 0.22, 1.4)
    solid(c, [disc(x, y + 17, 5)], 0xff9420, 3, 0.9, 0.2, 1)


def bluetooth(c, x, y):
    solid(c, [box(x - 17, y - 23, x + 17, y + 23, 17)], 0x2a6fd6, 7, 0.9)
    pts = [(x - 9, y - 9), (x + 8, y + 8), (x, y + 16), (x, y - 16), (x + 8, y - 8), (x - 9, y + 9)]
    solid(c, [line(*pts[i], *pts[i + 1], 3.2) for i in range(len(pts) - 1)], 0xffffff, 1.4, 0.3, 0.2, 0.8)


def globe(c, x, y):
    solid(c, [disc(x, y, 23)], 0x2f9be0, 9, 0.9)
    for shapes in ([poly((x - 16, y - 10), (x - 6, y - 17), (x + 2, y - 12), (x - 3, y - 4), (x - 11, y - 1), (x - 19, y - 2))],
                   [poly((x + 3, y + 1), (x + 15, y - 3), (x + 19, y + 7), (x + 10, y + 16), (x + 6, y + 9))],
                   [poly((x - 8, y + 9), (x - 1, y + 12), (x - 5, y + 19), (x - 11, y + 15))]):
        solid(c, shapes, 0x57c46a, 1.5, 0.3, 0, 0)
    flat(c, [oval(x - 6, y - 11, 12, 6)], 0xffffff, 0.35, 2)


def person(c, x, y, colour, k=1.0):
    solid(c, [box(x - 9 * k, y + 1 * k, x + 9 * k, y + 20 * k, 8 * k)], colour, 4.5 * k)
    solid(c, [disc(x, y - 8 * k, 8.5 * k)], 0xf6cfa8, 5 * k, 0.6)
    solid(c, [oval(x, y - 13 * k, 8.8 * k, 4.6 * k)], 0x6a4630, 2.5 * k, 0.6, 0.1, 0.6)
    for side in (-1, 1):
        flat(c, [disc(x + side * 3 * k, y - 7 * k, 1.2 * k)], 0x2c2f36)


def bubble(c, x0, y0, x1, y1, colour, tail):
    solid(c, [box(x0, y0, x1, y1, 11), poly((tail, y1 - 4), (tail + 10, y1 - 4), (tail, y1 + 8))], colour, 4, 0.8)
    for i in range(3):
        flat(c, [disc((x0 + x1) / 2 + (i - 1) * 9, (y0 + y1) / 2, 2.6)], 0xffffff if colour != 0xf7f9fb else 0x4a5a78)


def padlock(c, x, y):
    solid(c, [arc(x, y - 7, 11, 180, 360, 6), line(x - 11, y - 7, x - 11, y + 2, 6), line(x + 11, y - 7, x + 11, y + 2, 6)], 0xbfc6d0, 3, 0.9)
    solid(c, [box(x - 19, y - 2, x + 19, y + 24, 6)], 0xf5b231, 5, 0.8)
    solid(c, [disc(x, y + 8, 4), poly((x - 2.4, y + 8), (x + 2.4, y + 8), (x + 3.6, y + 18), (x - 3.6, y + 18))], 0x6a4a10, 1.2, 0.2, 0)


def info(c, x, y):
    solid(c, [disc(x, y, 23)], 0x2fa8e6, 8, 1.0)
    solid(c, [disc(x, y - 11, 4.4), box(x - 4, y - 3, x + 4, y + 16, 3)], 0xffffff, 2, 0.3, 0.2, 1)


def cycle(c, x, y):
    solid(c, [arc(x, y, 18, -20, 270, 7.5), poly((x - 2, y - 29), (x + 14, y - 18), (x - 2, y - 7))], 0x35b25a, 3.6, 0.9)


def power(c, x, y):
    solid(c, [disc(x, y, 23)], 0xe8503c, 8, 1.0)
    solid(c, [arc(x, y + 1, 11, -55, 235, 4.4), line(x, y - 13, x, y - 1, 4.4)], 0xffffff, 2, 0.3, 0.25, 1)


def parcel(c, x, y):
    solid(c, [poly((x, y - 21), (x + 27, y - 9), (x, y + 2), (x - 27, y - 9))], 0xe7bd82, 1.6, 0.4)
    solid(c, [poly((x - 27, y - 9), (x, y + 2), (x, y + 25), (x - 27, y + 12))], 0xc89456, 1.6, 0.3, 0)
    solid(c, [poly((x + 27, y - 9), (x, y + 2), (x, y + 25), (x + 27, y + 12))], 0xa87840, 1.6, 0.3, 0)
    solid(c, [poly((x - 14, y - 15), (x - 7, y - 18), (x + 20, y - 6), (x + 13, y - 3))], 0xf7eedb, 0.8, 0.2, 0)


# handhelds and consoles of our own design

def handheld(c, x, y, shell, glass, wide=False, buttons=(0xe8568c, 0x8a3fb0)):
    if wide:
        solid(c, [box(x - 33, y - 17, x + 33, y + 18, 11)], shell, 5)
        solid(c, [box(x - 17, y - 12, x + 17, y + 12, 2.5)], 0x39424f, 1.5, 0.3, 0)
        solid(c, [box(x - 13.5, y - 9, x + 13.5, y + 9, 1)], glass, 1, 1.0, 0, 0)
        solid(c, [box(x - 28.5, y - 2, x - 20, y + 2, 1), box(x - 26.2, y - 4.5, x - 22.2, y + 4.5, 1)], 0x2c3440, 1, 0.2, 0)
        solid(c, [disc(x + 22, y + 2, 3)], buttons[0], 2, 0.9, 0)
        solid(c, [disc(x + 28, y - 3, 3)], buttons[1], 2, 0.9, 0)
    else:
        solid(c, [box(x - 19, y - 26, x + 19, y + 27, 6)], shell, 4.5)
        solid(c, [box(x - 15, y - 21, x + 15, y + 3, 3)], 0x4a5260, 1.5, 0.3, 0)
        solid(c, [box(x - 11, y - 18, x + 11, y, 1)], glass, 1, 1.0, 0, 0)
        solid(c, [box(x - 14, y + 11, x - 4, y + 14.5, 1), box(x - 10.7, y + 7.7, x - 7.3, y + 17.7, 1)], 0x2c3440, 1, 0.2, 0)
        solid(c, [disc(x + 6, y + 14.5, 3.1)], buttons[0], 2, 0.9, 0.2, 0.8)
        solid(c, [disc(x + 13, y + 9.5, 3.1)], buttons[1], 2, 0.9, 0.2, 0.8)
    flat(c, [poly((x - 11, y - 18), (x + 2, y - 18), (x - 11, y - 3))], 0xffffff, 0.28, 0.4)



def discs(c, x, y):
    solid(c, [disc(x - 5, y - 1, 23)], 0xd8dde6, 3, 1.0, holes=[disc(x - 5, y - 1, 5)])
    for a, colour in ((0, 0x8ad8ff), (1, 0xffb8e0), (2, 0xfff0a0)):
        flat(c, [poly((x - 5, y - 1), (x - 5 + 21 * math.cos(3.6 + a * 0.3), y - 1 + 21 * math.sin(3.6 + a * 0.3)),
                      (x - 5 + 21 * math.cos(3.9 + a * 0.3), y - 1 + 21 * math.sin(3.9 + a * 0.3)))], colour, 0.55, 0.6)
    flat(c, [arc(x - 5, y - 1, 7, 0, 360, 1)], 0x9aa2b0)
    solid(c, [box(x + 7, y + 6, x + 31, y + 21, 7)], 0x596273, 3.5)
    solid(c, [disc(x + 24, y + 13.5, 2.6)], 0x2fa8e6, 1.5, 0.9, 0)
    solid(c, [box(x + 11, y + 12, x + 18, y + 15, 1)], 0xe8ebf0, 1, 0.2, 0)


def pad(c, x, y, shell, button):
    """A small flat controller."""
    solid(c, [box(x - 17, y - 8, x + 17, y + 8, 3.5)], shell, 3)
    solid(c, [box(x - 13, y - 1.5, x - 5, y + 1.5), box(x - 10.5, y - 4, x - 7.5, y + 4)], 0x2c3440, 1, 0.2, 0)
    solid(c, [disc(x + 6, y + 1.5, 2.8)], button, 2, 0.8, 0)
    solid(c, [disc(x + 12.5, y - 1.5, 2.8)], button, 2, 0.8, 0)


def deck(c, x, y):
    """A black machine with a round lid."""
    solid(c, [box(x - 29, y - 9, x + 29, y + 16, 9)], 0x2c323e, 6)
    solid(c, [oval(x - 2, y - 5, 21, 10.5)], 0x5a6274, 4, 0.8)
    solid(c, [oval(x - 2, y - 5, 14, 6.5)], 0x252a34, 2, 0.6, 0)
    flat(c, [box(x - 11, y - 7, x + 7, y - 4, 1)], 0x05070a)
    flat(c, [box(x - 23, y + 9, x + 2, y + 11.5, 1)], 0xe8433a)
    solid(c, [disc(x + 20, y + 8, 3.2)], 0xc4c8d0, 2, 0.8, 0)



def cross(c, x, y, r, arm, colour=0x23252b):
    flat(c, [box(x - r, y - arm, x + r, y + arm, 0.8), box(x - arm, y - r, x + arm, y + r, 0.8)], colour)


def pocket(c, x, y):
    """The first grey handheld: square top, one wide round corner below."""
    y -= 3  # its foot clear of the rim
    l, t, r, b = x - 17.5, y - 29, x + 17.5, y + 29
    body = [box(l, t, r, b - 11, 3), box(l, b - 16, r - 11, b, 3), disc(r - 11, b - 11, 11)]
    solid(c, body, 0xc9cac6, 2.6)
    flat(c, [line(l + 2, t + 3.2, r - 2, t + 3.2, 0.7)], 0x8d8f8b)
    flat(c, [box(l + 4, t + 6, r - 4, t + 30, 2.2), disc(r - 9, t + 25, 5)], 0x555a62)
    flat(c, [line(l + 6, t + 8.4, r - 6, t + 8.4, 0.8)], 0x8e3556)
    flat(c, [line(l + 6, t + 10, r - 6, t + 10, 0.8)], 0x32407a)
    gradient(c, [box(l + 9, t + 12, r - 9, t + 27, 0.6)], 0x9aab35, 0x7f9128, y0=t + 12, y1=t + 27)
    flat(c, [disc(l + 6.6, t + 17, 0.9)], 0xd8343a)
    cross(c, l + 9.5, y + 10, 5.6, 1.9)
    flat(c, [line(r - 14, y + 13.6, r - 6, y + 9.8, 7)], 0xb4b5b1)
    flat(c, [disc(r - 13.4, y + 13.4, 2.7), disc(r - 6.6, y + 10.2, 2.7)], 0x8c1f4a)
    flat(c, [line(x - 6.5, y + 21, x - 3, y + 19, 2), line(x + 0.5, y + 21, x + 4, y + 19, 2)], 0x767873)
    for i in range(4):
        flat(c, [line(r - 14 + i * 3, b - 3.5, r - 10 + i * 3, b - 10.5, 1)], 0x8d8f8b)


def colour_pocket(c, x, y):
    """The colour handheld: narrower at the shoulders, its foot one long curve."""
    y -= 3  # its foot clear of the rim
    l, t, r, b = x - 17, y - 29, x + 17, y + 29
    solid(c, [box(l, t, r, b - 7, 4.5), oval(x, b - 8, 17, 8.5)], 0x17a398, 3.2)
    flat(c, [box(l + 3.5, t + 3.5, r - 3.5, t + 29, 3.2), oval(x, t + 27, 13.5, 4)], 0x24262d)
    gradient(c, [box(l + 8, t + 8, r - 8, t + 26, 0.8)], 0xd9e4d0, 0xaebda8, y0=t + 8, y1=t + 26)
    flat(c, [disc(l + 5.6, t + 14, 0.9)], 0xe8433a)
    for i, tint in enumerate((0xe8433a, 0x9a58c8, 0x6cc04a, 0xf0c020, 0x38a8e8)):
        flat(c, [box(x - 6 + i * 2.6, t + 27.6, x - 4 + i * 2.6, t + 30, 0.4)], tint)
    cross(c, l + 8.5, y + 11, 5.4, 1.8)
    flat(c, [disc(r - 11.6, y + 13.4, 2.8), disc(r - 5.6, y + 9.6, 2.8)], 0x2c2e36)
    flat(c, [line(x - 6, y + 21.5, x - 2.5, y + 21.5, 1.9), line(x + 0.5, y + 21.5, x + 4, y + 21.5, 1.9)], 0x2c2e36)
    for i in range(3):
        for j in range(3):
            flat(c, [disc(x + 6 + i * 2.5, y + 22.5 + j * 2.2 - i * 0.4, 0.6)], 0x0b5c55)


def smooth(*points):
    """A closed curve through the points."""
    out = []
    for i in range(len(points)):
        p0, p1, p2, p3 = (points[(i + k - 1) % len(points)] for k in range(4))
        for n in range(8):
            t = n / 8
            out.append(tuple(0.5 * (2 * p1[j] + (p2[j] - p0[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t * t
                                    + (3 * p1[j] - p0[j] - 3 * p2[j] + p3[j]) * t ** 3) for j in (0, 1)))
    return poly(*out)


def advance(c, x, y):
    """The wide handheld, in its own outline: a flat top, round shoulders, full
    sides and one long curve below."""
    half = ((12, -22), (26, -21.5), (36, -19), (40, -11), (41, 1), (38.5, 13), (31, 18), (17, 21), (0, 22.5))
    whole = [(0, -22)] + list(half) + [(-px, py) for px, py in reversed(half[:-1])]
    solid(c, [smooth(*[(x + px, y + py) for px, py in whole])], 0x6a68b8, 3.4)
    flat(c, [poly((x - 21, y - 18), (x + 21, y - 18), (x + 18, y + 17), (x - 18, y + 17))], 0x1d1f26)
    gradient(c, [box(x - 16.5, y - 14, x + 16.5, y + 11, 0.8)], 0xb9c6c2, 0x8a9a98, y0=y - 14, y1=y + 11)
    flat(c, [poly((x - 16.5, y - 14), (x - 2, y - 14), (x - 16.5, y + 2))], 0xffffff, 0.22)
    cross(c, x - 30, y - 5, 6, 2, 0xd9dbe2)
    flat(c, [disc(x + 26.5, y - 2, 3.4), disc(x + 34.5, y - 6.5, 3.4)], 0xd9dbe2)
    flat(c, [line(x - 32, y + 7.5, x - 27, y + 9, 2.4), line(x - 32, y + 12, x - 27, y + 13.5, 2.4)], 0x35346a)
    for i in range(3):
        flat(c, [line(x + 26, y + 9 + i * 2.6, x + 34, y + 7 + i * 2.6, 0.9)], 0x35346a)
    flat(c, [disc(x + 22, y - 14, 1)], 0x54e07a)


def eight_pad(c, x, y):
    solid(c, [box(x - 19, y - 8.5, x + 19, y + 8.5, 1.6)], 0xc4c5c8, 1.6)
    flat(c, [box(x - 17, y - 5.5, x + 17, y + 7, 0.8)], 0x26272c)
    for i in range(3):
        flat(c, [box(x - 5, y - 4.4 + i * 2.6, x + 4, y - 2.8 + i * 2.6, 0.5)], 0x8d8f95)
    flat(c, [box(x - 5, y + 2.6, x + 4, y + 6, 1.2)], 0xc4c5c8)
    flat(c, [line(x - 3.6, y + 4.3, x - 1.8, y + 4.3, 1.2), line(x + 0.8, y + 4.3, x + 2.6, y + 4.3, 1.2)], 0x26272c)
    cross(c, x - 11.5, y + 1, 4.6, 1.5, 0x55575e)
    flat(c, [box(x + 6, y + 1.2, x + 10.4, y + 5.6, 0.6), box(x + 11.4, y + 1.2, x + 15.8, y + 5.6, 0.6)], 0xc4c5c8)
    flat(c, [disc(x + 8.2, y + 3.4, 1.8), disc(x + 13.6, y + 3.4, 1.8)], 0xc4262e)


def eight(c, x, y):
    """The front-loading grey machine seen from the front and a little above:
    its top running back to a narrower edge, the slats on it, the wide flap on
    its face and the dark foot set in underneath."""
    solid(c, [poly((x - 35, y - 27), (x + 19, y - 27), (x + 24, y - 2), (x - 40, y - 2))], 0xd6d7da, 2)
    flat(c, [poly((x + 3, y - 27), (x + 15, y - 27), (x + 18, y - 2), (x + 4, y - 2))], 0x45474e)
    for i in range(7):
        flat(c, [poly((x + 3.2, y - 23 + i * 3.1), (x + 15.8 + i * 0.3, y - 23 + i * 3.1),
                      (x + 16 + i * 0.3, y - 21.6 + i * 3.1), (x + 3.4, y - 21.6 + i * 3.1))], 0xa9abb0)
    solid(c, [box(x - 40, y - 2, x + 24, y + 10, 1.2)], 0xbcbec3, 1.6)
    flat(c, [box(x - 29, y + 0.4, x + 1, y + 7.6, 1)], 0x7b7e85)
    flat(c, [box(x - 28, y + 1.4, x, y + 6.6, 0.8)], 0xa4a7ae)
    solid(c, [box(x - 37, y + 10, x + 21, y + 21, 1.2)], 0x3a3c43, 1.6)
    flat(c, [box(x - 32, y + 13.5, x - 25, y + 17.5, 0.8), box(x - 22, y + 13.5, x - 15, y + 17.5, 0.8)], 0xc4262e)
    flat(c, [box(x - 4, y + 13, x + 5, y + 18, 1.4), box(x + 8, y + 13, x + 17, y + 18, 1.4)], 0x101115)
    eight_pad(c, x + 25, y + 9)


def sixteen(c, x, y):
    """The sixteen-bit machine with the grey deck, from above."""
    l, t, r, b = x - 36, y - 29, x + 12, y + 29
    solid(c, [box(l, t, r, b, 7)], 0xd9d5c2, 3)
    flat(c, [box(l + 4, t + 6, r - 4, b - 7, 4)], 0x9c9ca0)
    flat(c, [box(l + 7, t + 21, r - 7, t + 29, 4)], 0x6e6f75)
    flat(c, [box(l + 11, t + 23.6, r - 11, t + 26.4, 1.2)], 0x3c3d43)
    flat(c, [disc(r - 9, t + 11, 2.8)], 0x8a8b90)
    flat(c, [box(l + 7, b - 19, l + 14.5, b - 10, 2), box(r - 14.5, b - 19, r - 7, b - 10, 2)], 0x5c5d63)
    flat(c, [box(x - 17, b - 19, x - 7, b - 11, 1.6)], 0xb4b4b8)
    flat(c, [box(r - 12, b - 4.4, r - 7, b - 2.8, 0.5)], 0xc4262e)
    # its pad: two rounds joined, four coloured keys
    px, py = x + 24, y + 13
    solid(c, [disc(px - 9, py, 11), disc(px + 10, py, 11.5), box(px - 9, py - 11, px + 10, py + 6, 2)], 0xd2d3d7, 2.4)
    flat(c, [disc(px + 10, py, 8.6)], 0x8e8f95)
    cross(c, px - 9, py, 5.4, 1.8)
    for dx, dy, tint in ((0, -4.6, 0x3a55b0), (-4.6, 0, 0x2f8a58), (4.6, 0, 0xc4303a), (0, 4.6, 0xd8a020)):
        flat(c, [disc(px + 10 + dx, py + dy, 2.3)], tint)
    flat(c, [line(px - 2.6, py + 3, px - 0.4, py + 0.8, 1.5), line(px + 0.4, py + 3, px + 2.6, py + 0.8, 1.5)], 0x34363c)


def speed(c, x, y):
    """The black machine with the round deck and its red mark, from above."""
    l, t, r, b = x - 43, y - 25, x + 23, y + 23
    solid(c, [poly((l + 7, t), (r - 7, t), (r, t + 7), (r, b - 7), (r - 7, b), (l + 7, b), (l, b - 7), (l, t + 7))], 0x26282e, 2.4)
    for i in range(9):
        flat(c, [box(l + 3, t + 8 + i * 2.8, l + 13, t + 9.2 + i * 2.8)], 0x55585f)
    flat(c, [disc(x - 4, y - 3, 21.5)], 0x4a4d56)
    flat(c, [disc(x - 4, y - 3, 19.8)], 0x2f3138)
    flat(c, [box(x - 18, y - 13, x + 10, y - 7, 2.4)], 0x16171b)
    flat(c, [box(x - 14, y - 11, x + 6, y - 9, 0.8)], 0x5a5d66)
    flat(c, [box(x - 11.5, y + 2, x + 3.5, y + 16, 1.6)], 0x1c1d22)
    flat(c, [arc(x - 4, y - 3, 17.4, 62, 118, 2.6)], 0xc4262e)
    flat(c, [box(l + 4, b - 11, l + 10, b - 3, 0.8), box(l + 13, b - 11, l + 21, b - 3, 0.8)], 0x15161a)
    flat(c, [box(l + 6, b - 9.5, l + 8, b - 6), box(l + 15, b - 8.5, l + 18, b - 7)], 0xc4262e)
    # its pad: a wide crescent with three keys
    px, py = x + 30, y + 15
    solid(c, [oval(px, py - 2, 18, 10), disc(px - 11, py + 3, 7.5), disc(px + 11, py + 3, 7.5)], 0x1f2126, 2.4)
    flat(c, [disc(px - 9, py, 6.4)], 0x0f1013)
    cross(c, px - 9, py, 4.8, 1.6, 0x6a6d76)
    for i, (dx, dy) in enumerate(((3.6, 3.4), (8.4, 1.4), (13, -0.8))):
        flat(c, [disc(px + dx, py + dy, 2.2)], 0x6a6d76)


def polygon(c, x, y):
    """The first grey disc machine, from above: a round lid between two wings."""
    l, t, r, b = x - 42, y - 25, x + 24, y + 23
    solid(c, [box(l, t, l + 17, b, 2.4), box(r - 17, t, r, b, 2.4), box(l + 9, t + 2.5, r - 9, b - 2.5, 1.6)], 0xbfc0c4, 2)
    for i in range(12):
        flat(c, [box(l, t + 5 + i * 3.2, l + 2.6, t + 6.4 + i * 3.2), box(r - 2.6, t + 5 + i * 3.2, r, t + 6.4 + i * 3.2)], 0x83858c)
    flat(c, [disc(x - 9, y - 3, 19.5)], 0x8a8c93)
    gradient(c, [disc(x - 9, y - 3, 18.3)], 0xd3d4d8, 0xb4b6bb, y0=y - 21, y1=y + 15)
    for bx, by, radius in ((l + 8, b - 9, 5.4), (r - 8, b - 9, 5.4), (l + 8, b - 21, 2.8)):
        flat(c, [disc(bx, by, radius + 1)], 0x8a8c93)
        flat(c, [disc(bx, by, radius)], 0xb9bbc0)
    flat(c, [box(l + 7, b - 3.4, l + 9, b - 0.6)], 0x3ad06a)
    # its pad: two round ends on two handles
    px, py = x + 30, y + 12
    solid(c, [disc(px - 10, py, 9), disc(px + 10, py, 9), box(px - 10, py - 7, px + 10, py + 4, 1.5),
              line(px - 13, py + 3, px - 16, py + 14, 8.5), line(px + 13, py + 3, px + 16, py + 14, 8.5)], 0xc9cbcf, 2.4)
    cross(c, px - 10, py, 5.2, 1.7, 0x565961)
    for dx, dy, tint in ((0, -4.8, 0x2f9a6a), (4.8, 0, 0xc4303a), (0, 4.8, 0x3a68c0), (-4.8, 0, 0xc060a0)):
        flat(c, [disc(px + 10 + dx, py + dy, 2.3)], 0x34363c)
        flat(c, [disc(px + 10 + dx, py + dy, 1.1)], tint)
    flat(c, [line(px - 3.4, py + 1, px - 1, py + 1, 1.4), line(px + 1, py + 1, px + 3.4, py + 1, 1.4)], 0x565961)


def cabinet(c, x, y):
    solid(c, [poly((x - 18, y - 25), (x + 18, y - 25), (x + 18, y - 6), (x + 23, y + 3), (x + 18, y + 7), (x + 18, y + 27),
                   (x - 18, y + 27), (x - 18, y + 7), (x - 23, y + 3), (x - 18, y - 6))], 0x7a3fc0, 3.5)
    solid(c, [box(x - 14, y - 22, x + 14, y - 16, 2)], 0xffd23a, 2, 0.8, 0)
    solid(c, [box(x - 13, y - 13, x + 13, y - 1, 2)], 0x1d2440, 1.5, 0.9, 0)
    flat(c, [box(x - 6, y - 10, x - 1, y - 6), box(x + 2, y - 8, x + 7, y - 4)], 0x5ae0c0)
    solid(c, [line(x - 9, y + 3, x - 9, y - 1, 2)], 0xd0d6de, 1, 0.8, 0)
    solid(c, [disc(x - 9, y - 1, 3)], 0xe8433a, 2, 1.0, 0.2, 0.8)
    solid(c, [disc(x + 3, y + 3, 2.4)], 0x35b25a, 1.6, 1.0, 0)
    solid(c, [disc(x + 11, y + 3, 2.4)], 0x2fa8e6, 1.6, 1.0, 0)


def computer(c, x, y):
    solid(c, [box(x - 24, y - 24, x + 24, y + 7, 5)], 0xe4dccb, 4)
    solid(c, [box(x - 19, y - 19, x + 19, y + 2, 3)], 0x12301c, 2, 0.8, 0)
    for i, w in enumerate((22, 14, 27)):
        flat(c, [line(x - 14, y - 13 + i * 5, x - 14 + w, y - 13 + i * 5, 1.8)], 0x6cf08a)
    solid(c, [poly((x - 27, y + 12), (x + 27, y + 12), (x + 32, y + 24), (x - 32, y + 24))], 0xd8cfbc, 2.5)
    for r in range(2):
        for i in range(9):
            solid(c, [box(x - 25 + i * 5.7, y + 14 + r * 4.4, x - 21.4 + i * 5.7, y + 17 + r * 4.4, 0.8)], 0xf8f4ea, 0.8, 0.2, 0.15, 0.5)


# ---- the whole-picture compartments ----

def photos(c, x, y):
    """The last few things, pinned up."""
    for px, py, turn, shades in ((36, 56, -11, (0x2f7fd8, 0xbfe4ff)), (112, 58, 10, (0xe8702c, 0xffe29a)),
                                 (74, 54, -2, (0x2f9a50, 0xc8f0a0))):
        a = math.radians(turn)

        def at(dx, dy):
            return (px + dx * math.cos(a) - dy * math.sin(a), py + dx * math.sin(a) + dy * math.cos(a))
        solid(c, [poly(at(-25, -21), at(25, -21), at(25, 24), at(-25, 24))], 0xfbfbf8, 0.8, 0.1, 0.4, 2.6)
        gradient(c, [poly(at(-21, -17), at(21, -17), at(21, 15), at(-21, 15))], shades[0], shades[1], y0=py - 18, y1=py + 16)
        flat(c, [poly(at(-21, 15), at(-9, 0), at(2, 10), at(9, 3), at(21, 15))], 0x24583a, 0.85)
        flat(c, [disc(*at(9, -8), 4.5)], 0xfff6c0, 0.95, 0.4)
        solid(c, [disc(*at(0, -20), 3.4)], 0xe8433a, 2.5, 1.0, 0.35, 1.4)


def vertical(c, top, bottom):
    gradient(c, [box(0, 0, c.w, c.h)], top, bottom)


def lattice(c, one, two, size=17, alpha=0.5):
    """Squares on their corners, two colours, as on wrapping paper."""
    for j in range(-1, int(c.h / size * 2) + 2):
        for i in range(-1, int(c.w / size) + 2):
            x, y = i * size + (j % 2) * size / 2, j * size / 2
            h = size / 2 - 0.8
            flat(c, [poly((x, y - h), (x + h, y), (x, y + h), (x - h, y))], one if (i + j // 2) % 3 else two, alpha)


def rings(c, x, y, colour, alpha, step=13, width=4):
    for r in range(step, 190, step):
        flat(c, [arc(x, y, r, 0, 360, width)], colour, alpha)


def rays(c, x, y, colour, alpha, count=16):
    for i in range(count):
        a, b = 2 * math.pi * i / count, 2 * math.pi * (i + 0.5) / count
        flat(c, [poly((x, y), (x + 200 * math.cos(a), y + 200 * math.sin(a)),
                      (x + 200 * math.cos(b), y + 200 * math.sin(b)))], colour, alpha)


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
            flat(c, [box(i * size + 1, j * size + 1, i * size + size - 1, j * size + size - 1, 1.5)],
                 colours[random.integers(len(colours))], alpha * float(random.random()))


def pale(motif):
    """A white compartment with a faint motif, fading in toward the foot."""
    def draw(c):
        vertical(c, 0xffffff, 0xffffff)
        under = Canvas(c.w, c.h)
        motif(under)
        fade = np.clip((np.arange(c.h * S) / S / c.h - 0.15) * 1.5, 0, 1)[:, None]
        alpha = under.alpha * fade
        colour = np.where(under.alpha[..., None] > 1e-4, under.colour / np.maximum(under.alpha[..., None], 1e-4), 0)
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
BLUE, INK = 0x2a9fe0, 0x5a6472
SKY = (0xbfe6fa, 0xd8f0d0, 0xfde6c0, 0xdcd6f6)

# Each white compartment's own faint motif.
MOTIF = {
    "WATCH": lambda c: rays(c, 74, 40, 0x7cc4ee, 0.35),
    "CREATE": lambda c: bubbles(c, 0xf08a5a, 0.4, 3),
    "TOOLS": lambda c: lattice(c, 0xffc878, 0x9ed2f0, 18, 0.45),
    "SEARCH": lambda c: rings(c, 70, 33, 0x86d4c8, 0.4, 14, 5),
    "SYSTEMS": lambda c: mosaic(c, SKY, 13, 1.0),
}


def glow(c, x, y, rx, ry, colour, alpha):
    xs = (np.arange(c.w * S) / S - x) / rx
    ys = (np.arange(c.h * S) / S - y) / ry
    away = np.sqrt(xs[None, :] ** 2 + ys[:, None] ** 2)
    c.over(np.zeros_like(c.colour) + rgb(colour), np.clip(1 - away, 0, 1) ** 1.3 * alpha)


TINTS = (0x8fe0f0, 0xa8d4fa, 0xa0e8d0, 0xc8d4fa)


def white(name, draw, *args, tone=BLUE):
    tint = TINTS[sum(map(ord, name)) % 4]

    def behind(c):
        vertical(c, 0xffffff, 0xffffff)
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
            flipped[foot + 1:foot + 1 + rows] = data[foot - rows:foot][::-1]
            fade = np.clip(1 - (np.arange(data.shape[0]) - foot) / (22 * S), 0, 1)[:, None]
            c.over(flipped[..., :3], flipped[..., 3] * fade * 0.3)

    return (name, WHITE, behind, None, 1, tone, lambda c, x, y: draw(c, x, y, *args))


OUTLINE = 0x37bae6  # the blue of the line round what the hand is on


# Home's own: one blue and white, each compartment with a ground of its own,
# its thing rimmed in white and rising from the bottom edge.
DEEPER, BASE, SOFT, PALE, TITLE = 0x1187cc, 0x34b4e6, 0x7dd3f2, 0xcdeefa, 0x1c9fdb


def obj(c, *shapes, top=0x6fd3f5, bottom=0x25a9e0, lit=True, y0=36):
    """A thing: its soft shadow, its blue, and the light along its top."""
    mask = c.mask(*shapes)
    cast = np.roll(blur(mask, 1.8), int(2 * S), axis=0)
    cast[:int(2 * S)] = 0
    c.over(np.zeros_like(c.colour) + rgb(0x0a6fa8), cast * 0.22)
    gradient(c, list(shapes), top, bottom, y0=y0, y1=96)
    if lit:
        a = array(mask)
        edge = np.clip(a - np.roll(a, int(1.6 * S), axis=0), 0, 1)
        c.over(np.zeros_like(c.colour) + rgb(0xd4f2fd), edge * 0.85)


def white_thing(c, *shapes):
    obj(c, *shapes, top=0xffffff, bottom=0xdcf3fc, lit=False)


def tint(c, colour, *shapes, alpha=1.0):
    flat(c, list(shapes), colour, alpha)


def cut(c, *shapes):
    flat(c, list(shapes), 0xffffff)


def band(x, y, r, start, end, width):
    """Part of a ring, smooth, with round ends; degrees, clockwise from the right."""
    out, inner = r + width / 2, r - width / 2
    angles = [math.radians(start + (end - start) * i / 120) for i in range(121)]
    edge = [(x + out * math.cos(a), y + out * math.sin(a)) for a in angles]
    edge += [(x + inner * math.cos(a), y + inner * math.sin(a)) for a in reversed(angles)]
    ends = [disc(x + r * math.cos(a), y + r * math.sin(a), width / 2) for a in (angles[0], angles[-1])]

    def draw(d):
        for shape in (poly(*edge), *ends):
            shape(d)
    return draw


def radial(c, x, y, r, inner, outer):
    away = np.hypot(np.arange(c.w * S)[None, :] / S - x, np.arange(c.h * S)[:, None] / S - y) / r
    t = np.clip(away, 0, 1)[..., None]
    c.over((rgb(inner) * (1 - t) + rgb(outer) * t).astype(np.float32), np.ones(t.shape[:2], np.float32))


def turned(angle, x, y, *points):
    """Points given round (0, 0), turned by angle degrees and set at x, y."""
    a = math.radians(angle)
    return [(x + px * math.cos(a) - py * math.sin(a), y + px * math.sin(a) + py * math.cos(a)) for px, py in points]


def slab(angle, x, y, x0, y0, x1, y1, r):
    """A rounded box in that turned frame."""
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        pts += [(cx + r * math.cos(math.radians(a0 + i * 10)), cy + r * math.sin(math.radians(a0 + i * 10))) for i in range(10)]
    return poly(*turned(angle, x, y, *pts))


def spot(angle, x, y, px, py, r):
    return disc(*turned(angle, x, y, (px, py))[0], r)


def g_solid(c):
    vertical(c, 0x5cc9ef, 0x1c8fcd)
    glow(c, 40, 0, 120, 70, 0xbfeafc, 0.55)


def g_fade(c):
    vertical(c, 0xffffff, 0xd5f0fb)


def g_pale(c):
    vertical(c, 0xffffff, 0xffffff)
    glow(c, 74, 70, 88, 72, 0xbfe8fa, 1.0)


def g_watch(c):
    g_pale(c)
    for r in (40, 56, 72):
        flat(c, [band(74, 80, r, 0, 360, 4)], 0xbde8f8, 0.85)


def g_stripes(c):
    vertical(c, 0xffffff, 0xd6f1fb)
    for n in range(-92, 148, 16):
        flat(c, [poly((n, 92), (n + 8, 92), (n + 100, 0), (n + 92, 0))], 0xbde8f8, 0.4)


def g_read(c):
    vertical(c, 0xffffff, 0xd6f1fb)
    for y in range(30, 92, 10):
        flat(c, [box(0, y, 148, y + 2)], 0xbde8f8)


def g_play(c):
    vertical(c, 0xffffff, 0xf4fbff)
    for j in range(-1, 11):
        for i in range(-1, 9):
            x, y = i * 24 + (j % 2) * 12, j * 12
            flat(c, [poly((x, y - 10), (x + 10, y), (x, y + 10), (x - 10, y))], 0xd3eefa if i % 2 else 0xe9f7fd)


def g_listen(c):
    for n in range(0, 148 + 92, 2):
        t = n / 240
        colour = rgb(0x34beed) * (1 - t) + rgb(0x1478be) * t
        hexa = sum(int(round(float(v) * 255)) << s for v, s in zip(colour, (16, 8, 0)))
        flat(c, [poly((n, 0), (n + 3, 0), (n + 3 - 92, 92), (n - 92, 92))], hexa)


def g_create(c):
    vertical(c, 0xffffff, 0xf0faff)
    for x, y, r, k in ((16, 40, 9, 1), (30, 70, 5, 0), (132, 66, 12, 1), (122, 36, 5, 0), (6, 78, 7, 0), (142, 26, 8, 0)):
        flat(c, [disc(x, y, r)], 0xc4eaf9 if k else 0xe2f5fd)


def h_play(c):
    A, X, Y = -11, 86, 66
    obj(c, slab(A, X, Y, -60, -28, 70, 54, 34), slab(A, X, Y, -44, -34, -18, -20, 6), slab(A, X, Y, 22, -34, 48, -20, 6))
    white_thing(c, slab(A, X, Y, -36, -16, -25, 14, 3), slab(A, X, Y, -46, -6, -15, 5, 3))
    for px, py in ((22, 8), (38, -8)):
        flat(c, [spot(A, X, Y, px, py + 1.5, 9)], 0x1187cc, 0.5)
        white_thing(c, spot(A, X, Y, px, py, 8.5))


def h_listen(c):
    obj(c, disc(40, 96, 64), top=0xffffff, bottom=0xdcf3fc, lit=False, y0=32)
    for r in (54, 44, 35):
        flat(c, [band(40, 96, r, 0, 359.9, 2)], 0x8fd8f5)
    flat(c, [band(40, 96, 59, 195, 265, 5)], 0xc4ebfa)
    obj(c, disc(40, 96, 27), top=0x5fcbf1, bottom=0x1c9fdb, lit=False, y0=69)
    cut(c, disc(40, 96, 5))
    white_thing(c, oval(108, 74, 9, 7), line(115.5, 73, 115.5, 44, 4), line(115.5, 44.5, 128, 54, 5))
    white_thing(c, oval(128, 46, 5, 4), line(132, 45, 132, 31, 2.6), line(132, 31.5, 137, 36, 3))


def h_read(c):
    obj(c, box(8, 39, 140, 114, 10), top=0x2aa6de, bottom=0x1479b8, lit=False)
    white_thing(c, poly((15, 48), (30, 41), (52, 40), (66, 45), (73.4, 53), (73.4, 96), (15, 96)),
                poly((133, 48), (118, 41), (96, 40), (82, 45), (74.6, 53), (74.6, 96), (133, 96)))
    for y, a, b in ((60, 60, 123), (71, 52, 114), (82, 62, 119)):
        tint(c, 0x8fd8f5, line(26, y - 1, a, y, 3), line(88, y, b, y - 1, 3))
    obj(c, poly((104, 33), (117, 33), (117, 70), (110.5, 63), (104, 70)), top=0x5acdf2, bottom=0x1c9fdb)


def h_watch(c):
    obj(c, line(74, 38, 61, 31, 3), line(74, 38, 87, 31, 3), disc(61, 31, 3), disc(87, 31, 3),
        box(9, 36, 139, 116, 13), y0=36)
    gradient(c, [box(17, 43, 131, 104, 7)], 0x6fd6f5, 0x1fa3dc, y0=43, y1=92)
    tint(c, 0xffffff, poly((30, 43), (58, 43), (30, 92), (17, 92), (17, 66)), alpha=0.25)
    white_thing(c, poly((62, 51), (62, 82), (92, 66.5)))


def h_create(c):
    obj(c, oval(70, 80, 48, 40))
    white_thing(c, disc(40, 72, 7), disc(58, 57, 7), disc(81, 55, 7))
    cut(c, disc(68, 86, 9))
    obj(c, line(104, 72, 130, 40, 8), top=0x7dd3f2, bottom=0x34b4e6)
    obj(c, poly((92, 87), (100, 70), (110, 78)), top=0x1b9ad8, bottom=0x1187cc)


def h_tools(c):
    # a driver and a wrench crossed, both running off the bottom
    D = 45
    obj(c, slab(D, 112, 50, -11, -19, 11, 17, 10), top=0x5acdf2, bottom=0x1a9ad6, y0=38)
    for i in (-9, 0, 9):
        flat(c, [line(*turned(D, 112, 50, (-7, i), (7, i))[0], *turned(D, 112, 50, (-7, i), (7, i))[1], 3)], 0xd5f0fb)
    obj(c, slab(D, 112, 50, -5, 14, 5, 80, 3), top=0xc4ebfa, bottom=0x8fd8f5, lit=False)
    A, X, Y = -45, 50, 60
    obj(c, spot(A, X, Y, 0, 0, 22), slab(A, X, Y, -9, 8, 9, 80, 8),
        _cut(slab(A, X, Y, -8.5, -34, 8.5, 2, 8)))


def h_recent(c):
    X, Y = 68, 92
    obj(c, disc(X, Y, 46), y0=44)
    obj(c, disc(X, Y, 37), top=0xffffff, bottom=0xd5f0fb, lit=False)
    for a in (180, 225, 270, 315, 360):
        x, y = math.cos(math.radians(a)), math.sin(math.radians(a))
        tint(c, BASE, line(X + x * 28, Y + y * 28, X + x * 32, Y + y * 32, 4.4))
    tint(c, 0x1a86bc, line(X, Y, X - 17, Y - 15, 6), line(X, Y, X + 12, Y - 26, 5), disc(X, Y, 7))
    cut(c, disc(X, Y, 2.5))
    # the way back, round the outside: its head low on the left
    R, a = 56, math.radians(196)
    at = (X + R * math.cos(a), Y + R * math.sin(a))
    out, back = (math.cos(a), math.sin(a)), (math.sin(a), -math.cos(a))
    obj(c, band(X, Y, R, 200, 322, 7), poly((at[0] + out[0] * 10, at[1] + out[1] * 10),
        (at[0] - out[0] * 10, at[1] - out[1] * 10), (at[0] + back[0] * 14, at[1] + back[1] * 14)),
        top=0x2aa6de, bottom=0x1a9ad6, lit=False)


def _gear(x, y, outer, root, count, half):
    teeth = []
    for i in range(count):
        a = math.radians(-90 + i * 360 / count)
        teeth.append(poly(*[(x + r * math.cos(a + d), y + r * math.sin(a + d))
                            for r, d in ((root - 2, -half * 1.5), (outer, -half), (outer, half), (root - 2, half * 1.5))]))
    return [disc(x, y, root), *teeth]


def h_settings(c):
    obj(c, *_gear(42, 79, 27, 20, 8, 0.19), top=0xa5e2f8, bottom=0x7dd3f2)
    cut(c, disc(42, 79, 10))
    tint(c, 0x1a9ad6, disc(42, 79, 6))
    cut(c, disc(42, 79, 3.5))
    obj(c, *_gear(103, 88, 52, 40, 8, 0.19), top=0x5acdf2, bottom=0x1fa3dc)
    cut(c, disc(103, 88, 20))
    tint(c, 0x1a9ad6, disc(103, 88, 15))
    cut(c, disc(103, 88, 11))


def h_quit(c):
    glow(c, 74, 74, 60, 56, 0x9fe0f8, 0.9)
    white_thing(c, band(74, 76, 33, -55, 235, 12), line(74, 37, 74, 66, 12))


def native(name, draw, ground=g_pale, ink=TITLE):
    """One of Home's own."""
    def front(c, x, y):
        draw(c)

    return (name, DEEP if ink == 0xffffff else WHITE, ground, None, 1, ink, front)


def deep(name, draw, top, bottom, *args, motif=None):
    motif = motif or (lambda c: (glow(c, 40, 0, 130, 80, 0xffffff, 0.34),
                                 glow(c, 120, 92, 100, 60, 0xffffff, 0.16)))
    return (name, DEEP, rich(top, bottom, motif), None, 1, 0xffffff, lambda c, x, y: draw(c, x, y, *args))


SCENES = (
    native("PLAY", h_play, g_play),
    native("LISTEN", h_listen, g_listen, 0xffffff),
    native("READ", h_read, g_solid, 0xffffff),
    native("WATCH", h_watch, g_watch),
    native("CREATE", h_create, g_create),
    native("TOOLS", h_tools, g_fade),
    native("RECENT", h_recent),
    native("MANAGE", h_settings, g_fade),
    native("QUIT", h_quit, g_solid, 0xffffff),
    white("SEARCH", magnifier),
    white("SYSTEMS", lambda c, x, y: (cartridge(c, x - 24, y + 2, 0x8a929e, 0xe8568c), cartridge(c, x + 24, y + 2, 0x3a4252, 0x35b25a), cartridge(c, x, y - 1, 0xe8503c, 0xffd23a))),
    white("PORTS", parcel),
    deep("TOGETHER", lambda c, x, y: (person(c, x - 17, y, 0x2f86e0), person(c, x + 17, y, 0xe8503c)), 0xffa03a, 0xe05a18),
    deep("STAR", lambda c, x, y: (star(c, x, y + 2, 25), star(c, x - 34, y - 6, 8), star(c, x + 35, y + 10, 10)), 0x7a48c8, 0x32106a),
    white("STACK", cards),
    white("FOLDER", folder),
    white("SAVES", memory),
    white("STORAGE", memory, 0x4a5466),
    white("SOFTWARE", tiles),
    white("UPDATES", arrow_down),
    white("LOOKS", palette_),
    white("DISPLAY", screen, 0x202838, "bars"),
    white("TESTER", gamepad, 0xdfe4ea),
    white("BATTERY", battery),
    deep("SLEEP", moon, 0x3a4aa8, 0x0e1440),
    white("HARDWARE", gamepad, 0x596273, 0x2fa8e6),
    white("WIFI", wifi),
    white("BLUETOOTH", bluetooth),
    deep("NETWORK", globe, 0x2a6fd0, 0x0c2c68),
    white("PLAYERS", lambda c, x, y: (person(c, x - 22, y + 2, 0x35b25a, 0.85), person(c, x + 22, y + 2, 0xe8568c, 0.85), person(c, x, y, 0x2f86e0))),
    white("LANGUAGE", lambda c, x, y: (bubble(c, x - 31, y - 20, x + 8, y + 5, 0xf7f9fb, x - 22), bubble(c, x - 6, y - 6, x + 31, y + 18, 0x2fa8e6, x + 14))),
    white("LOCK", padlock),
    white("INFO", info),
    deep("SYSTEM", chip, 0x5a6a86, 0x1e2638),
    white("RESTART", cycle),
    white("POWER", power),
    white("APP", lambda c, x, y: (solid(c, [box(x - 23, y - 23, x + 23, y + 23, 12)], 0x2fa8e6, 7, 0.9), star(c, x, y, 14, 0xffffff))),
    # one for each kind of game system
    deep("POCKET", pocket, 0xaabb4e, 0x56691e),
    deep("HANDHELD", advance, 0x9fd2f4, 0x2c6fb0),
    deep("COLOUR", colour_pocket, 0xffc044, 0xe06c10),
    deep("EIGHT", eight, 0xe86a5a, 0x8c1c1c),
    deep("SIXTEEN", sixteen, 0x9a90d8, 0x453a86),
    deep("SPEED", speed, 0x3a86e8, 0x0c2e7c),
    deep("POLYGON", polygon, 0x7a8ca8, 0x2a3650),
    deep("ARCADE", cabinet, 0xe85aa8, 0x6e1260),
    deep("COMPUTER", computer, 0x3ab0a0, 0x0c5456),
    deep("VECTOR", vector, 0x24305c, 0x05081a),
    deep("FANTASY", gamepad, 0x44c8e8, 0x1466a8, 0xffd23a, 0xe8568c),
)


ZOOM = 1.22  # how much larger than drawn a thing stands on its compartment


MACHINES = ("POCKET", "HANDHELD", "COLOUR", "EIGHT", "SIXTEEN", "SPEED", "POLYGON")


def peeking(c, k):
    """A machine close up, looking in from the bottom edge: under the name,
    as wide as the compartment allows, and the rest of it cut away."""
    fine = 12
    whole = c.image(fine)
    thing = whole.crop(whole.getchannel("A").point(lambda a: 255 if a > 8 else 0).getbbox())
    wide, high = thing.width / fine, thing.height / fine
    z = min(1.8 if wide > high * 1.5 else 1.45, 126 / wide)
    top = max(31, c.h - 0.77 * high * z)  # at least a quarter of it is below the edge
    thing = thing.resize((round(wide * z * k), round(high * z * k)), Image.LANCZOS)
    out = Image.new("RGBA", (c.w * k, c.h * k), (0, 0, 0, 0))
    out.paste(thing, ((out.width - thing.width) // 2, round(top * k)))
    return out


def scene(entry, k=1):
    """The thing in front, on nothing, k times a compartment's size."""
    _, _, _, _, title, _, draw = entry
    c = Canvas()
    y = 36 if title == 0 else 59  # under the title, or over it
    draw(c, 74, y)
    if entry[0] in MACHINES:
        return peeking(c, k)
    if entry[2].__qualname__.startswith("native."):
        return c.image(k)  # already where it belongs
    return c.image(k, ZOOM if title == 0 else 1.08, (74, y))


def ground(entry, k=1):
    """The picture behind, for a compartment that has one of its own."""
    c = Canvas()
    entry[2](c)
    return c.image(k)


# ---- the pointer ----

def hand(font):
    """A white glove, the first finger up, at twice its size on a canvas whose
    fingertip is HAND_TIP (in final pixels)."""
    c = Canvas(48, 68)
    x, y = 13, 6   # the fingertip
    every = [
        line(x, y + 4, x, y + 28, 9.6),                          # first finger
        line(x + 8.2, y + 21.5, x + 8.2, y + 32, 8),
        line(x + 14.6, y + 24.5, x + 14.6, y + 34, 7.4),
        line(x + 20.4, y + 28, x + 20.2, y + 36, 6.6),
        box(x - 4.8, y + 27, x + 23.6, y + 44, 8),               # palm
        line(x - 7, y + 29, x - 1.5, y + 37, 8),                 # thumb
        poly((x - 4.5, y + 36), (x + 23.6, y + 36), (x + 19, y + 49), (x - 0.5, y + 49)),
        box(x - 0.5, y + 42, x + 19, y + 51, 5),
    ]
    shadow = c.mask(*every)
    cast = np.roll(blur(shadow, 1.6), (5 * S, 5 * S), (0, 1))
    cast[:5 * S] = 0  # what rolled round from the far sides
    cast[:, :5 * S] = 0
    c.over(np.zeros_like(c.colour) + rgb(0x101828), cast * 0.52)
    rim = array(shadow.filter(ImageFilter.MaxFilter(int(2 * 2.0 * S) + 1)))
    rim = np.asarray(Image.fromarray((rim * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6)), np.float32) / 255
    c.over(np.zeros_like(c.colour) + rgb(0x0c0e14), np.clip((rim - 0.5) * 3 + 0.5, 0, 1))
    face = np.zeros_like(c.colour)
    t = np.clip((np.arange(c.h * S) / S - (y + 20)) / 22, 0, 1)[:, None, None]
    face += rgb(0xffffff) + (rgb(0xc0e4ff) - rgb(0xffffff)) * t
    inside = array(shadow)
    c.over(face.astype(np.float32), inside)
    # where one finger meets the next, the outline dips in
    for dx, top, width in ((8.2, 21.5, 8), (14.6, 24.5, 7.4), (20.4, 28, 6.6)):
        flat(c, [arc(x + dx, y + top, width / 2, 180, 360, 1.5),
                 line(x + dx - width / 2, y + top, x + dx - width / 2, y + 36, 1.5)], 0x0c0e14, 1.0)
    # an upright "1" with its flag
    flat(c, [line(x + 10.4, y + 34, x + 10.4, y + 45.5, 3.4), line(x + 10.2, y + 34.4, x + 6.4, y + 37.6, 2.8)], 0x0a7fe0)
    alpha = np.clip(c.alpha, 0, 1)
    data = np.dstack([np.minimum(np.clip(c.colour, 0, 1), alpha[..., None]), alpha]) * 255 + 0.5
    # premultiplied, at twice the size
    full = Image.frombytes("RGBa", (c.w * S, c.h * S), data.astype(np.uint8).tobytes())
    narrow = full.resize((round(c.w * 2 * 0.85), c.h * 2), Image.BOX)
    whole = Image.new("RGBa", (c.w * 2, c.h * 2))
    whole.paste(narrow, (round(x * 2 * 0.15), 0))  # the fingertip stays where it was
    return whole


HAND_TIP = (13, 4)


# ---- the foot's buttons ----

def button(kind):
    """A round button, 96 by 96: matte grey in a thin cyan rim, a flat glyph."""
    c = Canvas(96, 96)
    x = y = 48
    flat(c, [disc(x + 1.5, y + 2.5, 40)], 0x6a6c74, 0.35, 2)
    flat(c, [disc(x, y, 39)], 0x52b4da)
    flat(c, [disc(x, y, 37)], 0xd6d6d8)
    gradient(c, [disc(x, y, 36.5)], 0xd4d4d7, 0xc2c3c7, y0=12, y1=84)
    under = c.mask(disc(x, y, 36.5), disc(x - 3, y - 5, 36, 0))
    c.over(np.zeros_like(c.colour) + rgb(0x8a8c94), blur(under, 1.5) * 0.35 * array(c.mask(disc(x, y, 36.5))))
    crescent = c.mask(disc(x - 1.5, y - 2.5, 32), disc(x + 3.5, y + 5, 32, 0))
    c.over(np.zeros_like(c.colour) + rgb(0xffffff), blur(crescent, 1.5) * 0.62 * array(c.mask(disc(x, y, 35))))
    grey = 0x929398
    if kind == "gear":
        shapes = [disc(x, y + 1, 12)]
        for i in range(8):
            a = i * math.pi / 4
            shapes.append(line(x, y + 1, x + 14.5 * math.cos(a), y + 1 + 14.5 * math.sin(a), 6))
        flat(c, shapes, grey)
        flat(c, [disc(x, y + 1, 5.5)], 0xcfd0d3)
    elif kind == "clock":
        flat(c, [disc(x, y + 1, 16)], grey)
        flat(c, [disc(x, y + 1, 12)], 0xcfd0d3)
        flat(c, [line(x, y + 1, x, y - 6.5, 3.5), line(x, y + 1, x + 7, y + 4, 3.5)], grey)
    else:
        flat(c, [line(x - 11, y - 3, x + 9, y - 3, 5.5), poly((x - 17, y - 3), (x - 5, y - 13), (x - 5, y + 7))], grey)
        flat(c, [arc(x + 6, y + 5, 8.5, -90, 90, 5.5), line(x - 5, y + 13.5, x + 6, y + 13.5, 5.5)], grey)
    return c.image()


def card_button():
    c = Canvas(40, 48)
    outline = [(4, 2), (29, 2), (37, 10), (37, 45), (4, 45)]
    flat(c, [poly(*[(px + 1.5, py + 2) for px, py in outline])], 0x6a6c74, 0.35, 1.2)
    flat(c, [poly(*outline)], 0x3aaedc)
    flat(c, [poly((7, 5), (28, 5), (34, 11), (34, 42), (7, 42))], 0xf8fbfd)
    for i in range(4):
        flat(c, [box(10 + i * 5.4, 8, 13 + i * 5.4, 15, 0.6)], 0x9ddaf2)
    flat(c, [box(7, 30, 34, 37)], 0x8fd6f0)
    return c.image()


def arrow(side):
    """A scroll arrow, 34 by 56: a glossy pale cyan wedge, its back hollowed,
    in a thin dark blue line."""
    c = Canvas(34, 56)

    def wedge(k, dx=0.0):
        back = [(5 * (1 - t) ** 2 + 2 * t * (1 - t) * 17 + 5 * t ** 2, 3 + 50 * t) for t in (i / 16 for i in range(17))]
        pts = [(31, 28)] + back[::-1]
        cx, cy = 17, 28
        out = [(cx + (px - cx) * k + dx, cy + (py - cy) * k) for px, py in pts]
        return out if side > 0 else [(34 - px, py) for px, py in out]
    flat(c, [poly(*wedge(1.04, 1.0))], 0x20304a, 0.3, 1.0)
    flat(c, [poly(*wedge(1.0))], 0x14507c)
    gradient(c, [poly(*wedge(0.83))], 0xe2f9ff, 0x52c4f0, y0=10, y1=46)
    gradient(c, [poly(*wedge(0.6))], 0xffffff, 0x9fe2fa, alpha=0.6, y0=14, y1=34)
    return c.image()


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
                out.append(0xc0 | 61)
                run = 0
            continue
        if run:
            out.append(0xc0 | (run - 1))
            run = 0
        r, g, b, a = p
        at = (r * 3 + g * 5 + b * 7 + a * 11) % 64
        if index[at] == p:
            out.append(at)
        else:
            index[at] = p
            if a != last[3]:
                out += bytes((0xff, r, g, b, a))
            else:
                dr, dg, db = ((r - last[0] + 128) % 256 - 128, (g - last[1] + 128) % 256 - 128,
                              (b - last[2] + 128) % 256 - 128)
                if -2 <= dr <= 1 and -2 <= dg <= 1 and -2 <= db <= 1:
                    out.append(0x40 | (dr + 2) << 4 | (dg + 2) << 2 | (db + 2))
                elif -32 <= dg <= 31 and -8 <= dr - dg <= 7 and -8 <= db - dg <= 7:
                    out += bytes((0x80 | (dg + 32), (dr - dg + 8) << 4 | (db - dg + 8)))
                else:
                    out += bytes((0xfe, r, g, b))
        last = p
    if run:
        out.append(0xc0 | (run - 1))
    return bytes(out)


if __name__ == "__main__":
    # A contact sheet to look at: python3 art.py OUT.png
    import pathlib
    import sys
    here = pathlib.Path(__file__).resolve().parent
    face = ImageFont.truetype(str(here / "Nunito.ttf"), 45)
    face.set_variation_by_name(b"ExtraBold")
    sheet = Image.new("RGB", (6 * 158 * 3, ((len(SCENES) + 5) // 6) * 102 * 3), (225, 227, 232))
    for i, entry in enumerate(SCENES):
        name, kind, top, bottom, title, tone, _ = entry
        tile = ground(entry).convert("RGB")
        layer = scene(entry)
        tile.paste(layer, (0, 0), layer)
        tile = tile.resize((W * 3, H * 3), Image.LANCZOS)
        ImageDraw.Draw(tile).text((W * 3 / 2, (76 if title == 0 else 14) * 3), name.title(), font=face,
                                  anchor="mm", fill=(tone >> 16, tone >> 8 & 255, tone & 255))
        sheet.paste(tile, ((i % 6) * 158 * 3, (i // 6) * 102 * 3))
    sheet.save(sys.argv[1])
