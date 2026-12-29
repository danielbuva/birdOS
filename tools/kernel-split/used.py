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
The middle part precedes block 0. A block with a plus arrives after the ones the card driver waits for.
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
    totals = re.findall(r'bird-late: (\d+) of (\d+) functions used', text)
    if not totals:
        sys.exit('this log has no list of used functions')
    if len(totals) != 1:
        sys.exit('expected one start in each log')
    taken, total = map(int, totals[0])
    if not 0 < taken <= total:
        sys.exit('bad number of used functions')
    found, seen, us = [], set(), 0
    for line in re.findall(r'bird-late: used(.*)', text):
        for one in line.split():
            if not re.fullmatch(r'[0-9a-f]{1,4}\.[0-9a-f]{1,8}\.[0-3][0-9a-f]', one):
                sys.exit(f'bad function record: {one}')
            number, more, where = one.split('.')
            index = int(number, 16)
            us += (int(more, 16) + (1 << 31)) % (1 << 32) - (1 << 31)       # two cores may write in the other order
            if index >= total or index in seen or us < 0:
                sys.exit(f'inconsistent function record: {one}')
            seen.add(index)
            found.append((index, us, int(where[0], 16), int(where[1], 16)))
    if len(found) != taken:
        sys.exit(f'the log has {len(found)} of {taken} used functions')
    return found, total


def block_of(at, place):
    """Match bird-late.c's block_start, including a short first block after the middle part."""
    block = split['BLOCK']
    start = at.get(split['MIDDLE_END'], at['bird_late'])
    address = at['bird_late'] + place
    if address < start:
        return 'middle'
    one = address // block
    return str(one - start // block) + ('+' if one * block >= at['bird_driver_end'] else '')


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
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    names = re.fullmatch(r'--names=(\d+),(\d+)', sys.argv[1])
    if names and int(names[1]) >= int(names[2]):
        sys.exit('the second time must be later than the first')
    older = names and sys.argv[2].startswith('--and=') and Path(sys.argv.pop(2)[6:]).read_text().splitlines()
    arguments = sys.argv[1 + bool(names):]
    if len(arguments) < 2:
        sys.exit('need a recording to order late code')
    linked, *logs = map(Path, arguments)
    from elftools.elf.elffile import ELFFile
    places, recorder = split['functions'](linked)
    if not recorder:
        sys.exit('need the recording kernel that wrote these logs')
    boundaries = ('bird_late', 'bird_driver_end', split['MIDDLE_END'])
    with open(linked / 'vmlinux', 'rb') as f:
        symbols = [(s['st_value'], s.name) for s in ELFFile(f).get_section_by_name('.symtab').iter_symbols()
                   if s['st_info']['type'] == 'STT_FUNC' or s.name in boundaries]
    at = {name: a for a, name in symbols if name in boundaries}
    copies = runpy.run_path(str(HERE / 'needed.py'))['file_names'](linked / 'vmlinux', symbols)
    listed, seen = list(places.items()), {}
    for log in logs:
        found, all_of_them = uses(log.read_text(errors='replace'))
        if all_of_them != len(listed):
            sys.exit(f'{log} is of another kernel: {all_of_them} late functions, not {len(listed)}')
        for number, us, core, how in found:
            place, name = listed[number]
            name = copies.get((at['bird_late'] + place, name), name)
            seen[name] = min(us, seen.get(name, us))
            if not names:
                print(us, block_of(at, place), core, ','.join(text for bit, text in HOW if how & bit) or '-', name)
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
