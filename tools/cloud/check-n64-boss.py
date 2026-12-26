#!/usr/bin/env python3
"""World Driver Championship's and Stunt Racer 64's lists are drawn without the interpreter.

    python3 tools/cloud/check-n64-boss.py TREE CORE.so [--renderers gliden64] [--witness CORE.so] [--pictures FOLDER]

Boss Game Studios wrote a graphics program that sorts nothing itself: the game hands it finished chains
of shapes, one list for the picture and one that waits until the game asks for it, and the two speak to
each other while the program runs. Here a cartridge of our own does that. A renderer that has the picture
at the end has had every command, in order, and each of the game's answers reached the program.
No game is needed.

TREE and how to build it: tools/cloud/check-n64-microcodes.py. --witness names a core built with Angrylion
(HAVE_THR_AL=1), which has to draw the same.
"""
import argparse
import importlib.util
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def beside(name):
    found = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"check-n64-{name}.py"))
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


sprites, microcodes, drawing = beside("sprites"), beside("microcodes"), beside("drawing")
RED, GREEN, BLUE, YELLOW, PINK, BACK = (getattr(sprites, name) for name in ("RED", "GREEN", "BLUE", "YELLOW", "PINK", "BACK"))
PROGRAM_SUM, PROGRAM = 0x1F7BB, 0x553538CC                  # by which the core and GLideN64 know the program
TRIANGLE, QUAD, NOTHING = 2, 4, 0
SHADE, TEXTURE = 0xFFFE793C, 0xFFFCF279
RING = 0x2F0000


