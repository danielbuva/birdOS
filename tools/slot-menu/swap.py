#!/usr/bin/env python3
"""Put the shelf menu into a built early archive in place of today's menu, for a start from memory.

usage: swap.py bird-initramfs.cpio.gz MENU FIRST_DIR OUT.cpio.gz
MENU is slot-menu-early from build.sh, FIRST_DIR comes from split.py. Today's program and its
picture leave, so each archive carries only its own menu. Everything else stays byte for byte.
"""
import gzip
import sys
import zlib
from pathlib import Path


def members(data):
    """The gzip members of an archive, each with the padding after it."""
    at = 0
    while at < len(data):
        d = zlib.decompressobj(31)
        raw = d.decompress(data[at:]) + d.flush()
        end = len(data) - len(d.unused_data)
        while end < len(data) and data[end] == 0:
            end += 1
        yield data[at:end], raw
        at = end


def entries(raw):
    at = 0
    while raw[at:at + 6] == b"070701":
        f = [int(raw[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        name = raw[at + 110:at + 110 + f[11] - 1].decode()
        body = (at + 110 + f[11] + 3) & ~3
        yield name, f, raw[body:body + f[6]]
        if name == "TRAILER!!!":
            return
        at = (body + f[6] + 3) & ~3
    raise SystemExit("not a newc archive")


def entry(name, f, data):
    f = list(f)
    f[6], f[11] = len(data), len(name) + 1
    head = b"070701" + b"".join(b"%08X" % v for v in f) + name.encode() + b"\0"
    head += bytes(-len(head) % 4)
    return head + data + bytes(-len(data) % 4)


def main(source, menu, first, out):
    parts = list(members(Path(source).read_bytes()))
    kept, raw = parts[:-1], parts[-1][1]
    new, seen, inode = bytearray(), set(), 0
    for name, f, data in entries(raw):
        plain = name.removeprefix("./")
        inode = max(inode, f[0])
        if plain == "opt/bird/launcher-base.xrgb":
            seen.add(plain)
            continue
        if plain == "opt/bird/bird-launcher":
            seen.add(plain)
            data = Path(menu).read_bytes()
            new += entry(name, f, data)
            for extra in ("slot-first.pack", "slot-carts.pack"):
                inode += 1000
                g = [inode, 0o100644, *f[2:]]
                new += entry(name.replace("bird-launcher", extra), g, (Path(first) / extra).read_bytes())
            continue
        new += entry(name, f, data)
    if len(seen) != 2:
        raise SystemExit("this archive does not carry today's menu")
    new += bytes(-len(new) % 512)
    packed = gzip.compress(bytes(new), 9, mtime=0)
    Path(out).write_bytes(b"".join(p for p, _ in kept) + packed)
    print(f"menu part: {len(parts[-1][0])} -> {len(packed)} bytes packed, {len(raw)} -> {len(new)} unpacked")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
