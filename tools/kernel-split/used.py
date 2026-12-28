#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which late functions a recording kernel (BIRD_LATE_RECORD) saw used in a start, from its log. Needs pyelftools.

    used.py LINKED LOG...           LINKED as for split.py, of exactly that kernel. One line for each function and start:
                                    microseconds, block, core, how it was called, name
    used.py --names=80,300 LINKED LOG...    handheld-ran.txt: only the names, in the order of their first use in any of the
                                    starts, and order.py's two lines behind those that were used by 80 ms and by 300 ms

    used.py --names=95,300 --and=handheld-ran.txt LINKED LOG...     the same, and what the older list had sooner stays that soon,
                                    each name behind the one that it followed there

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


def parts(lines, marks):
    """The names before, between and behind order.py's two lines."""
    ends = [-1, *map(lines.index, marks), len(lines)]
    return [[x for x in lines[a + 1:b] if x and x[0] != '#'] for a, b in zip(ends, ends[1:])]


def joined(new, old):
    """new's order. A name that old had in a sooner part, or that new lacks, is put into that part."""
    new, part = [x[:] for x in new], {name: n for n, some in enumerate(new) for name in some}
    for n, some in enumerate(old):
        last = None
        for name in some:
            if part.get(name, len(new)) > n:
                if name in part:
                    new[part[name]].remove(name)
                new[n].insert(new[n].index(last) + 1 if part.get(last) == n else 0, name)
                part[name] = n
            last = name
    return new


def main():
    names = re.fullmatch(r'--names=(\d+),(\d+)', sys.argv[1])
    older = names and sys.argv[2].startswith('--and=') and Path(sys.argv.pop(2)[6:]).read_text().splitlines()
    linked, *logs = map(Path, sys.argv[1 + bool(names):])
    from elftools.elf.elffile import ELFFile
    places, _ = split['functions'](linked)
    with open(linked / 'vmlinux', 'rb') as f:
        symbols = [(s['st_value'], s.name) for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
                   if s['st_info']['type'] == 'STT_FUNC' or s.name in ('bird_late', 'bird_driver_end')]
    at = {name: a for a, name in symbols if name in ('bird_late', 'bird_driver_end')}
    copies = runpy.run_path(str(HERE / 'needed.py'))['file_names'](linked / 'vmlinux', symbols)
    block = split['BLOCK']
    first, driver = at['bird_late'] // block, -(-at['bird_driver_end'] // block)
    listed, seen = list(places.items()), {}
    for log in logs:
        found, all_of_them = uses(log.read_text(errors='replace'))
        if all_of_them != len(listed):
            sys.exit(f'{log} is of another kernel: {all_of_them} late functions, not {len(listed)}')
        for number, us, core, how in found:
            place, name = listed[number]
            name = copies.get((at['bird_late'] + place, name), name)
            one = (at['bird_late'] + place) // block
            seen[name] = min(us, seen.get(name, us))
            if not names:
                print(us, f'{one - first}{"+" if one >= driver else ""}', core, ','.join(text for bit, text in HOW if how & bit) or '-', name)
    if names:
        marks = re.findall(r"^(?:STORAGE|ITSELF) = '(.*?)'", (HERE / 'order.py').read_text(), re.M)
        moments = [(int(ms) * 1000, mark) for ms, mark in zip(names.groups(), marks)]
        lines = [text for _, text in sorted([(us, name) for name, us in seen.items()] + moments, key=lambda one: one[0])]
        if older:
            first, *rest = joined(parts(lines, marks), parts(older, marks))
            lines = first + [x for mark, some in zip(marks, rest) for x in (mark, *some)]
        print(*lines, sep='\n')


if __name__ == '__main__':
    main()
