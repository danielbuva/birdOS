#!/usr/bin/env python3
"""Goshawk's four machines, cel drawn from freely licensed 3D models into
tools/goshawk/art/*.png. Run once, when a machine, an angle or a colour changes:

    python3 -B tools/goshawk/render.py MODELS

MODELS holds the four downloads named in apps/goshawk/CREDITS.txt (authors and
licences there), the two zips unpacked beside themselves. Needs Blender as a
Python module (pip install bpy), numpy, Pillow and a C compiler. The models are
only read: Blender runs none of their scripts."""
import pathlib
import subprocess
import struct
import sys
import tempfile

import numpy as np
from PIL import Image

ART = pathlib.Path(__file__).resolve().parent / "art"
WIDTH, HEIGHT, SCALE = 372, 392, 4

# x y z of each corner on the screen and in depth, the face's normal, and which
# loose part of which material it is. Out: depth, normal and part at each pixel.
RASTER = r"""
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
typedef struct { float v[9], n[3]; int id; } T;
int main(void) {
    int h[3];
    if (fread(h, 4, 3, stdin) != 3) return 1;
    int W = h[0], H = h[1];
    float *z = malloc(4L * W * H), *nm = calloc(W * H * 3L, 4);
    int *id = calloc((long)W * H, 4);
    for (int i = 0; i < W * H; i++) z[i] = 1e30f;
    for (int k = 0; k < h[2]; k++) {
        T t;
        if (fread(&t, sizeof t, 1, stdin) != 1) return 1;
        float *a = t.v, *b = t.v + 3, *c = t.v + 6;
        float d = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]);
        if (fabsf(d) < 1e-9f) continue;
        int x0 = floorf(fminf(a[0], fminf(b[0], c[0]))), x1 = ceilf(fmaxf(a[0], fmaxf(b[0], c[0])));
        int y0 = floorf(fminf(a[1], fminf(b[1], c[1]))), y1 = ceilf(fmaxf(a[1], fmaxf(b[1], c[1])));
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 > W) x1 = W;
        if (y1 > H) y1 = H;
        for (int y = y0; y < y1; y++)
            for (int x = x0; x < x1; x++) {
                float px = x + .5f, py = y + .5f;
                float u = ((px - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (py - a[1])) / d;
                float v = ((b[0] - a[0]) * (py - a[1]) - (px - a[0]) * (b[1] - a[1])) / d;
                if (u < -1e-5f || v < -1e-5f || u + v > 1.00001f) continue;
                float zz = a[2] + u * (b[2] - a[2]) + v * (c[2] - a[2]);
                int i = y * W + x;
                if (zz < z[i]) {
                    z[i] = zz, id[i] = t.id + 1;
                    nm[i * 3] = t.n[0], nm[i * 3 + 1] = t.n[1], nm[i * 3 + 2] = t.n[2];
                }
            }
    }
    fwrite(z, 4, (long)W * H, stdout);
    fwrite(nm, 4, W * H * 3L, stdout);
    fwrite(id, 4, (long)W * H, stdout);
    return 0;
}
"""


