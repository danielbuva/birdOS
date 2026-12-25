#!/usr/bin/env python3
"""Does a game always end when it is left, also in the middle of a graphics program?

A cartridge's graphics program is taken for Battle for Naboo's by its sum, so the interpreter runs
it. Like Factor 5's it uses the memory its own description lay in, and it waits until the graphics
chip has taken its list. The host ends as RetroArch does: the graphics context goes first, then the
game is unloaded. From then on nobody takes a list. More than 100 ms is a fault: with one more
picture played it was 600 ms on a computer and more than 20 s once on a handheld.

  check-n64-leave.py CORE HOST TREE

CORE: an x86 build of the core. HOST: tools/lrhost_gl of the core's own tree (TREE), built with
LRHOST_GL."""
import os, re, struct, subprocess, sys, tempfile

core, host, tree = sys.argv[1:4]
sys.path.insert(0, tree + "/tools/ci")
import gliden64_hle_dl as at  # noqa: E402

NABOO = 0x25c16         # what hle.c knows it by: the sum of the first 0x7c0 bytes
LIST = 0x300000
op = at.mips
T0, T1, T2, T3 = 8, 9, 10, 11


def li(r, v):
    return [op(0x0f, 0, r, v >> 16 & 0xffff), op(0x0d, r, r, v & 0xffff)]


def sw(r, at_, base):
    return op(0x2b, base, r, at_)


def lw(r, at_, base):
    return op(0x23, base, r, at_)


def mtc0(r, d):
    return 0x40800000 | r << 16 | d << 11


# The graphics program: START and END of a list to the graphics chip, and wait until CURRENT is there
program = [sw(0, 0xfc0, 0)] + li(T0, LIST) + li(T1, LIST + 16) + [
    mtc0(T0, 8), mtc0(T1, 9),
    0x40000000 | T2 << 16 | 10 << 11, op(0x05, T2, T1, -2), 0,      # mfc0 t2, CURRENT; bne t2, t1
    0x0000000d]                                                    # break
code = bytearray(struct.pack(">%dI" % len(program), *(w & 0xffffffff for w in program)).ljust(0x1000, b"\0"))
left, k = NABOO - sum(code[:0x7c0]), 0x100
while left:
    code[k] = min(left, 255)
    left -= code[k]
    k += 1
assert k < 0x7c0 and sum(code[:0x7c0]) == NABOO

cpu = li(T0, 0xA0000000 | LIST)
for k, v in enumerate([0xE7000000, 0, 0xE7000000, 0]):
    cpu += li(T1, v) + [sw(T1, 4 * k, T0)]
# PI: the code from the cartridge to memory
cpu += li(T0, 0xA4600000) + li(T1, at.UCODE) + [sw(T1, 0, T0)] + li(T1, 0x10000000 + at.PAYLOAD) + [sw(T1, 4, T0)]
cpu += li(T1, len(code) - 1) + [sw(T1, 0xC, T0), op(0x0f, 0, T0, 0xA440)]
for k, v in enumerate([0x3002, at.FB, at.WIDTH, 2, 0, 0x03E52239, 0x20D, 0xC15, 0x0C150C15, 0x006C02EC, 0x002501FF,
                       0x000E0204, 0x200, 0x400]):
    cpu += li(T2, v) + [sw(T2, 4 * k, T0)]
cpu += li(T0, 0xA4001000)
for k, v in enumerate(program):
    cpu += li(T1, v & 0xffffffff) + [sw(T1, 4 * k, T0)]
loop = len(cpu)
cpu += li(T2, 0xA4400010) + [lw(T1, 0, T2), op(0x0d, 0, T3, 0x200), op(0x05, T1, T3, -3), 0]
cpu += li(T0, 0xA4000FC0)
for k, v in enumerate([1, 0, 0, 0, at.UCODE, 0x1000, at.UDATA, 0x800, 0, 0, 0, 0, at.DL, 64, 0, 0]):
    cpu += li(T1, v) + [sw(T1, 4 * k, T0)]
cpu += li(T0, 0xA4080000) + [sw(0, 0, T0)] + li(T0, 0xA4040010) + [op(0x0d, 0, T1, 0x5), sw(T1, 0, T0)]
cpu += [lw(T1, 0, T2), op(0x0d, 0, T3, 0x200), op(0x04, T1, T3, -3), 0]
cpu += [op(0x04, 0, 0, loop - len(cpu) - 1), 0]
assert 0x40 + 4 * len(cpu) <= 0xf00

image = bytearray(0x100000)
image[0:4], image[8:12] = b"\x80\x37\x12\x40", b"\x80\0\x04\0"
image[0x20:0x34] = b"BIRD LEAVE".ljust(20)
image[0x40:0x40 + 4 * len(cpu)] = struct.pack(">%dI" % len(cpu), *(w & 0xffffffff for w in cpu))
image[at.PAYLOAD:at.PAYLOAD + len(code)] = code

failed = 0
for renderer in ("gliden64", "gln64"):
    with tempfile.TemporaryDirectory() as work:
        with open(work + "/r.z64", "wb") as out:
            out.write(image)
        try:
            done = subprocess.run([host, core, work + "/r.z64", "30"] + at.OPTIONS + [
                "parallel-n64-gliden64-API=opengl", "parallel-n64-gfxplugin=" + renderer],
                env=dict(os.environ, EGL_PLATFORM="surfaceless", LRHOST_SYSTEM_DIR=work),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
        except subprocess.TimeoutExpired as late:
            failed += 1
            played = b"per retro_run" in (late.stdout or b"")
            print(f"FAIL {renderer}: {'it played and' if played else 'it did not even play, and'} did not end in 20 s")
            continue
        text = done.stdout.decode(errors="replace")
        took = re.search(r"retro_deinit: ([0-9.]+) ms", text)
        good = done.returncode == 0 and took and float(took[1]) < 100
        failed += not good
        print(f"{'ok  ' if good else 'FAIL'} {renderer}: " + (f"left in {took[1]} ms" if took else text[-600:]))
sys.exit(1 if failed else 0)
