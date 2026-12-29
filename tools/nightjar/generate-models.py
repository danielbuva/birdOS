#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""nightjar's modelled things: low-polygon meshes with painted textures, shading
baked into them and posed loops. All shapes and pictures are our own.

usage: generate-models.py OUT [--sheet PNG]     OUT gets models.nj
Needs Pillow and numpy.

models.nj, little endian: "NJM4", u32 rows, then per row a folder's name in 12
bytes, u32 where its model starts and u32 its length (two folders may share
one). A model:
u16 vertices, u16 triangles, u8 poses, u8 texture rows, u16 loop in ms; u16 moving vertices, u8 Home size, u8 reserved; 256 u32 colors;
128 bytes per texture row (at most 192 rows); per pose two bytes, where a screen's picture is moved
to; per vertex u8 u, v, surface (0 paint, 1 screen or jacket, 2 cover, 3 printed disc), gloss; per triangle three u16; one full pose and then
only the moving vertices (first in each array) for each remaining pose.
Each vertex is i16 x, y, z (1/64) and i8 nx, ny, nz, 0. y is down, z is toward the viewer."""
import itertools
import math
import pathlib
import random
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from jackets import jackets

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
    top = [[x, -1.5, z] for x, z in ring]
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
        self.gloss = gloss

    def picture(self, rng, grain):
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
        coarse = grain.normal(128, 42, (max(1, h//6), max(1, w//6)))
        blur = Image.fromarray(np.clip(coarse, 0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        noise = np.asarray(blur, float) - 128
        fine = grain.normal(0, 30, (h, w))
        a *= 1 + noise[..., None] / 2600 + fine[..., None] / 4000
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for _ in range(self.w * self.h // 900):
            x, y = rng.randrange(w), rng.randrange(h)
            d.line((x, y, x + rng.randrange(-14, 15), y + rng.randrange(-4, 5)), fill=shade(self.color, 1.14))
        return im.resize((self.w, self.h), Image.LANCZOS)


def pack(charts):
    """Set the largest pictures down first, each at the lowest free height.
    The next picture can fill the space beside a tall, narrow screen."""
    at, heights = {}, [0] * (TEX + 1)
    for name in sorted(charts, key=lambda n: (-charts[n].w * charts[n].h, n)):
        c = charts[name]
        if c.w > TEX:
            raise SystemExit(f"texture too wide at {name}")
        # Adjacent pictures share a guard pixel. The outer guard can
        # fall outside the texture, where the sampler clamps anyway.
        span = c.w + 1
        y, x = min((max(heights[i:i + span]), i) for i in range(TEX - c.w + 1))
        if y + c.h > TALL:
            raise SystemExit(f"texture full at {name}")
        at[name] = (x, y)
        heights[x:x + span] = [y + c.h + 1] * span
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
        # Looking along the cable, wind each side toward the outside.
        rings.append([q + side * half, q - up * half, q - side * half, q + up * half])
    faces = []
    for a, b in zip(rings, rings[1:]):
        for k in range(4):
            faces.append(([a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]], chart))
    return faces


class Model:
    def __init__(self, name, loop_ms, charts, parts, pose, screen_frames=None, fit=False):
        self.fit = fit                         # sized and centred into its square
        self.name, self.loop, self.charts, self.parts = name, loop_ms, charts, parts
        self.pose = pose                       # (part name, 0..1) -> (3x3, shift)
        self.frames = screen_frames or (lambda k: (0, 0))

    def build(self):
        rng = random.Random(self.name)
        # Changing one picture must not repaint every model after it.
        grain = np.random.default_rng(int.from_bytes(self.name.encode(), "little"))
        at = pack(self.charts)
        atlas = Image.new("RGB", (TEX, TALL), (40, 40, 44))
        for name, chart in self.charts.items():
            im = jackets() if name == "prints" else chart.picture(rng, grain)
            x, y = at[name]
            # a border of its own colour, so a neighbour never bleeds in
            atlas.paste(im.resize((chart.w + 2, chart.h + 2)), (x - 1, y - 1))
            atlas.paste(im, (x, y))
        verts, uvs, flags, tris, owner = [], [], [], [], []
        gloss = []
        weld, shared_at = [], {}               # vertices that share one normal
        for part in self.parts:
            for ring, chart, *mapped in part.faces:
                paper = chart in ("@cover", "@disc")
                if not paper:
                    c = self.charts[chart]
                    x, y = at[chart]
                uv = mapped[0] if mapped else flat_uv(ring)
                first = len(verts)
                for point, (u, v) in zip(ring, uv):
                    verts.append(point)
                    if paper:
                        uvs.append((round(u * 63), round(v * 63)))
                    elif chart == "prints":  # first of sixteen 31px prints, with a pixel of bleed
                        uvs.append((round(x + 1 + u*28), round(y + 1 + v*28)))
                    else:
                        height = c.h // 4 if part.screen else c.h
                        uvs.append((round(x + u * (c.w - 1)), round(y + v * (height - 1))))
                    flags.append(3 if chart == "@disc" else 2 if paper else int(part.screen or chart == "prints"))
                    gloss.append(0 if paper else round(c.gloss * 255))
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
            for a, b, c in tris:  # faces are flat: facets, as they were
                n = np.cross(moved[b] - moved[a], moved[c] - moved[a])
                for i in (a, b, c):
                    normals[i] += n
            total = np.zeros_like(normals)
            np.add.at(total, weld, normals)
            normals = total[weld]
            normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1))[:, None]
            poses.append((moved, normals))
        if self.fit:
            poses = fitted(poses)
        poses = frame_grid(poses, self.name)
        # A rigid object needs only one pose. The camera moves at frame rate.
        if all(np.array_equal(moved, poses[0][0]) and self.frames(i) == self.frames(0)
               for i, (moved, normals) in enumerate(poses)):
            poses = poses[:1]
        colors = atlas.quantize(256, method=Image.MEDIANCUT, dither=Image.NONE)
        palette = colors.getpalette()[:768] + [0] * 768
        # Store identical corners once, keeping seams and hard edges separate.
        # Only the vertices that change need to be present in later poses.
        points = np.concatenate([np.concatenate([np.rint(v * 64), np.rint(n * 127)], axis=1)[:, None]
                                 for v, n in poses], axis=1).astype(int)
        distinct, remap = {}, []
        for i, (uv, flag) in enumerate(zip(uvs, flags)):
            remap.append(distinct.setdefault((uv, flag, gloss[i], points[i].tobytes()), i))
        changes = np.any(points != points[:, :1], axis=(1, 2))
        order = sorted(distinct.values(), key=lambda i: not changes[i])
        moving = sum(bool(changes[i]) for i in order)
        number = {old: new for new, old in enumerate(order)}
        # Keep the last chart's guard row. Empty shelves cost no card read or RAM.
        rows = min(TALL, max(at[key][1] + chart.h + 1 for key, chart in self.charts.items()))
        out = struct.pack("<HHBBHHH", len(order), len(tris), len(poses), rows, self.loop, moving, home_size(poses, self.name))
        out += b"".join(struct.pack("<BBBB", palette[i * 3 + 2], palette[i * 3 + 1], palette[i * 3], 0) for i in range(256))
        out += colors.tobytes()[:rows * TEX]
        out += b"".join(struct.pack("<bb", *self.frames(k)) for k in range(len(poses)))
        out += b"".join(struct.pack("<BBBB", *uvs[i], flags[i], gloss[i]) for i in order)
        # The label hides most of a cartridge face. Write its triangles
        # first so the depth test rejects the plastic behind the picture.
        tris.sort(key=lambda tri: flags[tri[0]] != 2)
        out += b"".join(struct.pack("<HHH", *(number[remap[i]] for i in tri)) for tri in tris)
        for k in range(len(poses)):
            out += b"".join(struct.pack("<hhhbbbB", *points[i, k], 0) for i in (order[:moving] if k else order))
        print(f"{self.name}: {len(order)} vertices, {len(tris)} triangles", file=sys.stderr)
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


def fitted(poses):
    """Every pose scaled and moved alike, so that what the resting view sees,
    lid open or shut, fills its square and stays inside it."""
    turn, lean = math.radians(16.2), math.radians(21.1)
    every = np.concatenate([moved for moved, _ in poses])
    deep = every[:, 2] * math.cos(turn) - every[:, 0] * math.sin(turn)
    across = every[:, 0] * math.cos(turn) + every[:, 2] * math.sin(turn)
    down = every[:, 1] * math.cos(lean) + deep * math.sin(lean)
    scale = min(1.0, 106 / np.ptp(across), 106 / np.ptp(down))
    shift = np.array([0, -(down.max() + down.min()) / 2 / math.cos(lean) * scale, 0])
    # Include perspective and the full sweep of the selected model. Some
    # controllers stand well in front of the center of the cabinet.
    placed = every * scale + shift
    extent = 0
    for yaw in (-.046, 0, .057):
        for pitch in (-.070, -.047):
            view = placed @ (rot("x", pitch) @ rot("y", yaw)).T
            extent = max(extent, np.max(np.abs(view[:, :2]) / (1 - view[:, 2:] / 360)))
    fit = min(1., 60 / extent)
    return [((moved * scale + shift) * fit, normals) for moved, normals in poses]


def sweep(name):
    """The two ends of the turn and the lean in ni_turn, in 1/1024 turns."""
    if name.startswith("#"):
        return -102, -14, -50, 14
    if name == "jewel":
        # The cover only opens once the case faces left.
        return -46, -20, -30, 0
    if name not in FOLDERS and name != "arcade":
        return -74, 74, -44, 7
    return -46, 58, -60, 11


def frame_grid(poses, name):
    """Center the projected object, including the travel of any lid."""
    points = np.concatenate([v for v, _ in poses])
    low, high = 0, 0
    start, stop, lean, tilt = sweep(name)
    for yaw in np.linspace(start, stop, 9):
        for pitch in (lean - tilt, lean + tilt):
            view = points @ (rot("x", pitch / 1024) @ rot("y", yaw / 1024)).T
            y = view[:, 1] / (1 - view[:, 2] / 360)
            low, high = min(low, y.min()), max(high, y.max())
    center = (low + high) / 2
    scale = min(1., 101 / (high - low))
    # A controller can sit closer to the viewer than the rest of the object.
    shift = np.array([0., -center * .94, 0.])
    return [((v + shift) * scale, n) for v, n in poses]


def home_size(poses, name):
    """Fit the sweep in the 148 px sprite and inside the orbit of lights.

    Stored beside the poses so no bounding box is needed while drawing.
    Cover the extremes of pitch in ni_turn, including the opening lid.
    """
    low, high, lean, tilt = sweep(name)
    points = np.concatenate([v for v, _ in poses])
    size = 152.
    for yaw in np.linspace(low, high, 10):
        for pitch in (lean - tilt, lean + tilt):
            view = points @ (rot("x", pitch / 1024) @ rot("y", yaw / 1024)).T
            xy = view[:, :2] / (1 - view[:, 2:] / 360)
            edge = np.max(np.abs(xy))
            radius = np.sqrt(np.max(np.sum(xy * xy, axis=1)))
            size = min(size, min(72. / edge, 85. / radius) * 128 / 1.2)
    return int(size)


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
        for x in (-12, 1):
            d.line((*px(x - 4, 30.8), *px(x + 4, 27.4)), fill=(74, 72, 82), width=16)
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
    ]

    return Model("gameboy", 2600, charts, parts, lambda name, t: still(), lambda k: (0, (k // 3 % 4) * 25))


def playstation():
    grey, dark = (169, 173, 180), (48, 52, 62)

    def top(d, w, h, rng):
        cx, cy, r = w * .5, h * .44, w * .30
        d.ellipse((cx - r * 1.1, cy - r * 1.1, cx + r * 1.1, cy + r * 1.1), fill=shade(grey, .54))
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
        d.ellipse((w * .06, h * .06, w * .94, h * .94), outline=shade(grey, .58), width=9)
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

    half = [(12, -9), (15, -12), (16, -16), (21, -17), (27, -16), (28, -11), (32, -8),
            (34, -3), (37, 19), (36, 24), (32, 28), (27, 29), (23, 28), (20, 24), (12, 8)]
    outline = half + [(-x, y) for x, y in half[::-1]]

    def pad(d, at, box_, disc_, line_):
        for sign in (-1, 1):
            # A rounded grip below each of the two circular pads.
            x = sign * 21
            pts = [(sign * a, b) for a, b in [(22, 4), (33, -4), (37, 22), (29, 29), (22, 25)]]
            d.polygon([at(a, b) for a, b in pts], fill=shade(grey, 1.13))
            line_(sign * 30, 8, sign * 32, 23, shade(grey, 1.25), 3.6)
            box_(x - 7, -18, x + 7, -8, shade(grey, .68), 2)
            disc_(x, 0, 13.4, shade(grey, .86))
            disc_(x, -.6, 12.6, shade(grey, 1.22))
            disc_(x, 0, 11.6, shade(grey, 1.12))
        # Four separate petals, with a narrow line between them.
        petal = np.array([[-3, -9], [3, -9], [3, -5], [0, -2], [-3, -5]])
        for k in range(4):
            xy = petal @ rot("z", k/4)[:2, :2].T
            d.polygon([at(-21+x, y) for x, y in xy], fill=dark)
        for x, y, col in ((21, -7, (70, 232, 168)), (28, 0, (255, 92, 96)), (21, 7, (130, 176, 255)),
                          (14, 0, (255, 140, 214))):
            disc_(x, y, 4.1, dark)
            disc_(x, y-.3, 2, col)
        box_(-7, 1, -2, 4, dark, .7)
        d.polygon((at(2, .5), at(8, 2.5), at(2, 4.5)), fill=dark)

    charts = {
        "top": Chart(grey, 62, 44, top), "front": Chart(grey, 62, 15, front), "side": Chart(shade(grey, .95), 44, 15, side),
        "under": Chart(dark, 8, 8), "edge": Chart(shade(grey, .94), 6, 6), "lid": Chart(grey, 38, 38, lid),
        "inner": Chart((232, 234, 244), 30, 30, under_lid), "disc": Chart((190, 195, 212), 30, 30, disc),
        "button": Chart(shade(grey, .98), 10, 10), "pad": flat(shade(grey, 1.09), outline, pad), "padside": Chart(shade(grey, .86), 12, 12),
        "cord": Chart((52, 54, 62), 6, 6), "black": Chart((32, 34, 42), 6, 6),
            }
    # 270 x 60 x 188 mm
    parts = [
        Part("body", box(50, 10.5, 35, 3, {"front": "front", "back": "side", "left": "side", "right": "side",
                                            "top": "top", "bottom": "under", "edge": "edge"}), at=(0, 6, -10)),
        Part("disc", cylinder(20, .1, 10, "disc", "disc", axis="y"), at=(0, -4.62, -14)),
        Part("hub", cylinder(3.5, .15, 6, "black", "black"), at=(0, -4.66, -14)),
        # The hinge fills the last few pixels down to the body even
        # when the lid turns edge-on. Its top is flush under the lid.
        Part("hinge", box(17, 2, 2.5, 0, every("edge")), at=(0, -4.28, -41.5)),
        Part("lid", hinged_lid(), at=(0, -5.02, -14)),
    ]
    # its pad on a cord, standing in front so that its face shows
    charts["pad"].gloss = .25
    parts.append(Part("pad", rimmed(outline, -5, 4, 1.8, "pad", "edge", "padside"),
                      at=(0, 32, 42), turn=(("x", .037),)))
    parts.append(Part("cord", tube(((-21, 9, 25), (-20, 12, 32), (-15, 13, 37), (-8, 13, 39), (-2, 18, 40), (0, 25.5, 41)), 1.3, "cord")))

    def pose(name, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .84))) * 1.8))
        if name == "lid":  # hinged at the back
            return about((0, -5, -44), rot("x", .165 * opened))
        if name == "disc":
            return about((0, -5.5, -14), rot("y", t))
        if name == "hub":
            return about((0, 0, 0), np.eye(3))
        if name == "pad":
            jig = pulse(t, .14, .2) + pulse(t, .66, .2)
            return about((0, 30, 40), rot("z", .03 * wave(t, 3) * jig), (0, -5 * jig, 0))
        if name == "open":
            return about((0, 0, 0), np.eye(3), (0, 1.4 * pulse(t, .02, .10), 0))
        return still()

    return Model("playstation", 3600, charts, parts, pose, fit=True)


def nes():
    light, dark, black, red = (216, 208, 190), (138, 126, 134), (30, 30, 36), (196, 40, 46)

    def top(d, w, h, rng):
        d.line((w * .04, h * .88, w * .66, h * .88), fill=shade(light, .82), width=4)
        d.rectangle((w * .72, 0, w * .90, h), fill=(34, 34, 40))
        d.rectangle((w * .72, h * .16, w * .90, h * .82), fill=shade(light, .88))
        for k in range(12):
            y = h * (.17 + k * .056)
            d.line((w * .72, y, w * .90, y), fill=shade(light, .48), width=5)

    def upper(d, w, h, rng):
        d.rectangle((w * .72, 0, w * .90, h), fill=(34, 34, 40))
        d.rectangle((w * .12, h * .08, w * .66, h * .86), fill=shade(light, 1.03), outline=shade(light, .55), width=5)
        d.rectangle((w * .18, h * .36, w * .36, h * .55), fill=red)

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
            d.rectangle((*px(x0, y0), *px(x1, y1)), fill=(164, 164, 174))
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
    parts.append(Part("pad", extrude(((-28, -9), (-26, -11), (26, -11), (28, -9), (28, 9), (26, 11),
                                      (-26, 11), (-28, 9)), -3.2, 3, "pad", "padside"),
                      at=(2, 30, 40), turn=(("x", -.02),)))
    parts.append(Part("cord", tube(((27, 9, 24), (20, 14, 38), (9, 14, 39), (4, 18, 40)), 1.3, "cord")))

    def pose(name, t):
        if name == "pad":
            jig = pulse(t, .18, .2) + pulse(t, .70, .2)
            return about((2, 36, 40), rot("z", .035 * wave(t, 3) * jig), (0, -5 * jig, 0))
        return still()

    return Model("nes", 3400, charts, parts, pose)


# ---- the arcade cabinet: its side is its shape ----

def cabinet():
    blue, dark, yellow = (51, 106, 212), (35, 41, 64), (255, 197, 66)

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
        # One big, bright space plane at a scale the grid can show.
        for f in range(4):
            top, hh = h * f / 4, h / 4
            d.rectangle((0, top, w, top + hh), fill=(15, 25, 75))
            for _ in range(8):
                x, y = rng.randrange(w), rng.randrange(int(hh))
                d.rectangle((x, top + y, x + 4, top + y + 4), fill=(182, 211, 245))
            x, y = w * (.70 - f * .11), top + hh * .22
            d.ellipse((x-.14*w, y-.16*hh, x+.14*w, y+.16*hh), fill=(255, 113, 48))
            d.line((x-.22*w, y+.07*hh, x+.22*w, y-.08*hh), fill=(255, 216, 98), width=10)
            x, y = w * (.32, .50, .68, .50)[f], top + hh * .66
            for sign in (-1, 1):
                dx = sign * w * .27
                d.polygon(((x, y-.24*hh), (x+dx, y+.15*hh), (x, y+.05*hh)), fill=(99, 216, 255))
                d.rectangle((x+dx*.83, y, x+dx*.83+10, y+.16*hh), fill=(255, 84, 76))
            d.polygon(((x, y-.27*hh), (x-.08*w, y+.11*hh), (x+.08*w, y+.11*hh)), fill=(242, 250, 255))
            d.polygon(((x-.06*w, y+.13*hh), (x+.06*w, y+.13*hh),
                       (x, y+hh*(.28 if f % 2 else .22))), fill=yellow)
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
    def section(outline, width):
        # One comet across all three panels of the cabinet.
        for ring, chart in prism(outline, width, "trim", "side"):
            if chart == "side":
                yield ring, chart, [((z + 20) / 40, (y + 54) / 106) for x, y, z in ring]
            else:
                yield ring, chart

    parts = [
        Part("base", list(section(base, 25))),
        Part("neck", list(section(neck, 25))),
        Part("head", list(section(head, 26))),
        Part("front", quad(22, 20, "front"), at=(0, 31, 20.2)),
        Part("rear", quad(23, 20, "rear"), at=(0, 30, -20.2), turn=(("y", .5),)),
        Part("rear", quad(23, 18, "rear"), at=(0, -11, -20.2), turn=(("y", .5),)),
        Part("marquee", quad(23, 7.5, "marquee"), at=(0, -45.5, 16.3)),
        Part("screen", quad(21, 18, "screen"), at=(0, -11, 10.4), turn=(("x", .047),), screen=True),
        Part("panel", box(27, 3.5, 11, 1.5, {"top": "panel", "front": "trim", "edge": "edge"}), at=(0, 11, 22),
             turn=(("x", -.025),)),
        Part("stick", cylinder(1.8, 4, 6, "steel", "steel"), at=(-12, 5, 23)),
        Part("stick", cylinder(5, 2, 8, "red", "red", r2=3), at=(-12, 0, 23)),
        Part("stick", cylinder(3, 2, 8, "red", "red", r2=5), at=(-12, -4, 23)),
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


# ---- more machines, all one way: the outline, a few faces, the rest painted ----

def lying(outline, top, bottom, face, side):
    """A top view (x, z pairs, z toward the viewer) given height from y top to y bottom."""
    out = []
    for ring, chart, *uv in extrude(outline, -bottom, -top, face, side):
        out.append(([[p[0], -p[2], p[1]] for p in ring], chart, *uv))
    return out


def sloped(outline, top, bottom, shrink, face, side):
    """lying(), with the top face drawn in toward the middle: sloping sides."""
    mid = np.array(outline, float).mean(axis=0)
    out = []
    for ring, chart, *uv in lying(outline, top, bottom, face, side):
        out.append(([p if p[1] > top + 1e-6 else [mid[0] + (p[0] - mid[0]) * (1 - shrink), p[1],
                     mid[1] + (p[2] - mid[1]) * (1 - shrink)] for p in ring], chart, *uv))
    return out


def painter(x0, y0, x1, y1, ground, draw):
    """A chart's paint in the model's own units: draw(d, at, box_, disc_, line_)."""
    def paint(d, w, h, rng):
        def at(x, y):
            return (w * (x - x0) / (x1 - x0), h * (y - y0) / (y1 - y0))

        def box_(a, b, c, e, fill, round_=0):
            box = (*at(a, b), *at(c, e))
            try:
                d.rounded_rectangle(box, round_ * w / (x1 - x0), fill=fill)
            except ValueError:  # Pillow 10.2 fails on a box barely taller than its two corners
                d.rectangle(box, fill=fill)

        def disc_(x, y, r, fill):
            d.ellipse((*at(x - r, y - r), *at(x + r, y + r)), fill=fill)

        def line_(a, b, c, e, fill, wide):
            d.line((*at(a, b), *at(c, e)), fill=fill, width=max(1, int(wide * w / (x1 - x0))))
        d.rectangle((0, 0, w, h), fill=ground)
        draw(d, at, box_, disc_, line_)
    return paint


def flat(color, outline, draw, per=1.0, ground=None):
    """The chart for an outline's own picture, one texel a unit times per."""
    o = np.array(outline, float)
    (x0, y0), (x1, y1) = o.min(axis=0), o.max(axis=0)
    w, h = max(8, int((x1 - x0) * per)), max(8, int((y1 - y0) * per))
    return Chart(color, min(w, 120), min(h, 96), painter(x0, y0, x1, y1, ground or color, draw))