class Lists:
    """Boss's main list and its second one, and what they point to."""

    def __init__(self, at, ring):
        self.at, self.memory, self.free = at, {}, 0x210000
        self.main, self.second, self.wanted, self.ring = [], [], [], ring

    keep, flat, want = (getattr(sprites.Scene, name) for name in ("keep", "flat", "want"))

    def chain(self, *commands):
        """Drawing commands the program reads by itself, up to its 0xDF."""
        words = [word & 0xFFFFFFFF for command in (*commands, (0xDF000000, 0)) for word in command]
        return self.keep(struct.pack(f">{len(words)}I", *words))

    def shape(self, kind, corners, chains=(0, 0, 0), after=0):
        """One shape. Its corners are places on the screen, already sorted by the game."""
        data = struct.pack(">4I", after, *chains)
        for x, y, color, s, t, w in corners:
            data += struct.pack(">hh4BhhI", x * 4, y * 4, *(part & 0xFF for part in color), 255, s << 5, t << 5, 0x7FFFFFFF // w)
        return self.keep(data) | kind

    def box(self, x, y, w, h, color, **more):
        """The second pair of corners is the program's: it draws 2, 3, 4 and then 1, 2, 3."""
        return self.shape(QUAD, [(x, y, color, 0, 0, 0x10000), (x + w, y, color, 16, 0, 0x10000),
                                 (x, y + h, color, 0, 16, 0x10000), (x + w, y + h, color, 16, 16, 0x10000)], **more)

    def finish(self, at):
        self.memory[at.DL] = struct.pack(f">{len(self.main)}I", *self.main)
        self.memory[at.DL + 0x1000] = struct.pack(f">{len(self.second)}I", *self.second)
        low, more = divmod(PROGRAM_SUM, 0x7C0)
        self.memory[at.UCODE] = microcodes.program(PROGRAM, bytes([low + 1]) * more + bytes([low]) * (0x7C0 - more))
        self.memory[at.UDATA] = bytes(0x800)
        return self.memory


def lists(at, ring, many):
    here = Lists(at, ring)
    image = 0xFF000000 | 2 << 19 | 319
    start = here.chain((image, at.FB + 0x80000), (image, at.FB), (0xED000000, 1280 << 12 | 960), (0xE7000000, 0),
                       (0xDD000000 | 0xFFFFFF, 0xFFFFFFFF), (0xEF000000 | 3 << 20, 0),
                       (0xF7000000, sprites.texel(BACK) << 16 | sprites.texel(BACK)), (0xF6000000 | 1276 << 12 | 956, 0),
                       (0xE7000000, 0), (0xEF000000 | 6 << 9, 0x0F0A4000), (0xFCFFFFFF, SHADE), (0xDE000000, 0xE00))
    here.main += [0x0E000000, start, 0x12000000, 0]          # draw that, and wait for the game's answer
    chain = here.box(16, 16, 32, 32, RED)
    chain = here.box(64, 16, 32, 32, GREEN, after=chain)
    chain = here.shape(TRIANGLE, [(112, 16, BLUE, 0, 0, 0x10000), (176, 16, BLUE, 0, 0, 0x10000), (112, 80, BLUE, 0, 0, 0x10000)], after=chain)
    # Many small ones in a row, more than the ring of commands holds
    for k in range(many):
        chain = here.box(16 + k % 64 * 4, 100 + k // 64 % 8 * 4, 4, 4, YELLOW, after=chain)
    load = here.chain((0xE7000000, 0), (0xFD000000 | 2 << 19 | 15, here.flat(PINK)), (0xF5000000 | 2 << 19 | 4 << 9, 7 << 24),
                      (0xE6000000, 0), (0xF4000000, 7 << 24 | 15 * 4 << 12 | 15 * 4), (0xE7000000, 0),
                      (0xF5000000 | 2 << 19 | 4 << 9, 0), (0xF2000000, 15 * 4 << 12 | 15 * 4), (0xFCFFFFFF, TEXTURE))
    textured = here.box(200, 16, 32, 32, RED, chains=(load, 0, 0))
    here.main += [0x10000000 | chain, textured]
    done = here.chain((0x29000000, 0))
    here.main += [0x0E000000, done, 0x02000000, 0]          # the end, once the game asked for the second list
    last = here.chain((0xE7000000, 0), (0xEF000000 | 3 << 20, 0), (0xF7000000, sprites.texel(YELLOW) << 16 | sprites.texel(YELLOW)),
                      (0xF6000000 | 295 << 14 | 47 << 2, 256 << 14 | 16 << 2))
    here.second += [0x0E000000, last, 0x1A000000, 0]
    here.want(16, 16, 32, 32, RED, "a shape")
    here.want(64, 16, 32, 32, GREEN, "a shape behind it in the chain")
    here.want(112, 16, 28, 28, BLUE, "a triangle")
    here.want(200, 16, 32, 32, PINK, "the second chain, with a texture")
    here.want(256, 16, 40, 32, YELLOW, "the list that waited for the game")
    if many:
        here.want(16, 100, 256, 32, YELLOW, "many shapes")
    return here


def cartridge(at, path, scene, slow):
    """The game: it starts the task, answers it once, asks for the second list. @slow: the answer comes a picture
    later, so a position is always saved in the middle of a task."""
    mips = at.mips
    t0, t1, t2, t3 = 8, 9, 10, 11
    li = lambda rt, v: [mips(0x0F, 0, rt, v >> 16 & 0xFFFF), mips(0x0D, rt, rt, v & 0xFFFF)]
    sw, lw = (lambda rt, off, base, op=op: mips(op, base, rt, off) for op in (0x2B, 0x23))
    andi = lambda rt, rs, value: mips(0x0C, rs, rt, value)
    until = lambda rs, rt: [mips(0x04, rs, rt, -3), 0]      # back to the two before while they are the same
    areas = scene.finish(at)
    payload = bytearray(at.UDATA + 0x800 - at.DL)
    for place, data in areas.items():
        payload[place - at.DL:place - at.DL + len(data)] = data
    program = li(t0, 0xA4600000) + li(t1, at.DL) + [sw(t1, 0, t0)] + li(t1, 0x10000000 + at.PAYLOAD) + [sw(t1, 4, t0)]
    program += li(t1, len(payload) - 1) + [sw(t1, 0xC, t0), mips(0x0F, 0, t0, 0xA440)]
    for k, value in enumerate((0x3002, at.FB, 320, 2, 0, 0x03E52239, 0x20D, 0xC15, 0x0C150C15, 0x006C02EC, 0x002501FF, 0x000E0204, 0x200, 0x400)):
        program += li(t2, value) + [sw(t2, 4 * k, t0)]
    program += li(t0, 0xA4000FC0)
    for k, value in enumerate((1, 0, 0, 0, at.UCODE, 0x1000, at.UDATA, 0x800, 0, 0, *scene.ring, at.DL, 0x1000, at.DL + 0x1000, 0x1000)):
        program += li(t1, value) + [sw(t1, 4 * k, t0)]
    program += li(t0, 0xA4040010) + li(t2, 0xA4400010)
    start = len(program)
    program += [lw(t1, 0, t2), mips(0x0D, 0, t3, 0x200), mips(0x05, t1, t3, -3), 0]
    program += li(t1, 0x8205) + [sw(t1, 0, t0)]             # both signals off, and go
    program += [lw(t1, 0, t0), andi(t1, t1, 0x400)] + until(t1, 0)          # the program waits:
    if slow:
        program += [lw(t1, 0, t2), mips(0x0D, 0, t3, 0x200)] + until(t1, t3)
        program += [lw(t1, 0, t2), mips(0x0D, 0, t3, 0x200), mips(0x05, t1, t3, -3), 0]
    program += li(t1, 0x8000) + [sw(t1, 0, t0)]             # answered
    program += li(t1, 0x400) + [sw(t1, 0, t0)]              # and the second list, please
    program += [lw(t1, 0, t2), mips(0x0D, 0, t3, 0x200)] + until(t1, t3)
    program += [mips(0x04, 0, 0, start - len(program) - 1), 0]
    image = bytearray(at.PAYLOAD + len(payload)).ljust(0x200000, b"\0")
    image[:4], image[8:12], image[0x20:0x34] = bytes.fromhex("80371240"), bytes.fromhex("80000400"), b"BIRD BOSS".ljust(20)
    code = struct.pack(f">{len(program)}I", *(one & 0xFFFFFFFF for one in program))
    assert 0x40 + len(code) <= 0x1000
    image[0x40:0x40 + len(code)], image[at.PAYLOAD:at.PAYLOAD + len(payload)] = code, payload
    Path(path).write_bytes(image)


def main():
    options = argparse.ArgumentParser()
    options.add_argument("tree", type=Path)
    options.add_argument("core", type=Path)
    options.add_argument("--renderers", default="gliden64")
    options.add_argument("--witness", type=Path)
    options.add_argument("--pictures", type=Path)
    word = options.parse_args()
    sys.path.insert(0, str(word.tree / "tools/ci"))
    import gliden64_hle_dl as at
    at.UCODE, at.UDATA = 0x300000, 0x301000
    host, wrong = str((word.tree / "lrhost_gl").resolve()), 0
    cores = [(name, word.core) for name in word.renderers.split(",")] + ([("angrylion", word.witness)] if word.witness else [])
    with tempfile.TemporaryDirectory() as temporary:
        os.mkdir(f"{temporary}/sys")
        for renderer, core in cores:
            state, slow = {"LRHOST_SAVE": f"{temporary}/state", "LRHOST_SAVE_AT": "5"}, "an answer a picture later"
            for name, ring, many, more in (("a few shapes", 0x10000, 0, {}), ("a ring smaller than the picture", 0x800, 512, {}),
                                           (slow, 0x10000, 0, state),
                                           ("a position saved in the middle", 0x10000, 0, {"LRHOST_STATE": state["LRHOST_SAVE"]})):
                if renderer == "angrylion" and more:
                    continue                                # it shows a picture before it is finished, and its reader can't be resumed
                scene = lists(at, (RING, RING + ring), many)
                cartridge(at, f"{temporary}/boss.z64", scene, bool(more))
                try:
                    # With a slow answer every other picture shows the list begun and not yet finished
                    seen = [at.run(host, str(core.resolve()), f"{temporary}/boss.z64", temporary, "opengl", renderer,
                                   env_extra={**more, "LRHOST_DUMP_FROM": str(number), "LRHOST_DUMP_TO": str(number)},
                                   options=["parallel-n64-gliden64-EnableFBEmulation=True", "parallel-n64-angrylion-vioverlay=Unfiltered"])
                            for number in ((8, 9) if more else (8,))]
                except (subprocess.TimeoutExpired, RuntimeError) as broken:
                    wrong += 1
                    print(f"WRONG {renderer}, {name}: {'it stands still' if isinstance(broken, subprocess.TimeoutExpired) else broken}")
                    continue
                seen = [drawing.doubled(frame) if renderer == "angrylion" else frame for frame in seen]
                frame = min(seen, key=lambda one: len(sprites.compare(one, scene.wanted)))
                if word.pictures:
                    microcodes.save(frame, word.pictures / f"{renderer}-{name.replace(' ', '-')}.png")
                bad = sprites.compare(frame, scene.wanted)
                wrong += bool(bad)
                print(f"{'WRONG' if bad else 'ok   '} {renderer}, {name}" + (": " + "; ".join(bad) if bad else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
