#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Late functions that a start runs before it mounts anything from the card.

    needed.py VMLINUX TRACE >> before-mount.txt
    needed.py --all VMLINUX TRACE       also those in front, to begin the list for a new kernel

VMLINUX is what order.py linked and the emulator started, TRACE what first.c wrote. Without
output the list is complete for that start. Aliases are all printed: any may name the section.
"""
from bisect import bisect_right
import subprocess
import sys


def needed(symbols, trace, until='get_tree_bdev_flags', every=False):
    """symbols: (address, name) of code, sorted. trace: addresses in the order they ran."""
    at = {}
    for address, name in symbols:
        at.setdefault(name, address)
    names = {}
    for address, name in symbols:
        names.setdefault(address, []).append(name)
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
    lines = subprocess.check_output(['aarch64-linux-gnu-nm', sys.argv[1]], text=True).splitlines()
    symbols = sorted((int(a, 16), name) for a, kind, name in map(str.split, lines) if kind in 'tTwW')
    # Linux marks a function weak that a processor's own code may replace. It is code like any other.
    # At the bound itself the first late function has a name of its own.
    with open(sys.argv[2]) as trace:
        found = needed(symbols, (int(line, 16) for line in trace), every=every)
    print('\n'.join(x for x in found if x not in ('bird_late', 'bird_late_end')), end='\n' if found else '')


if __name__ == '__main__':
    main()
