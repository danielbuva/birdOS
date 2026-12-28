#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""nightjar's modelled things: low-polygon meshes with painted textures, shading
baked into them and posed loops. All shapes and pictures are our own.

usage: generate-models.py OUT [--sheet PNG]     OUT gets models.nj
Needs Pillow and numpy.

models.nj, little endian: "NJM1", u32 count, count u32 offsets. A model:
u16 vertices, u16 triangles, u8 poses, u8 0, u16 loop in ms; 256 u32 colors;
128x192 bytes of texture; per pose two bytes, where a screen's picture is moved
to; per vertex u8 u, v, screen, 0; per triangle three u16; per pose and vertex
i16 x, y, z (1/64) and i8 nx, ny, nz, 0. y is down, z is toward the viewer."""
import math
import pathlib
import random
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TEX, TALL, BIG = 128, 192, 4          # the texture, and how much larger it is painted
POSES = 12


# ---- shapes: each face is (corner points, a chart name) ----

def rot(axis, turns):
    a = turns * 2 * math.pi
    c, s = math.cos(a), math.sin(a)
    return np.array({"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
                     "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis])


class Part:
    def __init__(self, name, faces, at=(0, 0, 0), turn=(), screen=False):
        self.name, self.at, self.screen = name, np.array(at, float), screen
        m = np.eye(3)
        for axis, turns in turn:
            m = rot(axis, turns) @ m
        self.faces = [(np.array(p, float) @ m.T + self.at, chart) for p, chart in faces]


def box(w, h, d, chamfer, charts):
    """Half sizes. charts: a dict for front back left right top bottom edge."""
    c = min(chamfer, w, h, d)
    half = (w, h, d)

    def point(corner, axis):
        # the corner, pulled in by the chamfer on the two other axes
        return [corner[i] * (half[i] if i == axis else half[i] - c) for i in range(3)]

    out = []
    names = {(0, 1): "right", (0, -1): "left", (1, 1): "bottom", (1, -1): "top", (2, 1): "front", (2, -1): "back"}
    for axis in range(3):
        for sign in (1, -1):
            i, j = [k for k in range(3) if k != axis]
            ring = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                corner = [0, 0, 0]
                corner[axis], corner[i], corner[j] = sign, a, b
                ring.append(point(corner, axis))
            out.append((ring, charts.get(names[axis, sign], charts["edge"])))
    if c > 0:
        for axis in range(3):  # edges run along this axis
            i, j = [k for k in range(3) if k != axis]
            for a in (-1, 1):
                for b in (-1, 1):
                    ring = []
                    for end, face in ((-1, i), (1, i), (1, j), (-1, j)):
                        corner = [0, 0, 0]
                        corner[axis], corner[i], corner[j] = end, a, b
                        ring.append(point(corner, face))
                    out.append((ring, charts["edge"]))
        for x in (-1, 1):
            for y in (-1, 1):
                for z in (-1, 1):
                    out.append(([point((x, y, z), k) for k in range(3)], charts["edge"]))
    return outward(out)


def outward(faces):
    """Every face of a convex shape wound so that it looks away from the middle."""
    middle = np.mean([p for ring, _ in faces for p in ring], axis=0)
    out = []
    for ring, chart in faces:
        p = np.array(ring, float)
        n = sum(np.cross(p[k], p[(k + 1) % len(p)]) for k in range(len(p)))
        out.append((ring if np.dot(n, p.mean(axis=0) - middle) > 0 else ring[::-1], chart))
    return out


def cylinder(r, half, sides, side, cap, r2=None, axis="y", under=None):
    """A drum on an axis, its far end of radius r2."""
    r2 = r if r2 is None else r2

    def at(radius, along, k):
        a = 2 * math.pi * k / sides
        u, v = radius * math.cos(a), radius * math.sin(a)
        return {"y": [u, along, v], "z": [u, v, along], "x": [along, u, v]}[axis]

    faces = [([at(r, -half, k) for k in range(sides)], cap),
             ([at(r2, half, k) for k in range(sides)], under or cap)]
    for k in range(sides):
        faces.append(([at(r, -half, k), at(r, -half, k + 1), at(r2, half, k + 1), at(r2, half, k)], side))
    return outward(faces)


def prism(outline, half, side, cap, chamfer=1.5):
    """A side view (z, y pairs, convex) pushed to both sides along x."""
    mid = np.mean(outline, axis=0)
    inner = [mid + (np.array(p) - mid) * (1 - chamfer / max(1.0, np.linalg.norm(np.array(p) - mid))) for p in outline]
    faces = [([[-half, p[1], p[0]] for p in inner], cap), ([[half, p[1], p[0]] for p in inner], cap)]
    n = len(outline)
    for k in range(n):
        a, b = outline[k], outline[(k + 1) % n]
        ia, ib = inner[k], inner[(k + 1) % n]
        faces.append(([[-half + chamfer, a[1], a[0]], [half - chamfer, a[1], a[0]],
                       [half - chamfer, b[1], b[0]], [-half + chamfer, b[1], b[0]]], side))
        for x, xi in ((-half + chamfer, -half), (half - chamfer, half)):
            faces.append(([[x, a[1], a[0]], [x, b[1], b[0]], [xi, ib[1], ib[0]], [xi, ia[1], ia[0]]], side))
    return outward(faces)


def quad(w, h, chart):
    return [([[-w, -h, 0], [w, -h, 0], [w, h, 0], [-w, h, 0]], chart)]


# ---- paint ----

def shade(color, k):
    return tuple(max(0, min(255, int(c * k))) for c in color)


class Chart:
    """A flat picture some faces wear: its pixels on the texture, and what is painted."""

    def __init__(self, color, w=4, h=4, paint=None, gloss=0.0):
        self.color, self.w, self.h, self.paint = color, w, h, paint

    def picture(self, rng):
        w, h = self.w * BIG, self.h * BIG
        im = Image.new("RGB", (w, h), self.color)
        d = ImageDraw.Draw(im)
        if self.w > 6 and self.h > 6:  # light from above, and a worn lit edge
            for y in range(h):
                d.line((0, y, w, y), fill=shade(self.color, 1.10 - 0.22 * y / h))
        if self.paint:
            self.paint(d, w, h, rng)
        if self.w > 10 and self.h > 10:
            d.rectangle((0, 0, w - 1, h - 1), outline=shade(self.color, 1.08), width=BIG)
        # grain, grime and a few scratches
        a = np.asarray(im, float)
        noise = np.array(Image.effect_noise((max(1, w // 6), max(1, h // 6)), 42).resize((w, h), Image.BICUBIC), float)
        fine = np.array(Image.effect_noise((w, h), 30), float)
        a *= (1 + (noise[..., None] - 128) / 2600 + (fine[..., None] - 128) / 4000)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for _ in range(self.w * self.h // 900):
            x, y = rng.randrange(w), rng.randrange(h)
            d.line((x, y, x + rng.randrange(-14, 15), y + rng.randrange(-4, 5)), fill=shade(self.color, 1.14))
        return im.resize((self.w, self.h), Image.LANCZOS)


def pack(charts):
    """Shelves, the tallest first. Returns each chart's corner."""
    at, x, y, row = {}, 0, 0, 0
    for name in sorted(charts, key=lambda n: (-charts[n].h, n)):
        c = charts[name]
        if x + c.w + 1 > TEX:
            x, y, row = 0, y + row + 1, 0
        if y + c.h > TALL:
            raise SystemExit(f"texture full at {name}")
        at[name] = (x, y)
        x, row = x + c.w + 1, max(row, c.h)
    return at


