# SPDX-License-Identifier: GPL-2.0-or-later
"""Linnet's pressed plants, drawn from the numbers here: no photograph, scan or
anyone's art goes in. Each petal, leaf and stem is a shape with its own veins,
blotches and browned edge, laid thin over the ones below as a pressed plant
lies. The same numbers give the same pictures."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SS = 3  # drawn this much larger, then shrunk


class Sheet:
    """A clear sheet: premultiplied colour and cover, in 0..1."""

    def __init__(self, width, height, seed):
        self.w, self.h = width * SS, height * SS
        self.rgb = np.zeros((self.h, self.w, 3), np.float32)
        self.a = np.zeros((self.h, self.w), np.float32)
        self.rng = np.random.default_rng(seed)
        self.coarse = self._noise(10)
        self.fine = self._noise(3)

    def _noise(self, cell):
        cell *= SS
        small = self.rng.random((self.h // cell + 2, self.w // cell + 2)).astype(np.float32)
        image = Image.fromarray(small, "F").resize((self.w + cell, self.h + cell), Image.BICUBIC)
        return np.asarray(image, np.float32)[: self.h, : self.w] - 0.5

    # ---- laying one piece down ----

    def lay(self, box, colour, alpha):
        """colour (h,w,3) and alpha (h,w) over the sheet at box=(x0,y0,x1,y1)."""
        x0, y0, x1, y1 = box
        under_a = self.a[y0:y1, x0:x1]
        under = self.rgb[y0:y1, x0:x1]
        keep = 1.0 - alpha[..., None]
        under[:] = colour * alpha[..., None] + under * keep
        under_a[:] = alpha + under_a * (1.0 - alpha)

    def mask(self, points):
        """The cover of a polygon (in small coordinates), and its box."""
        pts = np.asarray(points, np.float32) * SS
        x0, y0 = np.floor(pts.min(0)).astype(int) - 2
        x1, y1 = np.ceil(pts.max(0)).astype(int) + 2
        x0, y0 = max(int(x0), 0), max(int(y0), 0)
        x1, y1 = min(int(x1), self.w), min(int(y1), self.h)
        if x1 <= x0 or y1 <= y0:
            return None, None
        image = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(image).polygon([(float(x - x0), float(y - y0)) for x, y in pts], fill=255)
        return (x0, y0, x1, y1), np.asarray(image, np.float32) / 255.0

    def grid(self, box):
        x0, y0, x1, y1 = box
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        return xs / SS, ys / SS

    def rim(self, mask, width):
        """1 at the edge of a mask, falling to 0 `width` small pixels inside."""
        image = Image.fromarray((mask * 255).astype(np.uint8), "L")
        inner = image.filter(ImageFilter.GaussianBlur(width * SS))
        return np.clip((1.0 - np.asarray(inner, np.float32) / 255.0) * 2.0, 0, 1) * (mask > 0)

    # ---- the pieces ----

    def petal(self, base, angle, length, width, inner, outer, *, shape="round", veins=7,
              alpha=0.9, notch=0.0, ruffle=0.04, brown=0.5, vein_tone=None, throat=None):
        """A petal from `base` pointing `angle` degrees (0 is up)."""
        rng = self.rng
        turn = math.radians(angle)
        ax, ay = math.sin(turn), -math.cos(turn)
        px, py = -ay, ax
        bend = rng.uniform(-0.09, 0.09) * length
        phase = rng.uniform(0, 6.3, 3)
        steps = 46

        def half(t):
            if shape == "round":      # broad, blunt end
                w = math.sin(min(t, 1.0) * math.pi * 0.5) ** 0.85 * math.sqrt(max(1 - t ** 7, 0))
            elif shape == "point":    # widest before the middle, drawn to a tip
                w = math.sin(math.pi * min(t, 1.0) ** 0.75) ** 0.9
            elif shape == "strap":    # a daisy's ray
                w = min(t * 3.2 + 0.25, 1.0) * math.sqrt(max(1 - t ** 9, 0))
            else:                     # "fan": narrow claw, wide skirt
                w = t ** 1.3 * math.sqrt(max(1 - t ** 9, 0)) * 1.06
            return w * width / 2

        sides = ([], [])
        for side, sign in ((0, -1), (1, 1)):
            for i in range(steps + 1):
                t = i / steps
                w = half(t) * (1 + ruffle * math.sin(t * 17 + phase[side]) + rng.uniform(-ruffle, ruffle) * 0.6)
                reach = t * length
                off = bend * math.sin(math.pi * t) + sign * w
                sides[side].append((base[0] + ax * reach + px * off, base[1] + ay * reach + py * off))
        tip = []
        if shape in ("round", "fan", "strap"):
            # the far edge: a few soft scallops, with a notch in the middle
            a, b = sides[0][-4], sides[1][-4]
            for i in range(1, 14):
                s = i / 14
                reach = length * (0.985 + 0.02 * math.sin(s * math.pi * 3 + phase[2])
                                  - notch * math.exp(-((s - 0.5) / 0.12) ** 2))
                along = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
                push = reach - ((along[0] - base[0]) * ax + (along[1] - base[1]) * ay)
                push *= math.sin(math.pi * s) ** 0.35
                tip.append((along[0] + ax * push, along[1] + ay * push))
            outline = sides[0][:-3] + tip + sides[1][:-3][::-1]
        else:
            outline = sides[0] + sides[1][::-1]
        box, m = self.mask(outline)
        if m is None:
            return
        x0, y0, x1, y1 = box
        xs, ys = self.grid(box)
        u = ((xs - base[0]) * ax + (ys - base[1]) * ay) / length
        v = (xs - base[0]) * px + (ys - base[1]) * py - bend * np.sin(np.pi * np.clip(u, 0, 1))
        across = v / (width / 2 * np.maximum(np.clip(u, 0.05, 1) ** 0.5, 0.2))
        mix = np.clip((u - 0.15) / 0.75, 0, 1)[..., None]
        colour = np.array(inner, np.float32) * (1 - mix) + np.array(outer, np.float32) * mix
        coarse, fine = self.coarse[y0:y1, x0:x1], self.fine[y0:y1, x0:x1]
        colour *= (1 + coarse * 0.17 + fine * 0.11)[..., None]
        # veins fan out from the base and fade toward the edge
        line = np.abs(np.sin(across * veins * 1.45 + np.sin(u * 7 + phase[0]) * 0.35))
        line = np.clip(1 - line * 4.2, 0, 1) * np.clip(1.15 - u, 0, 1) * np.clip(u * 3, 0, 1)
        tone = np.array(vein_tone if vein_tone else [c * 0.55 for c in inner], np.float32)
        colour += (tone - colour) * (line * 0.55)[..., None]
        if throat:
            near = np.clip(1 - u / throat[1], 0, 1)[..., None] ** 0.8
            colour += (np.array(throat[0], np.float32) - colour) * near
        # pressed: one side folded a touch darker, the edge thin and browned
        colour *= (1 - 0.10 * np.clip(across * (1 if phase[1] > 3.1 else -1), 0, 1))[..., None]
        rim = self.rim(m, 2.2)
        burnt = np.clip(rim * (0.55 + coarse * 2.6), 0, 1) * brown
        colour += (np.array([0.52, 0.34, 0.20], np.float32) - colour) * burnt[..., None] * 0.8
        cover = m * alpha * (1 - 0.14 * np.clip(fine * 2 + coarse, 0, 1)) * (1 - 0.18 * rim)
        self.lay(box, np.clip(colour, 0, 1), cover)

    def leaf(self, base, angle, length, width, colour, *, serrate=0.0, curve=0.0, alpha=0.95,
             brown=0.35, ribs=6):
        rng = self.rng
        turn = math.radians(angle)
        ax, ay = math.sin(turn), -math.cos(turn)
        px, py = -ay, ax
        steps = 60
        sides = ([], [])
        for side, sign in ((0, -1), (1, 1)):
            for i in range(steps + 1):
                t = i / steps
                w = math.sin(math.pi * t ** 0.72) ** 0.95 * width / 2
                w *= 1 + serrate * (((t * 11 + side * 0.5) % 1.0) - 0.5) + rng.uniform(-0.03, 0.03)
                off = curve * length * math.sin(math.pi * t * 0.9) + sign * w
                sides[side].append((base[0] + ax * t * length + px * off, base[1] + ay * t * length + py * off))
        box, m = self.mask(sides[0] + sides[1][::-1])
        if m is None:
            return
        x0, y0, x1, y1 = box
        xs, ys = self.grid(box)
        u = ((xs - base[0]) * ax + (ys - base[1]) * ay) / length
        v = (xs - base[0]) * px + (ys - base[1]) * py - curve * length * np.sin(np.pi * np.clip(u, 0, 1) * 0.9)
        coarse, fine = self.coarse[y0:y1, x0:x1], self.fine[y0:y1, x0:x1]
        c = np.ones(m.shape + (3,), np.float32) * np.array(colour, np.float32)
        c *= (1 + coarse * 0.42 + fine * 0.2)[..., None]
        c *= (1 + 0.10 * np.clip(v / (width / 2), -1, 1))[..., None]
        pale = np.array([0.78, 0.76, 0.52], np.float32)
        mid = np.clip(1 - np.abs(v) / (0.9 * (1.15 - np.clip(u, 0, 1))), 0, 1)
        rib_at = (u * ribs - np.abs(v) / width * ribs * 0.75) % 1.0
        side = np.clip(1 - np.abs(rib_at - 0.5) * (length / ribs) * 1.5, 0, 1) * (np.abs(v) < width * 0.42)
        c += (pale - c) * np.clip(mid * 0.75 + side * 0.42, 0, 1)[..., None]
        rim = self.rim(m, 1.8)
        burnt = np.clip(rim * (0.5 + coarse * 3.0) + np.clip(coarse * 3.2 - 0.9, 0, 1), 0, 1) * brown
        c += (np.array([0.50, 0.36, 0.17], np.float32) - c) * burnt[..., None]
        self.lay(box, np.clip(c, 0, 1), m * alpha)

    def stem(self, points, start, end, colour, alpha=0.97):
        """A smooth line through `points` (Catmull-Rom), thinning from start to end."""
        pts = [points[0]] + list(points) + [points[-1]]
        path = []
        for i in range(1, len(pts) - 2):
            p0, p1, p2, p3 = (np.array(pts[i + k], np.float32) for k in (-1, 0, 1, 2))
            for s in np.linspace(0, 1, 24, endpoint=False):
                path.append(0.5 * (2 * p1 + (p2 - p0) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s
                                   + (3 * p1 - p0 - 3 * p2 + p3) * s ** 3))
        path.append(np.array(points[-1], np.float32))
        left, right = [], []
        for i, p in enumerate(path):
            d = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
            d = d / (np.linalg.norm(d) + 1e-6)
            w = (start + (end - start) * i / len(path)) / 2 * (1 + self.rng.uniform(-0.08, 0.08))
            left.append((p[0] - d[1] * w, p[1] + d[0] * w))
            right.append((p[0] + d[1] * w, p[1] - d[0] * w))
        box, m = self.mask(left + right[::-1])
        if m is None:
            return path
        x0, y0, x1, y1 = box
        coarse, fine = self.coarse[y0:y1, x0:x1], self.fine[y0:y1, x0:x1]
        c = np.ones(m.shape + (3,), np.float32) * np.array(colour, np.float32)
        c *= (1 + coarse * 0.5 + fine * 0.3)[..., None]
        rim = self.rim(m, 0.8)
        c *= (1 - 0.22 * rim)[..., None]
        self.lay(box, np.clip(c, 0, 1), m * alpha)
        return path

    def dot(self, at, radius, colour, alpha=1.0, squash=1.0):
        pts = []
        for i in range(14):
            t = i / 14 * math.tau
            r = radius * self.rng.uniform(0.82, 1.15)
            pts.append((at[0] + math.cos(t) * r, at[1] + math.sin(t) * r * squash))
        box, m = self.mask(pts)
        if m is None:
            return
        x0, y0, x1, y1 = box
        c = np.ones(m.shape + (3,), np.float32) * np.array(colour, np.float32)
        c *= (1 + self.fine[y0:y1, x0:x1] * 0.45)[..., None]
        self.lay(box, np.clip(c, 0, 1), m * alpha)

    def done(self, width, height, shadow=0.16):
        """Shrunk to size, with the flat little shadow a pressed thing keeps."""
        rgba = np.dstack([self.rgb, self.a])
        small = np.stack([np.asarray(Image.fromarray(rgba[..., i], "F").resize((width, height), Image.BOX))
                          for i in range(4)], axis=-1)
        a = np.clip(small[..., 3], 0, 1)
        blur = Image.fromarray((a * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(1.8))
        under = np.zeros_like(a)
        under[3:, 2:] = np.asarray(blur, np.float32)[:-3, :-2] / 255.0 * shadow
        under *= 1 - a
        rgb = small[..., :3] + np.array([0.30, 0.22, 0.14], np.float32) * under[..., None]
        a = a + under
        rgb = np.where(a[..., None] > 1e-3, rgb / np.maximum(a[..., None], 1e-3), 0)
        return np.clip(rgb, 0, 1), np.clip(a, 0, 1)


# ---- flower heads ----

def whorl(s, at, count, length, width, inner, outer, turn=0.0, squash=1.0, jitter=9.0, **kw):
    """Petals round a centre; squash tilts the head as the press caught it."""
    order = list(range(count))
    s.rng.shuffle(order)
    for i in order:
        angle = turn + i * 360 / count + s.rng.uniform(-jitter, jitter)
        r = math.radians(angle)
        reach = math.hypot(math.sin(r), math.cos(r) * squash)
        seen = math.degrees(math.atan2(math.sin(r), math.cos(r) * squash))
        s.petal(at, seen, length * reach * s.rng.uniform(0.9, 1.08), width * s.rng.uniform(0.88, 1.1),
                inner, outer, **kw)


def stamens(s, at, radius, count, colour, size=1.5, squash=1.0):
    for _ in range(count):
        t, r = s.rng.uniform(0, math.tau), radius * math.sqrt(s.rng.uniform(0, 1))
        shade = s.rng.uniform(0.7, 1.15)
        s.dot((at[0] + math.cos(t) * r, at[1] + math.sin(t) * r * squash), size,
              [min(c * shade, 1) for c in colour])


SAGE = (0.47, 0.52, 0.31)
OLIVE = (0.52, 0.49, 0.25)
DEEP = (0.33, 0.42, 0.24)
STEM = (0.46, 0.46, 0.24)


# ---- the plants, each on a 300 x 390 sheet ----

def cosmos(s):
    s.stem([(150, 380), (146, 300), (130, 220), (120, 128)], 4.6, 2.6, STEM)
    s.stem([(146, 300), (185, 240), (214, 190), (218, 150)], 3.0, 1.8, STEM)
    for base, angle, n in (((146, 312), -58, 9), ((142, 270), 52, 8), ((147, 345), 68, 7)):
        r = math.radians(angle)
        tip = (base[0] + math.sin(r) * 80, base[1] - math.cos(r) * 80)
        s.stem([base, tip], 2.2, 0.8, OLIVE)
        for i in range(1, n):
            t = i / n
            p = (base[0] + (tip[0] - base[0]) * t, base[1] + (tip[1] - base[1]) * t)
            for side in (-1, 1):
                s.leaf(p, angle + side * s.rng.uniform(32, 52), 30 * (1 - t * 0.5), 3.4, OLIVE, ribs=2)
    pink, pale = (0.72, 0.20, 0.46), (0.93, 0.55, 0.70)
    whorl(s, (120, 122), 8, 84, 52, pink, pale, turn=11, squash=0.92, shape="fan", veins=5, notch=0.045,
          alpha=0.88, brown=0.35, throat=((0.55, 0.08, 0.30), 0.24))
    stamens(s, (120, 122), 15, 90, (0.95, 0.72, 0.15), 1.8)
    stamens(s, (120, 122), 9, 26, (0.55, 0.32, 0.08), 1.2)
    for i in range(6):
        s.petal((218, 156), -50 + i * 20, 46, 17, (0.66, 0.14, 0.42), (0.90, 0.46, 0.66), shape="fan", veins=3)
    for a in (-55, -20, 22, 58):
        s.leaf((218, 160), a, 22, 6, DEEP)


def harebell(s):
    main = s.stem([(128, 384), (122, 300), (138, 200), (172, 112), (206, 76)], 3.4, 1.0, (0.45, 0.42, 0.26))
    hang = [(12, -40, 30, 1.2), (30, 52, 30, 1.25), (52, -54, 36, 1.4)]
    for index, dx, dy, big in hang:
        p = main[len(main) - 1 - index * len(main) // 100 - 3]
        q = (p[0] + dx, p[1] + dy - 18)
        s.stem([tuple(p), ((p[0] + q[0]) / 2, p[1] - 14), q], 1.5, 0.9, (0.45, 0.42, 0.26))
        lean = 180 + dx * 0.25
        for spread in (-27, 27, -11, 11, 0):
            s.petal(q, lean - spread, 40 * big, 19 * big, (0.33, 0.31, 0.68), (0.58, 0.58, 0.90),
                    shape="point", veins=3, alpha=0.82, brown=0.2, ruffle=0.02)
        for a in (-70, 0, 70):
            s.leaf((q[0], q[1] - 1), lean + a * 0.7, 13, 4, SAGE)
    for y, a in ((350, -34), (322, 40), (270, -28), (238, 30)):
        s.leaf((124 + (384 - y) * 0.03, y), a, 64 - (384 - y) * 0.18, 7, SAGE, curve=0.08 if a > 0 else -0.08)


def pansy(s):
    def bloom(at, size, angle, mid, edge, low):
        for turn, l, w in ((-34, 46, 50), (36, 46, 48)):
            s.petal(at, angle + turn, l * size, w * size, mid, edge, veins=5, alpha=0.93, brown=0.3)
        for turn, l, w in ((-104, 44, 44), (102, 44, 44)):
            s.petal(at, angle + turn, l * size, w * size, low, edge, veins=5, alpha=0.92, brown=0.25,
                    throat=((0.22, 0.05, 0.27), 0.55))
        s.petal(at, angle + 180, 52 * size, 62 * size, (0.98, 0.78, 0.20), (0.99, 0.91, 0.58), shape="fan",
                veins=6, alpha=0.93, brown=0.3, notch=0.05, vein_tone=(0.30, 0.10, 0.30),
                throat=((0.26, 0.06, 0.26), 0.45))
        stamens(s, at, 5 * size, 14, (0.98, 0.70, 0.08), 1.6)

    s.stem([(160, 380), (150, 300), (108, 215), (100, 120)], 3.6, 2.2, STEM)
    s.stem([(158, 364), (176, 300), (204, 262), (206, 232)], 3.2, 2.0, STEM)
    s.stem([(152, 312), (168, 220), (196, 150), (190, 92)], 2.4, 1.2, STEM)
    for base, angle, length in (((157, 352), -62, 74), ((160, 340), 58, 66), ((138, 262), -44, 52),
                                ((186, 288), 70, 46)):
        s.leaf(base, angle, length, length * 0.42, DEEP, serrate=0.16, curve=0.05)
    bloom((101, 118), 1.22, -8, (0.33, 0.14, 0.46), (0.55, 0.33, 0.68), (0.72, 0.56, 0.84))
    bloom((206, 226), 0.96, 16, (0.60, 0.16, 0.32), (0.79, 0.34, 0.44), (0.90, 0.66, 0.46))
    for a in (-30, 0, 28):
        s.petal((190, 96), a, 26, 13, (0.33, 0.14, 0.46), (0.60, 0.40, 0.72), shape="point", veins=2)
    for a in (-46, 46):
        s.leaf((190, 100), a, 22, 6, DEEP)


def poppy(s):
    hair = (0.48, 0.47, 0.27)
    s.stem([(178, 384), (190, 300), (160, 222), (132, 134)], 3.4, 2.4, hair)
    s.stem([(184, 344), (220, 270), (236, 190), (214, 156), (206, 170)], 2.6, 1.8, hair)
    for base, angle, length in (((181, 362), -55, 88), ((188, 324), 50, 70), ((176, 270), -38, 50)):
        r = math.radians(angle)
        s.stem([base, (base[0] + math.sin(r) * length, base[1] - math.cos(r) * length)], 2.0, 0.7, SAGE)
        for i in range(5):
            t = 0.2 + i * 0.16
            p = (base[0] + math.sin(r) * length * t, base[1] - math.cos(r) * length * t)
            for side in (-1, 1):
                s.leaf(p, angle + side * 46, 28 * (1.1 - t), 9, SAGE, serrate=0.5, ribs=3)
    red, scarlet = (0.62, 0.05, 0.06), (0.90, 0.24, 0.12)
    s.petal((132, 128), 4, 78, 108, (0.50, 0.03, 0.06), (0.76, 0.15, 0.10), shape="fan", veins=10, alpha=0.82,
            ruffle=0.09, brown=0.6, vein_tone=(0.40, 0.02, 0.06))
    for angle, l, w in ((-58, 92, 112), (64, 88, 104), (186, 82, 118), (-126, 66, 80)):
        s.petal((132, 128), angle, l, w, red, scarlet, shape="fan", veins=10, alpha=0.80, ruffle=0.09,
                brown=0.45, throat=((0.14, 0.04, 0.10), 0.34), vein_tone=(0.45, 0.02, 0.06))
    for i in range(46):
        t = i / 46 * math.tau
        r = s.rng.uniform(13, 24)
        p = (132 + math.cos(t) * r, 128 + math.sin(t) * r * 0.9)
        s.stem([(132, 128), p], 0.9, 0.6, (0.16, 0.08, 0.14))
        s.dot(p, 1.9, (0.14, 0.09, 0.17))
    s.dot((132, 128), 11, (0.45, 0.45, 0.30))
    for k in range(8):
        r = math.radians(k * 45)
        s.stem([(132, 128), (132 + math.cos(r) * 10, 128 + math.sin(r) * 10)], 1.6, 0.8, (0.22, 0.16, 0.16))
    # the bud that nodded
    s.petal((206, 166), 172, 36, 24, (0.45, 0.46, 0.27), (0.56, 0.55, 0.33), shape="point", veins=2)
    s.petal((207, 192), 176, 13, 9, red, scarlet, shape="point", veins=2)


def daisy(s):
    heads = (((112, 118), 1.0, 0.95), ((206, 180), 0.74, 0.7), ((88, 236), 0.56, 0.9))
    s.stem([(150, 384), (146, 290), (124, 200), (112, 122)], 4.2, 2.8, STEM)
    s.stem([(150, 340), (180, 280), (208, 220), (206, 184)], 3.0, 2.0, STEM)
    s.stem([(147, 352), (112, 310), (92, 270), (88, 240)], 2.4, 1.8, STEM)
    for y, a, l in ((356, -52, 70), (330, 46, 62), (288, -38, 46), (262, 44, 40), (220, -36, 30)):
        s.leaf((148 - (384 - y) * 0.12, y), a, l, l * 0.2, DEEP, serrate=0.35, curve=0.06 if a > 0 else -0.06)
    for at, size, squash in heads:
        for count, l, turn in ((17, 62, 0), (13, 56, 11)):
            whorl(s, at, count, l * size, 15 * size, (0.86, 0.83, 0.68), (0.99, 0.975, 0.92), turn=turn,
                  squash=squash, jitter=7, shape="strap", veins=1.6, alpha=0.94, brown=0.42,
                  vein_tone=(0.62, 0.60, 0.46))
        s.dot(at, 17 * size, (0.86, 0.62, 0.06), squash=squash)
        stamens(s, at, 16 * size, int(150 * size), (0.97, 0.76, 0.10), 1.5 * size + 0.3, squash)
        stamens(s, (at[0] + 3, at[1] + 4), 9 * size, int(30 * size), (0.66, 0.42, 0.04), 1.1, squash)


def lace(s):
    """Queen Anne's lace: an umbel of small umbels."""
    s.stem([(156, 386), (162, 290), (148, 215), (146, 166)], 4.6, 3.4, (0.50, 0.50, 0.28))
    for base, angle, length in (((158, 340), -56, 92), ((160, 300), 52, 76), ((157, 368), 60, 60)):
        r = math.radians(angle)
        tip = (base[0] + math.sin(r) * length, base[1] - math.cos(r) * length)
        s.stem([base, tip], 2.0, 0.7, OLIVE)
        for i in range(1, 7):
            t = i / 7
            p = (base[0] + (tip[0] - base[0]) * t, base[1] + (tip[1] - base[1]) * t)
            for side in (-1, 1):
                s.leaf(p, angle + side * 50, 34 * (1.05 - t), 7, OLIVE, serrate=0.7, ribs=3)
    hub = (146, 166)
    ends = [(0, -118), (-42, -104), (44, -106), (-80, -84), (84, -80), (-110, -58), (112, -52), (-22, -74),
            (26, -78), (-58, -52), (60, -50), (0, -46), (-92, -28), (90, -22)]
    for dx, dy in ends:
        end = (hub[0] + dx, hub[1] + dy * 0.92 + s.rng.uniform(-5, 5))
        s.stem([hub, (hub[0] + dx * 0.35, hub[1] + dy * 0.62), end], 1.5, 0.8, (0.53, 0.54, 0.30))
        for _ in range(13):
            a, d = s.rng.uniform(0, math.tau), 21 * math.sqrt(s.rng.uniform(0, 1))
            p = (end[0] + math.cos(a) * d, end[1] - 8 + math.sin(a) * d * 0.62)
            s.stem([end, p], 0.7, 0.5, (0.55, 0.56, 0.34))
            turn = s.rng.uniform(0, 72)
            for k in range(5):
                s.petal(p, turn + k * 72, s.rng.uniform(5.5, 7.5), 5.0, (0.84, 0.82, 0.62), (0.995, 0.98, 0.90),
                        veins=1, brown=0.55, alpha=0.95, ruffle=0.0)
            s.dot(p, 1.2, (0.70, 0.66, 0.34))
    s.dot((146, 120), 2.6, (0.38, 0.06, 0.16))


