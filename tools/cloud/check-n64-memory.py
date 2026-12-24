#!/usr/bin/env python3
"""An N64 game can send the renderer any numbers: it must stay inside its memory with all of them.

    python3 tools/cloud/check-n64-memory.py TREE CORE.so [--renderer gln64] [--program shapes|flat|direct]
                                            [--first 0] [--runs 100]

Each run is a list of commands for one of Nintendo's two graphics programs: "shapes", which
nearly every game uses, or "flat", for backgrounds and pieces of pictures. "direct" is lists
the game gives the drawing chip itself, without a program. Most of a list is
what a game would send. Between that stand commands with random numbers and addresses, more at
the ends of what a number can hold. No picture is looked at. The core is built with
AddressSanitizer, which stops at the first byte read or written outside. The same number
gives the same run again, and --keep FOLDER keeps the lists that failed.

A list may jump to itself, which would hang the console as well: runs that take too long are
counted, but aren't a fault.

TREE: tools/cloud/check-n64-microcodes.py. CORE.so comes from a second copy of it, built with

    make platform=unix HAVE_THR_AL=0 CC=GUARD CXX="g++ -fsanitize=address -fno-omit-frame-pointer -g1"

where GUARD is a script that calls gcc with the same flags and, for the files of gles2n64, with
-fno-common in place of -fcommon. Without that its arrays have no guarded space around them.
GLideN64 and gles2n64 share one name that way, so those files also need -DRDRAMSize=glnRDRAMSize.
"""
import argparse
import collections
import hashlib
import importlib.util
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


drawing, sprites, direct = beside("drawing"), beside("sprites"), beside("direct")
MEMORY = 0x800000
# For these cartridges glN64 has ways of its own
KNOWN = ("OgreBattle64", "MarioGolf64", "CONKER BFD", "MarioTennis", "Pilot Wings64", "THE LEGEND OF ZELDA", "LEGORacers",
         "Blast Corps", "YOSHI STORY", "PAPER MARIO", "Perfect Dark", "Beetle Adventure")
FAILED = 99                                                 # what AddressSanitizer ends with


