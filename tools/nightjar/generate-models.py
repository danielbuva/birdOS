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
    def __init__(self, name, faces, at=(0, 0, 0), turn=(), screen=False, smooth=False):
        self.name, self.at, self.screen = name, np.array(at, float), screen
        self.smooth = smooth                   # rounded: its faces share their normals
        m = np.eye(3)
        for axis, turns in turn:
            m = rot(axis, turns) @ m
        self.faces = [(np.array(f[0], float) @ m.T + self.at, *f[1:]) for f in faces]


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


def loft(path, broad, deep, chart, sides=10, cap=None):
    """A rounded limb: oval rings along a path in the x-y plane."""
    p = [np.array(q, float) for q in path]
    rings = []
    for k, q in enumerate(p):
        along = p[min(k + 1, len(p) - 1)] - p[max(k - 1, 0)]
        along /= np.linalg.norm(along)
        side = np.cross(along, (0, 0, 1.0))
        side /= np.linalg.norm(side)
        rings.append([q + side * broad[k] * math.cos(2 * math.pi * i / sides)
                      + np.array((0, 0, deep[k] * math.sin(2 * math.pi * i / sides))) for i in range(sides)])
    faces = []
    for a, b in zip(rings, rings[1:]):
        for i in range(sides):
            faces.append(([a[i], a[(i + 1) % sides], b[(i + 1) % sides], b[i]], chart))
    faces += [(rings[0][::-1], cap or chart), (rings[-1], cap or chart)]
    mid = np.mean(path, axis=0)
    out = []
    for ring, c in faces:   # outward from the nearest point of the path
        q = np.array(ring)
        m = q.mean(axis=0)
        near = min(p, key=lambda o: np.linalg.norm(o - m))
        n = sum(np.cross(q[k], q[(k + 1) % len(q)]) for k in range(len(q)))
        ref = m - near if np.linalg.norm(m - near) > 1e-3 else m - mid
        out.append((ring if np.dot(n, ref) > 0 else ring[::-1], c))
    return out


def dome(r, profile, side, face, sides=16):
    """A round end of a controller, turned about z: (z, share of r) from back to front."""
    rings = [[(r * k * math.cos(2 * math.pi * i / sides), r * k * math.sin(2 * math.pi * i / sides), z)
              for i in range(sides)] for z, k in profile]
    faces = [(rings[0], side), (rings[-1], face)]
    for a, b in zip(rings, rings[1:]):
        for i in range(sides):
            faces.append(([a[i], a[(i + 1) % sides], b[(i + 1) % sides], b[i]], side))
    return outward(faces)


def frustum(top, bottom, half, charts, edge):
    """A box whose underside is smaller: top and bottom are (half width, back z, front z)."""
    (wt, bt, ft), (wb, bb, fb) = top, bottom
    t = [(-wt, -half, bt), (wt, -half, bt), (wt, -half, ft), (-wt, -half, ft)]
    b = [(-wb, half, bb), (wb, half, bb), (wb, half, fb), (-wb, half, fb)]
    return outward([(t, charts["top"]), (b, charts["bottom"]),
                    ([t[3], t[2], b[2], b[3]], charts["front"]), ([t[1], t[0], b[0], b[1]], charts["back"]),
                    ([t[0], t[3], b[3], b[0]], charts["left"]), ([t[2], t[1], b[1], b[2]], charts["right"])])


def extrude(outline, back, front, face, side):
    """A flat thing with any outline: one picture across its whole front."""
    o = np.array(outline, float)
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(o, np.roll(o, -1, axis=0))) < 0:
        o = o[::-1]
    lo, size = o.min(axis=0), np.ptp(o, axis=0)

    def turns(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    left, ears = list(range(len(o))), []
    while len(left) > 2:        # cut one ear after another
        for k in range(len(left)):
            i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]
            a, b, c = o[i], o[j], o[l]
            if turns(a, b, c) <= 1e-9 or any(turns(a, b, o[q]) >= -1e-9 and turns(b, c, o[q]) >= -1e-9
                                             and turns(c, a, o[q]) >= -1e-9 for q in left if q not in (i, j, l)):
                continue
            ears.append((i, j, l))
            del left[k]
            break
        else:
            break
    faces = []
    for t in ears:
        faces.append(([[o[i][0], o[i][1], front] for i in t], face, (o[list(t)] - lo) / size))
        faces.append(([[o[i][0], o[i][1], back] for i in t[::-1]], side))
    for a, b in zip(o, np.roll(o, -1, axis=0)):
        faces.append(([[a[0], a[1], front], [a[0], a[1], back], [b[0], b[1], back], [b[0], b[1], front]], side))
    return faces