def flat_uv(ring):
    """Where a face's corners fall on its chart, 0 to 1, seen from outside."""
    p = np.array(ring, float)
    n = sum(np.cross(p[k], p[(k + 1) % len(p)]) for k in range(len(p)))
    n /= np.linalg.norm(n) or 1
    up = np.array([0, -1, 0.0]) if abs(n[1]) < 0.8 else np.array([0, 0, -1.0 if n[1] < 0 else 1.0])
    down = -(up - n * np.dot(up, n))
    down /= np.linalg.norm(down)
    right = np.cross(down, n)
    right /= np.linalg.norm(right)
    if np.dot(np.cross(right, down), n) < 0:
        right = -right
    u, v = p @ right, p @ down
    return np.stack([(u - u.min()) / max(1e-6, np.ptp(u)), (v - v.min()) / max(1e-6, np.ptp(v))], axis=1)


# ---- shade baked into the texture ----

def occlusion(tris, points, normals, rays=40, reach=26.0):
    """For each point, how much of the sky above it is open."""
    rng = np.random.default_rng(7)
    d = rng.normal(size=(rays, 3))
    d /= np.linalg.norm(d, axis=1)[:, None]
    a, e1, e2 = tris[:, 0], tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]
    open_ = np.ones(len(points))
    for start in range(0, len(points), 96):
        p, n = points[start:start + 96], normals[start:start + 96]
        dirs = np.where((n @ d.T)[..., None] < 0, -d[None], d[None])      # points x rays x 3
        o = p + n * 0.6
        s = o[:, None, :] - a[None]                                       # points x tris x 3
        q = np.cross(s, e1[None])
        h = np.cross(dirs[:, :, None, :], e2[None, None])                 # points x rays x tris x 3
        det = np.einsum("prtk,tk->prt", h, e1)
        inv = 1.0 / np.where(np.abs(det) < 1e-9, 1e-9, det)
        u = np.einsum("prtk,ptk->prt", h, s) * inv
        v = np.einsum("prk,ptk->prt", dirs, q) * inv
        t = np.einsum("ptk,tk->pt", q, e2)[:, None, :] * inv
        hit = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < reach)
        near = np.where(hit, 1 - t / reach, 0).max(axis=2)
        open_[start:start + 96] = 1 - near.mean(axis=1) * 1.5
    return np.clip(open_, 0.25, 1)


# ---- a model ----

def tube(points, half, chart):
    """A cord: one square tube along its points."""
    p = [np.array(q, float) for q in points]
    rings = []
    for k, q in enumerate(p):
        along = p[min(k + 1, len(p) - 1)] - p[max(k - 1, 0)]
        along /= np.linalg.norm(along)
        side = np.cross(along, (0, 0, 1.0) if abs(along[2]) < .9 else (0, 1.0, 0))
        side /= np.linalg.norm(side)
        up = np.cross(side, along)
        rings.append([q + side * half, q + up * half, q - side * half, q - up * half])
    faces = []
    for a, b in zip(rings, rings[1:]):
        for k in range(4):
            faces.append(([a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]], chart))
    return faces