def address(dice, known):
    kind = dice.random()
    if kind < .5:
        return dice.choice(known) + dice.randrange(0x800) * 8
    if kind < .8:
        return dice.randrange(MEMORY // 2)
    if kind < .95:
        return 0x80000000 | dice.randrange(MEMORY)
    return dice.getrandbits(32)


def odd(dice, known):
    """One command of the drawing chip or of the program for shapes, with odd numbers."""
    def bits(count):
        return dice.choice((0, 1, (1 << count) - 1, dice.getrandbits(count), dice.getrandbits(count),
                            dice.getrandbits(max(1, count // 2))))

    def place():
        return address(dice, known)

    def corners():
        return bits(12) << 12 | bits(12)

    texture = bits(3) << 21 | bits(2) << 19
    return dice.choice((
        lambda: (0xFD000000 | texture | bits(12), place()),
        lambda: (0xF5000000 | texture | bits(9) << 9 | bits(9), bits(3) << 24 | bits(24)),
        lambda: (0xF2000000 | corners(), bits(3) << 24 | corners()),
        lambda: (0xF3000000 | corners(), bits(3) << 24 | corners()),
        lambda: (0xF4000000 | corners(), bits(3) << 24 | corners()),
        lambda: (0xF0000000 | corners(), bits(3) << 24 | corners()),
        lambda: (0xE4000000 | corners(), bits(3) << 24 | corners()),
        lambda: (0xF6000000 | corners(), corners()),
        lambda: (0xED000000 | corners(), corners()),
        lambda: (0xFF000000 | texture | bits(12), place()),
        lambda: (0xFE000000, place()),
        lambda: (0xEF000000 | bits(24), bits(32)),
        lambda: (0xFC000000 | bits(24), bits(32)),
        lambda: (0x01000000 | dice.randrange(64) << 12 | dice.randrange(128), place()),
        lambda: (0x05000000 | bits(7) << 17 | bits(7) << 9 | bits(7) << 1, 0),
        lambda: (0x06000000 | bits(7) << 17 | bits(7) << 9 | bits(7) << 1, bits(7) << 17 | bits(7) << 9 | bits(7) << 1),
        lambda: (0x02000000 | bits(8) << 12 | bits(16), bits(32)),
        lambda: (0x03000000 | bits(8) << 1, bits(8) << 1),
        lambda: (0xDC000000 | dice.choice((8, 8, 10, 14, bits(8))) | bits(8) << 8 | bits(8) << 16, place()),
        lambda: (0xDB000000 | dice.randrange(8) << 17 | bits(16), bits(32) if dice.random() < .5 else place()),
        lambda: (0xD7000000 | bits(3) << 11 | bits(3) << 8 | 2, bits(32)),
        lambda: (0xDA380000 | bits(3), place() & ~7)))()


def shapes(at, dice):
    known = (at.VTX, at.MTX, at.TEX, at.PAL, at.FB, 0x3A0000)
    grid, most = drawing.Grid(at), dice.choice((1, 2, 4, 8))
    groups = [group for group, _ in drawing.GROUPS.values() if group]
    for number in range(drawing.ACROSS * drawing.DOWN):
        state = drawing.plain(dice)
        dice.choice(groups)(dice, state)
        for _ in range(dice.randrange(most + 1)):
            grid.cmd(*odd(dice, known))
        grid.draw(number, state)
        if dice.random() < .3:
            grid.cmd(0xFF000000 | 2 << 19 | 319, at.FB)
    return grid.finish()


def flat(at, dice):
    known = (at.VTX, at.MTX, at.TEX, at.PAL, at.FB, 0x210000, 0x300000)
    scene = sprites.Scene(at, dice.choice((1, 2)))
    raw, two = scene.list.raw, scene.list.two

    def half(*usual):
        return dice.choice(usual + (dice.getrandbits(16),))

    def picture():
        return dice.choice((0x210000, 0x300000, 0x100000, 0x3FF000, MEMORY - 0x1000, MEMORY - 8, dice.randrange(MEMORY),
                            dice.getrandbits(32)))

    def kind():
        return dice.choice((0, 2, 3, 4, dice.randrange(8))), dice.choice((0, 1, 2, 3, dice.randrange(8)))

    def background():
        return struct.pack(">HHHHHHHHIHBBHH", half(0, 64), half(640, 1280, 4, 0), half(0, 40), half(1280, 640), half(0, 64),
                           half(480, 960, 4, 0), half(0, 40), half(960, 480), picture(), half(0x33, 0, 1), *kind(), half(0),
                           half(0)) + struct.pack(">6H", *(half(0, 512, 1024, 80, 2047, 4096) for _ in range(6))) + bytes(8)

    def piece():
        load = struct.pack(">IIHHHHII", dice.choice((0x1033, 0x30, 0xFC1034)), picture(), half(256, 272, 0),
                           half(63, 255, 15, 511), half(512, 255, 3), half(0, 4, 8, 12), dice.getrandbits(32), 0xFFFFFFFF)
        return load + struct.pack(">10H4B", half(40, 400), half(1024, 512, 0), half(512, 1024, 0), half(0), half(40, 400),
                                  half(1024, 512, 0), half(512, 1024, 0), half(0), half(4, 2, 64), half(0, 100), *kind(),
                                  dice.randrange(16), dice.choice((0, 1, 16, 17)))

    for _ in range(dice.randrange(6, 60)):
        which = dice.random()
        if which < .3:
            raw(*odd(dice, known))
        elif which < .45:
            raw(0xE7000000)
            raw(0xEF000CF0 | dice.randrange(4) << 20 | dice.choice((0, 2, 3)) << 14 | dice.choice((0, 2)) << 12,
                dice.choice((0x0F0A4000, 0, dice.getrandbits(32))))
            raw(0xFCFFFFFF, 0xFFFCF279)
        elif which < .6:
            two(*dice.choice(((1, 9), (2, 10))), dice.choice((0x27, 0, dice.getrandbits(24))), scene.keep(background()))
        elif which < .95:
            at_piece = scene.keep(piece())
            command = dice.choice(((0x05, 0x05), (0xC1, 0x05), (0xC2, 0x06), (0xC3, 0x07), (0xC4, 0x08), (0x03, 0x01),
                                   (0x04, 0x02), (0x06, 0xDA)))
            two(*command, dice.choice((0x17, 0x2F, 0x0B, 0x17002F, dice.getrandbits(24))), at_piece + dice.choice((0, 24, 0, 0)))
        else:
            two(0xB2, 0xDC, dice.choice((0x16, 2, dice.getrandbits(24))), scene.keep(dice.randbytes(32)))
        if dice.random() < .2:
            raw(0xE7000000)
            raw(0xFF000000 | 2 << 19 | 319, at.FB)
            raw(0xED000000, 320 * 4 << 12 | 240 * 4)
    return scene.finish()


def given(at, dice):
    """Lists without a program: a cartridge instead of what goes into its memory."""
    cartridge = direct.Cartridge(at)
    cartridge.begin(direct.TEXTURE - direct.LISTS + 512)
    image = 0xFF000000 | 2 << 19 | at.WIDTH - 1
    color = dice.choice((sprites.RED, sprites.GREEN, sprites.BLUE))

    def place():
        return dice.randrange(280), dice.randrange(200), dice.randrange(1, 40), dice.randrange(1, 40)

    def corner():
        return dice.choice((0, 0x3FFF, dice.getrandbits(14), dice.randrange(960)))

    def slanted():
        kind = dice.randrange(8)
        numbers = 6 + (16 if kind & 4 else 0) + (16 if kind & 2 else 0) + (4 if kind & 1 else 0)
        return [(8 | kind) << 24 | dice.getrandbits(1) << 23 | dice.getrandbits(6) << 16 | corner(), corner() << 16 | corner(),
                *(dice.choice((0, 0xFFFFFFFF, dice.getrandbits(32), dice.randrange(320) << 16)) for _ in range(numbers))]

    for number in range(8):
        words = [image, at.FB, 0xED000000, 1280 << 12 | 960]
        for _ in range(dice.randrange(1, 12)):
            words += dice.choice((
                lambda: direct.filled(*place(), color), lambda: direct.textured(*place()), slanted, slanted,
                lambda: direct.triangle(*place(), color), lambda: list(odd(dice, (at.FB, direct.LISTS, direct.TEXTURE)))))()
        words += direct.DONE
        cuts = sorted(dice.randrange(1, len(words) // 2) * 8 for _ in range(dice.randrange(3)))
        cartridge.give(words, cuts=cuts, more=number > 0 and dice.random() < .3)
    return cartridge


PROGRAMS = {"shapes": (shapes, 0x3C0000), "flat": (flat, 0x280000), "direct": (given, 0x280000)}


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderer", default="gln64")
    options.add_argument("--program", choices=PROGRAMS, help="all if left out")
    options.add_argument("--first", type=int, default=0)
    options.add_argument("--runs", type=int, default=100)
    options.add_argument("--keep", type=Path)
    options = options.parse_args()

    guard = subprocess.run(["gcc", "-print-file-name=libasan.so"], capture_output=True, text=True, check=True).stdout.strip()
    if b"__asan_report" not in options.core.read_bytes():
        sys.exit(f"{options.core} was built without AddressSanitizer")
    sys.path.insert(0, str(options.tree.resolve() / "tools/ci"))
    import gliden64_hle_dl as at
    at.VTX, at.MTX, at.VP, at.TEX, at.PAL = 0x3B0000, 0x3B1000, 0x3B2000, 0x3B3000, 0x3B3C00
    failed = False

    def play(seed):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(folder + "/sys")
            cartridge = folder + "/run.z64"
            called = ("BIRD MEMORY", *KNOWN)[seed % (len(KNOWN) + 1)]
            made = make(at, random.Random(seed))
            if program == "direct":
                made.write(cartridge, called.encode())
            else:
                at.cartridge(cartridge, False, called, areas=made)
            with open(cartridge, "r+b") as file:            # a name of its own, see check-n64-drawing.py
                name = hashlib.sha1(file.read()).digest()[:8]
                file.seek(0x10)
                file.write(name)
            env = dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", LRHOST_SYSTEM_DIR=folder + "/sys",
                       LD_PRELOAD=guard, ASAN_OPTIONS=f"detect_leaks=0:detect_odr_violation=0:exitcode={FAILED}:"
                                                      f"log_path={folder}/report")
            try:
                code = subprocess.run([str(options.tree.resolve() / "lrhost_gl"), str(options.core.resolve()), cartridge, "6",
                                       *at.OPTIONS, "parallel-n64-gfxplugin=" + options.renderer], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25).returncode
            except subprocess.TimeoutExpired:
                return seed, "too long"
            if code == 0:
                return seed, "clean"
            if options.keep:
                options.keep.mkdir(parents=True, exist_ok=True)
                shutil.copy(cartridge, options.keep / f"{program}-{seed}.z64")
            report = "".join(file.read_text() for file in Path(folder).glob("report.*"))
            what = re.search(r"AddressSanitizer: (\S+)", report)
            where = [f"{name} {path.rsplit('/', 1)[-1]}" for name, path in re.findall(r"#\d+ \S+ in (\S+) (\S+:\d+)", report)]
            return seed, f"{what[1] if what else f'ended with {code}'}: {' < '.join(where[:3])}"

    for program in [options.program] if options.program else PROGRAMS:
        make, start = PROGRAMS[program]
        at.UCODE, at.UDATA = start, start + 0x1000
        ends = collections.defaultdict(list)
        with ThreadPoolExecutor(min(4, os.cpu_count())) as pool:
            for seed, end in pool.map(play, range(options.first, options.first + options.runs)):
                ends[end].append(seed)
        bad = options.runs - len(ends["clean"]) - len(ends["too long"])
        failed |= bad > 0
        print(f"{'WRONG' if bad else 'ok   '} {options.renderer}, {program}: {bad} of {options.runs} runs left the memory, "
              f"{len(ends['too long'])} took too long")
        for end, seeds in sorted(ends.items(), key=lambda item: -len(item[1])):
            if end not in ("clean", "too long"):
                print(f"      {len(seeds)}: {end} (run {seeds[0]})")
    return failed


if __name__ == "__main__":
    sys.exit(main())
