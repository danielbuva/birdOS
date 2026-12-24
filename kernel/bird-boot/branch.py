#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Write an arm64 Image's calls and page addresses the way branch.h explains, for a smaller zstd file.

    branch.py IMAGE OUTPUT      OUTPUT is what zstd gets
    branch.py --undo IN OUTPUT  the Image again

MARK goes in front of the zstd frame. It is a frame of its own, which zstd's
tools skip and older loaders refuse.
"""
from array import array
from pathlib import Path
import struct
import sys

MARK = struct.pack("<2I8s", 0x184d2a5b, 8, b"arm64-1\0")


def change(data, sign):
    words = array("I", data[:len(data) & ~3])
    if sys.byteorder == "big":
        words.byteswap()
    for i, word in enumerate(words):
        if word >> 26 == 0x25:
            words[i] = word & 0xfc000000 | word + sign * i & 0x3ffffff
        elif word & 0x9f000000 == 0x90000000:
            page = word >> 29 & 3 | word >> 3 & 0x1ffffc
            if not page + 0x20000 & 0x1c0000:
                page = (page + sign * (i >> 10) + 0x20000 & 0x3ffff) - 0x20000
                words[i] = word & 0x9f00001f | (page & 3) << 29 | (page & 0x1ffffc) << 3
    if sys.byteorder == "big":
        words.byteswap()
    return words.tobytes() + data[len(data) & ~3:]


if __name__ == "__main__":
    undo = sys.argv[1:2] == ["--undo"]
    if len(sys.argv) != 3 + undo:
        sys.exit(__doc__)
    source, target = map(Path, sys.argv[1 + undo:])
    data = source.read_bytes()
    result = change(data, -1 if undo else 1)
    assert change(result, 1 if undo else -1) == data
    target.write_bytes(result)
