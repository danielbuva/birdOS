#!/usr/bin/env python3
"""Are a texture's rows whole whatever the frontend loaded before?

    python3 tools/cloud/check-n64-rows.py TREE CORE.so [--renderers gliden64,...] [--pictures FOLDER]

OpenGL keeps one setting for how the rows of a texture lie in memory: each begins at a multiple of
1, 2, 4 or 8 bytes. The frontend loads its own letters and pictures and leaves the setting as it
needed it. A core that takes it for its own tears its textures: each row a dot further to the side
than the one above (Choro Q 64 2 with GLideN64).

A cartridge of our own cuts pieces of many widths out of a sheet and shows them. Their palette changes with
every picture, so that textures are loaded all the time, not in the first picture alone. No game is needed.
TREE and how to build it: tools/cloud/check-n64-microcodes.py. Needs a C compiler and OpenGL's headers.
"""
import argparse
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <EGL/egl.h>
EGLBoolean eglMakeCurrent(EGLDisplay display, EGLSurface draw, EGLSurface read, EGLContext context)
{
    EGLBoolean (*make)(EGLDisplay, EGLSurface, EGLSurface, EGLContext) = dlsym(RTLD_NEXT, "eglMakeCurrent");
    const EGLBoolean done = make(display, draw, read, context);
    void (*store)(unsigned, int) = (void (*)(unsigned, int))eglGetProcAddress("glPixelStorei");

    if (done && context && store)
        store(0x0CF5, atoi(getenv("ROWS_LEFT_AT")));    /* GL_UNPACK_ALIGNMENT */
    return done;
}
"""
WIDTHS = (23, 39, 45, 32, 24, 21, 31, 33, 47, 13, 22, 42)
HIGH = 14


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


commands = beside("commands")
sprites, microcodes = commands.sprites, commands.microcodes
COLOURS = (sprites.RED, sprites.GREEN, sprites.BLUE)


def draw(scene):
    """Each piece has three fields side by side. Returns a place in the palette no piece uses."""
    cmd = scene.cmd
    cmd(0xE7000000)
    cmd(0xEF000000 | 2 << 14 | 2 << 12 | 6 << 9, 0x00504240)
    cmd(0xFCFFFFFF, 0xFFFCF279)
    palette = scene.keep(struct.pack(">3H", *map(sprites.texel, COLOURS)).ljust(512, b"\0"))
    sheet, pieces, left, top = bytearray(256 * 96), [], 8, 4
    for wide in WIDTHS:
        if left + wide > 250:
            left, top = 8, top + 24
        for row in range(HIGH):
            for column in range(wide):
                sheet[(top + row) * 256 + left + column] = column * 3 // wide
        pieces.append((left, top, wide))
        left += wide + 5
    image, x, y = scene.keep(bytes(sheet)), 8, 20
    for left, top, wide in pieces:
        if x + wide > 310:
            x, y = 8, y + 40
        line = (wide + 7) // 8 << 9
        corner, end = left * 4 << 12 | top * 4, (left + wide - 1) * 4 << 12 | (top + HIGH - 1) * 4
        for first, second in ((0xFD100000, palette), (0xE8000000, 0), (0xF5000100, 7 << 24), (0xE6000000, 0),
                              (0xF0000000, 7 << 24 | 255 << 14), (0xE7000000, 0), (0xFD4800FF, image),
                              (0xF5480000 | line, 0x07080200), (0xE6000000, 0), (0xF4000000 | corner, 7 << 24 | end),
                              (0xE7000000, 0), (0xF5480000 | line, 0x00080200), (0xF2000000 | corner, end),
                              (0xE4000000 | (x + wide) * 4 << 12 | (y + HIGH) * 4, x * 4 << 12 | y * 4),
                              (0xE1000000, left * 32 << 16 | top * 32), (0xF1000000, 0x04000400)):
            cmd(first, second)
        for field, colour in enumerate(COLOURS):
            start, stop = -(-field * wide // 3), -(-(field + 1) * wide // 3)
            scene.want(x + start, y, stop - start, HIGH, colour, f"{wide} dots wide, field {field + 1}")
        x += wide + 8
    return palette + 8


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderers", default="gliden64,gln64,glide64")
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    at.UCODE, at.UDATA = 0x280000, 0x281000

    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        Path(temporary, "sys").mkdir()
        Path(temporary, "shim.c").write_text(SHIM)
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-o", f"{temporary}/shim.so", f"{temporary}/shim.c", "-ldl", "-lEGL"], check=True)
        scene = commands.Scene(at)
        unused = draw(scene)
        cartridge = f"{temporary}/scene.z64"
        at.cartridge(cartridge, False, "BIRD ROWS", areas=scene.finish(), step=(unused, 1))
        for renderer in word.renderers.split(","):
            for left in (1, 2, 4, 8):
                frame = at.run(str((word.tree / "lrhost_gl").resolve()), str(word.core.resolve()), cartridge, temporary, "opengl", renderer,
                               env_extra={"LD_PRELOAD": f"{temporary}/shim.so", "ROWS_LEFT_AT": str(left)},
                               options=["parallel-n64-gliden64-EnableFBEmulation=True"])
                if word.pictures:
                    microcodes.save(frame, word.pictures / f"rows-{renderer}-{left}.png")
                bad = sprites.compare(frame, scene.wanted)
                wrong += bool(bad)
                print(f"{'WRONG' if bad else 'ok   '} {renderer}, rows left at {left}" + (": " + "; ".join(bad) if bad else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
