#!/usr/bin/env python3
"""Is a game drawn that says where it draws only once, in its first list?

Rocket: Robot on Wheels sets the drawing area in its first list and never again. A cartridge does the same, then draws four coloured fields
in every list. The first list comes a few pictures after the start, with the TV on or still without lines. The picture must be the same as
with an area in every list.

  check-n64-early.py CORE HOST TREE [RENDERER ...]

CORE: an x86 build of the core. HOST: tools/lrhost_gl of the core's own tree (TREE), built with
LRHOST_GL. RENDERER: gln64 (default), gliden64."""
import os, struct, subprocess, sys, tempfile

core, host, tree = sys.argv[1:4]
sys.path.insert(0, tree + "/tools/ci")
import gliden64_hle_dl as at  # noqa: E402

op = at.mips
T0, T1, T2, T3 = 8, 9, 10, 11
FIRST, LATER = at.DL, at.DL + 0x400


def li(r, v):
    return [op(0x0f, 0, r, v >> 16 & 0xffff), op(0x0d, r, r, v & 0xffff)]


def sw(r, at_, base):
    return op(0x2b, base, r, at_)


def lw(r, at_, base):
    return op(0x23, base, r, at_)


def words(values):
    return struct.pack(">%dI" % len(values), *(v & 0xffffffff for v in values))


def fill(colour, left, top, right, bottom):
    return [0xE7000000, 0, 0xF7000000, colour << 16 | colour,
            0xF6000000 | (right - 1) << 14 | (bottom - 1) << 2, left << 14 | top << 2]


AREA = [0xED000000, 320 << 14 | 240 << 2]
HEAD = [0xE7000000, 0, 0xFE000000, at.FB + 0x40000, 0xFF10013F, at.FB, 0xBA001402, 0x00300000]
END = [0xE7000000, 0, 0xE9000000, 0, 0xB8000000, 0]
FIELDS = fill(0xF801, 0, 0, 160, 120) + fill(0x07C1, 160, 0, 320, 120) + fill(0x003F, 0, 120, 160, 240) + fill(0xFFC1, 160, 120, 320, 240)


# wait until the TV is at a line, and until it is past it
LINE = [lw(T1, 0x10, T2), op(0x0d, 0, T3, 0x200), op(0x05, T1, T3, -3), 0]
PAST = [lw(T1, 0x10, T2), op(0x0d, 0, T3, 0x200), op(0x04, T1, T3, -3), 0]


def cartridge(path, every, off):
    area = {FIRST: words(HEAD + ([] if every is None else AREA) + FIELDS + END), LATER: words(HEAD + (AREA if every else []) + FIELDS + END), at.UCODE: struct.pack(">I", 0x006bd77f).ljust(0x1000, b"\0"),
            at.UDATA: (b"\0" * 0x40 + b"RSP SW Version: 2.0D, 04-01-96" + b"\0").ljust(0x800, b"\0")}
    payload = bytearray(at.UDATA + 0x800 - at.DL)
    for a, data in area.items():
        payload[a - at.DL:a - at.DL + len(data)] = data
    cpu = li(T0, 0xA4600000) + li(T1, at.DL) + [sw(T1, 0, T0)] + li(T1, 0x10000000 + at.PAYLOAD) + [sw(T1, 4, T0)]
    cpu += li(T1, len(payload) - 1) + [sw(T1, 0xC, T0)] + li(T2, 0xA4400000)
    for k, v in enumerate([0x3002, at.FB, at.WIDTH, 2, 0, 0x03E52239, 0x20D, 0xC15, 0x0C150C15, 0x006C02EC, 0 if off else 0x002501FF, 0x000E0204, 0x200, 0x400]):
        cpu += li(T1, v) + [sw(T1, 4 * k, T2)]

    def task(which):
        out = li(T0, 0xA4000FC0)
        for k, v in enumerate([1, 0, 0, 0, at.UCODE, 0x1000, at.UDATA, 0x800, 0, 0, 0, 0, which, 0x100, 0, 0]):
            out += li(T1, v) + [sw(T1, 4 * k, T0)]
        out += LINE + li(T0, 0xA4040010) + [op(0x0d, 0, T1, 0x5), sw(T1, 0, T0)]             # the program runs
        return out + PAST

    cpu += 5 * (LINE + PAST) + task(FIRST) + 5 * (LINE + PAST) + li(T1, 0x002501FF) + [sw(T1, 0x28, T2)]
    loop = len(cpu)
    cpu += task(LATER)
    cpu += [op(0x04, 0, 0, loop - len(cpu) - 1), 0]
    assert 0x40 + 4 * len(cpu) <= 0xfc0
    image = bytearray(0x100000)
    image[0:4], image[8:12] = b"\x80\x37\x12\x40", b"\x80\0\x04\0"
    image[0x20:0x34] = b"BIRD EARLY".ljust(20)
    image[0x40:0x40 + 4 * len(cpu)] = words(cpu)
    image[at.PAYLOAD:at.PAYLOAD + len(payload)] = payload
    with open(path, "wb") as out:
        out.write(image)


failed = 0
for renderer in sys.argv[4:] or ["gln64"]:
    last = []
    for every, off in ((None, False), (True, False), (False, False), (False, True)):
        with tempfile.TemporaryDirectory() as work:
            cartridge(work + "/r.z64", every, off)
            done = subprocess.run([host, core, work + "/r.z64", "30"] + at.OPTIONS + ["parallel-n64-gliden64-API=opengl", "parallel-n64-gfxplugin=" + renderer],
                                  env=dict(os.environ, EGL_PLATFORM="surfaceless", LRHOST_SYSTEM_DIR=work, LRHOST_HASHLOG=work + "/log"),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
            assert done.returncode == 0, done.stdout.decode(errors="replace")[-1000:]
            last.append([line.split()[3] for line in open(work + "/log")][-1])
    assert last[0] != last[1], "nothing is drawn even with an area in every list"
    for name, picture in zip(("with the TV on", "with the TV still off"), last[2:]):
        failed += picture != last[1]
        print(f"{'ok  ' if picture == last[1] else 'FAIL'} {renderer}, an area only in the first list, {name}")
sys.exit(1 if failed else 0)
