#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Make the loader that shows whether the boot ROM's time follows the first stage's length.

    rom-length.py LOADER LENGTH OUTPUT

LOADER is a loader.bin with a 40,960-byte first stage. In OUTPUT the ROM reads
LENGTH bytes instead: zeros are added after the first stage or taken from its
padding, and the package behind it moves along, because the first stage looks for
it at the end of the length in its own header. Two header words change, length and
checksum. No instruction and no image does. U-Boot behind bird-boot stays at
its fixed sector. LENGTH "used" is the first stage's own, in whole sectors. Nothing is written to a card.
"""
from pathlib import Path
import runpy
import struct
import sys

HERE = Path(__file__).resolve().parent
FEL = runpy.run_path(str(HERE / "fel-image.py"))
SIZE, LIMIT = 40960, 49152      # LIMIT: U-Boot's own for this chip (SPL_MAX_SIZE and the header)
SMALLEST = 32768                # below it U-Boot looks at a fixed sector


def package_end(fit):
    nodes, ext = FEL["fdt_nodes"](fit)
    ends = [ext + struct.unpack(">I", p["data-offset"])[0] + struct.unpack(">I", p["data-size"])[0]
            for p in nodes.values() if "data-offset" in p]
    return -(-max(ends, default=ext) // 512) * 512


def used(loader):
    # fixed-places takes the length from the header alone.
    return max(0 if b"BPLC" in loader[:SIZE] else SMALLEST + 512, -(-len(loader[:SIZE].rstrip(b"\0")) // 512) * 512)


def resize(loader, length):
    now, _ = FEL["spl_header"](loader)
    if now != SIZE:
        raise ValueError(f"expected a {SIZE}-byte first stage, not {now}")
    smallest = 0 if b"BPLC" in loader[:SIZE] else SMALLEST
    if length % 512 or not smallest < length <= LIMIT:
        raise ValueError(f"the length must be whole sectors, above {smallest} and up to {LIMIT}")
    spl, rest = bytearray(loader[:SIZE]), loader[SIZE:]
    if any(spl[length:]):
        raise ValueError(f"the first stage itself is longer than {length} bytes")
    spl = spl[:length].ljust(length, b"\0")
    total, = struct.unpack_from("<I", spl, 12)
    struct.pack_into("<I", spl, 12, (total + length - SIZE) & 0xffffffff)
    struct.pack_into("<I", spl, 16, length)
    end = package_end(rest)
    package, behind = rest[:end], rest[end:]
    # sunxi-fel looks for the package at 32 KB or behind it, so there it stays. fixed-places counts from the length.
    start = max(length, SMALLEST)
    if start > length:
        at = spl.index(b"BPLC")
        for field in (at + 8, at + 20):
            sector, = struct.unpack_from("<I", spl, field)
            struct.pack_into("<I", spl, field, sector + (start - length) // 512)
        total += 2 * ((start - length) // 512)
        struct.pack_into("<I", spl, 12, (total + length - SIZE) & 0xffffffff)
    if behind.strip(b"\0"):     # U-Boot at bird-boot's fixed sector
        gap = len(behind) - len(behind.lstrip(b"\0"))
        if gap < start - SIZE:
            raise ValueError("the package would run into U-Boot")
        behind = behind[start - SIZE:] if start > SIZE else bytes(SIZE - start) + behind
    out = bytes(spl).ljust(start, b"\0") + package + behind
    if FEL["spl_header"](out)[0] != length or out[start:start + end] != package:
        raise ValueError("the new file does not read back")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    loader = Path(sys.argv[1]).read_bytes()
    made = resize(loader, used(loader) if sys.argv[2] == "used" else int(sys.argv[2], 0))
    with open(sys.argv[3], "xb") as f:
        f.write(made)