def triangles(path):
    """The model's faces in the world, with each one's material and loose part."""
    import bpy
    if path.suffix == ".obj":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.wm.obj_import(filepath=str(path))
    else:
        bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False)
    for thing in bpy.data.objects:
        for change in getattr(thing, "modifiers", []):
            if change.type == "SUBSURF":
                change.levels = min(change.render_levels, 2)
            if change.type == "EDGE_SPLIT":
                change.show_viewport = False
    graph = bpy.context.evaluated_depsgraph_get()
    corners, materials, parts, names, count = [], [], [], [], 0
    for instance in graph.object_instances:
        thing = instance.object
        if thing.type not in ("MESH", "CURVE") or thing.name.startswith("Plane"):
            continue
        try:
            mesh = thing.to_mesh()
        except RuntimeError:
            continue
        if not mesh or not mesh.polygons:
            continue
        world = np.array(instance.matrix_world)
        at = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get("co", at)
        at = at.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        joined = list(range(len(at)))

        def root(a):
            while joined[a] != a:
                joined[a] = joined[joined[a]]
                a = joined[a]
            return a

        for edge in mesh.edges:
            a, b = root(edge.vertices[0]), root(edge.vertices[1])
            joined[a] = b
        ids = {}
        mesh.calc_loop_triangles()
        for triangle in mesh.loop_triangles:
            part = ids.setdefault(root(triangle.vertices[0]), count + len(ids))
            slot = triangle.material_index
            material = mesh.materials[slot] if slot < len(mesh.materials) else None
            name = material.name if material else thing.name
            if name not in names:
                names.append(name)
            corners.append(at[list(triangle.vertices)])
            materials.append(names.index(name))
            parts.append(part)
        count += len(ids)
    return np.array(corners), np.array(materials), np.array(parts), names


def buffers(raster, model, yaw, pitch, width, height):
    corners, materials, parts, _ = model
    middle = (corners.reshape(-1, 3).max(0) + corners.reshape(-1, 3).min(0)) / 2
    ya, pi = np.radians(yaw), np.radians(pitch)
    turn = np.array([[np.cos(ya), -np.sin(ya), 0], [np.sin(ya), np.cos(ya), 0], [0, 0, 1]])
    tip = np.array([[1, 0, 0], [0, np.cos(pi), -np.sin(pi)], [0, np.sin(pi), np.cos(pi)]])
    at = (corners - middle) @ turn.T @ tip.T
    away = np.linalg.norm(at.reshape(-1, 3), axis=1).max() / np.tan(np.radians(14))
    seen = np.stack([at[..., 0], at[..., 2], at[..., 1] + away], -1)  # right, up, depth
    flat = seen[..., :2] / seen[..., 2:3]
    low, high = flat.reshape(-1, 2).min(0), flat.reshape(-1, 2).max(0)
    scale = 0.97 * min(width / (high - low)[0], height / (high - low)[1])
    x = (flat[..., 0] - (low + high)[0] / 2) * scale + width / 2
    y = height / 2 - (flat[..., 1] - (low + high)[1] / 2) * scale
    normal = np.cross(seen[:, 1] - seen[:, 0], seen[:, 2] - seen[:, 0])
    normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-12
    normal[(normal * seen.mean(1)).sum(1) > 0] *= -1
    record = np.zeros(len(corners), dtype=[("v", "9f4"), ("n", "3f4"), ("id", "i4")])
    record["v"] = np.stack([x, y, 1 - away / seen[..., 2]], -1).reshape(len(corners), 9)
    record["n"] = normal
    record["id"] = materials * 100000 + parts
    said = subprocess.run([raster], input=struct.pack("<3i", width, height, len(corners)) + record.tobytes(),
                          stdout=subprocess.PIPE, check=True).stdout
    pixels = width * height
    depth = np.frombuffer(said, "f4", pixels).reshape(height, width)
    normals = np.frombuffer(said, "f4", pixels * 3, pixels * 4).reshape(height, width, 3)
    ident = np.frombuffer(said, "i4", pixels, pixels * 16).reshape(height, width)
    return depth, normals, ident


