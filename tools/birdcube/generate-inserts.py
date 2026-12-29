#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render the little consoles inside birdcube's glass blocks.

The normal build uses the checked-in header. To draw it again, give this
program a tree with Nightjar's NJM3 generator and renderer. The originals
are in 574546793d51c8d58d49be56fe8f481344480f83. Needs clang, Pillow and
numpy, as for Nightjar. The model file exists only during this step.
"""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

from PIL import Image

SIDE = 44
OUT = pathlib.Path(__file__).resolve().parents[2] / "launcher/birdcube/inserts.generated.h"

# Render a mesh made in this invocation. The little picture goes in the
# square of glass, leaving the glass visible around its silhouette.
RENDER = r"""
#include <stdio.h>
typedef unsigned char u8;
typedef unsigned int u32;
#include "assets.generated.h"
#include "solid.h"
static _Alignas(8) u8 model[2<<20];
static u32 pixels[SIDE*SIDE];
int main(void) {
    struct ns_thing thing = {.mesh = model};
    if (fread(model, 1, sizeof(model), stdin) < NS_MESH_HEAD) return 1;
    ns_still = 1;
    ns_render(&thing, pixels, SIDE, 2, SIDE*.82f, (u32)-46, 964, 0);
    return fwrite(pixels, sizeof(pixels), 1, stdout) != 1;
}
"""


def draw(tree, work):
    code = tree / "launcher/nightjar"
    subprocess.run([sys.executable, "-B", tree / "tools/nightjar/generate-models.py", work], check=True)
    render = work / "draw"
    subprocess.run([os.getenv("CC", "clang"), "-O2", "-I", code, "-x", "c",
                    f"-DSIDE={SIDE}", "-", "-o", render], input=RENDER.encode(), check=True)
    source = (work / "models.nj").read_bytes()
    magic, count = struct.unpack_from("<4sI", source)
    if magic != b"NJM3":
        raise ValueError("expected NJM3")
    names, poses, result = {}, {}, bytearray()
    for i in range(count):
        folder, at, length = struct.unpack_from("<12sII", source, 8 + i * 20)
        folder = folder.rstrip(b"\0").decode("ascii")
        if folder.startswith("@"):
            continue
        if at not in poses:
            poses[at] = len(poses)
            result.extend(subprocess.check_output([render], input=source[at:at+length]))
        names[folder] = poses[at]
    return names, result


def header(names, raw):
    # A shared palette leaves room for extra systems. Keep the alpha in two
    # bits, since Nightjar takes four samples per pixel.
    rgb = bytes(min(255, c * 255 // max(1, raw[i | 3])) for i, c in enumerate(raw) if i % 4 != 3)
    image = Image.frombytes("RGB", (SIDE, len(raw)//(SIDE*4)), rgb, "raw", "BGR")
    indexed = image.quantize(colors=63, dither=Image.Dither.NONE)
    colors = [0, 0, 0] + indexed.getpalette()[:189]
    codes = [0 if a == 0 else (i + 1) | ((a >> 6) << 6) for i, a in zip(indexed.tobytes(), raw[3::4])]
    out = ["/* SPDX-License-Identifier: GPL-2.0-or-later",
           " * Drawn by tools/birdcube/generate-inserts.py from Nightjar's own model artwork. */",
           f"#define CUBE_INSERT {SIDE}",
           "static const struct { char folder[13]; u8 index; } cube_systems[] = {"]
    out.extend('    {"%s", %d},' % p for p in sorted(names.items()))
    out += ["};", "static const u32 cube_colors[64] = {"]
    for j in range(0, 192, 24):
        out.append("    " + "".join("0x%02x%02x%02x," % tuple(colors[k:k+3])
                                    for k in range(j, j+24, 3)))
    out += ["};", "static const u8 cube_inserts[] = {"]
    for j in range(0, len(codes), SIDE):
        out.append("    " + ",".join(map(str, codes[j:j+SIDE])) + ",")
    return "\n".join(out) + "\n};\n"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: generate-inserts.py NIGHTJAR_TREE")
    with tempfile.TemporaryDirectory() as tmp:
        OUT.write_text(header(*draw(pathlib.Path(sys.argv[1]), pathlib.Path(tmp))))