def forget_me_not(s):
    stems = ([(150, 384), (146, 300), (110, 220), (96, 140), (112, 96)],
             [(148, 330), (170, 250), (172, 180), (204, 122)],
             [(147, 300), (132, 232), (142, 170), (150, 128)])
    for points in stems:
        path = s.stem(points, 3.0, 1.1, (0.46, 0.50, 0.28))
        for f in (0.3, 0.52):
            p = path[int(len(path) * f)]
            s.leaf(tuple(p), s.rng.choice([-1, 1]) * s.rng.uniform(28, 52), 46, 12, SAGE, curve=0.05)
        end = path[-1]
        for k in range(11):
            a, d = s.rng.uniform(0, math.tau), 36 * math.sqrt(s.rng.uniform(0.02, 1))
            p = (end[0] + math.cos(a) * d, end[1] + math.sin(a) * d * 0.8)
            s.stem([tuple(end + (path[-14] - end) * 0.5), p], 1.0, 0.7, (0.46, 0.50, 0.28))
            if k > 8:  # still in bud
                s.dot(p, 4.0, (0.68, 0.42, 0.64))
                continue
            size, turn = s.rng.uniform(11, 14.5), s.rng.uniform(0, 72)
            for n in range(5):
                s.petal(p, turn + n * 72, size, size * 0.98, (0.30, 0.47, 0.82), (0.56, 0.70, 0.95), veins=2,
                        brown=0.2, alpha=0.95, ruffle=0.01)
            s.dot(p, 3.4, (0.98, 0.95, 0.80))
            s.dot(p, 2.3, (0.95, 0.72, 0.12))
            s.dot(p, 0.9, (0.45, 0.26, 0.10))