def letters(d, at, x, y, wide, tall, color, widths):
    """Blocks where a name would be: nothing that can be read."""
    for w in widths:
        d.rectangle((*at(x, y), *at(x + wide * w * .74, y + tall)), fill=color)
        x += wide * w


def cross(box_, x, y, r, t, color):
    box_(x - r, y - t, x + r, y + t, color)
    box_(x - t, y - r, x + t, y + r, color)


def dark_controls(rect, dot, x, y, buttons, well=(138, 144, 167)):
    """Paint a silvered thumb well and a glint on each black key."""
    soot, light = (13, 14, 22), (167, 177, 195)
    dot(x, y+.8, 10.7, soot)
    dot(x, y-.6, 10.2, light)
    dot(x, y, 9.3, well)
    cross(rect, x, y+.5, 8.5, 3.4, soot)
    cross(rect, x, y-1, 8, 2.7, (53, 56, 70))
    cross(rect, x, y+.3, 7.6, 2.5, soot)
    for x, y in buttons:
        dot(x, y+.6, 5.5, soot)
        dot(x, y-.7, 5.2, light)
        dot(x, y+.1, 4.5, soot)
        dot(x-1.2, y-1.6, 1.6, (108, 115, 139))


def plug_pad(outline, chart, at, parts, start, tip=-.02):
    """A pad standing in front of its machine, on a cord from a port."""
    parts.append(Part("pad", extrude(outline, -3.2, 3, chart, "padside"), at=at, turn=(("x", tip),)))
    x, y, z = start
    ax, ay, az = at
    # Where the centerline actually meets the shoulder. There need
    # not be any vertices near the middle of a straight upper edge.
    top = ay + min(v - u * (t - v) / (s - u) for (u, v), (s, t) in zip(outline, outline[1:] + outline[:1])
                   if min(u, s) <= 0 < max(u, s))
    # Plug into the rear half of the shoulder as the pad tips up.
    az += (top - ay) * math.sin(math.tau * tip) - 1.8
    bend = max(4, (top - y) * .42)
    parts.append(Part("cord", tube(((x, y, z), (x + (ax-x)*.27, y + bend, z + 7),
                                    (ax + (x-ax)*.18, top - 4, az - 1),
                                    (ax, top + 2.5, az)), 1.4, "cord")))


def wired(name, loop, charts, parts, pose=None):
    def whole(part, t):
        if part == "pad":
            jig = pulse(t, .18, .2) + pulse(t, .70, .2)
            return about((0, 30, 42), rot("z", .03 * wave(t, 3) * jig), (0, -4 * jig, 0))
        return pose(part, t) if pose else still()
    return Model(name, loop, charts, parts, whole, fit=True)


def pocket_screen(name):
    """Four frames of a tiny original scene, stacked on one chart."""
    def paint(d, w, h, rng):
        for k in range(4):
            def at(x, y):
                return x * w / 40, (k + y / 24) * h / 4

            def rect(x, y, width, height, ink):
                d.rectangle((*at(x, y), *at(x + width, y + height)), fill=ink)

            def poly(ink, *xy):
                d.polygon([at(x, y) for x, y in xy], fill=ink)

            def sun(x, y, r, ink):
                d.ellipse((*at(x-r, y-r), *at(x+r, y+r)), fill=ink)

            bob = (0, 1, 0, -1)[k]
            paper, ink = "#fff9de", "#142340"
            if name == "gba":                       # a road in the sunset
                rect(0, 0, 40, 24, "#fa746b")
                rect(0, 6, 40, 8, "#ffac52")
                sun(24, 7, 5, "#fff38c")
                poly("#7d477e", (0, 3), (12, 10), (20, 12), (35, 6), (40, 7), (40, 17), (0, 17))
                rect(0, 12, 40, 12, "#4a896f")
                poly(paper, (17, 11), (23, 11), (40, 24), (0, 24))
                poly("#454165", (18, 11), (22, 11), (37, 24), (3, 24))
                rect(19, 13+k*2, 2, 3, paper)
                x = 20 + 4*bob
                rect(x-6, 19, 12, 4, ink)
                rect(x-4, 15, 8, 4, "#ff453e")
                rect(x-3, 16, 6, 2, "#99e7fb")
                rect(x-6, 18, 12, 3, "#ed2536")
                for sign in (-1, 1):
                    rect(x+4*sign-1, 19, 2, 1, "#ffe352")
            elif name == "gbc":                    # reef
                rect(0, 0, 40, 24, "#27b7ce")
                rect(0, 8, 40, 16, "#1a89be")
                rect(0, 17, 40, 7, "#124c85")
                for x in range(0, 40, 6):
                    rect(x, 19+x%5, 6, 5-x%5, "#48c2a5")
                for x, y in ((2, 15), (5, 17), (32, 16), (35, 13)):
                    rect(x+bob, y, 2, 7, "#80df96")
                y = 11 + bob
                poly("#ff7434", (8, y-4), (16, y), (8, y+4))
                rect(14, y-4, 11, 8, "#ff8421")
                rect(12, y-2, 15, 4, "#ffba3d")
                rect(17, y-4, 2, 8, paper)
                rect(23, y-2, 2, 2, ink)
                for x in (28, 32):
                    sun(x, 2 + (x-k*2)%8, 1.4, "#b7f2ef")
            elif name == "gamegear":               # a biplane over clouds
                rect(0, 0, 40, 24, "#1775c9")
                rect(0, 12, 40, 12, "#45b6eb")
                for i in range(4):
                    x = 13*i - k*3
                    rect(x-3, 20, 14, 4, paper)
                    rect(x, 17, 7, 5, paper)
                    rect(x+2, 4+i%3, 6, 1, "#b4edff")
                y = 12 + 2*bob
                rect(0, y+1, 12, 1, paper)
                rect(11, y-3, 3, 4, "#ff4436")
                rect(11, y, 15, 3, "#e02826")
                rect(16, y-4, 7, 2, "#ffbb2b")
                rect(17, y-2, 2, 6, "#ffb034")
                rect(15, y+3, 8, 1, "#ffbb2b")
                rect(24, y-1, 3, 3, ink)
                rect(27, y-2, 1, 7, paper)
            elif name == "psp":                    # a ringed planet and a passing ship
                rect(0, 0, 40, 24, "#191448")
                for i in range(12):
                    rect((i*17 - 2*k) % 40, (i*13) % 23, 1, 1, paper)
                sun(27, 9, 7, "#8354ba")
                sun(28, 8, 6, "#ed9b72")
                poly("#ffeac0", (14, 15), (39, 3), (32, 9), (24, 12))
                x, y = 10 + 2*k, 16 + bob
                rect(0, y+1, x+2, 1, "#42efff")
                poly("#bbdef8", (x-3, y-4), (x+8, y+1), (x-4, y+3), (x, y))
                rect(x+1, y-1, 3, 2, "#1f73d6")
            elif name == "nds":                    # a keep above a river
                rect(0, 0, 40, 24, "#73d5fa")
                for x in (5, 22, 34):
                    rect(x-k*2, x%3+2, 8, 2, paper)
                poly("#649b66", (0, 10), (18, 14), (35, 7), (40, 10), (40, 24), (0, 24))
                rect(0, 16, 40, 8, "#b1d752")
                poly("#1e9acf", (19, 16), (21, 16), (28, 24), (10, 24))
                rect(12, 10, 16, 6, "#ecd6a4")
                for x in (13, 26):
                    rect(x-2, 8, 5, 8, paper)
                    poly("#cf4c3a", (x-4, 9), (x, 4), (x+4, 9))
                rect(18, 12, 4, 4, ink)
                for x in (2, 8, 33, 39):
                    poly("#117442", (x-4, 19), (x, 8+x%4), (x+4, 19))
            elif name == "arduboy":                # two colors on the OLED
                rect(0, 0, 40, 24, "#090d18")
                for x in (4, 15, 26):
                    rect(x, 16, 8, 2, paper)
                y = (9, 4, 9, 12)[k]
                rect(7+5*k, y, 5, 4, paper)
            else:                                   # handset
                rect(0, 0, 40, 24, "#213c6e")
                for i in range(6):
                    n = 2 + (i*5 + k*4) % 16
                    rect(3+6*i, 20-n, 4, n, "#79e8ac" if i < 4 else "#faf59c")

    return Chart((12, 16, 24), 36, 96, paint)


def handheld_model(name, loop, outline, thick, body, front, side=None):
    charts = {"front": flat(body, outline, front, 1.15), "side": Chart(side or shade(body, .86), 8, 8),
              "back": Chart(shade(body, .92), 8, 8)}
    charts["front"].gloss = .24 if name in ("gamegear", "gbc", "psp") else .10
    charts["side"].gloss = .34
    faces = []
    for ring, chart, *uv in extrude(outline, -thick, thick, "front", "side"):
        if chart == "side" and all(p[2] == -thick for p in ring):
            chart = "back"
        faces.append((ring, chart, *uv))
    parts = [Part("body", faces)]
    screens = {"phone": (17, 16, -22), "gbc": (16, 15, -22), "gba": (25, 16, -4), "gamegear": (22, 16, -4),
               "psp": (30, 16, -2), "arduboy": (19, 10, -27)}
    if name not in screens:
        return Model(name, loop, charts, parts, lambda part, t: still(), fit=True)

    w, h, y = screens[name]
    charts["view"] = pocket_screen(name)
    parts.append(Part("screen", quad(w, h, "view"), at=(0, y, thick+.3), screen=True))
    return Model(name, loop, charts, parts, lambda part, t: still(), lambda k: (0, (k % 4)*24), fit=True)


def gbc():
    teal, lens, grey = (22, 158, 160), (38, 40, 48), (101, 106, 126)
    outline = rounded(-29, -50, 29, 48, (6, 6, 17, 17), 3)
    for i in range(len(outline)):     # its foot is one gentle bow
        a, b = outline[i], outline[(i + 1) % len(outline)]
        if a[1] == b[1] == 48 and a[0] != b[0]:
            outline = outline[:i + 1] + [(a[0] + (b[0] - a[0]) * k / 4, 48) for k in (1, 2, 3)] + outline[i + 1:]
            break
    outline = [(x, y + 4 * max(0.0, 1 - (x / 29) ** 2) if y > 30 else y) for x, y in outline]

    def front(d, at, box_, disc_, line_):
        box_(-23, -43, 23, 2, lens, 6)
        d.polygon((at(-18, 1), at(18, 1), at(0, 6.5)), fill=lens)
        box_(-17, -38, 17, -5, (150, 178, 150))
        for k, c in enumerate(((236, 68, 80), (240, 170, 50), (90, 190, 90), (70, 120, 220), (200, 80, 200))):
            box_(-14 + k * 5.8, -3.5, -9.4 + k * 5.8, .5, c)
        box_(-12, -28, 12, -25, (40, 80, 70))
        box_(-7, -21, 7, -18, (40, 80, 70))
        disc_(-20, -24, 1.6, (236, 44, 44))
        dark_controls(box_, disc_, -16, 18, [(19, 14), (8, 20)], (34, 162, 165))
        for x in (-7, 5):
            line_(x - 3, 34, x + 3, 32, grey, 3)
        for k in range(5):
            line_(10 + k * 3.4, 43 - k * .6, 13 + k * 3.4, 37 - k * .6, shade(teal, .5), 1.4)
    return handheld_model("gbc", 2600, outline, 10, teal, front)


def gba():
    indigo, lens, black = (88, 78, 179), (31, 30, 40), (32, 31, 50)
    silver, white = (178, 181, 197), (241, 244, 250)
    half = [(29, -31), (47, -28), (53, -25), (55, -20), (56, 13), (55, 19),
            (51, 23), (33, 28), (18, 31), (0, 32)]
    outline = [(-x, y) for x, y in half[-2::-1]] + half

    def front(d, at, box_, disc_, line_):
        for sign in (-1, 1):
            pts = [(28, -31), (55, -28), (55, -20), (39, -23)]
            d.polygon([at(x * sign, y) for x, y in pts], fill=silver)
            line_(54 * sign, -17, 55 * sign, 14, silver, 2)
        box_(-29, -24, 29, 21, lens, 4)
        d.polygon([at(-27, 20), at(27, 20), at(12, 23), at(-12, 23)], fill=lens)
        box_(-25, -20, 25, 12, (104, 152, 197))
        letters(d, at, -14, 15, 28, 2.6, silver, (.22, .2, .28, .26))
        box_(-9, -30, 9, -26, shade(indigo, .75), 2)
        cross(box_, -42, -5, 8.6, 3.4, black)
        cross(box_, -42, -5, 7.6, 2.6, silver)
        cross(box_, -42, -6, 7, 2.3, white)
        for x, y in [(46, -7), (36, -3)]:
            disc_(x, y, 5.1, black)
            disc_(x, y-.6, 4.3, silver)
            disc_(x, y-1.2, 3.8, white)
        disc_(35, -19, 2, black)
        disc_(35, -19, 1, (83, 255, 117))
        for y in (9, 15):
            line_(-44, y - 2, -34, y, shade(indigo, .68), 3.6)
            disc_(-34, y, 2, white)
        for k in range(5):
            line_(34, 8 + k * 3, 47, 4 + k * 3, black, 1.5)
    return handheld_model("gba", 2600, outline, 8, indigo, front, silver)


