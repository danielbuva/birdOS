#!/usr/bin/env python3
"""Build a host-only SD protocol candidate for the RG34XX-SP boot slot.

Only these two exact release trees are supported. Leave card detect, power,
speed negotiation, the other slot and the Wi-Fi SDIO controller untouched.
"""
import argparse
import hashlib
from pathlib import Path
import struct

# Checked against dtc: only no-sdio and no-mmc appear in /soc/mmc@4020000.
PAIRS = {
    "cd9d26485537db23cc2404ad6ba29caf02b4c1c9874f88f3ea6efdd81cff9d26":
        "f40916a49607ade9e53e35a93667813a54a83452a33f462e57babb4a7dc3353b",
    "b75d0b5f058262b8b57e6419911581962db1837997cafa38fe8f9a69e7c2585d":
        "bb02e5924c67b6a84e9d58bbfaed5fc88dd053143b7f8d54fe3aace9dd04b17b",
}
SLOT = struct.pack(">I", 1) + b"mmc@4020000\0"  # aligned FDT_BEGIN_NODE


def transform(blob: bytes) -> bytes:
    expected = PAIRS.get(hashlib.sha256(blob).hexdigest())
    if not expected:
        raise SystemExit("unknown boot-slot DTB input")
    # Both pinned FDTs are packed, with the strings block last. Append the
    # names so every existing property keeps its original string offset.
    header = list(struct.unpack_from(">10I", blob))
    strings = header[8]
    pos = blob.index(SLOT, header[2], header[3]) + len(SLOT)
    names = b"no-sdio\0no-mmc\0"
    props = struct.pack(">6I", 3, 0, strings + len(b"no-sdio\0"), 3, 0, strings)
    header[1] += len(props) + len(names)  # totalsize
    header[3] += len(props)               # off_dt_strings
    header[8] += len(names)               # size_dt_strings
    header[9] += len(props)               # size_dt_struct
    result = struct.pack(">10I", *header) + blob[40:pos] + props + blob[pos:] + names
    if hashlib.sha256(result).hexdigest() != expected:
        raise SystemExit("unexpected SD-only DTB output")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.source.is_symlink() or not args.source.is_file():
        parser.error("expected a regular DTB input")
    data = transform(args.source.read_bytes())
    with args.output.open("xb") as out:
        out.write(data)
    print(hashlib.sha256(data).hexdigest(), args.output)