def lavender(s):
    for points, size in (([(150, 386), (146, 280), (128, 170), (112, 60)], 1.0),
                         ([(152, 386), (166, 290), (188, 190), (206, 92)], 0.92),
                         ([(148, 386), (142, 300), (158, 200), (158, 112)], 0.8)):
        path = s.stem(points, 2.8, 1.4, (0.52, 0.55, 0.37))
        total = len(path)
        for row in range(11):
            at = path[total - 1 - int(row * total * 0.033)]
            for side in (-1, 1, 0):
                if side == 0 and row % 2:
                    continue
                grow = size * (0.55 + 0.45 * min(1, (row + 1) / 4))
                angle = side * s.rng.uniform(24, 52) + s.rng.uniform(-8, 8)
                base = (at[0] + side * 2.5, at[1] + s.rng.uniform(-3, 4))
                s.petal(base, angle, 19 * grow, 9.5 * grow, (0.33, 0.25, 0.47), (0.55, 0.45, 0.70),
                        shape="point", veins=2, alpha=0.96, brown=0.3)
                if s.rng.uniform() < 0.45:
                    r = math.radians(angle)
                    tip = (base[0] + math.sin(r) * 17 * grow, base[1] - math.cos(r) * 17 * grow)
                    for a in (-40, 30):
                        s.petal(tip, angle + a, 9 * grow, 6.5 * grow, (0.52, 0.38, 0.72), (0.72, 0.60, 0.88),
                                veins=1, alpha=0.85)
    for y, a, l in ((372, -30, 96), (366, 26, 108), (336, -20, 82), (330, 34, 70), (300, -36, 56), (306, 14, 76)):
        s.leaf((148 + s.rng.uniform(-4, 4), y), a, l, 8, (0.56, 0.60, 0.45), curve=0.09 if a > 0 else -0.09)