def gamegear():
    black, lens, grey = (68, 70, 80), (10, 10, 14), (130, 132, 142)
    outline = rounded(-57, -30, 57, 30, (10, 10, 15, 15), 3)

    def front(d, at, box_, disc_, line_):
        d.polygon((at(-33, -30), at(33, -30), at(25, 23), at(-25, 23)), fill=lens)
        box_(-23, -22, 23, 13, (80, 160, 220))
        box_(-23, 1, 23, 13, (70, 170, 80))
        box_(-6, -10, 4, 2, (240, 240, 250))
        letters(d, at, -12, 16.5, 24, 2.6, grey, (.25, .25, .25, .25))
        for x, c in ((-48, (255, 55, 60)), (-44, (83, 231, 125)), (-40, (82, 137, 255))):
            line_(x - 2, -25, x + 1, -19, c, 2.2)
        dark_controls(box_, disc_, -43, -3, [(36, 2), (47, -5)])
        line_(39, -17, 48, -21, (32, 30, 46), 6)
        line_(39, -18, 48, -22, (143, 126, 255), 4)
        disc_(-28, -14, 1.7, (255, 55, 47))
        for k in range(16):
            disc_(-46 + (k % 4) * 4.4, 13 + (k // 4) * 3.8, 1.1, (12, 12, 14))
    return handheld_model("gamegear", 2600, outline, 12, black, front)


def psp():
    black, silver = (26, 28, 34), (168, 172, 184)
    half = [(36, -23.5), (47, -22), (54, -16), (57, -6), (57, 6), (54, 16), (47, 22), (36, 23.5)]
    outline = [(-x, y) for x, y in half[::-1]] + half

    def front(d, at, box_, disc_, line_):
        box_(-33, -21, 33, 17, (70, 74, 90))
        box_(-31, -19, 31, 15, (30, 50, 120))
        for k in range(5):
            box_(-23 + k * 10, -6, -17 + k * 10, 0, (220, 224, 240))
        d.polygon((at(-31, 15), at(-6, 2), at(12, 15)), fill=(60, 100, 190))
        box_(-33, 20.5, 33, 23, silver, 1.2)
        cross(box_, -45, -7, 8, 2.8, (140, 144, 158))
        disc_(-44, 11, 5.5, (96, 100, 114))
        for x, y, c in ((45, -12.5, (70, 220, 160)), (50.5, -7, (255, 96, 100)), (45, -1.5, (130, 170, 255)),
                        (39.5, -7, (255, 140, 214))):
            disc_(x, y, 3.2, (60, 62, 74))
            disc_(x, y, 1.4, c)
        letters(d, at, 40, 10, 12, 2.4, silver, (.34, .33, .33))
        line_(-57, -22, 57, -22, silver, 2.4)
        letters(d, at, -8, 16.2, 16, 2.8, (236, 238, 248), (.34, .33, .33))
    return handheld_model("psp", 3000, outline, 5.5, black, front, silver)


def clamshell(lid, deck):
    # Both printed faces need continuous coordinates across the triangles.
    lo, size = np.min(lid, axis=0), np.ptp(lid, axis=0)
    top = []
    for ring, chart, *uv in extrude(lid, -2.6, 2.6, "inner", "edge"):
        if chart == "edge" and all(p[2] == -2.6 for p in ring):
            top.append((ring, "outer", (np.array(ring)[:, :2] - lo) / size))
        else:
            top.append((ring, chart, *uv))
    return [Part("lid", top, at=(0, -22, -22)),
            Part("base", lying(deck, 9, 19, "keys", "edge"), at=(0, 0, 8)),
            Part("hinge", box(27, 5, 5, 2, every("edge")), at=(0, 8, -21))]


def fold_lid(part, t):
    # At a quarter turn the inside face rests on the deck at y = 9.
    if part == "lid":
        shut = pulse(t, 5/12, .5) ** 2
        return about((0, 6.4, -22), rot("x", -.25 * shut))
    return still()


def nds():
    silver, dark, black = (184, 188, 198), (62, 64, 76), (26, 28, 34)
    lid = rounded(-45, -29, 45, 29, (6,) * 4, 2)
    deck = rounded(-45, -28, 45, 28, (6,) * 4, 2)

    def inner(d, at, box_, disc_, line_):
        box_(-28, -23, 28, 19, black, 2)
        box_(-25, -20, 25, 16, (73, 137, 188))
        for x in (-37, 37):
            for k in range(9):
                disc_(x - 4 + (k % 3) * 4, -10 + (k // 3) * 4.4, 1.3, dark)

    def keys(d, at, box_, disc_, line_):
        box_(-24, -19, 24, 17, black, 2)
        box_(-21, -16, 21, 14, (156, 203, 112))
        for x, y in [(-15, -5), (-14, 6), (12, 7)]:
            disc_(x, y, 5, (51, 129, 91))
        for p, q in [((-2, -16), (2, -8)), ((2, -8), (-6, -2)), ((-6, -2), (9, 14))]:
            line_(*p, *q, (37, 141, 207), 5)
        disc_(7, -4, 4, (255, 244, 200))
        disc_(7, -4, 2.5, (211, 76, 36))
        cross(box_, -35, -6, 8.4, 3, black)
        for x, y in ((35, -12), (40, -6), (35, 0), (30, -6)):
            disc_(x, y, 3.3, black)
        for y in (9, 15):
            disc_(33, y, 1.6, dark)

    def outer(d, at, box_, disc_, line_):
        box_(-43, -27, 43, 26, (102, 111, 132), 5)
        box_(-42, -26, 42, 24, (215, 221, 230), 5)
        box_(-39, -24, 39, 23, silver, 4)
        for x in (-35, 22):
            box_(x, 22, x+13, 29, (97, 103, 118), 1)
            line_(x, 24, x+13, 24, (222, 225, 230), 2)
        box_(-10, -28, 10, -24, dark, 2)
        letters(d, at, -13, -4, 26, 5, (127, 133, 150), (.3, .22, .48))
        box_(26, 16, 33, 20, (55, 239, 160), 1)

    charts = {"inner": flat(shade(silver, .95), lid, inner), "outer": flat(silver, lid, outer, .70),
              "view": pocket_screen("nds"),
              "keys": flat(silver, deck, keys), "edge": Chart(shade(silver, .82), 8, 8),
              "base": Chart(shade(silver, .7), 8, 8)}
    parts = clamshell(lid, deck)
    parts.append(Part("lid", quad(25, 18, "view"), at=(0, -24, -19.2), screen=True))
    return Model("nds", 3400, charts, parts, fold_lid, lambda k: (0, (k % 4)*24), fit=True)


def key_paint(dot, x, y, r, color):
    """A recessed edge, the key and a single brush mark of light."""
    dot(x, y+.45, r+.63, (41, 42, 59))
    dot(x, y-.5, r, color)
    dot(x-.32*r, y-.53*r, .31*r, shade(color, 1.5))


def snes():
    grey, mid, purple, dpurple, black = (188, 188, 194), (150, 150, 160), (122, 104, 180), (80, 66, 132), (34, 34, 42)
    base = rounded(-48, -42, 48, 38, (5, 5, 12, 12), 3)
    hump = rounded(-25, -34, 25, -16, (2, 2, 2, 2), 1)
    half = [(20, -14), (27, -12), (32, -6), (33, 0), (31, 7), (25, 13), (17, 14), (9, 11)]
    pad = [(-x, y) for x, y in half[::-1]] + half

    def deck(d, at, box_, disc_, line_):
        box_(-48, -42, 48, -4, mid, 5)
        line_(-48, -3, 48, -3, black, 1.6)
        for x in (-33, 15):
            box_(x, 5, x + 18, 31, purple, 3)
            line_(x + 3, 18, x + 15, 18, dpurple, 3)
        box_(-9, 8, 9, 28, (132, 132, 142), 3)
        for k in range(7):
            for x0, x1 in ((-46, -37), (37, 46)):
                line_(x0, -36 + k * 5, x1, -36 + k * 5, (108, 108, 120), 1.8)
        line_(-48, 4, 48, 4, mid, 1.2)

    def slot(d, at, box_, disc_, line_):
        box_(-20, -28, 20, -22, black, 1)

    def front(d, w, h, rng):
        for x in (.17, .55):
            d.rounded_rectangle((w * x, h * .2, w * (x + .28), h * .8), 10, fill=(74, 74, 86))
            for k in range(5):
                d.ellipse((w * (x + .03 + k * .046), h * .42, w * (x + .06 + k * .046), h * .6), fill=black)

    def face(d, at, box_, disc_, line_):
        # The lobes sit along one straight shoulder. Each diagonal
        # pair of keys is recessed together inside the darker end.
        box_(-24, -14, 24, -11, (249, 247, 239))
        for x in (-20, 20):
            disc_(x, 1, 13, (139, 136, 148))
            disc_(x, -.5, 12.8, (226, 222, 217))
        disc_(-20, -.5, 8.7, mid)
        disc_(-20, .3, 8.1, (237, 234, 225))
        cross(box_, -20, .7, 6.6, 2.6, (86, 87, 103))
        cross(box_, -20, -.4, 6.1, 2.3, black)
        disc_(20, -.2, 11.6, (143, 140, 169))
        for x, y in ((20, -6), (26, 0)):
            line_(x-6, y+6, x, y, (247, 243, 248), 7)
        for x, y, c in ((20, -6, (166, 151, 235)), (26, 0, dpurple),
                        (20, 6, dpurple), (14, 0, (166, 151, 235))):
            key_paint(disc_, x, y, 2.85, c)
        for x in (-3.6, 3.6):
            line_(x-2, 4, x+1.5, .5, (255, 251, 245), 4)
            line_(x-2, 3, x+1.5, -.5, black, 2.9)
        letters(d, at, -9, -10.6, 18, 2.5, dpurple, (.34, .33, .33))

    charts = {"deck": flat(grey, base, deck, 1.0), "hump": flat((156, 156, 166), hump, slot, 1.3),
              "front": Chart(shade(grey, .93), 60, 14, front), "side": Chart(shade(grey, .86), 8, 8),
              "pad": flat((219, 218, 220), pad, face, 1.75), "padside": Chart(shade(grey, .64), 8, 8),
              "cord": Chart((36, 39, 50), 6, 6)}
    charts["pad"].gloss = .32
    parts = [Part("base", lying(base, -4, 17, "deck", "side")), Part("hump", lying(hump, -7, -4, "hump", "side")),
             Part("front", quad(34, 8, "front"), at=(0, 8, 38.4))]
    plug_pad(pad, "pad", (0, 39, 46), parts, (-12, 8, 38))
    return wired("snes", 3200, charts, parts)

def n64():
    body, mid, black = (79, 84, 103), (132, 142, 165), (22, 22, 28)
    base = [(-40, -38), (40, -38), (49, -14), (50, 18), (48, 33), (38, 45), (28, 43), (18, 24), (-18, 24), (-28, 43),
            (-38, 45), (-48, 33), (-50, 18), (-49, -14)]
    dome_ = [(-30, -34), (30, -34), (38, -12), (33, 12), (16, 22), (-16, 22), (-33, 12), (-38, -12)]
    # Distinct shoulders above the controls and three tapered handles.
    half = [(11, -23), (13, -20), (22, -19), (28, -15), (31, -8), (33, 6), (31, 21),
            (29, 25), (24, 25), (20, 17), (17, 7), (11, 7), (9, 10), (6, 29), (3, 37)]
    pad = [(-x, y) for x, y in half[::-1]] + half

    def deck(d, at, box_, disc_, line_):
        for s in (-1, 1):
            line_(s*40, -30, s*26, 24, black, 3)
            line_(s*39, -30, s*26, 23, mid, 1.6)
            for a, b in zip(base[1:6], base[2:7]):
                line_(s*a[0], a[1], s*b[0], b[1], (145, 157, 187), 4)
            line_(s*33, -24, s*37, -10, (167, 178, 206), 2)
            line_(s*42, 13, s*35, 34, (105, 115, 134), 3)
        line_(-40, -37, 40, -37, (159, 170, 197), 2)

    def top(d, at, box_, disc_, line_):
        box_(-25, -25, 25, -10, (169, 173, 195), 4)
        box_(-25, -25, 25, -12, black, 4)
        box_(-21, -22, 21, -15, mid, 2)
        box_(-20, -21, 20, -17, (7, 9, 18))
        box_(-15, -5, 15, 13, black, 3)
        box_(-14, -4, 14, 12, (100, 103, 123), 3)
        line_(-12, -3, 12, -3, (164, 171, 191), 2)
        for x in (-29, 24):
            box_(x-1, -3, x+6, 10, mid, 2)
            box_(x-1, -3, x+6, 8, black, 2)
            box_(x, -2, x+5, 2, (114, 119, 134), 1)

    def front(d, w, h, rng):
        for k, c in enumerate(((60, 160, 90), (50, 100, 210), (230, 180, 50), (214, 60, 60))):
            d.rectangle((w * (.40 + k * .05), 0, w * (.44 + k * .05), h * .26), fill=c)
        for k in range(4):
            x = w * (.06 + k * .24)
            d.ellipse((x, h * .28, x + w * .16, h * .96), fill=(16, 16, 20))
            for j in range(3):
                d.ellipse((x + w * (.030 + j * .034), h * .52, x + w * (.054 + j * .034), h * .72), fill=(150, 150, 164))

    def face(d, at, box_, disc_, line_):
        for sign in (-1, 1):
            p = [(sign*x, y) for x, y in [(16, 3), (24, 2), (32, -7), (34, 11), (30, 24), (22, 26)]]
            d.polygon([at(x, y) for x, y in p], fill=(159, 163, 176))
            line_(17*sign, 5, 23*sign, 20, (111, 116, 132), 2)
            line_(30*sign, -4, 28*sign, 19, (216, 219, 227), 2.2)
            line_(17*sign, 4, 25*sign, 2, (84, 89, 104), 2)
            line_(25*sign, 2, 31*sign, -4, (84, 89, 104), 2)
            line_(13*sign, -20, 11*sign, -10, (165, 167, 179), 1.9)
            line_(24*sign, -17, 12*sign, -19, (255, 253, 242), 2)
            line_(8*sign, 9, 4*sign, 32, (168, 169, 184), 2.5)
        box_(-10, -23, 10, -21, (254, 254, 255))
        letters(d, at, -7.5, -18.5, 15, 2.4, (129, 132, 147), (.25, .25, .25, .25))
        disc_(-20, -5, 7.6, (178, 181, 195))
        cross(box_, -20, -4, 6.4, 2.6, (24, 26, 41))
        cross(box_, -20, -5.5, 6, 2.1, (54, 57, 68))
        disc_(0, 10, 7.3, (240, 240, 245))
        disc_(0, 9, 7.1, (87, 90, 105))
        disc_(0, 8.8, 5, (29, 30, 43))
        disc_(0, 7.2, 3.8, (169, 174, 188))
        disc_(0, 6, 3.2, (248, 247, 243))
        key_paint(disc_, 0, -4, 3, (255, 43, 39))
        key_paint(disc_, 16, 0, 3.1, (16, 119, 247))
        key_paint(disc_, 11.5, -5.5, 3.1, (15, 197, 89))
        for x, y in ((22, -12), (26, -8), (22, -4), (18, -8)):
            key_paint(disc_, x, y, 2.27, (255, 204, 29))

    charts = {"deck": flat(body, base, deck, .55), "top": flat(shade(body, 1.08), dome_, top, .88),
              "front": Chart(shade(body, 1.04), 56, 12, front), "side": Chart(shade(body, .9), 8, 8),
              "pad": flat((221, 222, 227), pad, face, 1.60), "padside": Chart((103, 107, 122), 8, 8),
              "cord": Chart((35, 38, 51), 6, 6)}
    charts["deck"].gloss = charts["top"].gloss = .64
    charts["pad"].gloss = .31
    parts = [Part("base", lying(base, -2, 16, "deck", "side")), Part("dome", sloped(dome_, -8, -2, .14, "top", "side")),
             Part("front", quad(22, 6.5, "front"), at=(0, 7, 24.4))]
    plug_pad(pad, "pad", (0, 46, 46), parts, (-8, 8, 27))
    return wired("n64", 3200, charts, parts)


def megadrive():
    black, red = (76, 80, 94), (210, 52, 56)
    base = rounded(-52, -40, 52, 40, (7, 7, 14, 14), 3)
    ring = [(5 + 36 * math.cos(2 * math.pi * k / 16), -2 + 36 * math.sin(2 * math.pi * k / 16)) for k in range(16)]
    pad = [(-28, -9), (-16, -14), (0, -15.5), (16, -14), (28, -9), (34, 1), (33, 12), (26, 18), (18, 15),
           (9, 10), (0, 8.5), (-9, 10), (-18, 15), (-26, 18), (-33, 12), (-34, 1)]

    def deck(d, at, box_, disc_, line_):
        for k in range(5):
            line_(-49, -34 + k * 5, -36, -34 + k * 5, (20, 20, 24), 2)
        box_(-47, 0, -37, 7, (214, 216, 226), 2)
        box_(-47, 14, -37, 30, (214, 216, 226), 2)

    def top(d, at, box_, disc_, line_):
        disc_(5, -2, 35, (122, 126, 140))
        disc_(5, -2, 31, (30, 32, 40))
        box_(-19, -21, 29, -3, (83, 91, 113), 5)
        box_(-19, -19, 29, -4, (177, 193, 215), 4)
        box_(-18, -20, 28, -7, (9, 9, 14), 3)
        line_(-14, -15, 24, -15, (43, 46, 58), 1.8)
        box_(-10, 8, 20, 18, (226, 196, 110), 2)
        letters(d, at, -7, 10.5, 24, 5, (60, 46, 20), (.25, .25, .25, .25))
        d.polygon((at(-27, -2), at(-14, 8), at(-16, 20), at(-24, 14)), fill=red)

    def front(d, w, h, rng):
        for x in (.12, .58):
            d.rounded_rectangle((w * x, h * .22, w * (x + .28), h * .78), 8, fill=(14, 14, 18))
        d.ellipse((w * .46, h * .4, w * .52, h * .62), fill=red)

    def face(d, at, box_, disc_, line_):
        for sign in (-1, 1):
            line_(0, -14, 16*sign, -12.5, (179, 203, 229), 2.0)
            line_(16*sign, -12.5, 27*sign, -8, (169, 191, 215), 2.0)
            line_(27*sign, -8, 32*sign, .5, (135, 157, 189), 1.6)
            line_(13*sign, 10, 25*sign, 15, (49, 55, 72), 3.3)
            line_(26*sign, 15, 32*sign, 10, (49, 55, 72), 3.3)
        # The crest of the bowed face catches the sky.
        for sign in (-1, 1):
            for k, hue in enumerate(((193, 218, 241), (175, 198, 227), (154, 169, 198))):
                line_(0, -12 + 2*k, sign*15, -11 + 2*k, hue, 2.1)
                line_(sign*15, -11 + 2*k, sign*27, -6 + 2*k, hue, 2.1)
        dark_controls(box_, disc_, -19, -1, [], (174, 186, 210))
        for x, y in ((9, 3), (18, -1), (27, -4)):
            disc_(x, y+.5, 4.8, (19, 21, 32))
            disc_(x, y-.6, 4.3, (205, 216, 236))
            disc_(x, y, 3.6, (39, 41, 48))
            disc_(x, y-.4, 3, (255, 73, 58))
            disc_(x-.6, y-1.8, 1.25, (255, 184, 155))
        box_(-5, -4, 5, 1, (38, 40, 52), 2)
        box_(-4, -4, 4, -1, (220, 230, 245), 1.5)

    charts = {"deck": flat(black, base, deck, .46), "top": flat((54, 56, 66), ring, top, 1.1),
              "front": Chart(shade(black, 1.15), 56, 12, front), "side": Chart(shade(black, .9), 8, 8),
              "pad": flat((116, 127, 148), pad, face, 1.34), "padside": Chart((66, 74, 87), 8, 8), "cord": Chart((118, 139, 164), 6, 6)}
    charts["pad"].gloss, charts["top"].gloss = .35, .24
    parts = [Part("base", lying(base, -3, 15, "deck", "side")), Part("top", lying(ring, -10, -3, "top", "side")),
             Part("front", quad(32, 7, "front"), at=(0, 7, 40.4))]
    plug_pad(pad, "pad", (0, 40, 48), parts, (-14, 8, 40), tip=.052)
    return wired("megadrive", 3200, charts, parts)


def dreamcast():
    white, mid, black = (226, 224, 218), (170, 170, 176), (36, 36, 44)
    base = rounded(-48, -44, 48, 40, (9, 9, 14, 14), 3)
    lid = [(33 * math.cos(math.radians(a)), 33 * math.sin(math.radians(a))) for a in range(-60, 241, 20)]
    lid += [(-16, -31), (16, -31)]
    # The top is the arc of the round face. Its two narrow grips
    # continue below the shallow arch where the cable leaves the pad.
    half = [(0, -27), (10, -25), (18, -19), (25, -18), (29, -11), (29, 5),
            (27, 18), (24, 25), (20, 29), (18, 29), (15, 22), (9, 21), (0, 20)]
    pad = half + [(-x, y) for x, y in half[-2:0:-1]]

    def deck(d, at, box_, disc_, line_):
        disc_(0, -12, 36, (120, 120, 130))
        disc_(0, -12, 34, (196, 196, 200))
        for x in (-35, 35):
            disc_(x, 25, 8, mid)
            disc_(x, 25, 6, white)
        d.polygon((at(-10, 24), at(10, 24), at(0, 38)), fill=(92, 94, 106))
        disc_(0, 29, 2.8, (250, 132, 42))

    def top(d, at, box_, disc_, line_):
        disc_(0, 0, 33, (120, 122, 134))
        disc_(0, 0, 30.5, (220, 218, 214))
        letters(d, at, -12, 3, 24, 3, mid, (.25, .25, .25, .25))

    def under(d, at, box_, disc_, line_):
        disc_(0, 0, 30, (126, 128, 140))
        disc_(0, 0, 27, (190, 190, 198))
        disc_(0, 0, 11, (90, 92, 106))
        disc_(0, 0, 6, (208, 208, 216))
        box_(-13, -32, 13, -22, mid)

    def front(d, w, h, rng):
        for k in range(4):
            x = w * (.07 + k * .23)
            d.rectangle((x, h * .26, x + w * .17, h * .72), fill=black)
            d.rectangle((x + w * .03, h * .42, x + w * .14, h * .56), fill=(120, 120, 130))

    def face(d, at, box_, disc_, line_):
        # Paint the circular seam, VMU well and all the controls.
        ivory = (250, 249, 245)
        for sign in (-1, 1):
            pts = [(sign*x, y) for x, y in [(10, 6), (21, -10), (28, -7),
                                            (29, 17), (21, 29), (17, 22)]]
            d.polygon([at(x, y) for x, y in pts], fill=ivory)
            line_(10 * sign, 8, 17 * sign, 22, (191, 189, 186), 1.3)
        disc_(0, -6, 21, (126, 126, 132))
        disc_(0, -6.8, 20.7, ivory)
        box_(-10, -28, 10, 2, (112, 112, 118), 9)
        box_(-9.3, -28, 9.3, 1, (212, 211, 207), 8)
        letters(d, at, -5, -22, 10, 2, mid, (.32, .35, .33))
        box_(-7.6, -17.5, 7.6, -4, (112, 113, 118), 2.4)
        box_(-7, -16, 7, -5, (29, 61, 67), 1)
        box_(-6, -14.7, 6, -6, (79, 160, 159), 1)
        disc_(-20, -8, 6.8, (198, 198, 199))
        disc_(-20, -8, 5.2, (97, 96, 98))
        disc_(-20, -9, 4.2, ivory)
        cross(box_, -16, 4, 6.1, 2.9, (38, 42, 53))
        cross(box_, -16, 3.6, 4.4, 1.35, (182, 187, 191))
        d.polygon([at(0, 10), at(-3.2, 16), at(3.2, 16)], fill=(123, 124, 131))
        for x, y, c in ((18, -11, (20, 238, 113)), (24, -5, (16, 128, 255)),
                        (18, 1, (255, 54, 60)), (12, -5, (255, 220, 20))):
            disc_(x, y, 3.5, shade(c, .40))
            disc_(x, y-.4, 2.95, c)
            disc_(x-.8, y-1.5, .66, ivory)

    charts = {"deck": flat(white, base, deck, .7), "lid": flat((214, 212, 208), lid, top, .9),
              "inner": flat((200, 200, 206), lid, under, .5), "front": Chart(shade(white, .93), 56, 14, front),
              "side": Chart(shade(white, .86), 8, 8), "pad": flat(white, pad, face, 1.45),
              "padside": Chart(shade(white, .82), 8, 8), "cord": Chart((150, 150, 158), 6, 6),
              "disc": Chart((190, 196, 210), 24, 24, lambda d, w, h, r: (
                  d.ellipse((0, 0, w, h), fill=(186, 190, 200)), d.ellipse((w * .36, h * .36, w * .64, h * .64), fill=(60, 62, 74))))}
    cover = []
    for ring, chart, *uv in lying(lid, -2.6, .3, "lid", "side"):
        if chart == "side" and all(abs(p[1] - .3) < 1e-6 for p in ring):
            chart = "inner"
            uv = [np.array([[p[0], p[2]] for p in ring]) / 66 + .5]
        cover.append((ring, chart, *uv))
    parts = [Part("base", lying(base, -4, 17, "deck", "side")),
             Part("hinge", box(17, 3, 3, 1, every("side")), at=(0, -5, -41)),
             Part("disc", cylinder(26, .1, 16, "disc", "disc", axis="y"), at=(0, -4.62, -12)),
             Part("lid", cover, at=(0, -5.1, -12)),
             Part("front", quad(32, 8, "front"), at=(0, 8, 40.4))]
    charts["pad"].gloss = .26
    parts.append(Part("pad", rimmed(pad, -6, 4, 1.5, "pad", "side", "padside"),
                      at=(4, 54, 51), turn=(("x", .026), ("y", -.032), ("z", .013))))
    parts.append(Part("cord", tube(((-32, 8, 40), (-29, 16, 45), (-21, 21, 45), (-12, 26, 42),
                                    (-10, 65, 44), (-8, 76, 50), (-4, 80, 53),
                                    (1, 79, 54), (2, 68, 54)), 1.35, "cord")))

    def pose(name, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .84))) * 1.8))
        if name == "lid":
            return about((0, -5, -43), rot("x", .175 * opened))
        if name == "disc":
            return about((0, -4.6, -12), rot("y", t))
        return still()

    return wired("dreamcast", 3600, charts, parts, pose)


