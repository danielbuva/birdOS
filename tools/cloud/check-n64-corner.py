#!/usr/bin/env python3
"""Does a tile with its far corner at the limit look like one that ends where the rectangle does?

    python3 tools/cloud/check-n64-corner.py TREE CORE.so [--seeds 12] [--cut] [--other CORE.so] [--pictures FOLDER]

Some games draw a picture in strips of a few lines and leave the far corner of each strip's tile at 1023, 255.
Taken at its word that is a texture of 1,024 by 256 dots for a strip of 274 by 3. With n64_corner=1 (tools/system/cores.sh)
GLideN64 makes only what the rectangle reads. Here cartridges of our own draw rectangles by dice: formats, places,
steps (backwards and turned too), filters, one and two textures. Each is drawn with the corner at the limit and with
one just past what it reads. Then a second rectangle and two triangles read more of the same tile, with no command
between that would make the renderer look again. Both pictures have to be the same to the bit.

--cut also asks that the biggest texture made for the rectangles alone is no bigger with the corner at the limit. --other lays the pictures
of a second core beside them. TREE and how to build it: tools/cloud/check-n64-microcodes.py. Needs a C compiler.
"""
import argparse
import importlib.util
import os
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

SHIM = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef void (*any)(void);
typedef void (*image)(unsigned, int, int, int, int, int, unsigned, unsigned, const void *);
static image real;
static int most;
static void count(unsigned target, int level, int inside, int wide, int high, int border, unsigned format, unsigned type, const void *data)
{
    if (data && wide * high > most) {
        FILE *f = fopen(getenv("CORNER_MOST"), "w");
        most = wide * high;
        fprintf(f, "%d\n", most);
        fclose(f);
    }
    real(target, level, inside, wide, high, border, format, type, data);
}
any eglGetProcAddress(const char *name)
{
    static any (*get)(const char *);
    if (!get)
        get = (any (*)(const char *))dlsym(RTLD_NEXT, "eglGetProcAddress");
    if (strcmp(name, "glTexImage2D"))
        return get(name);
    real = (image)get(name);
    return (any)count;
}
"""
# format, size, bits a texel
KINDS = {"colour": (0, 2, 16), "wide colour": (0, 3, 32), "palette": (2, 1, 8), "small palette": (2, 0, 4),
         "grey": (4, 1, 8), "small grey": (4, 0, 4), "grey with alpha": (3, 2, 16)}
ONE_TEXTURE, TWO_TEXTURES = (0xFCFFFFFF, 0xFFFCF279), (0xFC117FFF, 0xFFFFFC38)


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


commands = beside("commands")
microcodes = commands.microcodes


def reach(start, step, count, first):
    """The furthest texel, and the filter's next one. Backwards it begins a step further."""
    ends = (start / 32, start / 32 + step / 1024 * count)
    return max(ends) - first + 2 - min(step, 0) / 1024


def corner(far, limit, near, first):
    """The tile's last texel: the limit, or the least half of it that holds the rectangle."""
    size = limit
    while near and size % 2 == 0 and size // 2 >= far:
        size //= 2
    return first + size - 1


def tile(scene, corners, first_s, first_t):
    for number, (last_s, last_t) in enumerate(corners):
        scene.cmd(0xF2000000 | first_s * 4 << 12 | first_t * 4, number << 24 | last_s * 4 << 12 | last_t * 4)


def draw(scene, seed, near, again):
    dice = random.Random(seed)
    noise, palette = scene.keep(dice.randbytes(8192 + 24 * 64)), scene.keep(dice.randbytes(512))
    # A list each: together they are longer than the room for one. And dots of its own each: GLideN64 takes the same
    # dots in lines of another length for the texture it has.
    for place in range(24):
        scene.call(scene.other(lambda: piece(scene, dice, noise + place * 64, palette, place, near, again)))


