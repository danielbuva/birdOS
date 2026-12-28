#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Late functions that a start runs before it mounts anything from the card.

    needed.py VMLINUX TRACE >> before-mount.txt
    needed.py --all VMLINUX TRACE       also those in front, to begin the list for a new kernel

VMLINUX is what order.py linked and the emulator started, TRACE what first.c wrote. Without
output the list is complete for that start. Aliases are all printed: any may name the section.
"""
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path
import re
import subprocess
import sys


def base(name):
    name, sep, path = name.partition('@')
    return re.sub(r'(?:\.(?:constprop|isra|part|cold)(?:\.[0-9a-f]+)?)+$', '', name) + sep + path


def qualified(symbols, ranges):
    """Only a name shared by different objects needs its file. A bare
    name remains valid for old kernels and sections without an owner.
    """
    ranges = sorted(ranges)
    starts = [a for a, b, path in ranges]
    owners = defaultdict(set)
    found = {}
    for address, name in symbols:
        i = bisect_right(starts, address) - 1
        if i >= 0 and address < ranges[i][1]:
            stem = base(name)
            path = ranges[i][2]
            owners[stem].add(path)
            found[address, name] = stem, path
    return {(a, name): name + '@' + path for (a, name), (stem, path) in found.items() if len(owners[stem]) > 1}


def symbols_of(kernel):
    lines = subprocess.check_output(['aarch64-linux-gnu-nm', kernel], text=True).splitlines()
    symbols = sorted((int(a, 16), name) for a, kind, name in map(str.split, lines) if kind in 'tTwW')
    return symbols, file_names(kernel, symbols)


def file_names(kernel, symbols):
    files = Path(kernel).with_suffix('.files')
    ranges = []
    if files.exists():
        for line in files.read_text().splitlines():
            address, size, path = line.split()
            start = int(address, 16)
            ranges.append((start, start + int(size, 16), path))
    return qualified(symbols, ranges)


def needed(symbols, trace, until='get_tree_bdev_flags', every=False, copies=None):
    """symbols: (address, name) of code, sorted. trace: addresses in the order they ran."""
    at = {}
    for address, name in symbols:
        at.setdefault(name, address)
    copies = copies or {}
    names = {}
    for address, name in symbols:
        names.setdefault(address, []).append(copies.get((address, name), name))
    starts, found = sorted(names), {}
    for address in trace:
        function = starts[bisect_right(starts, address) - 1]
        if function == at[until]:
            return list(found)
        if every or at['bird_late'] <= address < at['bird_late_end']:
            found.update(dict.fromkeys(names[function]))
    raise SystemExit(f'the start never came to {until}')


def main():
    every = sys.argv[1] == '--all' and bool(sys.argv.pop(1))
    symbols, copies = symbols_of(sys.argv[1])
    # Linux marks a function weak that a processor's own code may replace. It is code like any other.
    # At the bound itself the first late function has a name of its own.
    with open(sys.argv[2]) as trace:
        found = needed(symbols, (int(line, 16) for line in trace), every=every, copies=copies)
    print('\n'.join(x for x in found if x not in ('bird_late', 'bird_late_end')), end='\n' if found else '')


if __name__ == '__main__':
    main()