def profile(points, half, end, edge):
    """A side view (z toward the viewer, y down) given width: edge(z, y) names
    the chart of the face between two points, by the middle of that line."""
    faces = extrude([(-z, y) for z, y in points], -half, half, end, end)
    out = []
    for ring, chart, *uv in faces:
        turned = [[p[2], p[1], -p[0]] for p in ring]
        if len(turned) == 4:
            z, y = np.mean([p[2] for p in turned]), np.mean([p[1] for p in turned])
            chart, uv = edge(z, y) or chart, []
        out.append((turned, chart, *uv))
    return out


def board(half_w, half_h, draw, color, per=1.0):
    return flat(color, [(-half_w, -half_h), (half_w, half_h)], draw, per)


def ribs(box_, x0, x1, y0, y1, step, color, wide=1.6):
    y = y0
    while y <= y1:
        box_(x0, y, x1, y + wide, color)
        y += step


def stick(parts, at, base, tall, knob="knob", post="post"):
    """A joystick: a low square base, a post and its head."""
    x, y, z = at
    parts.append(Part("pad", box(base, 4, base, 2, {k: ("top" == k and "stickbase" or "padside") for k in
                                                     ("front", "back", "left", "right", "top", "bottom", "edge")}), at=(x, y, z)))
    parts.append(Part("pad", cylinder(2.6, tall / 2, 6, post, post), at=(x, y - 4 - tall / 2, z)))
    parts.append(Part("pad", cylinder(5.2, 3.2, 8, knob, knob), at=(x, y - 4 - tall, z)))


def cord_to(parts, a, b):
    mid = ((a[0] + b[0]) / 2, max(a[1], b[1]) + 2, (a[2] + b[2]) / 2 + 5)
    parts.append(Part("cord", tube((a, mid, b), 1.2, "cord")))


def stick_charts(base_color, head, draw=None):
    def base(d, at, box_, disc_, line_):
        disc_(0, 0, 6, (16, 16, 20))
        disc_(-6, -6, 2.6, (224, 60, 50))
        if draw:
            draw(d, at, box_, disc_, line_)
    return {"stickbase": board(10, 10, base, base_color, 1.4), "padside": Chart(shade(base_color, .85), 8, 8),
            "post": Chart((60, 60, 68), 6, 6), "knob": Chart(head, 8, 8), "cord": Chart((24, 24, 30), 6, 6)}


def mastersystem():
    black, red, grey, white = (40, 40, 46), (206, 40, 44), (120, 122, 134), (220, 222, 228)

    def rear(d, at, box_, disc_, line_):
        box_(-8, -13, 50, 13, red)
        box_(-24, -9, 24, -1, (10, 10, 12), 2)
        line_(-20, 4, 20, 4, white, 1.4)
        line_(-20, 8, 20, 8, white, 1.4)

    def slope(d, at, box_, disc_, line_):
        box_(-8, -17, 50, 17, red)
        for k in range(9):
            line_(-46 + k * 3.6, -8, -46 + k * 3.6, 10, (16, 16, 20), 1.4)
        box_(20, -6, 40, 2, grey, 1)

    def face(d, at, box_, disc_, line_):
        box_(-26, -12, 26, 12, (28, 28, 34), 2)
        box_(-22, -8, -5, 9, grey, 3)
        cross(box_, -13.5, .5, 6.5, 2.2, (12, 12, 14))
        for x in (6, 17):
            disc_(x, 1, 4.6, red)
        line_(-24, -10, 24, -10, red, 1.6)

    charts = {"rear": board(50, 13, rear, black), "slope": board(50, 17, slope, black),
              "end": Chart(shade(black, .9), 10, 10), "front": Chart(shade(black, 1.15), 40, 8),
              "pad": board(26, 12, face, black, 1.2), "padside": Chart((24, 24, 30), 8, 8), "cord": Chart((20, 20, 24), 6, 6)}
    body = profile([(-36, 12), (-36, -6), (-22, -13), (4, -13), (36, 3), (36, 12)], 50, "end",
                   lambda z, y: "rear" if y < -12 else "slope" if -10 < y < 2 and z > 10 else "front")
    body = [([[p[0] * (.84 if abs(p[0]) > 49 and p[1] < -12 else 1), p[1], p[2]] for p in f[0]], *f[1:]) for f in body]
    parts = [Part("base", body)]
    plug_pad([(-26, -12), (26, -12), (26, 12), (-26, 12)], "pad", (0, 27, 46), parts, (-14, 8, 36))
    return wired("mastersystem", 3200, charts, parts)


def atari2600():
    black, wood, silver = (36, 34, 34), (150, 90, 40), (190, 190, 196)

    def rear(d, at, box_, disc_, line_):
        for x in (-44, -34, 30, 40):
            box_(x, -9, x + 5, 3, silver, 1)
        box_(-18, -7, 18, 1, (10, 10, 10), 1)
        line_(-55, 8, 55, 8, (200, 110, 40), 2)

    def slope(d, at, box_, disc_, line_):
        ribs(box_, -53, 53, -24, 22, 6.5, (8, 8, 8), 3)

    def front(d, w, h, rng):
        d.rectangle((0, 0, w, h), fill=wood)
        for k in range(12):
            y = h * (k + rng.random()) / 12
            d.line((0, y, w, y + rng.randrange(-6, 7)), fill=shade(wood, .65 + .5 * rng.random()), width=3)

    charts = {"rear": board(55, 11, rear, black), "slope": board(55, 26, slope, (52, 48, 46)),
              "end": Chart(shade(black, .9), 10, 10), "front": Chart(wood, 56, 12, front), **stick_charts((30, 30, 34), (30, 30, 34))}
    body = profile([(-36, 12), (-36, -14), (-14, -14), (34, 2), (34, 12)], 55, "end",
                   lambda z, y: "rear" if y < -13 else "slope" if -12 < y < 1 else "front" if z > 30 else None)
    parts = [Part("base", body)]
    stick(parts, (16, 24, 52), 12, 20)
    cord_to(parts, (-10, 8, 34), (5, 25, 52))
    return wired("atari2600", 3200, charts, parts)


def keypad(box_, disc_, x, y, key, step=5.4):
    for j in range(4):
        for i in range(3):
            box_(x + i * step, y + j * step, x + i * step + step * .72, y + j * step + step * .72, key, 1)


def number_pad(body, plate, key, head):
    """The tall controller with a short stick and twelve keys."""
    def face(d, at, box_, disc_, line_):
        box_(-10, -22, 10, -10, plate, 3)
        disc_(0, -16, 4.6, head)
        keypad(box_, disc_, -8.6, -6, key, 6.2)
        for x in (-13, 9):
            box_(x, -12, x + 4, 2, (214, 56, 50), 1)
    return board(13, 24, face, body, 1.2)


def atari5200():
    black, silver, blue = (32, 32, 38), (188, 190, 198), (110, 140, 210)

    def lid(d, at, box_, disc_, line_):
        box_(-55, -16, 55, 16, (20, 20, 24))
        line_(-55, 13, 55, 13, silver, 2)

    def slope(d, at, box_, disc_, line_):
        ribs(box_, -55, 55, 10, 22, 3, (8, 8, 10))
        box_(-55, -5, 55, 9, silver)
        box_(41, 11, 51, 21, (28, 28, 32), 2)
        disc_(46, 16, 2, (240, 60, 42))
        box_(-16, -16, 16, -6, (8, 8, 10), 3)
        letters(d, at, -46, 0, 25, 3, (78, 80, 86), (.3, .25, .23, .22))

    def front(d, w, h, rng):
        for x in (.18, .34, .50, .66):
            d.rectangle((w*x, h*.23, w*(x+.10), h*.74), fill=(8, 8, 12))

    charts = {"lid": board(55, 15, lid, black), "slope": board(55, 22, slope, black, .9),
              "end": Chart(shade(black, .9), 10, 10), "front": Chart(black, 56, 10, front),
              "pad": number_pad(black, (60, 60, 68), silver, (16, 16, 20)), "padside": Chart((24, 24, 30), 8, 8),
              "cord": Chart((20, 20, 24), 6, 6)}
    body = profile([(-44, 15), (-44, -16), (-14, -16), (-10, -9), (46, 1), (46, 11), (40, 15)], 55, "end",
                   lambda z, y: "lid" if y < -11 else "slope" if -10 < y < 2 and z > 0 else "front" if z > 34 else None)
    parts = [Part("base", body)]
    plug_pad(rounded(-13, -24, 13, 24, (5,) * 4, 2), "pad", (24, 24, 58), parts, (-6, 8, 46))
    charts.update({"post": Chart((150, 152, 164), 6, 6), "knob": Chart((14, 14, 18), 8, 8)})
    parts.append(Part("pad", cylinder(3, 6, 6, "post", "post"), at=(24, 3, 68), turn=(("x", -.14),)))
    parts.append(Part("pad", cylinder(8, 4.5, 8, "knob", "knob"), at=(24, -3, 75), turn=(("x", -.14),)))
    return wired("atari5200", 3200, charts, parts)


def atari7800():
    black, silver = (30, 30, 36), (196, 198, 206)

    def top(d, at, box_, disc_, line_):
        box_(-52, -18, 52, 18, silver)
        for k, c in enumerate(((220, 60, 50), (240, 150, 40), (240, 220, 60), (70, 180, 90), (60, 120, 220))):
            box_(-52, 7 + k * 2.2, 52, 9.4 + k * 2.2, c)
        box_(-21, -10, 21, 1, (10, 10, 12), 2)

    def slope(d, at, box_, disc_, line_):
        box_(-30, 10, -18, 13, (90, 92, 104), 1)

    charts = {"top": board(52, 23, top, black, 1.0), "slope": board(52, 14, slope, black, .8),
              "end": Chart(shade(black, .9), 10, 10), "front": Chart(shade(black, 1.2), 40, 8),
              **stick_charts((34, 34, 40), (200, 50, 46))}
    body = profile([(-36, 10), (-36, -8), (10, -8), (36, 3), (36, 10)], 52, "end",
                   lambda z, y: "top" if y < -7 else "slope" if y < 1 and z > 6 else "front")
    parts = [Part("base", body)]
    stick(parts, (18, 20, 52), 11, 16)
    cord_to(parts, (-10, 7, 36), (8, 21, 52))
    return wired("atari7800", 3200, charts, parts)


def docked(name, body, deck, face, extras, outline=None, high=15, front=None, loop=3000, side=None):
    """A machine seen from above and a little in front: its top tells it."""
    outline = outline or rounded(-54, -36, 54, 36, (5,) * 4, 2)
    charts = {"deck": flat(body, outline, deck, 1.1), "side": Chart(side or shade(body, .86), 8, 8),
              "front": Chart(face, 56, 12, front)}
    zmax = max(p[1] for p in outline)
    parts = [Part("base", lying(outline, -4, high, "deck", "side")),
             Part("front", quad(max(abs(p[0]) for p in outline if p[1] > zmax - 9) * .9, (high + 4) * .36, "front"),
                  at=(0, (high - 4) / 2, zmax + .4))]
    for part_name, faces, at, more in extras:
        charts.update(more)
        parts.append(Part(part_name, faces, at=at))
    return Model(name, loop, charts, parts, lambda part, t: still(), fit=True)


def every(chart):
    return {k: chart for k in ("front", "back", "left", "right", "top", "bottom", "edge")}


