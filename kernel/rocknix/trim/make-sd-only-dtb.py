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
    "31359745a489512fa44e5fb2b56f3bcc48053af731eeb299d1e4ef4721cc23e4":
        "5847c3e1ffabbc13546b8e6f2ed8c62fa96e9918fe417173efe832c47eab3b27",
    "19b4392fdbce15593df232a2ea6b7978402ab81466d00dcb14f2883a2fbc15b5":
        "4b58a8c21648cafdca177028434bfa2f13a474238b62b07d81c2718c6c5e3d66",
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
