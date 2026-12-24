#!/usr/bin/env python3
"""Put the libraries a program asks most in front of its list, so that its start searches less.

    library-order.py ROOT [PROGRAM...]            says what would change
    library-order.py ROOT --write [PROGRAM...]    changes the order in the files, no other byte

Every program here binds all its symbols before main. For each one the loader asks the program's
libraries one after the other, in the order of the list in the file. The C library answers four of
ten questions and stands last. Nothing is added or left out. A new order is taken only if
every symbol still comes from the same library. The one exception is the few functions, such as
frexp, that glibc has in both libc and libm.
"""
# SPDX-License-Identifier: GPL-2.0-or-later
import argparse
import os
import struct
import sys
from collections import Counter
from pathlib import Path

NEEDED, STRTAB, SYMTAB, RELA, RELASZ, RUNPATH, SONAME, JMPREL, PLTRELSZ, RPATH = 1, 5, 6, 7, 8, 29, 14, 23, 2, 15
GNU_HASH = 0x6ffffef5
ONE_LIBRARY = {'libc.so.6', 'libm.so.6'}        # glibc's
PLACES = 'usr/lib', 'usr/lib/pulseaudio'
LEAST = 8               # fewer libraries than this aren't worth a look


class Elf:
    def __init__(self, path):
        self.path, self.data = path, path.read_bytes()
        d = self.data
        if d[:6] != b'\x7fELF\x02\x01' or struct.unpack_from('<H', d, 18)[0] != 183:
            raise ValueError('not a 64-bit ARM file')
        at, count = struct.unpack_from('<Q', d, 32)[0], struct.unpack_from('<H', d, 56)[0]
        self.parts, dynamic, self.loader = [], None, None
        for n in range(count):
            kind, _, offset, address, _, size, _, _ = struct.unpack_from('<IIQQQQQQ', d, at + 56 * n)
            if kind == 1:
                self.parts.append((address, offset, size))
            elif kind == 2:
                dynamic = offset, size
            elif kind == 3:
                self.loader = d[offset:offset + size].rstrip(b'\0').decode()
        if not dynamic:
            raise ValueError('nothing to load')
        self.needed_at, self.facts, listed = [], {}, []
        for offset in range(dynamic[0], sum(dynamic), 16):
            tag, value = struct.unpack_from('<qQ', d, offset)
            if tag == 0:
                break
            if tag == NEEDED:
                self.needed_at.append(offset)
                listed.append(value)
            self.facts[tag] = value
        self.names = self.file(self.facts[STRTAB])
        self.symbols = self.file(self.facts[SYMTAB])
        self.needed = [self.name(n) for n in listed]
        self.listed = dict(zip(self.needed, listed))
        self.soname = self.name(self.facts[SONAME]) if SONAME in self.facts else path.name
        self.offered = self.offers()

    def file(self, address):
        return next(address - start + offset for start, offset, size in self.parts if start <= address < start + size)

    def name(self, offset):
        start = self.names + offset
        return self.data[start:self.data.index(b'\0', start)].decode()

    def symbol(self, index):
        name, info, other, section, _, _ = struct.unpack_from('<IBBHQQ', self.data, self.symbols + 24 * index)
        return self.name(name), info >> 4, other & 3, section

    def offers(self):
        """Every name in its hash table, which is what the loader looks at."""
        if GNU_HASH not in self.facts:
            return set()
        at = self.file(self.facts[GNU_HASH])
        buckets, first, bloom, _ = struct.unpack_from('<IIII', self.data, at)
        heads = struct.unpack_from(f'<{buckets}I', self.data, at + 16 + 8 * bloom)
        chain, found = at + 16 + 8 * bloom + 4 * buckets, set()
        for index in filter(None, heads):
            while True:
                found.add(self.symbol(index)[0])
                if struct.unpack_from('<I', self.data, chain + 4 * (index - first))[0] & 1:
                    break
                index += 1
        return found

    def asks(self):
        """The names it wants from outside, once for each run of relocations that want the same."""
        last, names = None, []
        for table, size in (RELA, RELASZ), (JMPREL, PLTRELSZ):
            if table in self.facts:
                at = self.file(self.facts[table])
                for offset in range(at, at + self.facts[size], 24):
                    index = struct.unpack_from('<I', self.data, offset + 12)[0]
                    if index and index != last:
                        last = index
                        name, binding, hidden, _ = self.symbol(index)
                        if binding and not hidden:
                            names.append(name)
        return names