def piece(scene, dice, noise, palette, place, near, again):
    cmd = scene.cmd
    cmd(0xD7000002, 0xFFFFFFFF)
    kind = dice.choice(list(KINDS))
    fmt, siz, bits = KINDS[kind]
    two, turned, smooth = dice.random() < .3, dice.random() < .2, dice.random() < .7
    x, y = 8 + place % 6 * 50, 6 + place // 6 * 58
    w, h = dice.randint(3, 44), dice.randint(2, 26)
    wide = dice.randint(4, 32) * 64 // bits
    words = -(-wide * min(bits, 16) // 64)
    high = max(1, min((256 if fmt == 2 else 512) // words // (2 if bits == 32 else 1), dice.randint(1, 40)))
    first_s, first_t = dice.choice((0, 0, 0, 128)), dice.choice((0, 0, 0, 32))
    step_s, step_t = (dice.choice((1024, 1024, 512, dice.randint(100, 3000), -1024, -dice.randint(100, 2000))) for _ in "st")
    s, t = dice.randint(-64, 40 * 32) + 1500 * (step_s < 0), dice.randint(-64, 20 * 32) + 900 * (step_t < 0)
    cmd(0xE7000000)
    cmd(0xEF000000 | (1 << 20 if two else 0) | (2 << 14 if fmt == 2 else 0) | (2 << 12 if smooth else 0) | 6 << 9, 0x0F0A4000)
    cmd(*(TWO_TEXTURES if two else ONE_TEXTURE))
    if fmt == 2:
        for one in ((0xFD100000, palette), (0xE8000000, 0), (0xF5000100, 7 << 24), (0xE6000000, 0),
                    (0xF0000000, 7 << 24 | 255 << 14), (0xE7000000, 0)):
            cmd(*one)
    load = 3 if bits == 32 else 2 if bits == 16 else 1
    across = wide if bits > 4 else wide // 2
    for one in ((0xFD000000 | fmt << 21 | load << 19 | across - 1, noise), (0xF5000000 | fmt << 21 | load << 19 | words << 9, 7 << 24),
                (0xE6000000, 0), (0xF4000000, 7 << 24 | (across - 1) * 4 << 12 | (high - 1) * 4), (0xE7000000, 0)):
        cmd(*one)
    for number in range(2):
        cmd(0xF5000000 | fmt << 21 | siz << 19 | words << 9, number << 24 | 1 << 19 | 1 << 9)
    across, down = (h, w) if turned else (w, h)
    last = (corner(reach(s, step_s, across, first_s), 1024 - first_s, near, first_s),
            corner(reach(t, step_t, down, first_t), 256 - first_t, near, first_t))
    tile(scene, (last, last), first_s, first_t)
    cmd((0xE5000000 if turned else 0xE4000000) | (x + w) * 4 << 12 | (y + h) * 4, x * 4 << 12 | y * 4)
    cmd(0xE1000000, (s & 0xFFFF) << 16 | t & 0xFFFF)
    cmd(0xF1000000, (step_s & 0xFFFF) << 16 | step_t & 0xFFFF)
    if again == 0:
        return
    # more of the same tile, and with the corner at the limit nothing says that it is another texture
    if near:
        tile(scene, ((1023, 255), (1023, 255)), first_s, first_t)
    if again == 1:
        cmd(0xE4000000 | (x + 44) * 4 << 12 | (y + 50) * 4, x * 4 << 12 | (y + 28) * 4)
        cmd(0xE1000000, 0)
        cmd(0xF1000000, 9 * 1024 << 16 | 5 * 1024)
    else:
        scene.corners(x, y + 28, 44, 22, (255, 255, 255), inside=(900, 240))
        scene.fill()


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--seeds", type=int, default=12)
    options.add_argument("--cut", action="store_true")
    options.add_argument("--other", type=Path)
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    at.UCODE, at.UDATA = 0x280000, 0x281000

    wrong = 0
    with tempfile.TemporaryDirectory() as temporary:
        Path(temporary, "sys").mkdir()
        Path(temporary, "shim.c").write_text(SHIM)
        subprocess.run([os.environ.get("CC", "cc"), "-shared", "-fPIC", "-o", f"{temporary}/shim.so", f"{temporary}/shim.c", "-ldl"], check=True)

        def picture(core, seed, near, again):
            scene = commands.Scene(at)
            draw(scene, seed, near, again)
            cartridge = f"{temporary}/scene.z64"
            at.cartridge(cartridge, False, "BIRD CORNER", areas=scene.finish())
            Path(temporary, "most").write_text("0")
            frame = at.run(str((word.tree / "lrhost_gl").resolve()), str(core.resolve()), cartridge, temporary, "opengl", "gliden64",
                           env_extra={"LD_PRELOAD": f"{temporary}/shim.so", "CORNER_MOST": f"{temporary}/most"})
            return frame, int(Path(temporary, "most").read_text())

        for seed in range(word.seeds):
            for again, name in enumerate(("rectangles", "and a second rectangle", "and triangles")):
                limit, most = picture(word.core, seed, False, again)
                kept, least = picture(word.core, seed, True, again)
                bad = [f"{sum(limit[i:i + 4] != kept[i:i + 4] for i in range(0, len(limit), 4))} dots differ"] if limit != kept else []
                if word.other and picture(word.other, seed, False, again)[0] != limit:
                    bad.append("the other core draws something else")
                if word.cut and again == 0 and most > max(8192, least):
                    bad.append(f"{least} dots would have done")
                if len({limit[i:i + 4] for i in range(0, len(limit), 4)}) < 500:
                    bad.append("hardly anything was drawn")
                if word.pictures:
                    microcodes.save(limit, word.pictures / f"corner-{seed}-{again}.png")
                wrong += bool(bad)
                print(f"{'WRONG' if bad else 'ok   '} seed {seed}, {name}, biggest texture {most} dots" + (": " + "; ".join(bad) if bad else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
