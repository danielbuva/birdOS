#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the marker reader and optionally count two known AArch64 blocks."""
from pathlib import Path
import struct
import subprocess
import sys

from frames import counts


def require_bad(data):
    try:
        counts(data, 2)
    except ValueError:
        return
    raise AssertionError("Accepted damaged marks")


def check(data, expected):
    values = counts(data, 2)
    assert values == expected, values
    require_bad(data[:-1])
    require_bad(data + data[-16:])
    for offset in (0, 4, 16, 20, 32, 36, 48, 52):
        damaged = bytearray(data)
        damaged[offset] ^= 1
        require_bad(damaged)
    for offset in (8, 24, 40, 56):
        require_bad(data[:offset] + bytes(8) + data[offset + 8:])
    print("ok - both frame counts and 14 broken marker streams")


check(struct.pack("<IIQIIQIIQIIQ", 1, 0, 100, 2, 0, 105, 1, 1, 108, 2, 1, 124), [5, 16])

if len(sys.argv) > 1:
    qemu, plugin, work = [Path(arg).resolve() for arg in sys.argv[1:]]
    work.mkdir()
    # Each counted interval ends with mov, svc. The middle six instructions
    # belong to neither frame. Include a taken branch and skip a dead instruction.
    code = """
    .global _start
_start:
    mov x8, #1000
    mov x1, #0
    mov x0, #1
    svc 0
    nop
    mov x0, #2
    svc 0
    nop
    nop
    nop
    mov x1, #1
    mov x0, #1
    svc 0
    b 1f
    brk #0
1:
    nop
    nop
    mov x0, #2
    svc 0
    mov x8, #93
    mov x0, #0
    svc 0
"""
    subprocess.run(["gcc", "-x", "assembler", "-static", "-nostdlib", "-o", "blocks", "-"],
                   input=code, text=True, cwd=work, check=True)
    subprocess.run([qemu, "-cpu", "cortex-a53", "-plugin", f"{plugin},out=marks", "./blocks"],
                   cwd=work, check=True)
    check((work / "marks").read_bytes(), [3, 5])