class Libraries:
    def __init__(self, root):
        self.root, self.known = root, {}

    def get(self, name):
        if name not in self.known:
            self.known[name] = None
            for place in PLACES:
                path = self.root / place / name
                # Links inside the image are absolute at times.
                for _ in range(8):
                    if not path.is_symlink():
                        break
                    link = os.readlink(path)
                    path = self.root / link.lstrip('/') if link.startswith('/') else path.parent / link
                if path.is_file():
                    self.known[name] = Elf(path)
                    self.known[name].wants = self.known[name].asks()
                    break
        return self.known[name]

    def order(self, program, needed):
        """Breadth first, as the loader does it."""
        found, seen = [program], {program.soname}
        for item in found:
            for name in needed if item is program else item.needed:
                if name not in seen:
                    seen.add(name)
                    library = self.get(name)
                    if library is None:
                        raise LookupError(f'{name} is missing')
                    found.append(library)
        return found


def search(found):
    """How many libraries are asked at a start, and which one answers each question."""
    asked, answers = 0, {}
    places = {}
    for place, item in enumerate(found, 1):
        for name in item.offered:
            places.setdefault(name, place)
    for item in found:
        for name in item.wants:
            place = places.get(name)
            asked += place or len(found)
            answers[item.soname, name] = found[place - 1].soname if place else None
    return asked, answers


def same(before, after):
    return all(after[key] == library or {library, after[key]} == ONE_LIBRARY for key, library in before.items())


def best(program, libraries):
    program.wants = program.asks()
    found = libraries.order(program, program.needed)
    if len(found) < LEAST:
        return None
    start, answers = search(found)
    front, least = [], start
    favorites = [n for n, _ in Counter(answers.values()).most_common() if n in program.needed][:6]
    while favorites:
        tried = []
        for name in favorites:
            order = [*front, name, *(n for n in program.needed if n not in front and n != name)]
            asked, now = search(libraries.order(program, order))
            if same(answers, now):
                tried.append((asked, name))
        if not tried or min(tried)[0] > least * 0.97:
            break
        least, name = min(tried)
        front.append(name)
        favorites.remove(name)
    return (start, least, front, len(found)) if front else None


def write(program, front):
    order = [*front, *(n for n in program.needed if n not in front)]
    data = bytearray(program.data)
    for offset, name in zip(program.needed_at, order):
        struct.pack_into('<Q', data, offset + 8, program.listed[name])
    with program.path.open('r+b') as file:      # the same file: its mode, owner and links stay
        file.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root', type=Path)
    parser.add_argument('programs', nargs='*')
    parser.add_argument('--write', action='store_true')
    a = parser.parse_args()
    libraries, changed = Libraries(a.root), 0
    paths = [a.root / p.lstrip('/') for p in a.programs] or sorted(
        p for folder in ('usr/bin', 'usr/sbin') for p in (a.root / folder).glob('*') if p.is_file() and not p.is_symlink())
    for path in paths:
        with path.open('rb') as file:
            if file.read(6) != b'\x7fELF\x02\x01':
                continue
        try:
            program = Elf(path)
            if not program.loader or 'ld-linux-aarch64' not in program.loader or {RPATH, RUNPATH} & program.facts.keys():
                continue
            answer = best(program, libraries)
        except (ValueError, LookupError) as error:
            if a.programs:
                sys.exit(f'{path}: {error}')
            print(f'{path.name}: left alone, {error}')
            continue
        if answer:
            start, least, front, count = answer
            print(f'{path.name}: {count} files, {start:,} looks become {least:,} with {", ".join(front)} first')
            changed += 1
            if a.write:
                write(program, front)
    print(f'{changed} programs {"changed" if a.write else "would change"}')


if __name__ == '__main__':
    main()
