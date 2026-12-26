#!/usr/bin/env python3
"""Does the screen show the lines a game asks for, and nothing below them?

A cartridge draws shapes from line 70 to 170 and tells the console to show the first 120 lines.
What lies below them in memory is no picture: games leave the picture before there, or noise.
A renderer that always shows 240 lines puts it on the screen.

  check-n64-lines.py CORE HOST TREE

CORE: an x86 build of the core. HOST: tools/lrhost_gl of the core's own tree (TREE), built with
LRHOST_GL. Only GLideN64: the other renderers stretch the 120 lines over the whole screen."""
import inspect, os, subprocess, sys, tempfile

core, host, tree = sys.argv[1:4]
sys.path.insert(0, tree + "/tools/ci")
import gliden64_hle_dl as at  # noqa: E402

TOP, LINES, SHAPES = 0x25, 120, (70, 170)
source = inspect.getsource(at.cartridge)
assert source.count("0x002501FF") == 1
exec(source.replace("0x002501FF", "0x%08X" % (TOP << 16 | TOP + 2 * LINES)), at.__dict__)

with tempfile.TemporaryDirectory() as work:
    rom = work + "/s.z64"
    at.cartridge(rom, False, "BIRD LINES")
    run = subprocess.run([host, core, rom, "20"] + at.OPTIONS + [
        "parallel-n64-gliden64-API=opengl", "parallel-n64-gfxplugin=gliden64",
        "parallel-n64-gliden64-EnableFBEmulation=True"],
        env=dict(os.environ, EGL_PLATFORM="surfaceless", LRHOST_SYSTEM_DIR=work, LRHOST_DUMPDIR=work,
                 LRHOST_DUMP_FROM="16", LRHOST_DUMP_TO="16"),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    assert run.returncode == 0, run.stdout.decode(errors="replace")[-1500:]
    width, height = map(int, open(work + "/0016.raw.size").read().split())
    picture = open(work + "/0016.raw", "rb").read()

step = width * 4
lit = [y * 240 / height for y in range(height)
       if any(b > 40 for i, b in enumerate(picture[y * step:(y + 1) * step]) if i % 4 != 3)]
good = bool(lit) and abs(lit[0] - SHAPES[0]) <= 1 and abs(lit[-1] - LINES) <= 1
print("%s shapes on lines %d to %d, asked for %d to %d" % (("ok  " if good else "FAIL",) +
      ((lit[0], lit[-1]) if lit else (-1, -1)) + (SHAPES[0], LINES)))
sys.exit(0 if good else 1)
