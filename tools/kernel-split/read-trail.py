#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read failed transfers from a saved bird-late trail. Never contacts a handheld.

    read-trail.py FILE [--memory RAW]

FILE is the dmesg record saved by the crash collector or a live record
already copied out of memory. RAW is a second copy for comparison.
"""
import argparse
from pathlib import Path
import re
import struct

START = b'====1.000000-D\n'
END = b'\nKernel panic - not syncing: the end of the trail\n'
# bird-late-trail.h reserves one repair field per 128 bytes and one for the header.
BLOCKS = (32768 - 12 - 16 + 143) // 144
ROOM = 32768 - 12 - (BLOCKS + 1) * 16


def record(data, compare=False):
    """The collector strips the timestamp. Old text can survive a cleared header."""
    if data.startswith(b'DBGC'):
        if len(data) < 12:
            raise ValueError('short memory header')
        index, size = struct.unpack_from('<II', data, 4)
        if index or size > ROOM or len(data) < 12 + size:
            raise ValueError('invalid memory header')
        if not size and not compare:
            raise ValueError('cleared memory header, use the saved record and --memory')
        data = data[12:12 + (size or ROOM)]
        if not data.startswith(START):
            raise ValueError('missing trail header')
    data = data.removeprefix(START)
    trail, end, _ = data.partition(END)
    if not end or len(trail) > ROOM or not re.match(rb'^[0-9a-f]+ [0-3] setup ', trail):
        raise ValueError('expected a complete bird-late trail')
    return trail


def readings(trail):
    """bird_trail writes hex numbers and leaves off trailing zeroes."""
    needs = {}
    failed = []
    for line in trail.splitlines():
        match = re.fullmatch(rb'([0-9a-f]+) ([0-3]) (own read|needs)((?: [0-9a-f]+){0,4})', line)
        if not match:
            if re.match(rb'^[0-9a-f]+ [0-3] (own read|needs)\b', line):
                raise ValueError('damaged read or request in the trail')
            continue
        us, core, kind, fields = match.groups()
        us, core = int(us, 16), int(core)
        values = [int(x, 16) for x in fields.split()]
        a, b, c, d = values + [0] * (4 - len(values))
        if not values or d > 1:
            raise ValueError('invalid read or request in the trail')
        if kind == b'needs':
            needs[core] = (us, a, b)
        elif d:
            failed.append((us, core, a, b, c, needs.get(core)))
    return failed


def report(data, memory=None):
    trail = record(data)
    if memory is not None and record(memory, compare=True) != trail:
        raise ValueError('the two records differ')
    failed = readings(trail)
    if not failed:
        raise ValueError('no failed own read recorded here')
    lines, shown = [], {}
    bits = [(1, 'response error'), (6, 'response CRC'), (7, 'data CRC'),
            (8, 'response timeout'), (9, 'data timeout')]
    for us, core, sector, irq, dma, request in failed:
        names = ', '.join(label for bit, label in bits if irq & 1 << bit)
        lines.append(f'{us} us  core {core}  sector {sector:#x}  RINT {irq:#x}  IDST {dma:#x}' +
                     (f'  {names}' if names else ''))
        if request and request != shown.get(core):
            at, offset, block = request
            lines.append(f'  Last request on this core at {at} us, offset {offset:#x}, block {block}')
            shown[core] = request
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('file', type=Path)
    parser.add_argument('--memory', type=Path)
    args = parser.parse_args()
    try:
        print(report(args.file.read_bytes(), args.memory.read_bytes() if args.memory else None))
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
