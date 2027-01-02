#!/usr/bin/env python3
"""Is a page the game drew only once still there after a saved position is loaded?

A cartridge draws a page with its first list and from then on only a small square that moves over
it, without clearing. A position is saved in the middle, a new process loads it, and must show
the same pictures as the one that went on without a break. A position without a picture in it, as
an older core wrote it, must still load.

  check-n64-return.py CORE HOST TREE [RENDERER ...] [--previous CORE]

Use the matching lrhost_gl built in TREE. For GLES, choose gln64 explicitly.
With --previous, also load each core's file in the other and check that
the new reader can still use a position saved before the picture was added."""
import argparse
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("core")
parser.add_argument("host")
parser.add_argument("tree")
parser.add_argument("renderers", nargs="*")
parser.add_argument("--previous")
args = parser.parse_args()
core, host, tree = args.core, args.host, args.tree
sys.path.insert(0, tree + "/tools/ci")
import gliden64_hle_dl as at  # noqa: E402

RUNS, SAVED = 50, 20
STRIDE = 0x100
LISTS = at.VTX          # nothing here draws a shape: the lists of the pictures lie where the corners would
COUNT = 64              # up to the place of the graphics program
PICTURE = 640 * 480 * 2 + 16


def fill(colour, left, top, right, bottom):
    return [0xE7000000, 0, 0xF7000000, colour << 16 | colour,
            0xF6000000 | (right - 1) << 14 | (bottom - 1) << 2, left << 14 | top << 2]


def words(values):
    return struct.pack(">%dI" % len(values), *values)


# Every colour all or nothing, so that five bits hold it
RED, GREEN, BLUE, YELLOW, WHITE = 0xF801, 0x07C1, 0x003F, 0xFFC1, 0xFFFF
page = (fill(BLUE, 0, 0, 320, 240) + fill(RED, 24, 24, 296, 64) + fill(GREEN, 24, 80, 160, 216) +
        fill(YELLOW, 176, 80, 296, 216))
lists = b""
for k in range(COUNT):
    x = 20 + k % 100 * 2
    square = fill(WHITE, x, 120, x + 16, 136)
    lists += words((page if k == 1 else []) + square + [0xB8000000, 0]).ljust(STRIDE, b"\0")
main = words([0xE7000000, 0, 0xBC000006, 0, 0xED000000, 320 << 14 | 240 << 2,
              0xFE000000, at.FB + 0x40000, 0xFF10013F, at.FB, 0xBA001402, 0x00300000,
              0x06000000, LISTS,
              0xE7000000, 0, 0xE9000000, 0, 0xB8000000, 0])
CALL = at.DL + 13 * 4


def run(work, renderer, count, image=core, **more):
    rom, log = work + "/r.z64", work + "/log"
    at.cartridge(rom, False, "BIRD RETURN", areas={at.DL: main, LISTS: lists}, step=(CALL, STRIDE))
    if os.path.exists(log):
        os.unlink(log)
    done = subprocess.run([host, image, rom, str(count)] + at.OPTIONS + [
        "parallel-n64-gliden64-API=opengl", "parallel-n64-glide64-API=opengl",
        "parallel-n64-gfxplugin=" + renderer],
        env=dict(os.environ, EGL_PLATFORM="surfaceless", LRHOST_SYSTEM_DIR=work, LRHOST_HASHLOG=log, **more),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    assert done.returncode == 0, done.stdout.decode(errors="replace")[-1500:]
    order = []
    for line in open(log):
        picture = line.split()[3]
        if not order or order[-1] != picture:
            order.append(picture)
    return order


failed = 0
for renderer in args.renderers or ["gln64", "glide64"]:
    with tempfile.TemporaryDirectory() as work:
        state = work + "/state"
        whole = run(work, renderer, RUNS, LRHOST_SAVE=state, LRHOST_SAVE_AT=str(SAVED))
        assert len(whole) > RUNS / 3, "only %d pictures: the page doesn't change" % len(whole)
        back = run(work, renderer, 20, LRHOST_STATE=state)
        # (what the new process drew before it loaded the position comes first)
        pictures = [p for p in back if p in whole[5:]]
        lost = [p for p in back[2:] if p not in whole]
        good = len(pictures) >= 8 and not lost and \
            whole[whole.index(pictures[0]):][:len(pictures)] == pictures
        # Never subtract the size of the extension from a legacy position.
        # That would cut into the emulated machine, not remove a picture.
        current = Path(state).read_bytes()
        assert current[-PICTURE:][:8] == b"BIRDPIC1", "the writer did not include a page"
        legacy = work + "/previous"
        if args.previous:
            before = run(work, renderer, RUNS, args.previous, LRHOST_SAVE=legacy, LRHOST_SAVE_AT=str(SAVED))
            assert before == whole, "saving the picture changed ordinary play"
            length = os.path.getsize(legacy)
            assert (length + 7) & ~7 == len(current) - PICTURE
            # The old reader has no way to show the page. It must still
            # recover the same game with and without the trailer.
            expected = run(work, renderer, 20, args.previous, LRHOST_STATE=legacy)
            actual = run(work, renderer, 20, args.previous, LRHOST_STATE=state)
            assert len(expected) >= 8 and actual == expected, "different play after rollback"
        else:
            Path(legacy).write_bytes(current[:-PICTURE])
        old = run(work, renderer, 20, LRHOST_STATE=legacy)
        if args.previous:
            assert old == expected, "different play when opening an older position"
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {renderer}: {len(pictures)} of {len(back)} pictures after coming back are "
              f"those of the game that went on; without a picture in the position {sum(p in whole for p in old)} of {len(old)}")
sys.exit(1 if failed else 0)