def hinged_lid():
    """A round lid, straight where it is hinged at the back (x, z)."""
    ring = [(28 * math.cos(math.radians(a)), 28 * math.sin(math.radians(a))) for a in range(-45, 226, 27)]
    ring += [(-20, -30), (20, -30)]
    top = [[x, -.3, z] for x, z in ring]
    under = [[x, .3, z] for x, z in ring]
    faces = [(top, "lid"), (under, "inner")]
    for k in range(len(ring)):
        a, b = k, (k + 1) % len(ring)
        faces.append(([top[a], top[b], under[b], under[a]], "edge"))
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


def lively(t, foot):
    """The whole object, over its loop: always about the upright."""
    crouch = pulse(t, .48, .10) + pulse(t, .72, .10)
    air = pulse(t, .57, .17)
    squash = 1 - .08 * crouch + .07 * air
    m = rot("y", .055 * wave(t, 1) + .03 * wave(t, 2) * air) @ np.diag([1 / math.sqrt(squash), squash, 1 / math.sqrt(squash)])
    return about((0, foot, 0), m, (0, -10 * air, 0))


class Model:
    def __init__(self, name, loop_ms, charts, parts, pose, screen_frames=None, foot=None):
        self.name, self.loop, self.charts, self.parts = name, loop_ms, charts, parts
        self.foot = foot                       # where it stands, if it hops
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
        weld, shared_at = [], {}               # vertices that share one normal
        for part in self.parts:
            for ring, chart, *mapped in part.faces:
                c = self.charts[chart]
                x, y = at[chart]
                uv = mapped[0] if mapped else flat_uv(ring)
                first = len(verts)
                for point, (u, v) in zip(ring, uv):
                    verts.append(point)
                    uvs.append((int(round(x + 0.5 + u * (c.w - 1))), int(round(y + 0.5 + v * ((c.h // 4 if part.screen else c.h) - 1)))))
                    flags.append(1 if part.screen else 0)
                    owner.append(part.name)
                    if part.smooth:
                        key = (id(part), chart, tuple(np.round(point, 2)))
                        weld.append(shared_at.setdefault(key, len(weld)))
                    else:
                        weld.append(len(weld))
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
            if self.foot is not None:
                m, shift = lively(k / POSES, self.foot)
                moved = moved @ m.T + shift
            for a, b, c in tris:  # faces are flat: facets, as they were
                n = np.cross(moved[b] - moved[a], moved[c] - moved[a])
                for i in (a, b, c):
                    normals[i] += n
            total = np.zeros_like(normals)
            np.add.at(total, weld, normals)
            normals = total[weld]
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
            for _, chart, *_ in part.faces:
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
        for wide in (.20, .34):   # lettering where a name would be
            d.rectangle((x, h * .515, x + w * wide - 10, h * .552), fill=(46, 48, 130))
            x += w * wide
        def px(x, y):      # from the model's own units
            return (w * (x + 30) / 60, h * (y + 49) / 98)

        for x0, y0, x1, y1 in ((-23, 13.8, -9, 18.2), (-18.2, 9, -13.8, 23)):
            d.rectangle((*px(x0, y0), *px(x1, y1)), fill=black)
        for x, y in ((20, 12), (7, 17)):
            d.ellipse((*px(x - 4.4, y - 4.4), *px(x + 4.4, y + 4.4)), fill=maroon)
        for x in (-9, 6):
            d.line((*px(x - 4, 32.8), *px(x + 4, 29.4)), fill=(74, 72, 82), width=16)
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
        Part("body", slab(rounded(-30, -49, 30, 49, (3, 3, 22, 3), 2), -10, 10, "front", "back", "side")),
        Part("screen", quad(14.5, 14, "screen"), at=(0, -18.6, 10.4), screen=True),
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
        return still()

    return Model("gameboy", 2600, charts, parts, pose, lambda k: (0, (k // 3 % 4) * 25), foot=49)


def playstation():
    grey, dark = (138, 143, 152), (48, 52, 62)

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
            d.ellipse((w * x - w * rr, h * y - w * rr, w * x + w * rr, h * y + w * rr), fill=shade(grey, 1.14), outline=shade(grey, .5), width=6)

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
        d.ellipse((0, 0, w, h), fill=(232, 234, 244))
        d.ellipse((w * .38, h * .38, w * .62, h * .62), fill=(150, 154, 168))

    def disc(d, w, h, rng):
        d.ellipse((0, 0, w, h), fill=(186, 190, 200))
        d.pieslice((0, 0, w, h), 200, 236, fill=(236, 240, 250))
        d.pieslice((0, 0, w, h), 20, 50, fill=(226, 230, 244))
        d.ellipse((w * .34, h * .34, w * .66, h * .66), fill=(40, 42, 52))
        d.ellipse((w * .44, h * .44, w * .56, h * .56), fill=(150, 154, 166))

    def pad(d, w, h, rng):
        def px(x, y):
            return (w * (x + 37) / 74, h * (y + 15.5) / 46)

        def box_(x0, y0, x1, y1, fill):
            d.rectangle((*px(x0, y0), *px(x1, y1)), fill=fill)

        def disc_(x, y, r, fill=None, outline=None):
            d.ellipse((*px(x - r, y - r), *px(x + r, y + r)), fill=fill, outline=outline, width=4)

        box_(-37, -15.5, 37, -11.5, shade(grey, .72))           # the shoulder buttons
        for x in (-20, 20):
            disc_(x, 0, 11.6, shade(grey, 1.12))
        for x0, y0, x1, y1 in ((-28.5, -2.8, -23, 2.8), (-17, -2.8, -11.5, 2.8), (-22.8, -8.5, -17.2, -3),
                               (-22.8, 3, -17.2, 8.5)):
            box_(x0, y0, x1, y1, dark)
        for x, y, col in ((20, -6.6, (70, 232, 168)), (26.6, 0, (255, 92, 96)), (20, 6.6, (130, 176, 255)),
                          (13.4, 0, (255, 140, 214))):
            disc_(x, y, 3.7, dark)
            disc_(x, y, 2.1, outline=col)
        box_(-7.5, -1.6, -2.5, 1.4, dark)
        d.polygon((px(2.5, -2), px(8, 0), px(2.5, 2)), fill=dark)

    charts = {
        "top": Chart(grey, 62, 44, top), "front": Chart(grey, 62, 15, front), "side": Chart(shade(grey, .95), 44, 15, side),
        "under": Chart(dark, 8, 8), "edge": Chart(shade(grey, .94), 6, 6), "lid": Chart(grey, 38, 38, lid),
        "inner": Chart((232, 234, 244), 30, 30, under_lid), "disc": Chart((190, 195, 212), 30, 30, disc),
        "button": Chart(shade(grey, .98), 10, 10), "pad": Chart(grey, 74, 46, pad), "padside": Chart(shade(grey, .86), 12, 12),
        "cord": Chart((52, 54, 62), 6, 6), "black": Chart((32, 34, 42), 6, 6),
            }
    # 270 x 60 x 188 mm
    parts = [
        Part("body", box(50, 10.5, 35, 3, {"front": "front", "back": "side", "left": "side", "right": "side",
                                            "top": "top", "bottom": "under", "edge": "edge"}), at=(0, 6, -10)),
        Part("disc", cylinder(20, .1, 10, "disc", "disc", axis="y"), at=(0, -4.62, -14)),
        Part("hub", cylinder(3.5, .15, 6, "black", "black"), at=(0, -4.66, -14)),
        Part("lid", hinged_lid(), at=(0, -5.02, -14)),
    ]
    # its pad on a cord, standing in front so that its face shows
    place = {"at": (0, 24, 42), "turn": (("x", -.02),)}
    def pad_(faces, **more):
        parts.append(Part("pad", faces, **place, **more))
    half = ((10, -8), (15, -15.5), (26, -15.5), (31.5, -8), (34, 2), (37, 20), (34.5, 26), (28.5, 26.5),
            (23, 19), (18, 12.5), (10.5, 8))
    outline = list(half) + [(-x, y) for x, y in half[::-1]]
    pad_(extrude(outline, -3.2, 3, "pad", "padside"))
    parts.append(Part("cord", tube(((-21, 9, 25), (-20, 12, 32), (-15, 13, 37), (-8, 13, 39), (-2, 14, 40), (0, 17.5, 41)), 1.3, "cord")))

    def pose(name, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .84))) * 1.8))
        if name == "lid":  # hinged at the back
            return about((0, -5, -44), rot("x", .14 * opened))
        if name == "disc":
            return about((0, -5.5, -14), rot("y", t * 4))
        if name == "hub":
            return about((0, 0, 0), np.eye(3))
        if name == "pad":
            jig = pulse(t, .14, .2) + pulse(t, .66, .2)
            return about((0, 30, 40), rot("z", .03 * wave(t, 3) * jig), (0, -5 * jig, 0))
        if name == "open":
            return about((0, 0, 0), np.eye(3), (0, 1.4 * pulse(t, .02, .10), 0))
        return still()

    return Model("playstation", 3600, charts, parts, pose, foot=16)


def nes():
    light, dark, black, red = (216, 208, 190), (138, 126, 134), (30, 30, 36), (196, 40, 46)

    def top(d, w, h, rng):
        for k in range(6):  # the ribs across the back
            y = h * (.07 + k * .056)
            d.line((w * .08, y, w * .66, y), fill=(84, 82, 90), width=8)
        d.line((w * .02, h * .48, w * .98, h * .48), fill=shade(light, .68), width=5)
        d.rectangle((w * .72, 0, w * .90, h), fill=(34, 34, 40))

    def upper(d, w, h, rng):
        d.rectangle((w * .72, 0, w * .90, h), fill=(34, 34, 40))
        d.rectangle((w * .12, h * .08, w * .66, h * .86), fill=shade(light, 1.03), outline=shade(light, .55), width=5)
        x = w * .17
        for wide in (.055, .035, .05, .035, .055, .045):   # lettering where a name would be
            d.rectangle((x, h * .34, x + w * wide * .74, h * .56), fill=red)
            x += w * wide
        d.line((w * .17, h * .70, w * .44, h * .70), fill=red, width=5)

    def side(d, w, h, rng):
        for k in range(10):
            x = w * (.08 + k * .045)
            d.line((x, h * .18, x, h * .72), fill=shade(dark, .6), width=6)

    def front(d, w, h, rng):
        d.rectangle((w * .72, 0, w * .90, h * .92), fill=(34, 34, 40))
        for x in (.738, .818):  # two controller ports
            d.rounded_rectangle((w * x, h * .28, w * (x + .064), h * .78), 14, fill=(70, 70, 80))
            for k in range(3):
                d.ellipse((w * (x + .008 + k * .017), h * .44, w * (x + .022 + k * .017), h * .58), fill=(160, 160, 170))
        d.rectangle((w * .14, h * .22, w * .56, h * .82), outline=shade(dark, .72), width=5)
        d.rectangle((w * .165, h * .46, w * .19, h * .60), fill=(214, 60, 50))
        for x in (.23, .39):    # Power and Reset
            d.rectangle((w * x, h * .34, w * (x + .13), h * .72), fill=(104, 98, 108), outline=(62, 58, 68), width=4)
            d.line((w * (x + .025), h * .56, w * (x + .105), h * .56), fill=(216, 60, 66), width=7)

    def pad(d, w, h, rng):
        def px(x, y):
            return (w * (x + 28) / 56, h * (y + 12.5) / 25)

        d.rectangle((*px(-25.5, -9), *px(25.5, 10.5)), fill=black)
        for y in (-7.5, -4.6, -1.7):
            d.rectangle((*px(-8, y), *px(5, y + 1.8)), fill=(128, 128, 134))
        d.rectangle((*px(-8, 2), *px(5, 7.5)), fill=(188, 186, 180))
        for x in (-4.5, 1.5):
            d.line((*px(x - 1.6, 4.8), *px(x + 1.6, 4.8)), fill=(44, 44, 52), width=9)
        for x0, y0, x1, y1 in ((-20, -.2, -11, 3.2), (-17.2, -3, -13.8, 6)):
            d.rectangle((*px(x0, y0), *px(x1, y1)), fill=(96, 96, 106))
        for x in (10.5, 19.5):
            d.rectangle((*px(x - 4.2, -.2), *px(x + 4.2, 8)), fill=(206, 202, 192))
            d.ellipse((*px(x - 3.4, .5), *px(x + 3.4, 7.3)), fill=(214, 44, 52))
        d.line((*px(8, -5), *px(22, -5)), fill=red, width=7)

    charts = {
        "top": Chart(light, 60, 48, top), "front": Chart(dark, 60, 18, front), "side": Chart(dark, 48, 18, side),
        "upper": Chart(light, 60, 16, upper), "light": Chart(light, 12, 12), "dark": Chart(dark, 10, 10),
        "black": Chart(black, 8, 8),         "pad": Chart(light, 56, 25, pad),

        "padside": Chart(shade(light, .88), 10, 10), "cord": Chart((48, 48, 54), 6, 6),
    }
    # 256 x 89 x 203 mm: a light top over a grey base
    parts = [
        Part("base", frustum((47, -47, 28), (41, -44, 22), 9.5,
                             {"front": "front", "back": "side", "left": "side", "right": "side",
                              "top": "dark", "bottom": "dark"}, "dark"), at=(0, 8, 0)),
        Part("top", frustum((45, -46, 27), (47, -47, 28), 8,
                            {"front": "upper", "back": "light", "left": "light", "right": "light",
                             "top": "top", "bottom": "dark"}, "light"), at=(0, -9.5, 0)),
    ]
    parts.append(Part("pad", extrude(((-28, -10), (-25, -12.5), (25, -12.5), (28, -10), (28, 10), (25, 12.5),
                                      (-25, 12.5), (-28, 10)), -3.2, 3, "pad", "padside"),
                      at=(2, 30, 40), turn=(("x", -.02),)))
    parts.append(Part("cord", tube(((27, 9, 24), (20, 14, 38), (9, 14, 39), (4, 18, 40)), 1.3, "cord")))

    def pose(name, t):
        if name == "pad":
            jig = pulse(t, .18, .2) + pulse(t, .70, .2)
            return about((2, 36, 40), rot("z", .035 * wave(t, 3) * jig), (0, -5 * jig, 0))
        return still()

    return Model("nes", 3400, charts, parts, pose, foot=18)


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
