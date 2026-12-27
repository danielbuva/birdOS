#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which late functions a recording kernel (BIRD_LATE_RECORD) saw used in a start, from its log. Needs pyelftools.

    used.py LINKED LOG...           LINKED as for split.py, of exactly that kernel. One line for each function and start:
                                    microseconds, block, core, how it was called, name
    used.py --names LINKED LOG...   only the names, in the order of their first use in any of the starts

How: "irq" in an interrupt, "soft" in a soft one, "off" with interrupts off, "held" where it can't sleep, else "-".
A block marked with a plus arrives behind the ones that the card's driver waits for: nobody can count on it early.
"""
from pathlib import Path
import re
import runpy
import sys

HERE = Path(__file__).resolve().parent
split = runpy.run_path(str(HERE / 'split.py'))
HOW = (1, 'irq'), (2, 'soft'), (4, 'off'), (8, 'held')


def uses(text):
    """(function's number, microseconds, core, how), in the order they came."""
    total = re.search(r'bird-late: (\d+) of (\d+) functions used', text)
    if not total:
        sys.exit('this log has no list of used functions')
    found, us = [], 0
    for line in re.findall(r'bird-late: used((?: [0-9a-f]+\.[0-9a-f]+\.[0-9a-f]{2})+)', text):
        for number, more, where in (one.split('.') for one in line.split()):
            us += (int(more, 16) + (1 << 31)) % (1 << 32) - (1 << 31)       # two cores may write in the other order
            found.append((int(number, 16), us, int(where[0], 16), int(where[1], 16)))
    if len(found) != int(total[1]):
        print(f'the log has {len(found)} of {total[1]} used functions', file=sys.stderr)
    return found, int(total[2])


def main():
    names = sys.argv[1] == '--names'
    linked, *logs = map(Path, sys.argv[1 + names:])
    from elftools.elf.elffile import ELFFile
    places, _ = split['functions'](linked)
    with open(linked / 'vmlinux', 'rb') as f:
        at = {s.name: s['st_value'] for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
              if s.name in ('bird_late', 'bird_driver_end')}
    block = split['BLOCK']
    first, driver = at['bird_late'] // block, -(-at['bird_driver_end'] // block)
    listed, seen = list(places.items()), {}
    for log in logs:
        found, all_of_them = uses(log.read_text(errors='replace'))
        if all_of_them != len(listed):
            sys.exit(f'{log} is of another kernel: {all_of_them} late functions, not {len(listed)}')
        for number, us, core, how in found:
            place, name = listed[number]
            one = (at['bird_late'] + place) // block
            seen[name] = min(us, seen.get(name, us))
            if not names:
                print(us, f'{one - first}{"+" if one >= driver else ""}', core, ','.join(text for bit, text in HOW if how & bit) or '-', name)
    if names:
        print(*sorted(seen, key=seen.get), sep='\n')


if __name__ == '__main__':
    main()