class Model:
    def __init__(self, name, loop_ms, charts, parts, pose, screen_frames=None):
        self.name, self.loop, self.charts, self.parts = name, loop_ms, charts, parts
        self.pose = pose                       # (part name, 0..1) -> (3x3, shift)
        self.frames = screen_frames or (lambda k: (0, 0))

    def build(self):
        rng = random.Random(self.name)
        random.seed(self.name)
        at = pack(self.charts)
        atlas = Image.new("RGB", (TEX, TALL), (40, 40, 44))
        for name, chart in self.charts.items():
            im = chart.picture(rng)
            x, y = at[name]
            # a border of its own colour, so a neighbour never bleeds in
            atlas.paste(im.resize((chart.w + 2, chart.h + 2)), (x - 1, y - 1))
            atlas.paste(im, (x, y))
        verts, uvs, flags, tris, owner = [], [], [], [], []
        for part in self.parts:
            for ring, chart in part.faces:
                c = self.charts[chart]
                x, y = at[chart]
                uv = flat_uv(ring)
                first = len(verts)
                for point, (u, v) in zip(ring, uv):
                    verts.append(point)
                    uvs.append((int(round(x + 0.5 + u * (c.w - 1))), int(round(y + 0.5 + v * ((c.h // 4 if part.screen else c.h) - 1)))))
                    flags.append(1 if part.screen else 0)
                    owner.append(part.name)
                for k in range(1, len(ring) - 1):
                    tris.append((first, first + k, first + k + 1))
        verts = np.array(verts, float)
        self.bake(atlas, verts, uvs, tris, flags)
        poses = []
        for k in range(POSES):
            moved = verts.copy()
            normals = np.zeros_like(verts)
            for part in {o for o in owner}:
                m, shift = self.pose(part, k / POSES)
                pick = [i for i, o in enumerate(owner) if o == part]
                moved[pick] = verts[pick] @ m.T + shift
            m, shift = self.pose("", k / POSES)  # all of it
            moved = moved @ m.T + shift
            for a, b, c in tris:  # faces are flat: facets, as they were
                n = np.cross(moved[b] - moved[a], moved[c] - moved[a])
                for i in (a, b, c):
                    normals[i] += n
            normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1))[:, None]
            poses.append((moved, normals))
        colors = atlas.quantize(256, method=Image.MEDIANCUT, dither=Image.NONE)
        palette = colors.getpalette()[:768] + [0] * 768
        out = struct.pack("<HHBBH", len(verts), len(tris), POSES, 0, self.loop)
        out += b"".join(struct.pack("<BBBB", palette[i * 3 + 2], palette[i * 3 + 1], palette[i * 3], 0) for i in range(256))
        out += colors.tobytes()
        out += b"".join(struct.pack("<bb", *self.frames(k)) for k in range(POSES))
        out += b"".join(struct.pack("<BBBB", u, v, f, 0) for (u, v), f in zip(uvs, flags))
        out += b"".join(struct.pack("<HHH", *t) for t in tris)
        for moved, normals in poses:
            for p, n in zip(moved, normals):
                out += struct.pack("<hhhbbbB", *(int(round(v * 64)) for v in p), *(int(round(v * 127)) for v in n), 0)
        print(f"{self.name}: {len(verts)} vertices, {len(tris)} triangles", file=sys.stderr)
        return out, atlas

    def bake(self, atlas, verts, uvs, tris, flags):
        """Darkens each texel by how shut in its place on the model is."""
        px = np.asarray(atlas, float).copy()
        points, normals, texels = [], [], []
        seen = np.zeros((TALL, TEX), bool)
        shared = {}
        for part in self.parts:
            for _, chart in part.faces:
                shared[chart] = shared.get(chart, 0) + 1
        at = pack(self.charts)

        def own(u, v):
            for name, (x, y) in at.items():
                c = self.charts[name]
                if x <= u < x + c.w and y <= v < y + c.h:
                    return shared.get(name, 0) == 1
            return False
        for a, b, c in tris:
            if flags[a] or not own(*uvs[a]):
                continue
            tri = verts[[a, b, c]]
            n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
            if np.linalg.norm(n) < 1e-9:
                continue
            n /= np.linalg.norm(n)
            uv = np.array([uvs[a], uvs[b], uvs[c]], float)
            lo, hi = np.floor(uv.min(0)).astype(int), np.ceil(uv.max(0)).astype(int)
            m = np.array([uv[1] - uv[0], uv[2] - uv[0]]).T
            if abs(np.linalg.det(m)) < 1e-6:
                continue
            for y in range(max(0, lo[1]), min(TALL, hi[1] + 1)):
                for x in range(max(0, lo[0]), min(TEX, hi[0] + 1)):
                    s, t = np.linalg.solve(m, np.array([x, y], float) - uv[0])
                    if seen[y, x] or s < -0.15 or t < -0.15 or s + t > 1.15:
                        continue
                    seen[y, x] = True
                    s, t = min(max(s, 0), 1), min(max(t, 0), 1)
                    points.append(tri[0] + (tri[1] - tri[0]) * s + (tri[2] - tri[0]) * t)
                    normals.append(n)
                    texels.append((y, x))
        light = occlusion(verts[np.array(tris)], np.array(points), np.array(normals))
        k = np.ones((TALL, TEX))
        for (y, x), v in zip(texels, light):
            k[y, x] = v
        k = np.asarray(Image.fromarray((k * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6)), float) / 255
        out = px * (0.62 + 0.38 * k[..., None]) * np.array([1.0, 1.0, 1.0])
        atlas.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)))


def still():
    return np.eye(3), np.zeros(3)


def about(pivot, m, shift=(0, 0, 0)):
    pivot = np.array(pivot, float)
    return m, pivot - m @ pivot + np.array(shift, float)


def wave(t, turns=1, phase=0.0):
    return math.sin(2 * math.pi * (t * turns + phase))


def pulse(t, start, length):
    """0, then up and down again between start and start + length of the loop."""
    a = (t - start) % 1.0
    return math.sin(math.pi * a / length) if a < length else 0.0


# ---- the consoles, from photographs of the real ones: proportions, where the
# slots, lids, buttons and ports are, and the colors; no maker's marks ----

def slab(outline, back, front, fc, bc, sc, chamfer=1.6):
    """A flat shape (x, y pairs, convex) pushed from back to front in z."""
    o = np.array(outline, float)
    mid = o.mean(axis=0)
    inner = [mid + (p - mid) * (1 - chamfer / max(1.0, np.linalg.norm(p - mid))) for p in o]
    faces = [([[p[0], p[1], front] for p in inner], fc), ([[p[0], p[1], back] for p in inner], bc)]
    n = len(o)
    for k in range(n):
        a, b, ia, ib = o[k], o[(k + 1) % n], inner[k], inner[(k + 1) % n]
        faces.append(([[a[0], a[1], front - chamfer], [b[0], b[1], front - chamfer],
                       [b[0], b[1], back + chamfer], [a[0], a[1], back + chamfer]], sc))
        for z, zi in ((front - chamfer, front), (back + chamfer, back)):
            faces.append(([[a[0], a[1], z], [b[0], b[1], z], [ib[0], ib[1], zi], [ia[0], ia[1], zi]], sc))
    return outward(faces)


def rounded(x0, y0, x1, y1, radii, steps=2):
    """A rectangle's outline with its own radius at each corner, from top left."""
    out = []
    for (cx, cy, sx, sy, start), r in zip(((x0, y0, 1, 1, .5), (x1, y0, -1, 1, .75), (x1, y1, -1, -1, 0),
                                           (x0, y1, 1, -1, .25)), radii):
        for k in range(steps + 1):
            a = 2 * math.pi * (start + .25 * k / steps)
            out.append((cx + sx * r + r * math.cos(a), cy + sy * r + r * math.sin(a)))
    return out


def gameboy():
    body, lens, maroon, black = (224, 214, 192), (100, 102, 116), (158, 34, 82), (34, 34, 40)

    def front(d, w, h, rng):
        def r(x0, y0, x1, y1, fill, rad=(0, 0, 0, 0)):
            d.polygon(rounded(w * x0, h * y0, w * x1, h * y1, [w * q for q in rad], 5), fill=fill)
        d.line((0, h * .062, w, h * .062), fill=shade(body, .62), width=5)   # the slot's seam
        for x in (.09, .91):
            d.line((w * x, 0, w * x, h * .06), fill=shade(body, .62), width=4)
        r(.09, .09, .91, .50, lens, (.05, .05, .17, .05))
        d.rectangle((w * .25, h * .155, w * .75, h * .465), fill=(52, 58, 56))
        for y, col in ((.112, (170, 36, 90)), (.128, (48, 56, 140))):
            d.line((w * .13, h * y, w * .25, h * y), fill=col, width=5)
            d.line((w * .75, h * y, w * .87, h * y), fill=col, width=5)
        d.ellipse((w * .12, h * .235, w * .17, h * .265), fill=(236, 44, 44))
        x = w * .12
        for wide in (.16, .14, .09, .14):   # lettering where a name would be
            d.rectangle((x, h * .515, x + w * wide - 10, h * .552), fill=(46, 48, 130))
            x += w * wide
        for k in range(5):   # the speaker's slanted slots
            x, y = w * (.56 + k * .075), h * (.915 - k * .010)
            d.line((x, y, x + w * .075, y - h * .095), fill=shade(body, .52), width=7)

    def back(d, w, h, rng):
        d.rectangle((w * .16, h * .04, w * .84, h * .34), fill=shade(body, .70), outline=shade(body, .5), width=4)
        d.rectangle((w * .10, h * .52, w * .90, h * .96), outline=shade(body, .55), width=6)
        d.rectangle((w * .22, h * .12, w * .78, h * .28), fill=(214, 208, 190))
        for k in range(3):
            d.line((w * .28, h * (.16 + k * .04), w * .72, h * (.16 + k * .04)), fill=(70, 70, 80), width=4)

    def screen(d, w, h, rng):
        ink, mid_, paper = (44, 62, 40), (78, 98, 46), (126, 134, 52)
        for f in range(4):
            top, hh = h * f / 4, h / 4
            d.rectangle((0, top, w, top + hh), fill=paper)
            d.rectangle((0, top + hh * .76, w, top + hh), fill=mid_)
            for x in range(0, w + 24, 24):
                d.rectangle((x - f * 6, top + hh * .76, x - f * 6 + 12, top + hh * .86), fill=ink)
            hop = (0, 12, 18, 8)[f]
            x = w * .26
            d.rectangle((x, top + hh * .50 - hop, x + 20, top + hh * .76 - hop), fill=ink)
            d.rectangle((x + 3, top + hh * .34 - hop, x + 23, top + hh * .52 - hop), fill=ink)
            bx = w * (.80 - .11 * f)
            d.rectangle((bx, top + hh * .60, bx + 15, top + hh * .76), fill=ink)
            d.rectangle((w * .60 - f * 9, top + hh * .14, w * .60 + 28 - f * 9, top + hh * .24), fill=mid_)

    charts = {
        "front": Chart(body, 46, 76, front), "back": Chart(shade(body, .94), 30, 50, back),
        "side": Chart(shade(body, .90), 8, 8), "screen": Chart((126, 134, 52), 28, 100, screen),
        "black": Chart(black, 10, 10), "maroon": Chart(maroon, 14, 14), "rubber": Chart((74, 72, 82), 10, 6), "knob": Chart((214, 210, 200), 10, 6),
        "cart": Chart((120, 122, 132), 24, 12, lambda d, w, h, r: d.rectangle((w * .12, h * .3, w * .88, h), fill=(232, 184, 56))),
    }
    # 90 x 148 x 32 mm
    parts = [
        Part("body", slab(rounded(-30, -49, 30, 49, (3, 3, 22, 3), 4), -10, 10, "front", "back", "side")),
        Part("screen", quad(14.5, 14, "screen"), at=(0, -18.6, 10.4), screen=True),
        Part("cross", box(8, 2.8, 2.5, .8, {"front": "black", "edge": "black"}), at=(-16, 16, 11)),
        Part("cross", box(2.8, 8, 2.5, .8, {"front": "black", "edge": "black"}), at=(-16, 16, 11.2)),
        Part("a", cylinder(4.3, 2.5, 10, "maroon", "maroon", r2=3.7, axis="z"), at=(20, 12, 11)),
        Part("b", cylinder(4.3, 2.5, 10, "maroon", "maroon", r2=3.7, axis="z"), at=(7, 17, 11)),
        Part("select", box(6, 1.8, 1.6, .8, {"front": "rubber", "edge": "rubber"}), at=(-9, 31, 10.5),
             turn=(("z", -.075),)),
        Part("start", box(6, 1.8, 1.6, .8, {"front": "rubber", "edge": "rubber"}), at=(6, 31, 10.5),
             turn=(("z", -.07),)),
        Part("switch", box(6, 1.2, 3, .5, {"edge": "knob", "top": "knob", "front": "knob"}), at=(-15, -49.4, 3)),
        Part("cart", box(19, 8, 5, 1, {"front": "cart", "back": "cart", "edge": "side"}), at=(0, -45.5, -5)),
    ]

    def pose(name, t):
        if name == "a":
            return about((0, 0, 0), np.eye(3), (0, 0, -3 * max(pulse(t, .10, .12), pulse(t, .58, .12))))
        if name == "b":
            return about((0, 0, 0), np.eye(3), (0, 0, -3 * pulse(t, .34, .12)))
        if name == "cross":
            return about((-16, 16, 9), rot("y", .035 * wave(t, 2)) @ rot("x", .035 * wave(t, 3)))
        if name == "cart":  # the game is pushed up and drops home
            return about((0, 0, 0), np.eye(3), (0, -9 * pulse(t, .62, .30), 0))
        if name == "":
            hop = pulse(t, .60, .22)
            if hop == 0:
                return about((0, 49, 0), rot("y", .045 * wave(t, 1)), (0, -2.5 * (1 + wave(t, 2)), 0))
            squash = 1 + .06 * hop - .05 * (pulse(t, .52, .10) + pulse(t, .82, .12))
            return about((0, 49, 0), np.diag([1 / math.sqrt(squash), squash, 1]), (0, -8 * hop, 0))
        return still()

    return Model("gameboy", 2600, charts, parts, pose, lambda k: (0, (k // 3 % 4) * 25))


def playstation():
    grey, dark = (178, 180, 184), (62, 64, 72)

    def top(d, w, h, rng):
        cx, cy, r = w * .5, h * .44, w * .30
        d.ellipse((cx - r * 1.1, cy - r * 1.1, cx + r * 1.1, cy + r * 1.1), fill=shade(grey, .72))
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=shade(grey, .9))
        for x0 in (.02, .83):  # the slats at the back corners
            for k in range(6):
                y = h * (.05 + k * .045)
                d.line((w * x0, y, w * (x0 + .15), y), fill=shade(grey, .55), width=6)
        d.line((w * .02, h * .36, w * .17, h * .36), fill=shade(grey, .7), width=4)
        d.line((w * .83, h * .36, w * .98, h * .36), fill=shade(grey, .7), width=4)
        for x, y, rr in ((.14, .80, .085), (.86, .80, .085), (.12, .57, .045)):
            d.ellipse((w * x - w * rr, h * y - w * rr, w * x + w * rr, h * y + w * rr), fill=shade(grey, .68))

    def front(d, w, h, rng):
        d.line((0, h * .08, w, h * .08), fill=shade(grey, .6), width=5)
        for x in (.21, .56):  # a memory card's slot over each controller's port
            d.rectangle((w * x, h * .16, w * (x + .23), h * .40), fill=(30, 32, 40))
            d.rectangle((w * (x + .02), h * .50, w * (x + .21), h * .90), fill=shade(grey, .72))
            d.rounded_rectangle((w * (x + .035), h * .58, w * (x + .195), h * .84), 10, fill=(34, 36, 44))
            for k in range(5):
                d.ellipse((w * (x + .055 + k * .026), h * .67, w * (x + .068 + k * .026), h * .75), fill=(150, 150, 158))

    def side(d, w, h, rng):
        for k in range(9):
            x = w * (.08 + k * .05)
            d.line((x, h * .15, x, h * .72), fill=shade(grey, .55), width=6)

    def lid(d, w, h, rng):
        cx, cy = w / 2, h / 2
        d.ellipse((w * .06, h * .06, w * .94, h * .94), outline=shade(grey, .72), width=8)
        d.ellipse((w * .36, h * .36, w * .64, h * .64), outline=shade(grey, .8), width=4)
        d.line((w * .30, h * .24, w * .70, h * .24), fill=(92, 94, 104), width=6)  # where a name would be

    def under_lid(d, w, h, rng):
        d.ellipse((0, 0, w, h), fill=(128, 130, 138))
        d.ellipse((w * .38, h * .38, w * .62, h * .62), fill=(150, 154, 168))

    def disc(d, w, h, rng):
        d.ellipse((0, 0, w, h), fill=(186, 190, 200))
        d.pieslice((0, 0, w, h), 200, 236, fill=(236, 240, 250))
        d.pieslice((0, 0, w, h), 20, 50, fill=(226, 230, 244))
        d.ellipse((w * .34, h * .34, w * .66, h * .66), fill=(40, 42, 52))
        d.ellipse((w * .44, h * .44, w * .56, h * .56), fill=(150, 154, 166))

    def pad(d, w, h, rng):
        d.rectangle((w * .30, h * .48, w * .42, h * .62), fill=dark)
        d.polygon(((w * .58, h * .46), (w * .72, h * .55), (w * .58, h * .64)), fill=dark)
        d.line((w * .34, h * .22, w * .66, h * .22), fill=shade(grey, .55), width=5)

    def padl(d, w, h, rng):
        cx, cy = w * .5, h * .5
        d.ellipse((w * .08, h * .08, w * .92, h * .92), fill=shade(grey, .86))
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):   # four separate keys, pointed inward
            ax, ay = -dy, dx
            pts = [(cx + w * (dx * a + ax * b), cy + h * (dy * a + ay * b))
                   for a, b in ((.08, 0), (.18, -.10), (.34, -.10), (.34, .10), (.18, .10))]
            d.polygon(pts, fill=dark)

    def padr(d, w, h, rng):
        d.ellipse((w * .08, h * .08, w * .92, h * .92), fill=shade(grey, .86))
        for k, col in enumerate(((48, 200, 132), (240, 70, 80), (96, 140, 240), (232, 120, 196))):
            dx, dy = ((0, -1), (1, 0), (0, 1), (-1, 0))[k]
            x, y, r = w * (.5 + dx * .25), h * (.5 + dy * .25), w * .085
            d.ellipse((x - w * .13, y - h * .13, x + w * .13, y + h * .13), fill=shade(grey, .62))
            if k == 0:
                d.line((x, y - r, x + r, y + r * .7, x - r, y + r * .7, x, y - r), fill=col, width=8)
            elif k == 1:
                d.ellipse((x - r, y - r, x + r, y + r), outline=col, width=8)
            elif k == 2:
                d.line((x - r, y - r, x + r, y + r), fill=col, width=8)
                d.line((x - r, y + r, x + r, y - r), fill=col, width=8)
            else:
                d.rectangle((x - r * .85, y - r * .85, x + r * .85, y + r * .85), outline=col, width=8)

    charts = {
        "top": Chart(grey, 62, 44, top), "front": Chart(grey, 62, 15, front), "side": Chart(shade(grey, .95), 44, 15, side),
        "under": Chart(dark, 8, 8), "edge": Chart(shade(grey, .94), 6, 6), "lid": Chart(grey, 38, 38, lid),
        "inner": Chart((128, 130, 138), 30, 30, under_lid), "disc": Chart((190, 195, 212), 30, 30, disc),
        "button": Chart(shade(grey, .98), 10, 10), "pad": Chart(grey, 56, 30, pad), "padside": Chart(shade(grey, .86), 12, 12),
        "cord": Chart((52, 54, 62), 6, 6), "black": Chart((32, 34, 42), 6, 6),
        "padl": Chart(grey, 30, 30, padl), "padr": Chart(grey, 30, 30, padr),
    }
    # 270 x 60 x 188 mm
    parts = [
        Part("body", box(50, 10.5, 35, 3, {"front": "front", "back": "side", "left": "side", "right": "side",
                                            "top": "top", "bottom": "under", "edge": "edge"}), at=(0, 6, -10)),
        Part("disc", cylinder(20, .8, 14, "disc", "disc", axis="y"), at=(0, -5.5, -14)),
        Part("hub", cylinder(3.5, 2, 8, "black", "black"), at=(0, -6, -14)),
        Part("lid", cylinder(28, 2.2, 16, "edge", "lid", axis="y", under="inner"), at=(0, -7.5, -14)),
        Part("power", cylinder(9.4, 1.8, 10, "button", "button", axis="y"), at=(-36, -6, 11)),
        Part("open", cylinder(9.4, 1.8, 10, "button", "button", axis="y"), at=(36, -6, 11)),
        Part("reset", cylinder(3.6, 1.4, 10, "button", "button", axis="y"), at=(-37, -5.5, -5)),
    ]
    # its pad on a cord, lying in front
    tilt = (("x", -.035),)
    parts.append(Part("pad", slab(rounded(-17, -8, 17, 5, (2, 2, 2, 2)), -3, 2, "pad", "padside", "padside", 1.2),
                      at=(0, 24, 40), turn=tilt))
    for side_, face in ((-1, "padl"), (1, "padr")):
        lobe = rounded(-11.5, -11.5, 11.5, 11.5, (11.2,) * 4)
        parts.append(Part("pad", slab(lobe, -3.5, 3, face, "padside", "padside", 1.4), at=(side_ * 20, 23, 41), turn=tilt))
        grip = rounded(-7.5, -4, 7.5, 24, (7, 7, 7.3, 7.3))
        parts.append(Part("pad", slab(grip, -4, 2, "padside", "padside", "padside", 2),
                          at=(side_ * 23, 29, 40), turn=(("z", side_ * -.07),) + tilt))
    parts.append(Part("cord", tube(((-21, 9, 25), (-21, 13, 32), (-17, 16, 36), (-9, 16, 38), (-2, 16, 39), (0, 19, 40)), 1.3, "cord")))

    def pose(name, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .84))) * 1.8))
        if name == "lid":  # hinged at the back
            return about((0, -8, -42), rot("x", .13 * opened))
        if name == "disc":
            return about((0, -5.5, -14), rot("y", t * 4))
        if name == "hub":
            return about((0, 0, 0), np.eye(3))
        if name == "pad":
            jig = pulse(t, .14, .2) + pulse(t, .66, .2)
            return about((0, 30, 40), rot("z", .03 * wave(t, 3) * jig), (0, -5 * jig, 0))
        if name == "open":
            return about((0, 0, 0), np.eye(3), (0, 1.4 * pulse(t, .02, .10), 0))
        return about((0, 16, 0), rot("y", .03 * wave(t, 1)))

    return Model("playstation", 3600, charts, parts, pose)