def coleco():
    black, silver = (44, 44, 50), (186, 188, 196)

    def deck(d, at, box_, disc_, line_):
        box_(-51, -33, 0, 16, (8, 8, 10), 3)
        for y in (-21, 2):
            box_(-49, y-10, -2, y+10, (60, 60, 66), 2)
            disc_(-41, y, 7, (12, 14, 18))
            for row in range(3):
                for col in range(4):
                    x, v = -25 + col*5.4, y-7 + row*5
                    box_(x, v, x+4, v+3.8, (216, 216, 218), .7)
        ribs(box_, 3, 51, -32, -24, 3, (10, 10, 12))
        ribs(box_, -50, -13, 19, 32, 3, (10, 10, 12))
        box_(11, -13, 46, 4, (142, 142, 144), 2)
        box_(14, 8, 45, 17, (12, 12, 16), 1)
        box_(17, 10, 42, 16, silver)
        box_(5, 19, 50, 31, silver, 1)
        box_(6, 26, 49, 29, black)

    def front(d, w, h, rng):
        d.rectangle((0, h * .12, w, h * .5), fill=silver)
        for k, c in enumerate(((220, 60, 50), (240, 200, 60), (70, 180, 90), (60, 120, 220))):
            d.rectangle((w * (.08 + k * .045), h * .2, w * (.115 + k * .045), h * .42), fill=c)
        d.rectangle((w * .62, h * .04, w * .92, h * .9), fill=(6, 6, 8), outline=(110, 112, 124), width=3)

    knobs = [("knob%d" % i, cylinder(7, 5.6, 8, "knob", "tip", r2=4), (-41, -8, z),
              {"knob": Chart(black, 8, 8), "tip": Chart((232, 230, 218), 8, 8)})
             for i, z in enumerate((-21, 2))]
    return docked("coleco", black, deck, black, knobs, front=front)


def intellivision():
    brown, gold, dark = (92, 58, 36), (204, 168, 96), (30, 26, 24)

    def deck(d, at, box_, disc_, line_):
        box_(-54, -28, 54, 28, gold, 2)
        for x in (-48, 24):
            box_(x, -28, x + 24, 28, dark, 3)
            keypad(box_, disc_, x + 4.6, -24, (200, 190, 170), 5.4)
            disc_(x + 12, 13, 8, gold)
            disc_(x + 12, 13, 3, (150, 118, 60))
        box_(-18, -20, 18, -8, (10, 10, 10), 2)
        letters(d, at, -16, 2, 32, 5, dark, (.25, .25, .25, .25))
        for x in (-16, 4):
            box_(x, 16, x + 12, 22, dark, 1)

    def front(d, w, h, rng):
        d.rectangle((0, h * .08, w, h * .24), fill=gold)
        for k in range(8):
            y = h * (.3 + .08 * k)
            d.line((0, y, w, y + rng.randrange(-4, 5)), fill=shade(brown, .7 + .4 * rng.random()), width=2)

    return docked("intellivision", brown, deck, brown, [], outline=rounded(-58, -30, 58, 30, (4,) * 4, 1), high=13, front=front)


def channelf():
    wood, black = (110, 63, 38), (44, 44, 50)

    def deck(d, at, box_, disc_, line_):
        box_(-41, -30, 41, -24, (18, 18, 23))
        line_(-41, -26, 41, -26, (216, 180, 100), 1.6)
        letters(d, at, -36, -23, 32, 4, (220, 220, 212), (.35, .18, .23, .24))

    def keys(d, at, box_, disc_, line_):
        box_(-43, -9, -1, 7, (14, 14, 18))
        for k in range(5):
            box_(-42 + k * 8, -5, -36 + k * 8, 3, (255, 204, 45) if not k else (250, 238, 204), 1)
        box_(6, -12, 43, 6, (16, 16, 20), 1)
        line_(12, 3, 36, 3, (160, 150, 130), 1.5)

    def grip(d, w, h, rng):
        for k in range(10):
            d.line((w * .1, h * k / 10, w * .9, h * k / 10), fill=(86, 86, 94), width=4)

    charts = {"deck": board(46, 26, deck, black), "wood": Chart(wood, 24, 10), "dark": Chart((16, 16, 20)),
              "keys": board(46, 13, keys, (74, 74, 80)), "edge": Chart((84, 84, 92)),
              "handle": Chart(black, 16, 36, grip), "tip": Chart((20, 20, 24)), "cord": Chart(black)}
    parts = [Part("base", box(49, 7, 39, 2, dict(every("wood"), top="keys")), at=(0, 11, 0)),
             Part("top", box(48, 9, 26, 2, dict(every("wood"), top="deck", front="edge")), at=(0, -5, -13)),
             Part("slot", quad(19, 7, "dark"), at=(23, -3, 13.3)),
             Part("buttons", quad(46, 13, "keys"), at=(0, 3.7, 26), turn=(("x", .25),))]
    # Two long grips with a triangular head. Fan them out from one side.
    for i, x in enumerate((0, 28)):
        name = "wand%d" % i
        parts += [Part(name, box(7, 19, 6, 2, dict(every("dark"), front="handle")), at=(x, 28, 55)),
                  Part(name, cylinder(3, 3, 6, "edge", "tip"), at=(x, 7, 55)),
                  Part(name, cylinder(9, 4, 3, "tip", "edge", r2=7), at=(x, 1, 55)),
                  Part("cord", tube(((x-16, 10, 39), (x-16, 24, 44), (x-12, 44, 50), (x, 44, 55)), 1, "cord"))]

    def pose(part, t):
        if part == "wand0":
            return about((0, 44, 55), rot("z", -.12 - .05 * pulse(t, .12, .46)))
        if part == "wand1":
            return about((28, 44, 55), rot("z", .04 + .04 * pulse(t, .56, .4)))
        return still()

    return Model("channelf", 3000, charts, parts, pose, fit=True)


def odyssey2():
    silver, black, red = (188, 190, 196), (30, 30, 36), (206, 50, 46)

    def rear(d, at, box_, disc_, line_):
        box_(-30, -8, 14, 1, black, 2)
        box_(28, -8, 36, 2, red, 1)
        ribs(box_, -50, -36, -9, 8, 4.4, shade(silver, .55), 1.6)

    def keys(d, at, box_, disc_, line_):
        box_(-48, -19, 48, 17, black, 3)
        for j in range(4):
            for i in range(11 - (j == 3)):
                x, y = -45 + i * 8.2 + j * 1.2, -16 + j * 8
                box_(x, y, x + 6, y + 5.6, (168, 170, 180), 1)

    charts = {"rear": board(52, 13, rear, silver), "keys": board(52, 22, keys, silver, 1.1),
              "end": Chart(shade(silver, .84), 10, 10), "front": Chart(shade(silver, .92), 40, 8),
              **stick_charts((40, 40, 48), (30, 30, 34))}
    body = profile([(-38, 10), (-38, -11), (-8, -11), (36, 1), (36, 10)], 52, "end",
                   lambda z, y: "rear" if y < -10 else "keys" if y < 0 and z > 0 else "front")
    parts = [Part("base", body)]
    stick(parts, (22, 21, 53), 11, 17)
    cord_to(parts, (-10, 7, 36), (12, 22, 53))
    return wired("odyssey2", 3200, charts, parts)


def sega32x():
    neck = rounded(-25, -12, 25, 16, (4,) * 4, 1)
    cap = rounded(-41, -24, 41, 21, (19, 19, 14, 14), 3)

    def top(d, at, box_, disc_, line_):
        box_(-25, -18, 25, -9, (8, 8, 10), 3)
        line_(-28, -1, 0, 15, (108, 112, 128), 1.3)
        line_(0, 15, 28, -1, (108, 112, 128), 1.3)
        box_(-6, 0, 6, 4, (188, 190, 196), 1)

    system = megadrive()
    system.name = "sega32x"
    system.charts["top"].w = system.charts["top"].h = 44
    system.charts.update(podtop=flat((62, 64, 76), cap, top, .8), podside=Chart((48, 50, 60)),
                         rim=Chart((72, 74, 84)))
    system.parts += [Part("neck", lying(neck, -24, -10, "podside", "podside")),
                     Part("cap", sloped(cap, -39, -24, .20, "podtop", "podside")),
                     Part("lip", sloped(cap, -24, -20, -.04, "rim", "rim"))]
    return system


def lidded(name, body, ring, base, deck, top, under, front, pad, face, pad_color, r, at_z, hinge_open=.1):
    """A top loader: a round lid that lifts to show the disc going round."""
    lid = [(r * math.cos(2 * math.pi * k / 16), r * math.sin(2 * math.pi * k / 16)) for k in range(16)]
    charts = {"deck": flat(body, base, deck, .75), "lid": flat(ring, lid, top, 1.0), "inner": flat((150, 152, 162), lid, under, .4),
              "front": Chart(shade(body, 1.1), 56, 14, front), "side": Chart(shade(body, .86), 8, 8),
              "pad": flat(pad_color, pad, face, 1.1), "padside": Chart(shade(pad_color, .8), 8, 8), "cord": Chart((24, 24, 30), 6, 6),
              "disc": Chart((190, 196, 210), 20, 20, lambda d, w, h, rng: (
                  d.ellipse((0, 0, w, h), fill=(196, 200, 210)), d.pieslice((0, 0, w, h), 20, 70, fill=(230, 214, 140)),
                  d.ellipse((w * .36, h * .36, w * .64, h * .64), fill=(60, 62, 74))))}
    cover = []
    for ring_, chart, *uv in lying(lid, -2.6, .3, "lid", "side"):
        if chart == "side" and all(abs(p[1] - .3) < 1e-6 for p in ring_):
            chart = "inner"
            uv = [np.array([[p[0], p[2]] for p in ring_]) / (r * 2) + .5]
        cover.append((ring_, chart, *uv))
    zmax = max(p[1] for p in base)
    parts = [Part("base", lying(base, -4, 17, "deck", "side")),
             Part("disc", cylinder(r * .7, .1, 10, "disc", "disc", axis="y"), at=(0, -4.62, at_z)),
             Part("lid", cover, at=(0, -5.1, at_z)), Part("front", quad(32, 8, "front"), at=(0, 8, zmax + .4))]
    plug_pad(pad, "pad", (0, 32, zmax + 9), parts, (-18, 9, zmax))

    def pose(part, t):
        opened = min(1.0, max(0.0, math.sin(math.pi * min(1, max(0, (t - .08) / .84))) * 1.8))
        if part == "lid":
            return about((0, -5, at_z - r), rot("x", hinge_open * opened))
        if part == "disc":
            return about((0, -4.6, at_z), rot("y", t))
        return still()

    return wired(name, 3600, charts, parts, pose)


def neogeocd():
    black, gold = (36, 36, 42), (214, 176, 90)
    base = rounded(-48, -42, 48, 40, (6, 6, 18, 18), 3)

    def deck(d, at, box_, disc_, line_):
        disc_(0, -10, 32, (96, 98, 110))
        disc_(0, -10, 30, (16, 16, 20))
        for x in (-40, 30):
            box_(x, 26, x + 10, 32, (150, 152, 164), 2)
        letters(d, at, -16, 26, 32, 4, gold, (.34, .33, .33))

    def top(d, at, box_, disc_, line_):
        disc_(0, 0, 27, (90, 92, 104))
        disc_(0, 0, 24.5, black)
        letters(d, at, -17, -4, 34, 6, (232, 232, 240), (.26, .26, .24, .24))
        line_(-14, 8, 14, 8, gold, 2.4)

    def under(d, at, box_, disc_, line_):
        disc_(0, 0, 8, (90, 92, 104))

    def front(d, w, h, rng):
        for x in (.14, .64):
            d.ellipse((w * x, h * .2, w * (x + .12), h * .84), fill=(10, 10, 12))
            d.ellipse((w * (x + .14), h * .3, w * (x + .22), h * .74), fill=(10, 10, 12))
        d.rectangle((w * .44, h * .4, w * .56, h * .6), fill=gold)

    pad = rounded(-30, -12, 30, 16, (7, 7, 12, 12), 3)

    def face(d, at, box_, disc_, line_):
        disc_(-16, 2, 10, (16, 16, 20))
        disc_(-16, 1, 5.6, (90, 92, 104))
        for x, y, c in ((7, 7, (214, 56, 56)), (13, -1, (236, 196, 50)), (20, -5, (60, 170, 80)), (25, 4, (60, 110, 210))):
            disc_(x, y, 3.3, c)

    return lidded("neogeocd", black, black, base, deck, top, under, front, pad, face, (44, 44, 52), 27, -10)


