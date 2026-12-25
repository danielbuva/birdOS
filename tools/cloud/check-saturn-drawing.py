#!/usr/bin/env python3
"""Do the Saturn core's shorter ways to read tiles and sprites (saturn-draw.patch) give the same pixels?

    check-saturn-drawing.py TREE [--runs N] [--speed] [--cc aarch64-linux-gnu-gcc]
        [--runner "qemu-aarch64 -L /usr/aarch64-linux-gnu"]

TREE is the core's source with saturn-draw.patch, nothing needs to be built. Its vidogl.c is
compiled twice, with bird_draw.h and without. Both read the same random tiles, bitmaps,
sprites and maps that scroll line by line: every size, color mode, priority and mix, end codes, the end of the memory. The texture,
the space around it and where the next one starts must be the same. Then the check breaks one line
of bird_draw.h and must notice. --speed prints nanoseconds a pixel for what games ask for most,
which means something only on the handheld itself."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

HOST = Path(__file__).with_name("saturn-drawing-host.c")
FLAGS = ("-static -mcpu=cortex-a53 -O3 -ffast-math -w -std=gnu11 -DNDEBUG -DAARCH64 -D__LIBRETRO__ -DHAVE_LIBGL -DVERSION=\"3.4.2\" -DHAVE_LROUND "
         "-DHAVE_BUILTIN_BSWAP16=1 -DHAVE_BUILTIN_BSWAP32=1 -DHAVE_C99_VARIADIC_MACROS=1 -DHAVE_FLOORF=1 -DHAVE_GETTIMEOFDAY=1 -DHAVE_STDINT_H=1 "
         "-DHAVE_SYS_TIME_H=1 -DIMPROVED_SAVESTATES -DARCH_IS_LINUX=1 -DDYNAREC_DEVMIYAX=1 -DHAVE_GLSYM_PRIVATE -DHAVE_SYS_PARAM_H -DHAVE_MUSASHI=1 "
         "-D_OGLES3_ -DHAVE_OPENGLES -DHAVE_OPENGLES3").split()
# Planted faults: in tiles, in sprites and in the rows of a map
FAULTS = (("birdNibbles(from), &c", "birdNibbles(from + 1), &c"), ("(base & 0x8000) && rgb)", "(base & 0x8000) && rgb && SPD)"), ("turn ? vrev64_u8(dots) : dots", "dots"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree"); p.add_argument("--runs", type=int, default=60000); p.add_argument("--speed", action="store_true")
    p.add_argument("--cc", default="aarch64-linux-gnu-gcc"); p.add_argument("--runner", default="qemu-aarch64 -L /usr/aarch64-linux-gnu")
    a = p.parse_args()
    src = Path(a.tree).resolve() / "yabause/src"; runner = shlex.split(a.runner)
    header = (src / "bird_draw.h").read_text()
    with tempfile.TemporaryDirectory(prefix="bird-draw-") as folder:
        work = Path(folder)

        def build(name, *more):
            subprocess.run([a.cc, *FLAGS, *more, HOST, *(f"-I{src}{x}" for x in ("", "/libretro", "/libretro/libretro-common/include", "/musashi", "/libchdr/include")),
                            "-o", work / name, "-Wl,--unresolved-symbols=ignore-all", "-lm"], check=True)      # OpenGL: nothing is drawn
            return [*runner, str(work / name)]

        def answers(argv):
            r = subprocess.run([*argv, str(a.runs)], capture_output=True, text=True, timeout=1800)
            if r.returncode or r.stdout.count("\n") != a.runs:
                raise SystemExit(f"stopped with {r.returncode} after {r.stdout.count(chr(10))} of {a.runs}\n{r.stderr[-500:]}")
            return r.stdout.splitlines()

        old = build("old", "-DBIRD_OLD_DRAWING"); new = build("new")
        before = answers(old); different = [(x, y) for x, y in zip(before, answers(new)) if x != y]
        for x, y in different[:8]:
            print(f"old {x}\nnew {y}")
        print(f"{a.runs} tiles, sprites and maps, {len(different)} different")
        for k, (right, wrong) in enumerate(FAULTS):
            assert header.count(right) == 1, right
            place = work / f"fault{k}"; place.mkdir()
            (place / "bird_draw.h").write_text(header.replace(right, wrong))
            text = (src / "vidogl.c").read_text(); assert text.count('"bird_draw.h"') == 1
            (place / "vidogl.c").write_text(text.replace('"bird_draw.h"', f'"{place}/bird_draw.h"'))
            found = sum(x != y for x, y in zip(before, answers(build(f"f{k}", f"-I{place}"))))
            print(f"planted fault {k + 1}: {found} found")
            if not found: different.append(None)
        if a.speed:
            for name, argv in (("old", old), ("new", new)):
                print(name, subprocess.run([*argv, "0"], capture_output=True, text=True, check=True).stdout.replace("\n", " "))
    print("not the same" if different else "the same everywhere")
    return bool(different)


if __name__ == "__main__":
    sys.exit(main())