def nes():
    light, dark, black, red = (216, 208, 190), (138, 126, 134), (30, 30, 36), (196, 40, 46)

    def top(d, w, h, rng):
        for k in range(6):  # the ribs across the back
            y = h * (.05 + k * .048)
            d.line((w * .12, y, w * .66, y), fill=(84, 82, 90), width=7)
        d.line((w * .02, h * .47, w * .98, h * .47), fill=shade(light, .65), width=4)

    def flap(d, w, h, rng):  # the door's own front, with red where the name is
        d.rectangle((0, 0, w - 1, h - 1), outline=shade(light, .62), width=4)
        x = w * .14
        for wide in (.06, .04, .05, .04, .06, .05):   # lettering where a name would be
            d.rectangle((x, h * .50, x + w * wide * .72, h * .68), fill=red)
            x += w * wide
        d.line((w * .14, h * .80, w * .42, h * .80), fill=red, width=4)

    def upper(d, w, h, rng):
        d.rectangle((w * .06, h * .10, w * .66, h * .94), fill=(24, 24, 28))   # behind the door

    def front(d, w, h, rng):
        d.rectangle((0, 0, w, h * .10), fill=(70, 66, 76))
        d.rectangle((w * .72, 0, w * .90, h * .90), fill=black)
        for x in (.735, .815):  # two controller ports
            d.rounded_rectangle((w * x, h * .26, w * (x + .065), h * .80), 8, fill=(70, 70, 80))
            d.ellipse((w * x, h * .50, w * (x + .065), h * .90), fill=(70, 70, 80))
            for k in range(3):
                d.ellipse((w * (x + .008 + k * .017), h * .46, w * (x + .022 + k * .017), h * .60), fill=(150, 150, 160))
        d.rectangle((w * .09, h * .30, w * .50, h * .82), fill=shade(dark, .72))
        d.ellipse((w * .11, h * .48, w * .145, h * .62), fill=(244, 60, 50))

    def side(d, w, h, rng):
        d.rectangle((0, 0, w, h * .20), fill=light)
        for k in range(10):
            x = w * (.06 + k * .045)
            d.line((x, h * .30, x, h * .80), fill=shade(dark, .55), width=5)

    def pad(d, w, h, rng):
        d.rounded_rectangle((w * .05, h * .16, w * .95, h * .90), 14, fill=black)
        for y in (.28, .40, .52):
            d.rectangle((w * .37, h * y, w * .63, h * (y + .06)), fill=(150, 150, 156))
        cx, cy = w * .21, h * .56
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (0, 0)):
            d.rectangle((cx + dx * 14 - 7, cy + dy * 14 - 7, cx + dx * 14 + 7, cy + dy * 14 + 7), fill=(70, 70, 78))
        for x in (.42, .52):
            d.rounded_rectangle((w * x, h * .70, w * (x + .07), h * .78), 5, fill=(96, 96, 104))
        for x in (.71, .84):
            d.rectangle((w * (x - .055), h * .56, w * (x + .055), h * .80), fill=(206, 206, 200))
            d.ellipse((w * (x - .045), h * .575, w * (x + .045), h * .785), fill=red)

    charts = {
        "top": Chart(light, 60, 48, top), "front": Chart(dark, 60, 18, front), "side": Chart(dark, 48, 18, side),
        "upper": Chart(light, 60, 16, upper),
        "flap": Chart(light, 36, 14, flap), "light": Chart(light, 12, 12), "dark": Chart(dark, 10, 10),
        "black": Chart(black, 8, 8), "button": Chart((112, 106, 116), 12, 8, lambda d, w, h, r: d.line((w * .24, h * .5, w * .76, h * .5), fill=(216, 60, 66), width=5)),
        "pad": Chart(light, 48, 22, pad),
        "padside": Chart(shade(light, .88), 10, 10), "cord": Chart((48, 48, 54), 6, 6),
    }
    # 256 x 89 x 203 mm: a light top over a grey base
    stripe = [([[21, -17.8, -46], [37, -17.8, -46], [37, -17.8, 25], [21, -17.8, 25]], "black"),
              ([[21, -17.8, 25], [37, -17.8, 25], [37, -15.5, 27.6], [21, -15.5, 27.6]], "black"),
              ([[21, -15.5, 27.6], [37, -15.5, 27.6], [37, .5, 27.6], [21, .5, 27.6]], "black")]
    parts = [
        Part("stripe", stripe),
        Part("base", box(46, 9.5, 37, 3, {"front": "front", "back": "side", "left": "side", "right": "side",
                                          "top": "dark", "bottom": "dark", "edge": "dark"}), at=(0, 8, -10)),
        Part("top", box(47, 9, 38, 2.5, {"front": "upper", "top": "top", "bottom": "dark", "edge": "light",
                                         "back": "light", "left": "light", "right": "light"}), at=(0, -8.5, -10)),
        Part("flap", box(29, 8, 11, .8, {"front": "flap", "top": "light", "bottom": "black", "left": "light", "right": "light", "back": "black", "edge": "light"}), at=(-13, -9.5, 19)),
        Part("power", box(8.5, 4.6, 2, .8, {"front": "button", "edge": "button"}), at=(-23, 10, 29)),
        Part("reset", box(8.5, 4.6, 2, .8, {"front": "button", "edge": "button"}), at=(-5, 10, 29)),
    ]
    parts.append(Part("pad", box(27, 12.5, 3, 1.2, {"front": "pad", "back": "padside", "edge": "padside"}),
                      at=(2, 29, 40), turn=(("x", -.06),)))
    parts.append(Part("cord", tube(((14, 9, 28), (14, 13, 33), (10, 16, 37), (4, 16, 39), (2, 19, 40)), 1.3, "cord")))

    def pose(name, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .60))) * 1.8))
        if name == "flap":  # the door over the cartridge lifts on its back edge
            return about((-13, -17, 6), rot("x", .11 * opened))
        if name == "power":
            return about((0, 0, 0), np.eye(3), (0, 0, -2.2 * pulse(t, .72, .12)))
        if name == "reset":
            return about((0, 0, 0), np.eye(3), (0, 0, -2.2 * pulse(t, .86, .10)))
        if name == "pad":
            jig = pulse(t, .18, .2) + pulse(t, .70, .2)
            return about((2, 36, 40), rot("z", .035 * wave(t, 3) * jig), (0, -5 * jig, 0))
        return about((0, 16, 0), rot("y", .03 * wave(t, 1)))

    return Model("nes", 3400, charts, parts, pose)


