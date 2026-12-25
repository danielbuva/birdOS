#!/usr/bin/env python3
"""Two builds of ParaLLEl N64 must leave the console's whole memory the same, to the byte, after programs that try the translator's edges.

    check-n64-jumps.py OLD.so NEW.so HOST [--seeds 3] [--pictures 1500] [--runner "qemu-aarch64 -L ROOT"]

For changes to the translated code itself: parallel-interrupts.patch and parallel-joined.patch. No game is needed. Two cartridges of our own:

    registers   reads and writes the processor's control registers by dice: interrupts off and on, the timer, both halves of the
                float registers, exceptions on purpose, a register read behind a branch
    web         2,048 small pieces of code on 64 pages, joined by every kind of branch, near and far, by address and through the
                address table, while pages are rewritten and mapped to other places

Both keep a sum that depends on every step and on the console's clock, so one instruction or one cycle more changes it. The
translated code is AArch64: elsewhere --runner names qemu-aarch64 with a system that has OpenGL ES. HOST is the core's own
tools/lrhost_gl (make lrhost_gl), built for the same processor. Needs clang, ld.lld and llvm-objcopy."""
import argparse
import os
from pathlib import Path
import random
import shlex
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MIPS = "-target mips-none-elf -mips3 -mabi=32 -mno-abicalls -fno-pic -G0".split()
LAYOUT = """SECTIONS { . = 0x80000400; .text : { *(.text.first) *(.text*) *(.rodata*) *(.data*) *(.sdata*) *(.bss*) *(.sbss*) *(COMMON) }
. = 0xA4000040; .boot : { *(.boot) } /DISCARD/ : { *(.reginfo) *(.MIPS*) *(.comment) *(.pdr) } }"""
PAGES, CELLS, VERSIONS = 64, 32, 4                  # cells of 32 instructions; each page in four versions
STATE, FUEL, SCRATCH = (8, 9, 10, 11), 12, 13       # t0 to t3, t4, t5


def r_type(op, rs, rt, rd, shift=0):
    return rs << 21 | rt << 16 | rd << 11 | shift << 6 | op


def i_type(op, rs, rt, number):
    return op << 26 | rs << 21 | rt << 16 | number & 0xFFFF


def arithmetic(dice):
    a, b, to = (dice.choice(STATE) for _ in range(3))
    return dice.choice((lambda: i_type(9, a, b, dice.getrandbits(16)), lambda: r_type(0x21, a, to, b), lambda: r_type(0x26, a, to, b),
                        lambda: r_type(0x23, a, to, b), lambda: r_type(0, 0, a, b, dice.randrange(1, 31)),
                        lambda: r_type(2, 0, a, b, dice.randrange(1, 31)), lambda: i_type(14, a, b, dice.getrandbits(16)),
                        lambda: i_type(15, 0, SCRATCH, dice.getrandbits(16))))()


def branch(dice, distance):
    """One of the twelve conditional branches; the likely ones skip the instruction behind them."""
    a, b, kind = dice.choice((*STATE, SCRATCH)), dice.choice((*STATE, 0)), dice.randrange(12)
    if kind < 8:
        return i_type((4, 5, 20, 21, 6, 7, 22, 23)[kind], a, b if kind < 4 else 0, distance)
    return i_type(1, a, kind - 8, distance)


def page(dice, number):
    words = []
    for cell in range(CELLS):
        start = number * 1024 + cell * 32

        def away(at):
            """To the start of some cell: this page, the ones beside it, or anywhere a branch reaches. A cell of branches goes to an ordinary one."""
            to = dice.choice((number, number, (number + 1) % PAGES, (number - 1) % PAGES, dice.randrange(PAGES), dice.randrange(PAGES)))
            if not -31 <= to - number < 31:
                to = number
            return (to * 1024 + (dice.randrange(1, CELLS) & ~3 | dice.randrange(1, 4) if cell % 4 == 0 else dice.randrange(CELLS)) * 32) - (start + at + 1)

        if cell % 4 == 0:
            # Only branches. The translator joins a conditional one to another block directly when no register waits to be written back.
            code = []
            for _ in range(dice.randrange(1, 4)):
                code += [branch(dice, away(len(code))), 0]
            code += [i_type(4, 0, 0, away(len(code))), 0]
            words += code + [0] * (32 - len(code))
            continue
        code = [arithmetic(dice) for _ in range(dice.randrange(1, 5))]
        code += [i_type(9, FUEL, FUEL, -1), i_type(7, FUEL, 0, 3), arithmetic(dice), 0x03E00008, arithmetic(dice)]     # out of fuel: jr ra
        for _ in range(dice.randrange(1, 4)):
            code += [branch(dice, away(len(code))), arithmetic(dice)]
            code += [arithmetic(dice) for _ in range(dice.randrange(3))]
        if dice.random() < .6 or cell % 4 == 3:
            code += [i_type(4, 0, 0, away(len(code))), arithmetic(dice)]
        else:                                                               # runs on into the next cell
            code += [arithmetic(dice) for _ in range(32 - len(code))]
        assert len(code) <= 32
        words += code + [0] * (32 - len(code))
    return struct.pack(">1024I", *words)