def primrose(s):
    """Evening primrose."""
    path = s.stem([(140, 386), (148, 290), (138, 190), (156, 96), (164, 70)], 4.4, 1.6, (0.56, 0.42, 0.24))
    for f, a, l in ((0.08, -60, 82), (0.16, 56, 74), (0.28, -46, 62), (0.40, 50, 58), (0.62, -40, 46),
                    (0.74, 42, 36)):
        s.leaf(tuple(path[int(len(path) * f)]), a, l, l * 0.2, SAGE, curve=0.07 if a > 0 else -0.07)

    def open_flower(at, size, squash, turn):
        whorl(s, at, 4, 58 * size, 66 * size, (0.95, 0.74, 0.16), (0.99, 0.89, 0.42), turn=turn, squash=squash,
              jitter=6, shape="fan", notch=0.13, veins=6, alpha=0.86, brown=0.4, vein_tone=(0.82, 0.55, 0.08))
        for k in range(8):
            r = math.radians(k * 45 + turn)
            p = (at[0] + math.cos(r) * 17 * size, at[1] + math.sin(r) * 17 * size * squash)
            s.stem([at, p], 1.1, 0.8, (0.86, 0.66, 0.14))
            s.dot(p, 2.4 * size, (0.90, 0.60, 0.05))
        s.dot(at, 4.5 * size, (0.78, 0.55, 0.10))

    s.stem([(147, 244), (116, 220), (100, 196)], 2.2, 1.6, (0.56, 0.46, 0.24))
    open_flower((100, 188), 0.94, 0.95, 40)
    open_flower((178, 122), 0.80, 0.76, 8)
    for p, a in (((164, 72), 8), ((154, 80), -26), ((172, 84), 34), ((146, 104), -40)):
        s.petal(p, a, 40, 10, (0.66, 0.56, 0.20), (0.88, 0.72, 0.26), shape="point", veins=2)


