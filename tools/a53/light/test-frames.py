#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check the marker reader and optionally count two known AArch64 blocks."""
from pathlib import Path
import struct
import subprocess
import sys

from frames import counts
from first import split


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


def check_start():
    # A picture during load, on the first run or on a later run.
    bad = []
    for calls in (0, 1, 3):
        marks = [(1, 0, 80), (2, 0, 100)]
        if calls:
            marks.append((3, 0, 115))
        marks.append((4, max(0, calls - 1), 140))
        data = b"".join(struct.pack("<IIQ", *mark) for mark in marks)
        assert split(data, 34, calls) == dict(read=20, load=14 if calls else 34,
                                               draw=20 if calls else 0, total=34, mark_overhead=6)
        bad.extend([(data[:-1], 34, calls), (data[16:], 34, calls),
                    (data, 10, calls), (data, 40, calls), (data, 34, calls + 1)])
        for offset in range(0, len(data), 16):
            for field in (0, 4, 8):
                damaged = bytearray(data)
                if field == 8:
                    damaged[offset + 8:offset + 16] = bytes(8)
                else:
                    damaged[offset + field] ^= 1
                bad.append((damaged, 34, calls))
    for args in bad:
        try:
            split(*args)
        except ValueError:
            continue
        raise AssertionError(f"Accepted bad startup marks {args}")
    print(f"ok - three first picture positions and {len(bad)} broken startup counts")


check_start()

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
