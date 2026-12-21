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
    "3a459d66758366d940496035c6a3393dceda2b65dc187b27989f6c03118b024a":
        "439b8c2fb32d9724b724cbbda947d7c1db0f22be9027e7a866cef0d50886203e",
    "10fe64aae4088b754e09cf6ef0c9b7006e171b20fa881b2a6ab28364b801dbb2":
        "6e6175c40ec33f314da96f67a100d54f538a100728c7bdf75991deae3844013a",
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
