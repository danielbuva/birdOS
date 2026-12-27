#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assemble extra programs outside the training set. Use a new scratch directory."""
import argparse
from pathlib import Path
import subprocess
import sys

import nintendo
import layers
import portable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import frame_roms

GENERATORS = {"gb": portable, "gba": portable, "nes": nintendo, "snes": nintendo,
              "md": layers, "pce": layers}


def assemble(folder, name, source):
    folder.mkdir()
    (folder / "code.s").write_text(source)

    def run(*args):
        subprocess.run(args, check=True, cwd=folder)

    if name == "gb":
        run("z80asm", "-o", "raw", "code.s")
    elif name == "gba":
        run("arm-none-eabi-as", "-mcpu=arm7tdmi", "-o", "o", "code.s")
        run("arm-none-eabi-ld", "-Ttext", "0x08000000", "-o", "elf", "o")
        run("arm-none-eabi-objcopy", "-O", "binary", "elf", "raw")
    elif name == "md":
        run("m68k-linux-gnu-as", "-m68000", "-o", "o", "code.s")
        run("m68k-linux-gnu-ld", "--oformat", "binary", "-Ttext", "0", "-o", "raw", "o")
    else:
        cpu = {"nes": "6502", "snes": "65816", "pce": "huc6280"}[name]
        (folder / "cfg").write_text('MEMORY { M: start=0, size=$10000, file="raw"; }\n'
                                    'SEGMENTS { CODE: load=M, type=rw; }\n')
        run("ca65", "--cpu", cpu, "-o", "o", "code.s")
        run("ld65", "-C", "cfg", "o")
    return frame_roms.rom(name, (folder / "raw").read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--system", action="append", choices=GENERATORS)
    a = parser.parse_args()
    a.out.mkdir()
    for name in a.system or GENERATORS:
        stem = name + (".asm" if name == "gb" else ".s")
        source = (HERE.parent / "frame-roms" / stem).read_text()
        original = assemble(a.out / name, name, source)
        if original != frame_roms.rom(name):
            raise ValueError(f"The assembler did not reproduce Frame for {name}")
        for label, text in GENERATORS[name].variants(name, source).items():
            game = a.out / (label + Path(frame_roms.FILES[name]).suffix)
            data = assemble(a.out / (name + "-" + label), name, text)
            if data == original:
                raise ValueError(f"{label} did not change {name}")
            game.write_bytes(data)
            print(game)


if __name__ == "__main__":
    main()