def threedo():
    black, silver = (34, 34, 40), (178, 180, 190)
    base = rounded(-45, -36, 45, 38, (3,) * 4, 1)
    top_ = rounded(-36, -32, 36, 26, (8, 8, 16, 16), 3)

    def deck(d, at, box_, disc_, line_):
        box_(-40, -34, 40, 32, (24, 24, 28), 8)

    def top(d, at, box_, disc_, line_):
        box_(-30, -26, 30, 20, (78, 80, 92), 10)
        box_(-27, -23, 27, 17, (50, 50, 60), 9)

    def front(d, w, h, rng):
        d.rounded_rectangle((w * .1, h * .12, w * .9, h * .56), 6, fill=(44, 44, 54), outline=(130, 132, 146), width=5)
        d.rectangle((w * .4, h * .66, w * .6, h * .82), fill=(214, 180, 90))

    pad = [(-26, -10), (26, -10), (32, -2), (30, 14), (22, 18), (13, 9), (-13, 9), (-22, 18), (-30, 14), (-32, -2)]

    def face(d, at, box_, disc_, line_):
        cross(box_, -18, 0, 7, 2.4, (8, 8, 10))
        for x, y in ((11, 4), (18, 0), (25, -3)):
            disc_(x, y, 3.3, (214, 56, 56))

    charts = {"deck": flat(black, base, deck, .75), "top": flat((46, 46, 54), top_, top, 1.1),
              "front": Chart(black, 60, 20, front), "side": Chart(shade(black, .86), 8, 8),
              "pad": flat((44, 44, 52), pad, face, 1.2), "padside": Chart((30, 30, 36), 8, 8), "cord": Chart((24, 24, 30), 6, 6)}
    parts = [Part("base", lying(base, -4, 18, "deck", "side")), Part("top", sloped(top_, -10, -4, .1, "top", "side")),
             Part("front", quad(36, 9, "front"), at=(0, 7, 38.4))]
    charts["foot"] = Chart((72, 74, 86), 16, 16, lambda d, w, h, rng: [d.line((w * k / 4, 0, w * k / 4, h), fill=(30, 30, 36), width=w // 12) for k in (1, 2, 3)])
    charts["cream"] = Chart((228, 218, 180), 6, 6)
    for x in (-45, 45):
        for z in (-33, 35):
            parts.append(Part("foot", cylinder(9, 12, 8, "foot", "foot"), at=(x, 7, z)))
        parts.append(Part("bar", quad(7, 1.8, "cream"), at=(x, 6, 44.6)))
    plug_pad(pad, "pad", (0, 32, 50), parts, (-20, 9, 40))
    return wired("threedo", 3200, charts, parts)


def neogeo():
    black, gold = (34, 34, 40), (214, 176, 90)
    base = rounded(-58, -34, 58, 32, (4, 4, 10, 10), 2)

    def deck(d, at, box_, disc_, line_):
        box_(-33, -26, 33, -10, (70, 72, 84), 4)
        box_(-30, -22, 30, -15, (4, 4, 6), 2)
        disc_(-42, 14, 8, (12, 12, 14))
        disc_(-42, 14, 4, (206, 60, 50))
        disc_(42, 14, 5, (90, 92, 104))
        letters(d, at, -20, 10, 40, 7, gold, (.26, .26, .24, .24))

    def front(d, w, h, rng):
        for x in (.14, .72):
            d.rounded_rectangle((w * x, h * .25, w * (x + .14), h * .75), 8, fill=(10, 10, 12))

    def face(d, at, box_, disc_, line_):
        disc_(-30, 3, 11, (12, 12, 14))
        for x, y, c in ((-4, 12, (214, 56, 56)), (11, 3, (236, 196, 50)), (27, -1, (60, 170, 80)), (43, 3, (60, 110, 210))):
            disc_(x, y, 7, c)
        letters(d, at, -8, -17, 30, 4, gold, (.34, .33, .33))

    charts = {"deck": flat(black, base, deck, .8), "front": Chart(shade(black, 1.15), 56, 10, front), "side": Chart(shade(black, .86), 8, 8),
              "board": board(52, 25, face, (46, 46, 56), 1.0), "cord": Chart((24, 24, 30), 6, 6),
              "post": Chart((160, 162, 172), 6, 6), "knob": Chart((30, 30, 34), 8, 8)}
    parts = [Part("base", lying(base, -2, 12, "deck", "side")), Part("front", quad(44, 5, "front"), at=(0, 5, 32.4)),
             Part("pad", lying([(-52, -25), (52, -25), (52, 25), (-52, 25)], -5, 5, "board", "side"), at=(0, 24, 66)),
             Part("pad", cylinder(3, 8, 6, "post", "post"), at=(-30, 12, 69)),
             Part("pad", cylinder(9, 5, 8, "knob", "knob"), at=(-30, 3, 69))]
    cord_to(parts, (-10, 6, 32), (0, 22, 42))
    return wired("neogeo", 3200, charts, parts)


def ngp():
    silver, lens, dark = (176, 182, 198), (40, 42, 52), (44, 46, 56)
    half = [(30, -34), (46, -32), (54, -24), (56, 20), (48, 32), (30, 35)]
    outline = [(-x, y) for x, y in half[::-1]] + half

    def front(d, at, box_, disc_, line_):
        box_(-24, -27, 24, 24, lens, 4)
        box_(-18, -20, 18, 16, (130, 170, 200))
        box_(-18, 4, 18, 16, (90, 160, 90))
        box_(-6, -6, 4, 5, (230, 90, 70))
        disc_(-40, -4, 10, (130, 134, 150))
        disc_(-40, -4, 5.6, dark)
        disc_(37, 5, 5.2, dark)
        disc_(46, -6, 5.2, dark)
        line_(36, -22, 46, -22, dark, 3.4)
        for k, c in enumerate(((220, 60, 60), (236, 190, 50), (60, 170, 90), (60, 110, 210), (170, 80, 190))):
            box_(-15 + k * 6, 27, -10 + k * 6, 30, c)
        for k in range(12):
            disc_(-46 + (k % 4) * 3.8, 16 + (k // 4) * 3.8, 1, dark)
    return handheld_model("ngp", 2600, outline, 9, silver, front)


def lynx():
    black, lens, orange, dark = (54, 54, 62), (14, 14, 18), (240, 150, 40), (16, 16, 20)
    half = [(34, -30), (50, -33), (62, -26), (66, -6), (64, 16), (52, 31), (36, 27)]
    outline = [(-x, y) for x, y in half[::-1]] + half

    def front(d, at, box_, disc_, line_):
        box_(-27, -23, 27, 22, lens, 3)
        box_(-21, -15, 21, 16, (60, 90, 190))
        box_(-21, 3, 21, 16, (80, 160, 80))
        box_(-7, -7, 5, 5, (236, 190, 60))
        letters(d, at, -18, -21, 36, 4.6, orange, (.27, .25, .24, .24))
        disc_(-47, -5, 12, (30, 30, 36))
        cross(box_, -47, -5, 9, 3, dark)
        for x, y in ((42, 6), (53, 2), (42, 18), (53, 14)):
            disc_(x, y, 4, dark)
        for y in (-18, -8):
            box_(30, y, 37, y + 5, (110, 112, 124), 1)
        for k in range(20):
            disc_(40 + (k % 5) * 3.8, -26 + (k // 5) * 4, 1.1, dark)
    return handheld_model("lynx", 2600, outline, 11, black, front)


def megaduck():
    white, lens, teal, dark = (226, 228, 232), (58, 70, 92), (40, 150, 170), (60, 72, 96)
    outline = [(-28, -52), (28, -52), (33, -47), (33, -22), (37, -18), (37, -2), (33, 2), (33, 40), (26, 50),
               (14, 54), (-26, 54), (-33, 47), (-33, -47)]

    def front(d, at, box_, disc_, line_):
        box_(-27, -46, 27, 2, lens, 6)
        box_(-19, -38, 19, -6, (150, 184, 90))
        box_(-10, -26, 6, -22, (60, 90, 50))
        box_(-6, -18, 10, -14, (60, 90, 50))
        disc_(-16, 18, 11, teal)
        cross(box_, -16, 18, 7.4, 2.4, (20, 90, 108))
        disc_(24, 14, 6, teal)
        disc_(9, 21, 6, teal)
        for x in (-12, 6):
            box_(x, 35, x + 10, 39, dark, 2)
        letters(d, at, -22, 43, 30, 4.4, dark, (.26, .24, .26, .24))
    return handheld_model("megaduck", 2600, outline, 9, white, front)


def arduboy():
    card, red, lens = (150, 176, 196), (226, 48, 56), (10, 10, 14)
    outline = rounded(-32, -52, 32, 52, (6,) * 4, 2)

    def front(d, at, box_, disc_, line_):
        box_(-30, -50, 30, 50, (206, 222, 234), 5)
        box_(-27, -47, 27, 47, (234, 234, 230), 3)
        box_(-22, -40, 22, -14, (90, 104, 120), 1)
        box_(-20, -38, 20, -16, lens, 1)
        box_(-17, -36, 3, -31, (236, 240, 250))
        box_(-8, -25, 16, -20, (236, 240, 250))
        for x in range(-20, 22, 5):
            line_(x, -12, x + 4, -5, (122, 136, 142), 1)
            box_(x, 33, x + 2, 36, (164, 168, 164))
        box_(9, 30, 23, 44, (84, 88, 98))
        box_(10, 31, 22, 43, lens)
        cross(box_, -13, 15, 11, 4, lens)
        disc_(9, 22, 5.5, red)
        disc_(19, 12, 5.5, red)
        box_(-9, 39, 9, 47, (134, 140, 154), 1)
        box_(-6, 41, 6, 46, lens)
        for x in (-27, 27):
            for y in (-46, 46):
                disc_(x, y, 2.6, (170, 180, 196))

    return handheld_model("arduboy", 2600, outline, 3, card, front, (170, 180, 200))


def gamewatch():
    orange, gold, black, cream = (214, 108, 40), (214, 180, 110), (30, 28, 28), (236, 230, 214)
    lid = rounded(-46, -28, 46, 28, (5,) * 4, 2)

    def screen(d, box_, y0, y1):
        box_(-28, y0, 28, y1, black, 2)
        box_(-25, y0 + 3, 25, y1 - 3, (184, 194, 180))
        for k in range(3):
            x = -25 + (k % 2)*13
            box_(x, y0 + 9 + k * 10, x + 37, y0 + 11.4 + k * 10, (150, 70, 50))
            x += 9 if k % 2 else 26
            box_(x, y0+3+k*10, x+3, y0+9+k*10, (82, 92, 82))
        box_(-14, y0 + 14, -9, y0 + 21, black)

    def inner(d, at, box_, disc_, line_):
        screen(d, box_, -23, 19)
        for x in (-39, 34):
            box_(x, -20, x + 5, -15, gold, 1)

    def keys(d, at, box_, disc_, line_):
        screen(d, box_, -22, 18)
        box_(-43, -20, -31, -8, cream, 2)
        cross(box_, -37, 10, 8, 2.8, black)
        disc_(37, 9, 7.6, cream)
        disc_(37, 9, 4.6, black)
        for y in (-18, -12, -6):
            box_(33, y, 41, y + 3.4, black, 1)

    def outer(d, at, box_, disc_, line_):
        box_(-42, -20, 42, 20, gold, 2)
        letters(d, at, -24, -4, 48, 8, black, (.26, .26, .24, .24))

    charts = {"inner": flat(orange, lid, inner, 1.1), "outer": flat(orange, lid, outer, .6), "keys": flat(orange, lid, keys, 1.1),
              "edge": Chart(shade(orange, .82), 8, 8), "base": Chart(shade(orange, .7), 8, 8)}
    return Model("gamewatch", 3400, charts, clamshell(lid, lid), fold_lid, fit=True)


# ---- games: one physical object per format, one label per game ----

def label(w, h, x, y, z, name="paper"):
    return Part(name, quad(w, h, "@cover"), at=(x, y, z))


def cartridge(name, outline, paper, color, depth=6):
    """The shell has its own stepped outline. The inset, grip and screws are paint."""
    w, h, cy = paper
    left, right = min(x for x, y in outline), max(x for x, y in outline)
    top, bottom = min(y for x, y in outline), max(y for x, y in outline)
    ink, rim = shade(color, .46), shade(color, 1.3)
    dark = name in ("advance", "clear", "card", "round", "floppy")
    if dark:
        rim = tuple(min(222, c + 49) for c in color)
    steel = (158, 163, 174)

    def face(d, at, rect, dot, line):
        rect(-w-3, cy-h-3, w+3, cy+h+3, rim, 3)
        rect(-w-3, cy-h-3, w+3, cy+h+1, ink, 3)
        rect(-w-1, cy-h-1, w+1, cy+h+1, shade(ink, .55), 1)
        if name in ("small", "clear", "advance"):
            rect(-w+1, top+4, w-1, cy-h-5, ink, 5)
            rect(-w+3, top+5, w-3, cy-h-6, color, 4)
            if dark:
                line(-w+5, top+5, w-5, top+5, (175, 191, 204), .95)
                line(-w+3, cy-h-5, w-3, cy-h-5, rim, 1.2)
            letters(d, at, -w*.58, top+6.4, w*1.16, 2.6, rim, (.22, .3, .15, .33))
            for i in range(3):
                y = top + 5 + 3*i
                for x in (left+2, right-11):
                    line(x, y, x+9, y, ink, 1.5)
                    line(x, y+1, x+9, y+1, rim, 1)
        elif name == "tall":
            for y in range(-45, 30, 5):
                line(-31, y, -22, y, ink, 2.5)
                line(-31, y+2, -22, y+2, rim, 1)
            rect(-16, 24, 16, 31, ink, 2)
        elif name == "wide":
            for side in (-1, 1):
                for y in range(-24, 16, 8):
                    line(39.5*side, y, 49*side, y, ink, 2.2)
                    line(39.5*side, y+2, 49*side, y+2, rim, 1)
            rect(-45, 25, 45, 31, ink, 2)
            rect(-44, 26, 44, 30, color, 2)
        elif name in ("arch", "round"):
            for sign in (-1, 1):
                for x in range(36, 48, 3):
                    line(x*sign, -16, x*sign, 19, ink, 1.5)
                dot(40*sign, 23, 2.8, ink)
                dot(40*sign, 23, 1.4, steel)
        elif name == "floppy":
            rect(-36, -49, 30, -14, ink, 2)
            rect(8, -48, 24, -18, (12, 12, 18))
            for x in (-45, 38):
                rect(x-1, 35, x+8, 44, rim)
                rect(x, 36, x+7, 43, (4, 4, 8))
        if name not in ("floppy", "wide"):
            y = bottom - (5 if name == "advance" else 7)
            d.polygon([at(-5, y-2), at(5, y-2), at(0, y+3)], fill=ink)
            line(-4, y-3, 4, y-3, rim, 1.2)

    def back(d, at, rect, dot, line):
        rect(left+5, top+9, right-5, 6, ink, 3)
        rect(left+7, top+10, right-7, 5, color, 3)
        for y in range(int(top+14), 2, 5):
            line(left+12, y, right-14, y, rim, 1.4)
        if name == "card":
            for x in range(-34, 33, 6):
                rect(x, 13, x+4, 43, (214, 164, 70))
        else:
            for x in (-w*.66, w*.66):
                dot(x, 16, 3, ink)
                dot(x, 16, 1.6, steel)

    def seam(d, w, h, rng):
        d.rectangle((0, 0, w, h*.50), fill=shade(color, .93))
        d.rectangle((0, h*.45, w, h*.62), fill=shade(color, .38))
        d.rectangle((0, h*.62, w, h*.71), fill=rim)

    charts = {"front": flat(color, outline, face, 1.15), "back": flat(color, outline, back, .54),
              "lip": Chart(rim, gloss=.54), "edge": Chart(shade(color, .81), 4, 16, seam, .19)}
    charts["front"].gloss = .39 if dark else .19
    shell = []
    for ring, chart, *uv in rimmed(outline, -depth, depth, min(depth*.25, 1.4), "front", "lip", "edge"):
        if all(v[2] == -depth for v in ring):
            chart = "back"
            uv = [np.clip([((right-x)/(right-left), (y-top)/(bottom-top)) for x, y, z in ring], 0, 1)]
        shell.append((ring, chart, *uv))
    parts = [Part("body", shell), label(w, h, 0, cy, depth+.24)]
    if name == "floppy":
        def shutter(d, w, h, rng):
            d.rectangle((w*.64, h*.1, w*.88, h*.92), fill=ink)
            d.line((0, h*.94, w, h*.94), fill=(240, 244, 255), width=4)
        charts["shutter"] = Chart(steel, 52, 32, shutter)
        parts.append(Part("shutter", quad(24, 16, "shutter"), at=(4, -32, depth+.5)))

    def pose(part, t):
        if part == "shutter":
            return np.eye(3), (-16 * min(1, pulse(t, .2, .52) * 1.4), 0, 0)
        return still()

    return Model(name, 3000, charts, parts, pose)


def jewel():
    """An opening jewel case with a hinged cover and a disc locked to the tray."""
    def tray(d, at, rect, dot, line):
        dot(3, 0, 39, (12, 14, 22))
        for x in (-39, 39):
            for y in (-34, 34):
                dot(x, y, 2, (108, 112, 128))

    def spine(d, w, h, rng):
        for x in range(0, w, 9):
            d.line((x, 0, x, h), fill=(100, 105, 118), width=3)

    def inlay(d, w, h, rng):
        d.rectangle((w*.04, h*.04, w*.96, h*.96), fill=(200, 204, 214))
        d.rectangle((w*.085, h*.1, w*.91, h*.61), fill=(42, 50, 72))
        for i in range(4):
            y = h*(.67+.063*i)
            d.rectangle((w*.1, y, w*(.67 if i%3 else .84), y+h*.024), fill=(94, 105, 124))

    shell = (157, 171, 188)
    charts = {"edge": Chart(shell, 8, 8), "tray": board(46, 41, tray, (40, 44, 56), .65),
              "rim": Chart((236, 239, 248)),
              "spine": Chart((22, 25, 34), 12, 68, spine), "inlay": Chart((86, 94, 110), 46, 46, inlay)}
    parts = [Part("tray", box(46, 41, 3, 1, dict(every("edge"), front="tray"))),
             Part("disc", cylinder(36, .6, 24, "rim", "rim", axis="z", under="@disc"), at=(3, 0, 4)),
             Part("hinge", box(4, 41, 2.5, .65, dict(every("edge"), front="spine")), at=(-42, 0, 5.5)),
             Part("cover", box(42, 41, 1, .7, dict(every("edge"), back="inlay")), at=(4, 0, 7)),
             Part("cover", quad(33, 19, "@cover"), at=(4, -12, 5.8), turn=(("y", .5),)),
             label(39.5, 38.5, 4, 0, 8.2, "cover")]

    def pose(part, t):
        opened = min(1., pulse(t, .08, .84) ** 2 * 1.25)
        if not part:  # the tray leans back to make room for the door
            return np.eye(3), (10 * opened, -4 * opened, -38 * opened)
        if part == "cover":
            return about((-38, 0, 7), rot("y", -.294 * opened))
        return still()

    return Model("jewel", 4200, charts, parts, pose)


def pocket_disc():
    """A portrait sleeve slides aside, leaving the disc turning in its shell."""
    outline = rounded(-34, -33, 34, 33, (32, 32, 6, 6), 4)

    def front(d, at, rect, dot, line):
        dot(0, -1, 31.5, (88, 95, 112))
        dot(0, -1, 30, (214, 220, 230))
        rect(-30, 24, -23, 29, (72, 82, 98), 2)
        rect(23, 24, 30, 29, (72, 82, 98), 2)

    charts = {"case": flat((242, 242, 236), outline, front),
              "rim": Chart((150, 158, 172)), "glass": Chart((229, 233, 246), gloss=.8),
              "inset": Chart((46, 56, 79))}
    parts = [Part("shell", extrude(outline, -4, 4, "case", "rim"), at=(17, 8, -5)),
             Part("record", cylinder(28, .45, 20, "rim", "rim", axis="z", under="@disc"), at=(17, 7, 0)),
             Part("sleeve", box(30, 49, 3, .85, dict(every("glass"), front="inset")), at=(-15, 0, 6)),
             label(28, 47, -15, 0, 9.3, "sleeve")]

    def pose(part, t):
        open_by = min(1., pulse(t, .04, .92) ** 2 * 1.56)
        if part == "sleeve":
            return about((-15, 0, 6), rot("z", -.014 * open_by), (-10 * open_by, -open_by, 0))
        if part == "record":
            turn = min(1., max(0., (t - .19) / .62))
            return about((17, 7, 0), rot("z", turn * turn * (3 - 2 * turn)))
        return still()
    return Model("pocket", 3800, charts, parts, pose)


def arcade_game():
    model = cabinet()
    model.name = "arcade"
    model.parts = [part for part in model.parts if part.name != "screen"]
    model.parts.append(Part("glass", quad(20, 19, "@cover"), at=(0, -11, 10.4), turn=(("x", .047),)))
    del model.charts["screen"]
    model.frames = lambda k: (0, 0)
    return model


# Home computers with a wedge keyboard and desktops with a separate drive.
def phone():
    outline = rounded(-25, -54, 25, 54, (12, 12, 16, 16), 3)

    def front(d, at, rect, dot, line):
        rect(-22, -49, 22, 12, (38, 44, 58), 7)
        rect(-7, -46, 7, -44, (122, 128, 136))
        rect(-18, -40, 18, -5, (156, 174, 187), 2)
        dot(0, 4, 7, (200, 210, 224))
        dot(0, 4, 4, (50, 64, 86))
        for x, color in [(-14, (82, 198, 82)), (14, (236, 74, 48))]:
            rect(x-4, 2, x+4, 6, color, 2)
        for y in range(15, 44, 8):
            for x in (-13, 0, 13):
                rect(x-5, y, x+5, y+5, (224, 230, 234), 2)
    return handheld_model("phone", 1800, outline, 8, (62, 84, 118), front)


def computer(desktop):
    body = (202, 197, 179) if desktop else (178, 160, 132)
    dark, steel = (38, 38, 42), (124, 120, 110)

    def surround(d, at, rect, dot, line):
        rect(-36, -27, 36, 23, steel, 5)
        rect(-34, -25, 34, 21, dark, 5)
        for x in range(-32, -8, 4):
            rect(x, 26, x+2, 28, dark)
        dot(31, 27, 2, (110, 226, 84))

    def keys(d, at, rect, dot, line):
        rect(-46, -12, 45, 15, (88, 78, 65), 2)
        for row in range(4):
            for col in range(13):
                x, y = -44+col*6.3+row, -10+row*5
                rect(x, y, x+5.2, y+3.8, (234, 226, 209) if desktop else dark, .5)
        rect(-22, 10, 17, 14, body)
        for row in range(4):
            rect(39, -10+row*5, 44, -6+row*5, steel)
        for i, color in enumerate(((212, 76, 56), (239, 189, 64), (77, 161, 197))):
            rect(-46+6*i, -17, -40+6*i, -14, color)

    def monitor(d, w, h, rng):
        for k in range(4):
            y = k*h/4
            d.rectangle((0, y, w, y+h/4), fill=(22, 32, 50) if desktop else (39, 61, 134))
            for j, width in enumerate((.56, .78, .33)):
                d.rectangle((w*.1, y+h*(.04+j*.032), w*width, y+h*(.05+j*.032)), fill=(166, 206, 226))
            if k < 2:
                d.rectangle((w*.1, y+h*.16, w*.18, y+h*.18), fill=(254, 242, 206))

    charts = {"edge": Chart(shade(body, .88), 10, 10), "bezel": board(41, 32, surround, body),
              "glass": Chart(dark, 40, 112, monitor), "keys": board(49, 20, keys, body, .8),
              "foot": Chart(steel), "slot": Chart(dark)}
    parts = [Part("monitor", box(42, 32, 19, 2, dict(every("edge"), front="bezel")), at=(0, -18, -19)),
             Part("screen", quad(31, 21, "glass"), at=(0, -20, .4), screen=True),
             Part("foot", box(31, 4, 15, 1, every("foot")), at=(0, 18, -17)),
             Part("keys", box(49, 20, 5 if desktop else 10, 1.6, dict(every("edge"), front="keys")),
                  at=(0, 27, 32), turn=(("x", .21),))]
    if desktop:
        parts += [Part("drive", box(47, 9, 24, 1.5, every("edge")), at=(0, 26, -12)),
                  Part("slot", quad(15, 2, "slot"), at=(24, 22, 12.4))]
    return Model("desktop" if desktop else "computer", 1800, charts, parts, lambda part, t: still(),
                 lambda k: (0, k // 3 * 28), fit=True)


def media():
    gray, black = (166, 170, 181), (52, 54, 65)
    yield cartridge("small", [(-43, -39), (-34, -39), (-34, -48), (41, -48), (43, -46),
                               (43, 46), (41, 48), (-41, 48), (-43, 46)], (34, 28, 6), gray)
    yield cartridge("clear", rounded(-43, -48, 43, 48, (11, 11, 3, 3)), (34, 28, 6), (92, 118, 148))
    yield cartridge("advance", [(-53, -32), (53, -32), (53, -18), (47, -18), (47, 32), (-47, 32),
                                 (-47, -18), (-53, -18)], (41, 20.5, 4.5), (84, 88, 99))
    yield cartridge("tall", [(-39, -51), (39, -51), (39, 35), (34, 35), (34, 51),
                              (-34, 51), (-34, 35), (-39, 35)], (20, 30, -13), (140, 145, 155))
    yield cartridge("wide", [(-53, -35), (53, -35), (53, 19), (48, 19), (48, 35),
                              (-48, 35), (-48, 19), (-53, 19)], (37, 26, -5), (193, 194, 202), 8)
    yield cartridge("round", rounded(-51, -33, 51, 34, (18, 18, 3, 3), 3), (33, 26, 0), black, 8)
    yield cartridge("arch", [(-52, -20), (-49, -25), (-32, -32), (-14, -35), (14, -35), (32, -32),
                              (49, -25), (52, -20), (52, 34), (41, 34), (41, 29), (34, 29), (34, 34),
                              (-34, 34), (-34, 29), (-41, 29), (-41, 34), (-52, 34)], (33, 23, 0), gray, 8)
    yield cartridge("card", [(-44, -47), (31, -47), (44, -34), (44, 41), (40, 46), (-44, 46)],
                    (36, 34, -4), black, 4)
    yield cartridge("floppy", [(-48, -48), (40, -48), (48, -40), (48, 48), (-48, 48)], (35, 24, 14), black, 3)
    yield jewel()
    yield pocket_disc()
    yield arcade_game()
    yield computer(False)
    yield computer(True)
    yield phone()


# ---- Home objects ----

# All of the miniatures share brushed silver, dark blue enamel and ice blue
# glass. Large details are painted on their surfaces at their final size.
SILVER = (183, 205, 234)
PEARL = (237, 244, 255)
STEEL = (93, 127, 181)
NAVY = (28, 49, 87)
INK = (10, 19, 43)
AQUA = (85, 218, 255)
GOLD = (250, 186, 80)


def materials(**more):
    colors = dict(silver=SILVER, pearl=PEARL, steel=STEEL, navy=NAVY, ink=INK, aqua=AQUA, gold=GOLD)
    return {**{k: Chart(v) for k, v in colors.items()}, **more}


def miniature(name, charts, parts, pose=None, loop=4000):
    for key, chart in charts.items():
        chart.gloss = {"ink": .03, "navy": .18, "silver": .86, "steel": .64, "gold": .60, "aqua": .92,
                       "metal": .38, "dial": .42, "key": .50, "paper": .04, "page": .04, "plate": .04}.get(key, .38)
    return Model("#" + name, loop, charts, parts, pose or (lambda part, t: still()))


def rimmed(outline, back, front, width, face, edge, side):
    """A beveled border following the painted face, even around an inside
    corner. The edge of the housing can carry a seam all the way around."""
    shell = extrude(outline, back, front, face, side)
    # The last quads run around the sides in winding order.
    sides = shell[-len(outline):]
    shell = shell[:-len(outline)]
    rim = np.array([ring[0][:2] for ring, _ in sides])
    delta = np.roll(rim, -1, axis=0) - rim
    normal = np.column_stack((delta[:, 1], -delta[:, 0])) / np.linalg.norm(delta, axis=1)[:, None]
    bisect = normal + np.roll(normal, 1, axis=0)
    outer = rim + bisect * (width / np.linalg.norm(bisect, axis=1))[:, None]
    rear = {tuple(inner): [*point, back] for inner, point in zip(rim, outer)}
    for i, (ring, chart, *_) in enumerate(shell):
        if ring[0][2] == back:
            shell[i] = ([rear[tuple(p[:2])] for p in ring], side)
    for i, ((p, _, _, q), _) in enumerate(sides):
        a, b = outer[i], outer[(i + 1) % len(rim)]
        low, high = [*a, front - width], [*b, front - width]
        shell.append(([p, low, high, q], edge))
        shell.append(([low, [*a, back], [*b, back], high], side, [(0, 0), (0, 1), (1, 1), (1, 0)]))
    return shell


def home_pad():
    half = [(0, -22), (12, -22), (22, -26), (36, -26), (43, -21), (49, -9), (55, 17),
            (54, 27), (49, 33), (42, 34), (36, 30), (24, 14), (17, 17), (10, 16), (4, 12), (0, 12)]
    outline = half + [(-x, y) for x, y in half[-2:0:-1]]

    def pad(d, at, rect, dot, line):
        for sign in (-1, 1):
            a = sign * 30
            d.polygon([at(sign * x, y) for x, y in [(26, 4), (48, -3), (56, 35), (39, 35)]], fill=STEEL)
            d.polygon([at(sign * x, y) for x, y in [(27, 5), (46, -3), (54, 26), (46, 32)]], fill=NAVY)
            line(sign * 48, 10, sign * 51, 23, (110, 172, 212), 1.6)
            for i in range(2):
                x, y = sign * (42 + i * 2.8), 16 + i * 5
                line(x - sign * 2, y + 1, x + sign * 3, y - 1, STEEL, 1.5)
            dot(a, -6, 16, STEEL)
            dot(a, -7, 15, INK)
            dot(a, -7, 13, NAVY)
            x = sign * 16
            dot(x, 8, 10, SILVER)
            dot(x, 7, 9, INK)
            dot(x, 6, 7, STEEL)
            dot(x, 6.8, 6, (47, 63, 89))
            dot(x, 6, 4, NAVY)
        cross(rect, -30, -6, 10, 3.6, INK)
        cross(rect, -30, -7.5, 10, 3.1, SILVER)
        for i, color in enumerate(((232, 88, 98), (99, 218, 155), AQUA, GOLD)):
            x, y = 30 + wave(i / 4 + .25) * 8, -7 + wave(i / 4) * 8
            dot(x, y, 4.8, INK)
            dot(x, y - .75, 3.8, color)
            dot(x - 1, y - 2.2, 1, PEARL)
        rect(-12, -21, 12, -7, NAVY, 4)
        rect(-8, -17, 8, -14, AQUA, 1.4)
        for x in (-8, 2):
            rect(x, -3, x + 6, 0, INK, 1.5)

    def seam(d, w, h, rng):
        d.rectangle((0, h * .47, w, h), fill=NAVY)
        d.rectangle((0, h * .46, w, h * .55), fill=INK)
        d.rectangle((0, 0, w, h * .08), fill=PEARL)

    parts = [Part("pad", rimmed(outline, -12, 8, 2.4, "face", "silver", "seam"))]
    for x in (-30, 30):
        parts.append(Part("trigger", box(11, 3, 6, 0, every("navy")), at=(x, -28, -1)))
    return miniature("play", materials(face=flat(PEARL, outline, pad, 1.12), seam=Chart(STEEL, 6, 22, seam)), parts)


def home_headphones():
    def arc(radius, i):
        angle = math.pi * (.97 - .94 * i / 12)
        return radius * math.cos(angle), -radius * math.sin(angle) + 2
    arch = [arc(47, i) for i in range(13)] + [arc(38, i) for i in range(12, -1, -1)]
    inlay = [arc(44, i) for i in range(13)] + [arc(42, i) for i in range(12, -1, -1)]
    parts = [Part("band", extrude(arch, -6, 6, "silver", "navy")),
             Part("trim", extrude(inlay, 6, 6.4, "aqua", "navy"))]
    for sign in (-1, 1):
        parts.append(Part("join", box(6, 10, 6, 2, every("steel")), at=(42 * sign, 2, 0)))
        # The shells, trim and cushions share a pivot. Even the closer
        # earcup still shows a slice of the cushion at the far turn.
        axis = -.182 if sign < 0 else .148
        angle = -.038 * sign
        for offset, r, thick, c in [(9, 17, 5, "silver"), (1, 20, 3, "aqua"), (-8, 22, 6, "steel")]:
            at = np.array([36*sign, 22, 0]) + rot("y", axis) @ rot("z", angle) @ [offset*sign, 0, 0]
            taper = 3 if offset < 0 else 0
            parts.append(Part("cup", cylinder(r - (taper if sign > 0 else 0), thick, 10, c, "pad" if offset < 0 else c,
                                               r - (taper if sign < 0 else 0), axis="x"),
                              at=at, turn=(("z", angle), ("y", axis)), smooth=True))

    def pads(d, at, rect, dot, line):
        for r, color in [(21, PEARL), (18, SILVER), (16, NAVY), (14, STEEL), (12, INK), (8, AQUA), (6, INK)]:
            dot(0, 0, r, color)
        dot(0, 0, 3, AQUA)
    return miniature("listen", materials(pad=board(22, 22, pads, PEARL)), parts)


def home_book():
    cream = (255, 244, 216)

    def paper(d, at, rect, dot, line):
        # A chapter heading, one paragraph, a little gold rule.
        rect(-16, -25, 5, -21, NAVY, 1)
        line(-16, -17, 16, -17, (210, 144, 55), 2)
        for y, end in ((-10, 16), (-4, 11), (2, 16), (8, 3), (17, 14), (23, 6)):
            line(-15 if y != 17 else -9, y, end, y, (83, 96, 122), 2.1)
        rect(17, -32, 22, 32, (216, 196, 165))
        rect(20, -32, 22, 32, (160, 138, 111))

    def plate(d, at, rect, dot, line):
        rect(-17, -25, 17, 6, (94, 180, 232))
        dot(-8, -16, 6, (255, 220, 117))
        d.polygon([at(-17, 2), at(4, -20), at(17, -2), at(17, 6), at(-17, 6)], fill=NAVY)
        d.polygon([at(-5, -11), at(4, -20), at(12, -9), at(2, -13)], fill=PEARL)
        for y, end in ((13, 16), (18, 13), (23, 8)):
            line(-17, y, end, y, STEEL, 2)
        rect(17, -32, 22, 32, (216, 196, 165))

    def lighthouse(d, at, rect, dot, line):
        rect(-22, -32, -17, 32, (190, 167, 132))
        rect(-16, -25, 18, 9, (62, 144, 205))
        dot(9, -15, 6, (255, 215, 109))
        rect(-16, -2, 18, 9, (34, 80, 134))
        d.polygon([at(-16, -3), at(-9, -5), at(7, 4), at(-16, 5)], fill=INK)
        d.polygon([at(-9, -3), at(-7, -17), at(-3, -17), at(0, 1)], fill=PEARL)
        rect(-8, -12, -2, -9, (242, 77, 57))
        rect(-9, -19, -1, -16, (220, 59, 42))
        line(3, 4, 17, 4, AQUA, 1.8)
        line(-15, 16, 16, 16, NAVY, 2)
        line(-15, 22, 4, 22, STEEL, 2)

    charts = materials(paper=board(22, 32, paper, cream), plate=board(22, 32, plate, cream),
                       page=board(22, 32, lighthouse, cream))
    # Let the paper dip into the binding, with a shallow arch at the edge.
    profile = [(0, 2), (7, 7), (22, 12), (36, 13), (46, 12)]
    parts, leaf = [], {1: [], -1: []}
    for sign in (-1, 1):
        parts.append(Part("board", box(26, 37, 3, 1, every("steel")),
                          at=(sign * 24, 0, -6), turn=(("y", -sign * .036),)))
        pages = []
        for (a, z), (b, h) in zip(profile, profile[1:]):
            corners = [(a, -34, z), (b, -34, h), (b, 34, h), (a, 34, z)]
            face = [(sign*x, y, v) for x, y, v in corners][::sign]
            pages.append((face, "paper", [(1-abs(x)/46, .5+y/68) for x, y, v in face]))
            for side in (-1, 1):
                # Top and bottom edges of the page block.
                edge = [(a, z), (b, h), (b, b*.23-7), (a, a*.23-7)]
                pages.append(([(sign*x, side*34, v) for x, v in edge][::sign*side], "silver"))
            sheet = [(x, y, v+1) for x, y, v in corners][::sign]
            coords = [(x/46 if sign > 0 else 1-x/46, .5+y/68) for x, y, v in sheet]
            leaf[sign].append((sheet, "page" if sign > 0 else "plate", coords))
        pages.append(([(46*sign, y, v) for y, v in ((-34, 12), (-34, 3), (34, 3), (34, 12))][::sign], "pearl"))
        parts.append(Part("block", pages, smooth=True))
    parts.append(Part("ribbon", box(3, 10, 1, .6, every("gold")), at=(-11, 32, 9)))
    parts.extend([Part("recto", leaf[1], smooth=True), Part("verso", leaf[-1], smooth=True),
                  Part("edge", quad(.6, 34, "pearl"))])

    def pose(part, t):
        if part in ("recto", "verso", "edge"):
            # The loose sheet straightens halfway through the turn.
            turn = pulse(t, .08, .84) ** 2
            rotate, curl = rot("y", -.5 * turn), math.cos(math.pi * turn)
            if part == "edge":
                return rotate @ rot("y", .25), (0, 0, 3) + rotate @ (46, 0, 10*curl)
            offset = rotate @ (0, 0, .6 if part == "recto" else -.6)
            return about((0, 0, 3), rotate @ np.diag([1, 1, curl]), offset)
        return still()
    return miniature("read", charts, parts, pose, 4850)


def home_film():
    def stripes(d, at, rect, dot, line):
        for x in range(-40, 46, 18):
            line(x + 4, -6, x - 4, 6, PEARL, 7)
        dot(-38, 0, 3, STEEL)
        dot(-38, 0, 1.2, PEARL)

    def sunset(d, at, rect, dot, line):
        rect(-36, -18, 36, 17, (37, 85, 147))
        rect(-36, -6, 36, 17, (244, 146, 115))
        dot(4, 0, 11, (255, 223, 144))
        for i in range(4):
            line(-36, 4 + i * 4, 36, 4 + i * 4, (126, 104, 159), 2.4)
        for sign in (-1, 1):
            x = sign * 36
            d.polygon([at(x, -11), at(x * .71, 2), at(x * .24, 14), at(x * .20, 17), at(x, 17)], fill=INK)
            for y in range(-20, 22, 7):
                rect(sign * 40 - 2, y, sign * 40 + 2, y + 4, SILVER, .6)

    charts = materials(bars=board(46, 6, stripes, INK), film=board(46, 25, sunset, NAVY))
    parts = [Part("body", box(46, 25, 6, 1, dict(every("steel"), front="film")), at=(0, 14, 0)),
             Part("rim", box(46, 6, 6, .6, dict(every("ink"), front="bars")), at=(0, -17, 0)),
             Part("clap", box(46, 6, 6, .6, dict(every("silver"), front="bars")), at=(0, -29, 0))]

    def pose(part, t):
        if part == "clap":
            return about((-39, -24, 0), rot("z", -.043 * pulse(t, .1, .53)))
        return still()
    return miniature("watch", charts, parts, pose, 3300)

def home_paint():
    shape = [(-40, -17), (-33, -28), (-16, -37), (9, -39), (29, -33), (43, -20), (47, -2),
             (44, 20), (33, 33), (19, 35), (10, 31), (5, 21), (0, 18), (-11, 23), (-20, 29),
             (-32, 26), (-41, 17), (-46, 1)]

    def paints(d, at, rect, dot, line):
        for x, y, c in ((-29, 3, (255, 83, 78)), (-20, -17, (255, 174, 69)), (2, -24, (255, 224, 88)),
                        (24, -15, (79, 226, 145)), (31, 7, AQUA), (21, 23, (110, 90, 232))):
            dot(x + 1, y + 2, 8, (155, 95, 55))
            dot(x, y, 8, c)
            dot(x - 2, y - 3, 2, PEARL)
        dot(-19, 13, 7, (129, 77, 53))
        dot(-19, 14, 5, INK)

    parts = [Part("palette", extrude(shape, -6, 0, "paints", "gold")),
             Part("brush", cylinder(3, 34, 7, "navy", "ink", 5), at=(0, 12, 6)),
             Part("brush", cylinder(6, 7, 7, "silver", "silver", 4), at=(0, -23, 6)),
             Part("brush", cylinder(1, 9, 7, "aqua", "aqua", 6), at=(0, -39, 6))]

    def pose(part, t):
        return about((0, 0, 6), rot("z", .092 + .034 * wave(t))) if part == "brush" else still()
    return miniature("create", materials(paints=flat((231, 167, 99), shape, paints)), parts, pose)


def home_tools():
    spanner = [(0, -20), (-7, -20), (-13, -30), (-8, -44), (-18, -39), (-23, -30),
               (-23, -20), (-18, -12), (-10, -7), (-9, 32), (-13, 39), (-11, 47), (-5, 51),
               (5, 51), (11, 47), (13, 39), (9, 32), (9, -7), (15, -15), (18, -26), (13, -36), (7, -23)]

    def chrome(d, at, rect, dot, line):
        d.polygon([at(-24, -12), at(16, -42), at(24, -10), at(-15, 19)], fill=SILVER)
        line(-18, -19, 18, -43, PEARL, 5)
        line(-17, -12, 20, -37, (164, 197, 226), 2)
        rect(-6, -8, 5, 31, STEEL, 4)
        rect(-4, -6, 5, 29, SILVER, 4)
        line(-7, 1, -7, 29, PEARL, 2)
        dot(0, 40, 7.5, STEEL)
        dot(0, 41, 6, INK)
        line(-21, -26, -18, -17, PEARL, 2)
        line(-18, -17, -10, -10, PEARL, 2)
    parts = [Part("key", rimmed(spanner, 1, 12, 1.7, "metal", "silver", "steel"), turn=(("z", .12),))]
    for y, half, r, cap, c in [(-17, 25, 4, 4, "silver"), (-44, 4, 6, 4, "steel"),
                               (10, 4, 12, 12, "navy"), (28, 16, 10, 12, "gold"), (46, 4, 12, 9, "navy")]:
        parts.append(Part("driver", cylinder(r, half, 8, c, c, cap), at=(0, y, -12)))

    def pose(part, t):
        return about((0, 0, -12), rot("z", -.12 - .04 * wave(t))) if part == "driver" else still()
    return miniature("tools", materials(metal=flat(PEARL, spanner, chrome)), parts, pose)


def home_clock():
    def dial(d, at, rect, dot, line):
        for r, c in [(43, NAVY), (40, STEEL), (38, SILVER), (35, PEARL)]:
            dot(0, 0, r, c)
        for i in range(12):
            x, y = wave(i / 12), -wave(i / 12 + .25)
            line(32*x, 32*y, 26*x, 26*y, NAVY, 3.8 if i % 3 == 0 else 2.2)
        line(0, 0, -16, -12, NAVY, 5)
        line(0, 0, 15, -20, INK, 4)
        dot(0, 0, 4, GOLD)

    # A backwards arrow around the face echoes the hand going back.
    path = np.linspace(-.466, -.06, 13)
    tip = [(-34, -16), (-50, 3), (-59, -20)]
    arrow = [(50 * math.cos(a * math.tau), 50 * math.sin(a * math.tau)) for a in path]
    arrow += [(43 * math.cos(a * math.tau), 43 * math.sin(a * math.tau)) for a in path[::-1]] + tip
    parts = [Part("case", cylinder(44, 9, 24, "steel", "dial", axis="z")),
             Part("history", extrude(arrow, 6, 11, "gold", "steel")),
             Part("hand", box(1.1, 20, 1, 0.5, every("red")), at=(0, -11, 11)),
             Part("pin", cylinder(3, 1, 8, "ink", "ink", axis="z"), at=(0, 0, 13))]

    def pose(part, t):
        return (rot("z", -t), (0, 0, 0)) if part == "hand" else still()
    return miniature("recent", materials(red=Chart((227, 77, 53)), dial=board(44, 44, dial, SILVER)), parts, pose, 6100)


def home_settings():
    def face(d, at, rect, dot, line):
        rect(-38, -30, 38, 30, NAVY, 3)
        for x in (-24, 0, 24):
            rect(x-4, -24, x+4, 25, STEEL, 2)
            rect(x-4, -25, x+4, 23, INK, 2)
            line(x, -21, x, 21, (73, 106, 154), 1.5)
            for i in range(-2, 3):
                line(x+6, i*10, x+(12 if i == 0 else 10), i*10, PEARL, 2.2)
        for x in (-40, 40):
            for y in (-33, 33):
                dot(x, y, 2, PEARL)

    charts = materials(face=board(44, 37, face, STEEL))
    parts = [Part("case", box(45, 38, 5, 1, every("navy")), at=(0, 0, -7)),
             Part("deck", box(46, 39, 5.5, 2, dict(every("silver"), front="face")), at=(0, 0, 3.5))]
    for i, x in enumerate((-24, 0, 24)):
        parts.append(Part(str(i), box(9.6, 8, 4.5, 1.5, dict(every("steel"), front="pearl", top="silver")), at=(x, 0, 13)))
        parts.append(Part(str(i), quad(8, 2.2, "aqua" if i != 1 else "gold"), at=(x, 0, 17.7)))

    def pose(part, t):
        if part and part.isdigit():
            i = int(part)
            y = (-14, 14, 0)[i] + (4, 4, 6)[i] * wave(t, 1, (.19, .34, .24)[i])
            return np.eye(3), (0, y, 0)
        return still()
    return miniature("settings", charts, parts, pose, 5400)


def home_power():
    def button(d, at, rect, dot, line):
        dot(0, 0, 35, (101, 36, 50))
        dot(-1, -1, 33, (210, 60, 60))
        dot(-2, -3, 30, (239, 80, 72))
        d.arc((*at(-19, -17), *at(19, 21)), -50, 230, fill=PEARL, width=24)
        rect(-3, -23, 3, 2, PEARL, 2)
    parts = [Part("case", cylinder(45, 9, 24, "steel", "silver", axis="z")),
             Part("recess", cylinder(40, 1, 24, "navy", "ink", axis="z"), at=(0, 0, 10)),
             Part("cap", cylinder(35, 5, 24, "red", "key", axis="z"), at=(0, 0, 16))]

    def pose(part, t):
        return (np.eye(3), (0, 0, -6 * pulse(t, .36, .25))) if part == "cap" else still()
    return miniature("quit", materials(red=Chart((155, 43, 61)), key=board(35, 35, button, NAVY)), parts, pose)


def home_scraper():
    """A lens following a mountain ridge in a pair of photographs."""
    def scene(d, at, rect, dot, line):
        rect(-38, -29, 38, 22, (61, 148, 209))
        dot(22, -16, 8, (255, 220, 117))
        d.polygon([at(-38, 8), at(-17, -21), at(9, 11), at(26, -6), at(38, 4), at(38, 22), at(-38, 22)], fill=NAVY)
        d.polygon([at(-27, -8), at(-17, -21), at(-6, -8), at(-15, -12), at(-20, -9), at(-22, -13)], fill=PEARL)
        d.polygon([at(-38, 4), at(-11, 13), at(20, 7), at(38, 12), at(38, 22), at(-38, 22)], fill=(79, 189, 143))
        rect(-38, 17, 38, 22, (75, 178, 218))

    def lens(d, at, rect, dot, line):
        dot(0, 0, 21, NAVY)
        dot(0, 0, 18.5, AQUA)
        dot(0, 0, 15, (63, 151, 211))
        d.polygon([at(-14, 4), at(2, -9), at(14, 8), at(0, 14), at(-9, 11)], fill=NAVY)
        dot(-6, -6, 4.5, PEARL)
        dot(1, -10, 2, SILVER)

    parts = [Part("back", box(43, 34, 2, 1, every("steel")), at=(-3, -3, -5), turn=(("z", -.038),)),
             Part("print", box(43, 34, 2, 1, dict(every("silver"), front="photo")), turn=(("z", .014),)),
             Part("glass", cylinder(21, 3, 16, "silver", "lens", axis="z"), at=(6, 5, 9)),
             Part("glass", box(5, 15, 3, 1, every("steel")), at=(29, 28, 9), turn=(("z", -.125),))]

    def pose(part, t):
        return (np.eye(3), (10*wave(t), 5*wave(t, 2), 0)) if part == "glass" else still()
    return miniature("scraper", materials(photo=board(42, 33, scene, PEARL), lens=board(21, 21, lens, SILVER)),
                     parts, pose)


def home_icon(name):
    def face(d, at, rect, dot, line):
        rect(-34, -28, 34, 26, INK, 2)
        if name == "missing":
            rect(-33, -27, 33, 25, INK, 2)
            rect(-31, -23, 30, 24, NAVY, 2)
            line(-31, 25, 31, 25, SILVER, 1.7)
            line(32, -16, 32, 23, STEEL, 2)
            for x in (-21, 20):
                line(x, -37, x, -31, NAVY, 3)
            d.arc((*at(-12, -21), *at(12, 0)), 180, 420, fill=GOLD, width=23)
            line(8, -3, 0, 3, GOLD, 5)
            rect(-3, 3, 3, 8, GOLD, 1)
            dot(0, 16, 3.8, GOLD)
        else:
            for y in (-12, 10):
                for x in (-12, 12):
                    rect(x-9, y-9, x+9, y+9, AQUA if x*y < 0 else SILVER, 3)
        for x in range(-24, 29, 7):
            rect(x, 32, x+4, 40, GOLD)
    outline = [(-39, -37), (-31, -45), (31, -45), (39, -37), (39, 41), (-39, 41)]
    if name == "missing":
        outline[2:4] = [(21, -45), (21, -37), (29, -37), (29, -32), (39, -32)]
    parts = [Part("case", rimmed(outline, -8, 6, 2, "face", "silver", "navy"))]
    return miniature(name, materials(face=flat(STEEL, outline, face)), parts)


# ---- media shelves ----

def print_sheet(**charts):
    # Offset like a screen, but by the index of a book, album or film.
    return materials(prints=Chart(INK, 124, 124), **charts)


def grooves(d, w, h, rng):
    for k in range(11):
        radius = .49 - k*.027
        d.ellipse((w*(.5-radius), h*(.5-radius), w*(.5+radius), h*(.5+radius)),
                  fill=(23, 27, 48), outline=(60, 69, 94), width=2)
    for a in (12, 192):
        for width, color in ((36, (46, 55, 81)), (17, (66, 78, 107)), (6, (104, 115, 145))):
            d.pieslice((4, 4, w-4, h-4), a-width/2, a+width/2, fill=color)
    d.ellipse((w*.29, h*.29, w*.71, h*.71), fill=GOLD)
    d.ellipse((w*.46, h*.46, w*.54, h*.54), fill=INK)


def album():
    # The open right edge lets the record slip out between the boards.
    parts = [Part("sleeve", box(37, 37, .8, 0, every("silver")), at=(-12, 0, -3)),
             Part("sleeve", box(37, 37, .8, 0, every("pearl")), at=(-12, 0, 3)),
             Part("spine", box(2, 37, 4, 0, every("navy")), at=(-48, 0, 0)),
             Part("art", quad(33, 34, "prints"), at=(-11, 0, 4)),
             Part("record", cylinder(35, 1, 20, "ink", "ink", axis="z", under="wax"), at=(6, 0, 0))]

    def pose(part, t):
        if part == "record":
            lift = pulse(t, .05, .87) ** 2
            return about((6, 0, 0), rot("z", -.08 * lift), (19 * lift, 0, 0))
        return still()
    return miniature("album", print_sheet(wax=Chart(INK, 56, 56, grooves)), parts, pose, 3600)


def sticker(radius, sides, chart):
    """A flat circle on the face of the solid below it."""
    return [([(radius * math.cos(i*math.tau/sides), radius * math.sin(i*math.tau/sides), 0)
              for i in range(sides)], chart)]


def track():
    # The colored center turns inside the stationary reflections on the vinyl.
    parts = [Part("record", cylinder(43, 2, 24, "steel", "ink", axis="z", under="wax"), at=(4, 0, 0)),
             Part("label", sticker(20, 16, "prints"), at=(4, 0, 2.65)),
             Part("hole", sticker(3, 8, "ink"), at=(4, 0, 3.4))]
    note = [(-4, -24), (14, -16), (14, -7), (2, -12), (2, 15), (-4, 15)]
    parts.append(Part("note", rimmed(note, -1, 3, 1, "gold", "pearl", "steel"), at=(-30, 3, 10)))
    parts.append(Part("note", dome(11, [(-4, .76), (1, 1), (5, .73), (7, .34)], "gold", "pearl", 10),
                      at=(-40, 20, 11)))

    def pose(part, t):
        if part == "label":
            return about((4, 0, 0), rot("z", t))
        if part == "note":
            return about((-31, 18, 13), rot("z", wave(t, 2)*.014), (0, 3*wave(t, 2), 0))
        return still()
    return miniature("track", print_sheet(wax=Chart(INK, 62, 62, grooves)), parts, pose, 3500)


def hardback(shelf):
    def paper(d, at, rect, dot, line):
        rect(-19, -25, 12, -22, NAVY)
        dot(17, -23, 2, GOLD)
        for k in range(5):
            line(-19, 6+k*4.5, 6 if k == 4 else 19, 6+k*4.5, STEEL, 1.5)

    def edge(d, w, h, rng):
        for i in range(2, h, 11):
            d.line((0, i, w, i), fill=(180, 155, 112), width=3)

    def cloth(d, at, rect, dot, line):
        for y in (-36, -32, 32, 36):
            line(-6, y, 6, y, GOLD, 2)
        rect(-3, -21, 3, 16, STEEL, 1)

    stock = (249, 235, 202)
    charts = print_sheet(page=board(23, 32, paper, stock, .86), paper=Chart(stock, 16, 24, edge),
                         cloth=board(5, 42, cloth, NAVY, .68))
    parts = []
    if shelf:
        for k, c in enumerate(("steel", "gold")):
            parts.append(Part("rear" + str(k), box(30, 40, 5, 0, dict(every(c), right="paper", top="paper")),
                              at=(7-k*11, -1, -23+12*k), turn=(("z", .034-k*.033),)))
    x = -12 if shelf else 0
    parts += [Part("back", box(31, 42, 1.4, 0, every("navy")), at=(x, 0, -5)),
              Part("pages", box(29, 40, 5, 0, dict(every("paper"), front="page")), at=(x, 0, 1.5)),
              Part("ribbon", box(3, 7, .7, 0, every("gold")), at=(x+14, 39, 2)),
              Part("spine", box(4, 42, 8, 1, dict(every("navy"), front="cloth")), at=(x-29, 0, 1)),
              Part("cover", box(28, 42, 1.3, 0, dict(every("navy"), back="page")), at=(x+3, 0, 8.5)),
              Part("cover", quad(26, 35, "gold"), at=(x+3, 0, 10)),
              Part("cover", quad(24, 33, "prints"), at=(x+3, 0, 10.25))]
    if not shelf:
        parts.append(Part("plate", quad(20, 12, "prints"), at=(0, -9, 6.8)))

    def pose(part, t):
        opened = pulse(t, .08, .82) ** 2
        if shelf and part.startswith("rear"):
            flip = opened if part == "rear0" else opened * .4
            return about((0, 33, 0), rot("z", .031*flip), (0, -3 * flip, 0))
        if not shelf and part == "cover":
            return about((-25, 0, 8.5), rot("y", -.302 * opened))
        return still()
    return miniature("books" if shelf else "volume", charts, parts, pose, 4100)


def video(shelf):
    if shelf:
        def stripes(d, at, rect, dot, line):
            for x in range(-36, 46, 20):
                line(x-4, 6, x+5, -6, PEARL, 8)
            dot(-39, 0, 3.5, SILVER)
            dot(-39, 0, 1.6, STEEL)

        charts = print_sheet(slate=board(45, 6, stripes, INK))
        parts = [Part("slate", box(45, 31, 4, 1.5, every("ink")), at=(0, 12, 0)),
                 Part("art", quad(34, 26, "prints"), at=(0, 12, 4.4)),
                 Part("lower", box(45, 6, 5, 0, dict(every("navy"), front="slate")), at=(0, -24, 0)),
                 Part("upper", box(45, 6, 5, 0, dict(every("navy"), front="slate")), at=(0, -36, 0))]
        for x in (-40, 40):
            for y in range(-9, 40, 11):
                parts.append(Part("holes", quad(2.6, 3.4, "pearl"), at=(x, y, 4.45)))

        def clap(part, t):
            if part == "upper":
                return about((-41, -30, 0), rot("z", -.04 * pulse(t, .15, .46)))
            return still()
        return miniature("films", charts, parts, clap, 3000)

    def tape(d, at, rect, dot, line):
        rect(-55, -34, 55, -23, (53, 64, 89))
        line(-55, -24, 55, -24, INK, 3)
        line(-55, -21, 55, -21, STEEL, 1.5)
        rect(-21, -17, 21, 25, PEARL, 2)
        for sign in (-1, 1):
            x = 36*sign
            rect(x-11, -16, x+11, 25, STEEL, 4)
            rect(x-10, -15, x+10, 24, INK, 4)
            dot(x, 4, 10, (8, 11, 22))
            for y in (-12, 19):
                line(x-6, y, x+6, y, SILVER, 2)
            for i in range(5):
                x = (20+i*5)*sign
                line(x, 28, x, 34, STEEL, 2)

    def hub(d, w, h, rng):
        for k in range(3):
            x, y = .5+.29*wave(k/3), .5+.29*wave(k/3, phase=.25)
            d.ellipse((w*(x-.12), h*(y-.12), w*(x+.12), h*(y+.12)), fill=INK)
        d.ellipse((w*.34, h*.34, w*.66, h*.66), fill=STEEL)

    parts = [Part("shell", box(55, 34, 8, 1.6, dict(every("ink"), front="tape", edge="steel"))),
             Part("art", quad(19, 19, "prints"), at=(0, 4, 8.4))]
    for x in (-36, 36):
        parts.append(Part("left" if x < 0 else "right", sticker(8, 12, "hub"), at=(x, 4, 8.6)))

    def wind(part, t):
        if part in ("left", "right"):
            return about((-36 if part == "left" else 36, 4, 0), rot("z", t))
        return still()
    return miniature("tape", print_sheet(tape=board(55, 34, tape, NAVY, .88), hub=Chart(PEARL, 16, 16, hub)),
                     parts, wind, 3100)


def home_objects():
    yield home_pad()
    yield home_headphones()
    yield home_book()
    yield home_film()
    yield home_paint()
    yield home_tools()
    yield home_clock()
    yield home_settings()
    yield home_power()
    yield home_scraper()
    yield home_icon("app")
    yield home_icon("missing")
    yield album()
    yield track()
    yield hardback(True)
    yield hardback(False)
    yield video(True)
    yield video(False)


# which folders wear which model
FOLDERS = {
    "phone": ("J2ME",),
    "computer": ("C64", "C128", "VIC20", "PLUS4", "PET", "AMIGA", "ATARIST", "ATARI800", "APPLE2", "CPC", "MSX", "X1", "PC88"),
    "desktop": ("PC98", "DOS", "SCUMMVM", "EASYRPG", "CAVESTORY", "WOLF", "DOOM", "ONSCRIPTER", "CHIP8"),
    "gameboy": ("GB",), "gbc": ("GBC",), "gba": ("GBA",), "gamegear": ("GG",), "psp": ("PSP",), "nds": ("NDS",),
    "playstation": ("PS",), "nes": ("FC",), "snes": ("SNES",), "n64": ("N64",), "megadrive": ("MD",),
    "dreamcast": ("DREAMCAST",), "cabinet": ("FBNEO", "MAME", "HBMAME", "CPS1", "CPS2", "CPS3", "NAOMI", "ATOMISWAVE", "DAPHNE", "OUTRUN"),
    "mastersystem": ("MS",), "atari2600": ("A2600",), "atari5200": ("A5200",), "atari7800": ("A7800",),
    "coleco": ("COLECO",), "intellivision": ("INTV",), "odyssey2": ("ODYSSEY2",), "channelf": ("CHANNELF",),
    "sega32x": ("32X",), "neogeocd": ("NEOCD",), "threedo": ("3DO",), "neogeo": ("NEOGEO",), "ngp": ("NGP",),
    "lynx": ("LYNX",), "megaduck": ("MEGADUCK",), "arduboy": ("ARDUBOY",), "gamewatch": ("GW",),
}

MODELS = (gameboy, gbc, gba, gamegear, psp, nds, playstation, nes, snes, n64, megadrive, dreamcast, cabinet,
          mastersystem, atari2600, atari5200, atari7800, coleco, intellivision, odyssey2, channelf, sega32x,
          neogeocd, threedo, neogeo, ngp, lynx, megaduck, arduboy, gamewatch)


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    blobs, atlases, names = [], [], []
    for model in itertools.chain((make() for make in MODELS), media(), home_objects()):
        blob, atlas = model.build()
        blobs.append(blob + b"\0" * (-len(blob) % 4))
        atlases.append(atlas)
        names.append((model.name,) if model.name.startswith("#") else FOLDERS.get(model.name, ("@" + model.name,)))
    # "NJM4", how many names, then each folder's name with where its model is
    rows = [(folder, k) for k, folders in enumerate(names) for folder in folders]
    at, places = 8 + 20 * len(rows), []
    for blob in blobs:
        places.append((at, len(blob)))
        at += len(blob)
    head = struct.pack("<4sI", b"NJM4", len(rows))
    for folder, k in rows:
        head += struct.pack("<12sII", folder.encode(), *places[k])
    if at > 2 << 20 or len(rows) > 128 or any(len(name.encode()) > 12 for name, _ in rows):
        raise SystemExit("Nightjar's models no longer fit the menu")
    (out / "models.nj").write_bytes(head + b"".join(blobs))
    if "--sheet" in sys.argv:
        sheet = Image.new("RGB", (TEX * 2 * len(atlases), TALL * 2))
        for i, atlas in enumerate(atlases):
            sheet.paste(atlas.resize((TEX * 2, TALL * 2), Image.NEAREST), (i * TEX * 2, 0))
        sheet.save(sys.argv[sys.argv.index("--sheet") + 1])


if __name__ == "__main__":
    main()
