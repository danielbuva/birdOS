#!/usr/bin/env python3
"""The functions in some blocks of a program, as lines for start-order.awk.

block-names.py SYMBOLS INSTALLED "23-26 29" [LIST]: SYMBOLS is the program or library with its
symbols, INSTALLED the stripped file a handheld read, the numbers the 128 KiB blocks that a
start on it still took from the card (tools/bench/page-replay.c), and LIST a list whose names
are left out. The two files must hold the same code. Block numbers fit one build only, names
last: the linker moves them into .start, where start-blocks.py finds them (docs/SD_CARD.md).
"""
import pathlib
import re
import struct
import sys

BLOCK = 128 << 10


def table(data):
    """The section headers of a 64-bit program, and {name: header}."""
    if data[:6] != b"\x7fELF\x02\x01":
        sys.exit("block-names: not a 64-bit program")
    at, = struct.unpack_from("<Q", data, 40)
    size, count, names = struct.unpack_from("<3H", data, 58)
    found = [struct.unpack_from("<2I4Q2I2Q", data, at + k*size) for k in range(count)]
    return found, {text(data, found[names][4] + s[0]): s for s in found}


def text(data, at):
    return data[at:data.index(b"\0", at)].decode()


def names(symbols, installed, blocks):
    found, ours = table(symbols)
    _, theirs = table(installed)
    code, other = ours[".text"], theirs.get(".text")
    if not other or (code[3], code[5]) != (other[3], other[5]) or \
            symbols[code[4]:code[4] + code[5]] != installed[other[4]:other[4] + other[5]]:
        sys.exit("block-names: the two files do not hold the same code")
    wanted = set()
    for part in blocks.split():
        first, _, last = part.partition("-")
        wanted.update(range(int(first), int(last or first) + 1))
    if ".symtab" not in ours:
        sys.exit("block-names: no symbols")
    symtab = ours[".symtab"]
    strings = found[symtab[6]][4]
    out = {}
    for at in range(symtab[4], symtab[4] + symtab[5], 24):
        name, info, _, _, value, size = struct.unpack_from("<IBBHQQ", symbols, at)
        if info & 15 != 2 or not size or not code[3] <= value < code[3] + code[5]:
            continue
        first = other[4] + value - code[3]    # where the installed file holds it
        if wanted & set(range(first // BLOCK, (first + size - 1) // BLOCK + 1)):
            # Without what the compiler adds to a copy of a function that it changed.
            out[re.sub(r"\.(isra|part|constprop|cold)\b.*", "", text(symbols, strings + name))] = value
    return sorted(out, key=out.get)


if __name__ == "__main__":
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    listed = set()
    if len(sys.argv) == 5:
        listed = {line.split()[0] for line in open(sys.argv[4]) if line.strip() and line[0] != "#"}
    for name in names(pathlib.Path(sys.argv[1]).read_bytes(), pathlib.Path(sys.argv[2]).read_bytes(), sys.argv[3]):
        if name not in listed:
            print(name)
