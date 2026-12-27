#!/usr/bin/env python3
"""Do the pieces that bird-tables asks for (early-tables.c) hold every folder and inode list a start reads?

    check-start-lists.py SYSTEM

SYSTEM is a SquashFS file with zstd. It is only read. A piece that is left out costs a start one wait for the card
and nothing else, so this says what is missing and ends with 1. Needs the zstd program."""
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# What /init, the hand-over and PID 1 look at until applications are ready, beside what early-warm.c names.
PATHS = ("flash", "storage", "dev", "proc", "sys", "run", "etc/passwd", "etc/group", "usr/bin/busybox", "usr/bin/seatd",
         "usr/lib/kernel-overlays/base/lib/firmware", "var/lib/systemd")


def asked(inodes, names, last, used):
    """As run() in early-tables.c."""
    size = {k: int(v) * 1024 for k, v in re.findall(r"#define (FIRST|BEFORE|BEHIND|LAST) \((\d+) \* 1024ull\)", (HERE / "early-tables.c").read_text())}
    start, end = max(names - size["BEFORE"], inodes), min(names + size["BEHIND"], last)
    return [(start, end), (inodes, inodes + size["FIRST"]), (max(last - size["LAST"], end), used)]


def paths():
    text = (HERE / "early-warm.c").read_text()
    lists = "".join(re.search(rf"\b{name}\[\] = \{{(.*?)\}};", text, re.S)[1] for name in ("looked_at_system", "read_system", "line", "shell"))
    return [*PATHS, *re.findall(r'"([^"]+)"', lists)]


class Table:
    """Blocks of up to 8 KB, each packed by itself. A place is (block as an offset in the table, byte in the unpacked block)."""

    def __init__(self, data, at):
        self.at, self.blocks, packed, p = at, [], [], 0
        while p < len(data):
            head, = struct.unpack_from("<H", data, p)
            body = data[p + 2:p + 2 + (head & 0x7FFF)]
            self.blocks.append([p, p + 2 + len(body), None if not head & 0x8000 else body])
            packed += [body] if not head & 0x8000 else []
            p += 2 + len(body)
        text = subprocess.run(["zstd", "-dcq"], input=b"".join(packed), stdout=subprocess.PIPE, check=True).stdout
        self.text, self.starts = b"", {}
        for i, block in enumerate(self.blocks):
            if block[2] is None:
                # All but a table's last block hold 8 KB.
                block[2], text = text[:8192], text[8192:]
            self.starts[block[0]] = len(self.text)
            self.text += block[2]

    def place(self, block, byte):
        return self.starts[block] + byte

    def pieces(self, start, end):
        """Where in the file the blocks lie that hold these bytes of the table."""
        found, at = [], 0
        for a, b, body in self.blocks:
            if at < end and at + len(body) > start:
                found.append((self.at + a, self.at + b))
            at += len(body)
        return found


def main(path):
    data = Path(path).read_bytes()
    head = struct.unpack_from("<5I6H8Q", data)
    root, used, inodes, names, last = head[11], head[12], *head[15:18]
    if head[0] != 0x73717368 or head[5] != 6:
        sys.exit("not a SquashFS with zstd")
    # The fragments' own list lies between the names and their index.
    ends = min([last, *struct.unpack_from("<Q", data, last)]) if head[4] else last
    nodes, folders = Table(data[inodes:names], inodes), Table(data[names:ends], names)
    needed = {}

    def folder(block, byte):
        at = nodes.place(block, byte)
        kind, = struct.unpack_from("<H", nodes.text, at)
        if kind not in (1, 8):
            return None
        if kind == 1:
            start, _, size, off, _ = struct.unpack_from("<IIHHI", nodes.text, at + 16)
        else:
            _, size, start, _, _, off, _ = struct.unpack_from("<4I2HI", nodes.text, at + 16)
        return folders.place(start, off), size - 3

    def look(path):
        here, at = "", (root >> 16, root & 0xFFFF)
        for part in ["", *path.split("/")]:
            if part:
                inside = folder(*at)
                begin, size = inside if inside else (0, 0)
                q, found = begin, None
                while q < begin + size and not found:
                    count, block, _ = struct.unpack_from("<3I", folders.text, q)
                    group, q = q, q + 12
                    for _ in range(count + 1):
                        byte, _, _, length = struct.unpack_from("<HhHH", folders.text, q)
                        name = folders.text[q + 8:q + 9 + length].decode(errors="replace")
                        q += 9 + length
                        if name == part:
                            found = block, byte
                            break
                if not found:
                    return
                # A long folder has an index, and Linux begins at the block that holds the name.
                for piece in folders.pieces(group if size > 8192 else begin, q):
                    needed.setdefault(piece, f"{part} in /{here}")
                at, here = found, f"{here}/{part}".strip("/")
            start = nodes.place(*at)
            for piece in nodes.pieces(start, start + 16):
                needed.setdefault(piece, f"/{here}")

    for path in paths():
        look(path)
    ranges = asked(inodes, names, last, used)
    # Linux reads whole pages.
    holds = lambda a, b: any(x & -4096 <= a and b <= -(-y & -4096) for x, y in ranges)
    missing = [(piece, why) for piece, why in sorted(needed.items()) if not holds(*piece)]
    print(f"a start reads {len(needed)} pieces of SYSTEM's lists, {sum(b - a for a, b in needed) >> 10} KB of {(used - inodes) >> 10}. "
          f"Asked for ahead: {sum(b - a for a, b in ranges) >> 10} KB, which hold {len(needed) - len(missing)} of them.")
    print(f"from {(min(a for a, _ in needed if a > inodes + 4096) - names) / 1024:+.0f} KB on, seen from where the names begin")
    for (a, b), why in missing:
        print(f"  left out: {(a - names) / 1024:+.1f} to {(b - names) / 1024:+.1f} KB, {why}")
    return bool(missing)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