# ---- the arcade cabinet: its side is its shape ----

def cabinet():
    blue, dark, yellow = (38, 66, 150), (28, 30, 44), (236, 188, 52)

    def side(d, w, h, rng):  # a comet down the side, ours
        d.polygon(((w * .1, h * .95), (w * .55, h * .2), (w * .75, h * .28)), fill=(214, 66, 52))
        d.polygon(((w * .2, h * .95), (w * .62, h * .24), (w * .72, h * .28)), fill=yellow)
        d.ellipse((w * .52, h * .12, w * .86, h * .34), fill=(246, 240, 220))
        for _ in range(26):
            x, y = rng.randrange(w), rng.randrange(h)
            d.ellipse((x, y, x + 6, y + 6), fill=(210, 224, 255))

    def front(d, w, h, rng):
        d.rectangle((w * .24, h * .12, w * .76, h * .78), fill=shade(dark, 1.3), outline=(150, 156, 176), width=5)
        for x in (.34, .58):
            d.rectangle((w * x, h * .24, w * (x + .08), h * .44), fill=(255, 140, 40))
            d.line((w * (x + .04), h * .27, w * (x + .04), h * .41), fill=(70, 20, 10), width=4)
        d.rectangle((w * .36, h * .56, w * .64, h * .70), fill=(70, 74, 90))

    def marquee(d, w, h, rng):
        d.rectangle((0, 0, w, h), fill=(250, 224, 120))
        d.polygon(((w * .08, h * .5), (w * .2, h * .1), (w * .32, h * .5), (w * .2, h * .9)), fill=(214, 58, 62))
        d.polygon(((w * .68, h * .5), (w * .8, h * .1), (w * .92, h * .5), (w * .8, h * .9)), fill=(214, 58, 62))
        for k, col in enumerate(((60, 90, 190), (60, 160, 110), (214, 58, 62), (110, 60, 170))):
            x = w * (.34 + k * .085)
            d.rectangle((x, h * .25, x + w * .06, h * .75), fill=col)

    def screen(d, w, h, rng):
        for f in range(4):
            top, hh = h * f / 4, h / 4
            d.rectangle((0, top, w, top + hh), fill=(14, 14, 44))
            for _ in range(10):
                x, y = rng.randrange(w), rng.randrange(int(hh))
                d.rectangle((x, top + y, x + 4, top + y + 4), fill=(190, 196, 240))
            for j in range(2):
                for i in range(4):
                    x = w * (.14 + i * .2) + (f % 2) * 10
                    y = top + hh * (.14 + j * .2)
                    d.rectangle((x, y, x + 16, y + 9), fill=((90, 220, 110), (240, 100, 180))[j])
                    d.rectangle((x + (f % 2) * 3, y + 9, x + 5 + (f % 2) * 3, y + 13), fill=(200, 230, 255))
            x = w * (.3, .45, .62, .45)[f]
            d.polygon(((x, top + hh * .86), (x + 13, top + hh * .66), (x + 26, top + hh * .86)), fill=(90, 190, 255))
            d.rectangle((x + 11, top + hh * (.56 - f * .08), x + 15, top + hh * (.64 - f * .08)), fill=(255, 244, 120))
        d.rectangle((0, 0, w - 1, h - 1), outline=(0, 0, 0), width=2)

    def panel(d, w, h, rng):
        d.rectangle((0, 0, w, h), fill=(52, 54, 72))
        d.line((0, h * .12, w, h * .12), fill=yellow, width=6)
        d.ellipse((w * .14, h * .3, w * .40, h * .8), fill=(26, 26, 36))
        for x, y in ((.60, .55), (.74, .45), (.87, .50)):
            d.ellipse((w * (x - .06), h * (y - .16), w * (x + .06), h * (y + .16)), fill=(20, 20, 30))

    def rear(d, w, h, rng):
        d.rectangle((w * .14, h * .12, w * .86, h * .88), outline=shade(blue, .5), width=6)
        for k in range(7):
            y = h * (.22 + k * .06)
            d.line((w * .26, y, w * .74, y), fill=(14, 16, 30), width=7)
        d.ellipse((w * .42, h * .70, w * .58, h * .82), fill=(186, 190, 204))

    charts = {
        "rear": Chart(shade(blue, .8), 28, 40, rear),
        "side": Chart(blue, 40, 80, side), "front": Chart(shade(blue, .9), 36, 34, front),
        "trim": Chart(dark, 12, 12), "marquee": Chart((250, 224, 120), 44, 16, marquee),
        "screen": Chart((14, 14, 44), 34, 112, screen), "panel": Chart((52, 54, 72), 44, 18, panel),
        "edge": Chart((200, 206, 220), 4, 4), "red": Chart((204, 40, 48), 12, 12), "yellow": Chart(yellow, 10, 10),
        "green": Chart((48, 168, 96), 10, 10), "steel": Chart((188, 194, 208), 6, 6),
    }
    # seen from the left: z toward the front, y down
    base = [(-20, 8), (20, 8), (20, 52), (-20, 52)]
    neck = [(-20, -30), (4, -30), (16, 8), (-20, 8)]
    head = [(-20, -54), (16, -54), (16, -37), (6, -30), (-20, -30)]
    parts = [
        Part("base", prism(base, 25, "trim", "side")),
        Part("neck", prism(neck, 25, "trim", "side")),
        Part("head", prism(head, 26, "trim", "side")),
        Part("front", quad(22, 20, "front"), at=(0, 31, 20.2)),
        Part("rear", quad(23, 20, "rear"), at=(0, 30, -20.2), turn=(("y", .5),)),
        Part("rear", quad(23, 18, "rear"), at=(0, -11, -20.2), turn=(("y", .5),)),
        Part("marquee", quad(23, 7.5, "marquee"), at=(0, -45.5, 16.3)),
        Part("screen", quad(19, 18, "screen"), at=(0, -11, 10.4), turn=(("x", .047),), screen=True),
        Part("panel", box(27, 3.5, 11, 1.5, {"top": "panel", "front": "trim", "edge": "edge"}), at=(0, 11, 22),
             turn=(("x", -.025),)),
        Part("stick", cylinder(1.8, 7, 6, "steel", "steel"), at=(-12, 2, 23)),
        Part("stick", cylinder(3, 3, 8, "red", "red", r2=6, axis="y"), at=(-12, -7, 23)),
        Part("stick", cylinder(6, 2.5, 8, "red", "red", r2=3, axis="y"), at=(-12, -11.5, 23)),
        Part("b1", cylinder(4, 2.5, 8, "yellow", "yellow"), at=(5, 8, 25)),
        Part("b2", cylinder(4, 2.5, 8, "green", "green"), at=(15, 7, 23)),
    ]

    def pose(name, t):
        if name == "stick":
            return about((-12, 9, 23), rot("z", .085 * wave(t, 3)) @ rot("x", .05 * wave(t, 2, .25)))
        if name == "b1":
            return about((0, 0, 0), np.eye(3), (0, 3 * max(pulse(t, .12, .1), pulse(t, .46, .1)), 0))
        if name == "b2":
            return about((0, 0, 0), np.eye(3), (0, 3 * max(pulse(t, .29, .1), pulse(t, .79, .1)), 0))
        if name == "":
            rock = pulse(t, .70, .28)
            squash = 1 + .045 * wave(t, 2) * rock
            return about((0, 52, 0), np.diag([1, squash, 1]), (0, -6 * rock, 0))
        return still()

    return Model("cabinet", 3000, charts, parts, pose, lambda k: (0, (k % 4) * 28))


MODELS = (gameboy, playstation, nes, cabinet)


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    np.random.seed(1)
    blobs, atlases = [], []
    for make in MODELS:
        blob, atlas = make().build()
        blobs.append(blob)
        atlases.append(atlas)
    at = 8 + 4 * len(blobs)
    head = struct.pack("<4sI", b"NJM1", len(blobs))
    for blob in blobs:
        head += struct.pack("<I", at)
        at += len(blob) + (-len(blob) % 4)
    (out / "models.nj").write_bytes(head + b"".join(b + b"\0" * (-len(b) % 4) for b in blobs))
    if "--sheet" in sys.argv:
        sheet = Image.new("RGB", (TEX * 4 * len(atlases), TALL * 4))
        for i, atlas in enumerate(atlases):
            sheet.paste(atlas.resize((TEX * 4, TALL * 4), Image.NEAREST), (i * TEX * 4, 0))
        sheet.save(sys.argv[sys.argv.index("--sheet") + 1])


if __name__ == "__main__":
    main()