def cel(depth, normals, ident, colour_of, rim, line=4, rim_at=0.80):
    """Three flat tones, a coloured light from behind and ink lines."""
    height, width = depth.shape
    there = ident > 0
    light = np.array((-0.55, 0.65, -0.52))
    lit = (normals * (light / np.linalg.norm(light))).sum(-1)[..., None]
    found, back = np.unique(ident, return_inverse=True)
    colours = np.array([colour_of(i - 1) if i else (0, 0, 0) for i in found], float)
    base = colours[back.reshape(height, width)]
    picture = np.where(lit > 0.62, base + (255 - base) * 0.34,
                       np.where(lit > 0.18, base, base * np.array((0.52, 0.40, 0.68))))
    side = np.array((0.85, 0.1, -0.25))
    picture[((normals * (side / np.linalg.norm(side))).sum(-1) > rim_at) & there] = rim
    inked = np.zeros((height, width), bool)
    for dy, dx in ((0, 1), (1, 0)):
        for step in range(1, line):
            far = (slice(dy * step, None), slice(dx * step, None))
            near = (slice(None, height - dy * step), slice(None, width - dx * step))
            edge = ident[far] != ident[near]
            both = there[far] & there[near]
            with np.errstate(invalid="ignore"):
                edge |= both & (np.abs(depth[far] - depth[near]) > 0.014)
                if step < line - 1:
                    edge |= both & ((normals[far] * normals[near]).sum(-1) < 0.55)
            inked[near] |= edge
    picture[inked] = (18, 8, 34)
    alpha = (there | inked) * 255.0
    return Image.fromarray(np.dstack([picture, alpha]).clip(0, 255).astype("uint8"), "RGBA")


WHITE, RED, GOLD, NAVY, STEEL, CYAN = (222, 224, 238), (226, 48, 58), (250, 184, 40), (58, 54, 128), (128, 132, 170), (60, 235, 255)


def by_name(model, table, other):
    names = model[3]
    return lambda i: table.get(names[i // 100000], other)


def by_size(model, ranks):
    """A model with one material: its parts by size, the largest the first colour."""
    corners, _, parts, _ = model
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    total = np.bincount(parts, weights=area)
    order = {part: rank for rank, part in enumerate(np.argsort(-total, kind="stable"))}
    return lambda i: ranks[order[i % 100000] % len(ranks)]


# name, file, turned, tipped, colours, light from behind
MACHINES = [
    ("goshawk", "robot game.blend", 30, -4, lambda m: by_name(m, {
        "procedural": WHITE, "arm": RED, "under body": NAVY, "arm roll": GOLD, "missles": GOLD,
        "missle stripe": RED, "guns": STEEL, "screw": NAVY}, STEEL), CYAN),
    ("strider", "Mech4/Mech4_final.blend", -30, 4, lambda m: by_size(m, [
        WHITE, NAVY, RED, WHITE, RED, GOLD, STEEL, WHITE, NAVY, RED, STEEL, GOLD]), (90, 235, 255)),
    ("thunder", "Mech5_final3.blend", 24, -6, lambda m: (
        lambda pick: lambda i: CYAN if m[3][i // 100000] == "Windows" else pick(i))(
        by_size(m, [WHITE, NAVY, WHITE, RED, RED, NAVY, GOLD, WHITE, STEEL, RED])), (255, 214, 70)),
    ("gryphon", "mcu-43 gryphon.obj", -32, 2, lambda m: by_size(m, [
        WHITE, NAVY, GOLD, GOLD, NAVY, RED, RED, STEEL, WHITE, STEEL]), CYAN),
]


def main():
    models = pathlib.Path(sys.argv[1]).resolve()
    ART.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        source, raster = pathlib.Path(tmp) / "raster.c", pathlib.Path(tmp) / "raster"
        source.write_text(RASTER)
        subprocess.run(["cc", "-O2", "-o", raster, source, "-lm"], check=True)
        for name, file, yaw, pitch, colours, rim in MACHINES:
            found = sorted(models.rglob(file))
            if not found:
                sys.exit(f"{file} is not under {models}")
            model = triangles(found[0])
            big = cel(*buffers(raster, model, yaw, pitch, WIDTH * SCALE, HEIGHT * SCALE), colours(model), rim)
            small = big.convert("RGBa").resize((WIDTH, HEIGHT), Image.LANCZOS).convert("RGBA")
            box = small.getchannel("A").point(lambda a: 255 if a >= 72 else 0).getbbox()
            small.crop(box).save(ART / f"{name}.png")
            print(name, small.crop(box).size)


if __name__ == "__main__":
    main()
