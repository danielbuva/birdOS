#!/usr/bin/env python3
"""Is a page the game drew only once still there after a saved position is loaded?

A cartridge draws a page with its first list and from then on only a small square that moves over
it, without clearing. A position is saved in the middle, a new process loads it, and must show
the same pictures as the one that went on without a break. A position without a picture in it, as
an older core wrote it, must still load.

  check-n64-return.py CORE HOST TREE [RENDERER ...]

CORE: an x86 build of the core. HOST: tools/lrhost_gl of the core's own tree (TREE), built with
LRHOST_GL. RENDERER: gln64 and glide64 (default), gliden64."""
import os, struct, subprocess, sys, tempfile

core, host, tree = sys.argv[1:4]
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


def run(work, renderer, count, **more):
    rom, log = work + "/r.z64", work + "/log"
    at.cartridge(rom, False, "BIRD RETURN", areas={at.DL: main, LISTS: lists}, step=(CALL, STRIDE))
    if os.path.exists(log):
        os.unlink(log)
    done = subprocess.run([host, core, rom, str(count)] + at.OPTIONS + [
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
for renderer in sys.argv[4:] or ["gln64", "glide64"]:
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
        data = open(state, "rb").read()
        with open(state, "wb") as out:
            out.write(data[:len(data) - PICTURE])
        old = run(work, renderer, 20, LRHOST_STATE=state)
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {renderer}: {len(pictures)} of {len(back)} pictures after coming back are "
              f"those of the game that went on; without a picture in the position {sum(p in whole for p in old)} of {len(old)}")
sys.exit(1 if failed else 0)