def flax(s):
    stems = ([(148, 386), (144, 280), (120, 190), (98, 108)], [(150, 386), (156, 284), (170, 190), (196, 130)],
             [(149, 340), (150, 250), (140, 150), (158, 72)], [(152, 320), (188, 262), (214, 234), (226, 204)])
    for points in stems:
        path = s.stem(points, 2.0, 0.9, (0.47, 0.50, 0.30))
        for i in range(8, len(path) - 8, 6):
            s.leaf(tuple(path[i]), (-1) ** (i // 6) * s.rng.uniform(16, 34), 26, 3.6, SAGE, ribs=1)
    for at, size, squash in (((97, 104), 1.0, 0.95), ((197, 126), 0.86, 0.72), ((160, 68), 0.66, 0.9)):
        whorl(s, at, 5, 38 * size, 40 * size, (0.27, 0.42, 0.78), (0.58, 0.72, 0.94), turn=17, squash=squash,
              shape="fan", veins=5, alpha=0.84, brown=0.3, vein_tone=(0.20, 0.30, 0.64),
              throat=((0.94, 0.90, 0.74), 0.20))
        stamens(s, at, 5 * size, 14, (0.95, 0.80, 0.28), 1.3)
    for at in ((226, 202), (134, 112), (84, 160), (214, 172)):
        s.stem([(at[0] - 6, at[1] + 26), at], 0.9, 0.7, (0.47, 0.50, 0.30))
        s.dot((at[0], at[1] - 4), 6, (0.62, 0.52, 0.28), squash=1.15)
        for a in (-30, 0, 30):
            s.leaf((at[0], at[1] + 3), a, 11, 4, SAGE, ribs=1)


def fern(s):
    spine = s.stem([(128, 386), (140, 300), (158, 200), (172, 110), (192, 46)], 3.6, 0.7, (0.42, 0.34, 0.16))
    n = len(spine)
    for k, i in enumerate(range(int(n * 0.10), n - 4, max(n // 17, 1))):
        t = i / n
        length = 92 * math.sin(math.pi * (t * 0.78 + 0.12)) * (1 - t * 0.35)
        for side in (-1, 1):
            base = spine[min(i + (3 if side > 0 else 0), n - 1)]
            angle = side * (66 - t * 24) + 9
            r = math.radians(angle)
            s.stem([tuple(base), (base[0] + math.sin(r) * length * 0.9, base[1] - math.cos(r) * length * 0.9)],
                   1.1, 0.5, (0.42, 0.40, 0.18))
            count = max(int(length / 8), 2)
            for j in range(count):
                u = (j + 0.4) / count
                p = (base[0] + math.sin(r) * length * u, base[1] - math.cos(r) * length * u)
                size = 17 * (1 - u * 0.65) * (1 - t * 0.3)
                for w in (-1, 1):
                    s.leaf(p, angle + w * 58, size, size * 0.52, (0.36, 0.45, 0.20), serrate=0.1, brown=0.3,
                           ribs=2)
    s.leaf(tuple(spine[-4]), 14, 26, 9, (0.36, 0.45, 0.20))


# name, maker, what the label says in hand
PLANTS = (
    ("cosmos", cosmos, "cosmos", "by the back fence"),
    ("harebell", harebell, "harebell", "from the windy path"),
    ("pansy", pansy, "viola", "between two paving stones"),
    ("poppy", poppy, "field poppy", "lost a petal in the press"),
    ("daisy", daisy, "oxeye daisy", "a whole armful"),
    ("lace", lace, "Queen Anne's lace", "roadside, after rain"),
    ("forgetmenot", forget_me_not, "forget-me-not", "down by the stream"),
    ("lavender", lavender, "lavender", "still smells of July"),
    ("primrose", primrose, "evening primrose", "opens at dusk"),
    ("flax", flax, "blue flax", "what the linnet eats"),
    ("fern", fern, "fern", "off the shady wall"),
)


# ---- small sprigs, for a game without a picture: drawn on 160 x 170 ----

def _sprig_stem(s, colour=STEM):
    return s.stem([(72, 168), (80, 120), (74, 80), (84, 44)], 2.6, 1.0, colour)


def sprig_blue(s):
    path = _sprig_stem(s)
    for a, f in ((-46, 0.2), (44, 0.42), (-36, 0.62)):
        s.leaf(tuple(path[int(len(path) * f)]), a, 40, 11, SAGE)
    for p in ((84, 42), (62, 62), (106, 66), (92, 90)):
        s.stem([tuple(path[int(len(path) * 0.6)]), p], 1.0, 0.7, STEM)
        for k in range(5):
            s.petal(p, k * 72 + p[0], 17, 16, (0.28, 0.45, 0.82), (0.58, 0.72, 0.95), veins=2, brown=0.2)
        s.dot(p, 3.6, (0.96, 0.76, 0.16))


def sprig_daisy(s):
    path = _sprig_stem(s)
    s.leaf(tuple(path[14]), -48, 48, 13, DEEP, serrate=0.3)
    s.leaf(tuple(path[30]), 42, 36, 10, DEEP, serrate=0.3)
    whorl(s, (84, 48), 19, 36, 9, (0.88, 0.84, 0.70), (0.99, 0.98, 0.93), squash=0.9, shape="strap", veins=1.6,
          brown=0.45, vein_tone=(0.62, 0.60, 0.46))
    stamens(s, (84, 48), 10, 90, (0.97, 0.74, 0.08), 1.4)


def sprig_pink(s):
    path = _sprig_stem(s)
    for a, f in ((-52, 0.25), (50, 0.35), (-34, 0.55)):
        s.leaf(tuple(path[int(len(path) * f)]), a, 34, 9, OLIVE)
    whorl(s, (84, 46), 5, 40, 42, (0.72, 0.22, 0.44), (0.95, 0.62, 0.72), turn=14, shape="fan", veins=5,
          notch=0.06, alpha=0.88, throat=((0.55, 0.10, 0.28), 0.3))
    stamens(s, (84, 46), 7, 24, (0.95, 0.78, 0.20), 1.4)
    s.stem([tuple(path[40]), (112, 72), (116, 58)], 1.2, 0.8, STEM)
    s.petal((116, 62), 10, 24, 12, (0.70, 0.18, 0.42), (0.90, 0.50, 0.66), shape="point")


def sprig_yellow(s):
    path = _sprig_stem(s)
    s.leaf(tuple(path[18]), 46, 52, 8, SAGE, curve=0.08)
    s.leaf(tuple(path[8]), -40, 60, 8, SAGE, curve=-0.08)
    for at, size, stem_at in (((84, 44), 1.0, 70), ((54, 76), 0.72, 38), ((112, 84), 0.66, 30)):
        s.stem([tuple(path[min(stem_at, len(path) - 1)]), at], 1.2, 0.8, STEM)
        whorl(s, at, 5, 24 * size, 25 * size, (0.93, 0.68, 0.06), (0.99, 0.87, 0.28), turn=size * 100,
              veins=4, alpha=0.93, vein_tone=(0.80, 0.52, 0.02))
        stamens(s, at, 6 * size, 26, (0.86, 0.55, 0.04), 1.2)


def sprig_fern(s):
    spine = s.stem([(70, 168), (78, 120), (86, 70), (100, 22)], 2.2, 0.6, (0.42, 0.36, 0.16))
    n = len(spine)
    for i in range(8, n - 3, 6):
        t = i / n
        for side in (-1, 1):
            s.leaf(tuple(spine[i]), side * (62 - 20 * t) + 12, 44 * (1 - t * 0.75), 11 * (1 - t * 0.5),
                   (0.38, 0.47, 0.22), serrate=0.35, ribs=4)


def sprig_lilac(s):
    path = _sprig_stem(s, (0.52, 0.55, 0.37))
    for row in range(10):
        at = path[len(path) - 1 - row * 3]
        for side in (-1, 1):
            s.petal((at[0] + side * 2, at[1]), side * s.rng.uniform(26, 50), 17, 9, (0.38, 0.27, 0.52),
                    (0.66, 0.54, 0.80), shape="point", veins=2)
    s.leaf((76, 150), -34, 62, 8, (0.56, 0.60, 0.45), curve=-0.1)
    s.leaf((78, 140), 30, 56, 8, (0.56, 0.60, 0.45), curve=0.1)


def sprig_leaves(s):
    path = _sprig_stem(s, (0.48, 0.30, 0.20))
    tints = ((0.70, 0.34, 0.14), (0.78, 0.52, 0.14), (0.56, 0.22, 0.14), (0.66, 0.46, 0.18), (0.48, 0.48, 0.20))
    for k, f in enumerate((0.3, 0.45, 0.62, 0.8, 0.97)):
        s.leaf(tuple(path[int((len(path) - 1) * f)]), (-52, 48, -38, 36, 8)[k], 56 - k * 4, 30 - k * 2,
               tints[k], serrate=0.14, brown=0.5, ribs=5)


def sprig_red(s):
    s.stem([(70, 168), (84, 120), (72, 84), (80, 56)], 2.4, 1.6, OLIVE)
    s.leaf((80, 130), -50, 46, 12, SAGE, serrate=0.5)
    s.leaf((78, 108), 54, 38, 10, SAGE, serrate=0.5)
    s.petal((80, 52), 2, 40, 54, (0.50, 0.03, 0.06), (0.76, 0.15, 0.10), shape="fan", veins=8, alpha=0.82,
            ruffle=0.08, brown=0.6)
    for angle, l, w in ((-54, 46, 56), (56, 44, 52), (184, 38, 56)):
        s.petal((80, 52), angle, l, w, (0.64, 0.06, 0.06), (0.91, 0.28, 0.13), shape="fan", veins=8,
                alpha=0.82, ruffle=0.08, throat=((0.15, 0.04, 0.10), 0.3))
    stamens(s, (80, 52), 11, 34, (0.16, 0.08, 0.16), 1.6)
    s.dot((80, 52), 4.5, (0.46, 0.46, 0.30))


SPRIGS = (sprig_blue, sprig_daisy, sprig_pink, sprig_yellow, sprig_fern, sprig_lilac, sprig_leaves, sprig_red)


def plant(index):
    s = Sheet(300, 390, 100 + index)
    PLANTS[index][1](s)
    return s.done(300, 390)


def sprig(index):
    s = Sheet(160, 170, 300 + index)
    SPRIGS[index](s)
    return s.done(208, 221)


if __name__ == "__main__":
    # a contact sheet on cream paper, to look at
    import sys

    paper = np.array([0.965, 0.945, 0.905], np.float32)
    sheet = np.ones((390 * 2 + 170, 300 * 6, 3), np.float32) * paper
    for i in range(len(PLANTS)):
        rgb, a = plant(i)
        y, x = i // 6 * 390, i % 6 * 300
        sheet[y:y + 390, x:x + 300] = rgb * a[..., None] + sheet[y:y + 390, x:x + 300] * (1 - a[..., None])
    for i in range(len(SPRIGS)):
        rgb, a = sprig(i)
        x = i * 225
        sheet[729:950, x:x + 208] = rgb * a[..., None] + sheet[729:950, x:x + 208] * (1 - a[..., None])
    Image.fromarray((sheet * 255).astype(np.uint8)).save(sys.argv[1])