def cartridge(work, name, seed):
    first = seed * 2654435761 & 0xFFFFFFFF
    subprocess.run(["clang", *MIPS, "-O2", "-ffreestanding", "-w", f"-DDICE={first}u", "-c",
                    HERE / f"n64-jumps-{name}.c", "-o", work / "cart.o"], check=True)
    subprocess.run(["clang", *MIPS, "-c", HERE / "n64-jumps-boot.S", "-o", work / "boot.o"], check=True)
    (work / "layout").write_text(LAYOUT)
    subprocess.run(["ld.lld", "-T", work / "layout", work / "cart.o", work / "boot.o", "-o", work / "cart.elf", "-e", "_boot"], check=True)
    parts = []
    for section in ("boot", "text"):
        subprocess.run(["llvm-objcopy", "-O", "binary", "-j", "." + section, work / "cart.elf", work / section], check=True)
        parts.append((work / section).read_bytes())
    assert len(parts[1]) < 0x8000
    head = bytes.fromhex("803712400000000fA4000040") + bytes(4) + struct.pack(">II", 0x12345678, seed) + bytes(8) + b"BIRD JUMPS".ljust(20) + bytes(12)
    image = ((head + parts[0]).ljust(0x1000, b"\0") + parts[1]).ljust(0x10000, b"\0")
    if name == "web":
        dice = random.Random(seed)
        image += b"".join(page(dice, number) for _ in range(VERSIONS) for number in range(PAGES))
    path = work / f"{name}-{seed}.z64"
    path.write_bytes(image.ljust(0x200000, b"\0"))
    return path


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("old", type=Path); p.add_argument("new", type=Path); p.add_argument("host", type=Path)
    p.add_argument("--seeds", type=int, default=3); p.add_argument("--pictures", type=int, default=1500); p.add_argument("--runner", default="")
    a = p.parse_args()
    good = True
    with tempfile.TemporaryDirectory(prefix="bird-n64-jumps-") as folder:
        work = Path(folder)
        for name in ("registers", "web"):
            for seed in range(1, a.seeds + 1):
                cart, memory = cartridge(work, name, seed), []
                for core in (a.old, a.new):
                    ram = work / "ram"; ram.unlink(missing_ok=True)
                    r = subprocess.run([*shlex.split(a.runner), a.host.resolve(), core.resolve(), cart, str(a.pictures), "parallel-n64-cpucore=dynamic_recompiler",
                                        "parallel-n64-gfxplugin=gln64", "parallel-n64-rspplugin=hle"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800,
                                       env=dict(os.environ, EGL_PLATFORM="surfaceless", LIBGL_ALWAYS_SOFTWARE="1", LRHOST_SYSTEM_DIR=folder, LRHOST_RAMDUMP=str(ram)))
                    if r.returncode or not ram.exists():
                        sys.exit(f"{core} stopped with {r.returncode}: {r.stdout.decode(errors='replace')[-600:]}")
                    memory.append(ram.read_bytes())
                total, steps, count, rounds = struct.unpack("<4I", memory[0][0xFF000:0xFF010])
                # The programs stop themselves at an exception they don't expect.
                same, whole = memory[0] == memory[1], not steps >> 31 and rounds > 1000
                good &= same and whole
                print(f"{'ok  ' if same and whole else 'FAIL'} {name} {seed}: {rounds} rounds, {count} {'interrupts' if name == 'registers' else 'pages rewritten'}, "
                      f"sum {total:08x}, memory {'the same' if same else 'DIFFERS'}{'' if whole else ', but the program did not run as it should'}", flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
