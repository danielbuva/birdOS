#!/usr/bin/env python3
"""Add to each path of a list the blocks that a start needs, for bird-ready unpack.

start-blocks.py ROOT <first-game.txt. Only a program laid out by start-order.awk has a
section .start; there the other code, the constants that wait (.later) and the exception
tables stay on the card: "/usr/bin/retroarch 0-14 48-56 65". A name may stand before the path,
"PSP /usr/bin/ppsspp". Every other line stays as it is.

"PSP /usr/lib/libavcodec.so.60 linked" is a library that a program's start only links: the blocks
with its lists of names, its data and the functions that run when it is loaded, not its other code.

A font is mapped, and a start draws few letters of it: its tables and the block in which its letters
begin, where Latin ones lie. The menu's font is 2.2 MB, and 13 of its 17 blocks are letters of Asia.
"""
import pathlib
import struct
import sys

BLOCK = 128 << 10       # SYSTEM's block size (docs/SD_CARD.md)
WAIT = {".text", ".later", ".eh_frame", "glyf"}
WAIT_LINKED = WAIT | {".rodata", ".eh_frame_hdr", ".gcc_except_table"}
# A list holds names, so a new version of a program slowly leaves it behind. Below this many
# bytes in .start, record the list again (docs/SD_CARD.md) and set the number anew.
LEAST = {"/usr/lib/dri/sun4i-drm_dri.so": 1_700_000}


def sections(data):
    """{name: (its first byte, its end)} of a 64-bit program, or of a TrueType font."""
    if data[:4] == b"\0\1\0\0":
        tables = [struct.unpack_from(">4s3I", data, 12 + 16*k) for k in range(struct.unpack_from(">H", data, 4)[0])]
        return {name.decode("latin-1"): (at, at + size) for name, _, at, size in tables}
    if data[:6] != b"\x7fELF\x02\x01":
        return {}
    table, = struct.unpack_from("<Q", data, 40)
    size, count, names = struct.unpack_from("<3H", data, 58)
    found = [struct.unpack_from("<2I4Q", data, table + k*size) for k in range(count)]
    start = found[names][4]
    return {data[start + s[0]:data.index(b"\0", start + s[0])].decode(): (s[4], s[4] + s[5]) for s in found if s[1] != 8}


def loaded(data, found):
    """Where in the file the functions lie that run when a library is loaded."""
    offset, kind = struct.unpack_from("<Q", data, 32)[0], struct.unpack_from("<2H", data, 54)
    parts = [struct.unpack_from("<2I4Q", data, offset + k*kind[0]) for k in range(kind[1])]
    parts = [(at, start, start + size) for what, _, at, start, _, size in parts if what == 1]
    first, end = found.get(".init_array", (0, 0))
    calls = {at: struct.unpack_from("<Q", data, at)[0] for at in range(first, end, 8)}

    def place(address):
        return next((at + address - start for at, start, stop in parts if start <= address < stop), 0)

    for at in range(*found.get(".rela.dyn", (0, 0)), 24):
        where, _, name, addend = struct.unpack_from("<Q2IQ", data, at)
        if place(where) in calls:    # name 0 is none, with the address 0
            calls[place(where)] = addend + struct.unpack_from("<Q", data, found[".dynsym"][0] + 24*name + 8)[0]
    # The compiler's own begin the code.
    return [found[".text"][0], *(place(x) for x in calls.values())]


def blocks(data, linked=False):
    """The first and last block of each stretch that a start needs, or nothing to say."""
    found = sections(data)
    if not {".start", "glyf"} & found.keys() and not (linked and ".text" in found):
        return []
    need = [True] * -(-len(data)//BLOCK)
    for name in (WAIT_LINKED if linked else WAIT) & found.keys():
        first, end = found[name]
        for block in range(-(-first//BLOCK), end//BLOCK):
            need[block] = False
    for at in loaded(data, found) if linked else ():
        need[at//BLOCK] = True
    edges = [k for k in range(len(need) + 1) if (k and need[k - 1]) != (k < len(need) and need[k])]
    return [(a, b - 1) for a, b in zip(edges[::2], edges[1::2])]


if __name__ == "__main__":
    root = pathlib.Path(sys.argv[1]).resolve()
    for line in sys.stdin.read().splitlines():
        linked = line.endswith(" linked") and line[0] != "#"
        line = line.removesuffix(" linked") if linked else line
        path = line.rpartition(" ")[2]
        if path.startswith("/") and line[0] != "#":
            file = pathlib.Path(str(root) + path)
            if file.is_file():
                first, end = sections(file.read_bytes()).get(".start", (0, 0))
                if end - first < LEAST.get(path, 0):
                    sys.exit(f"start-blocks: only {end - first} bytes of {path} are laid out for a start. Its list is out of date")
                line += "".join(f" {a}-{b}" if b > a else f" {a}" for a, b in blocks(file.read_bytes(), linked))
        print(line)
