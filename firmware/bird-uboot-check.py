#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Is a loader file, or a backup of the card's loader area, whole?

    bird-uboot-check.py FILE

Exit 0: nothing is wrong with it. 1: it is broken, with the reason. bird-uboot-flash.sh asks before it writes a file.
What is compared: the first stage's checksum, the package's length, its checksums where the first stage holds them, the
second copy, and U-Boot against the checksum that bird-boot was built with. A loader from before bird-boot has no
checksum of its images. The two on our cards are known by their digest, any other is said to be only partly checked.
"""
import hashlib
from pathlib import Path
import struct
import sys
import zlib

SPL_LIMIT, PACKAGE = 49152, 32768   # the first stage's longest, and where a package begins at the earliest
COPY, BEHIND = 496 * 512, 1008 * 512    # sectors 512 and 1024 of the card
# The loaders on our cards that lack checksums, by their first stage's.
KNOWN = {0xcdab9f80: (474169, "fe50103b9e5451875f488a170a6508d8683b6801301a00d545133c8c8c7ebafe"),
         0x6449b5cf: (579072, "1c9d2aa601d868af8b53c67a88ac4a32206d88e1608071bdb2739e9d75f40761")}
TREE = b"\xd0\r\xfe\xed"


class Broken(Exception):
    pass


def need(true, why):
    if not true:
        raise Broken(why)


def first_stage(data, at, name):
    need(len(data) >= at + 32 and data[at + 4:at + 12] == b"eGON.BT0", f"{name} has no header")
    total, length = struct.unpack_from("<2I", data, at + 12)
    need(0 < length <= SPL_LIMIT and length % 512 == 0, f"{name} has a wrong length")
    need(at + length <= len(data), f"{name} is cut short")
    words = struct.unpack_from(f"<{length // 4}I", data, at)
    need((sum(words) - total + 0x5f0a6c39) & 0xffffffff == total, f"{name} has a wrong checksum")
    return length


def images(fit):
    """Name, start and length of each image in the package, and where the package ends."""
    need(fit[:4] == TREE and len(fit) >= 40, "there is no package behind the first stage")
    size, struct_at, strings_at = struct.unpack_from(">3I", fit, 4)
    need(size <= len(fit), "the package is cut short")
    at, path, found = struct_at, [], {}
    try:
        while True:
            tag, = struct.unpack_from(">I", fit, at)
            at += 4
            if tag == 1:
                end = fit.index(b"\0", at)
                path.append(fit[at:end])
                at = end + 4 & ~3
            elif tag == 2:
                path.pop()
            elif tag == 3:
                length, name = struct.unpack_from(">2I", fit, at)
                name = fit[strings_at + name:fit.index(b"\0", strings_at + name)]
                if len(path) == 3 and path[1] == b"images":
                    found.setdefault(path[2].decode(), {})[name] = at + 8, length
                at += 8 + length + 3 & ~3
            elif tag == 9:
                break
            elif tag != 4:
                raise ValueError
    except (struct.error, ValueError, IndexError):
        raise Broken("the package can't be read") from None
    places = {}
    for name, keys in found.items():
        if b"data" in keys:
            places[name] = keys[b"data"]
        elif b"data-offset" in keys and b"data-size" in keys:
            offset, length = (struct.unpack_from(">I", fit, keys[key][0])[0] for key in (b"data-offset", b"data-size"))
            places[name] = (size + 3 & ~3) + offset, length
    need({"uboot", "atf", "fdt-1"} <= places.keys(), "the package lacks an image")
    end = max(size, *(at + length for at, length in places.values()))
    need(end <= len(fit), "the package is cut short")
    return places, end


def holds(program, number):
    """Whether the program has the number: as a word, or as the two halves of a load."""
    if len(program) >= 4 and struct.pack("<I", number) in program:
        return True
    words = struct.unpack(f"<{len(program) // 4}I", program[:len(program) & ~3])
    low, high = 0x52800000 | (number & 0xffff) << 5, 0x72a00000 | (number >> 16) << 5
    for at, word in enumerate(words):
        if word & ~31 == low and high | word & 31 in words[at + 1:at + 16]:
            return True
    return False


def uboot_behind(data, start, program):
    """U-Boot ends with its tree. bird-boot has the checksum of both."""
    at = data.find(TREE, start)
    while at >= 0:
        end = at + struct.unpack_from(">I", data.ljust(at + 8, b"\0"), at + 4)[0]
        total = zlib.crc32(data[start:end])
        # The compiler keeps the one or the other.
        if end <= len(data) and (holds(program, total) or holds(program, total ^ 0xffffffff)):
            return
        at = data.find(TREE, at + 1)
    raise Broken("U-Boot behind bird-boot is damaged or cut short")


def check(data):
    """What could not be checked, or "". Raises Broken."""
    length = first_stage(data, 0, "the first stage")
    stage, = struct.unpack_from("<I", data, 12)
    if stage in KNOWN:
        size, digest = KNOWN[stage]
        need(hashlib.sha256(data[:size]).hexdigest() == digest, f"it begins like {digest[:8]} and is not that file")
        return ""
    base = max(length, PACKAGE)
    places, end = images(data[base:])
    end += base
    program = data[base + places["uboot"][0]:][:places["uboot"][1]]
    at = data.find(b"BPLC", 0, length)
    if at >= 0:
        need(at + 32 <= length, "the first stage has no list of its images")
        for sector, size, total in struct.iter_unpack("<3I", data[at + 8:at + 32]):
            place = length + sector * 512    # counted from its own end
            need(size and place + size <= len(data) and zlib.crc32(data[place:place + size]) == total,
                 "BL31 or bird-boot has a wrong checksum")
    if data[COPY + 4:COPY + 12] == b"eGON.BT0" and end <= COPY:
        first_stage(data, COPY, "the second copy's first stage")
        need(data[COPY:COPY + end] == data[:end], "the second copy differs from the first")
        start = BEHIND
    else:
        rest = data[-(-end // 512) * 512:]
        start = len(data) - len(rest.lstrip(b"\0")) & ~511
    if b"bird-boot 1" in program or b"bird.start=1" in program:
        need(start < len(data), "U-Boot behind bird-boot is missing")
        uboot_behind(data, start, program)
        return "" if at >= 0 else "BL31 and bird-boot have no checksum in this file"
    return "its images have no checksum, and it is not a file known here"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        note = check(Path(sys.argv[1]).read_bytes())
    except Broken as why:
        print(f"broken: {why}")
        sys.exit(1)
    print(f"only partly checked: {note}" if note else "whole")
