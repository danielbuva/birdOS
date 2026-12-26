#!/usr/bin/env python3
"""firmware/bird-uboot-check.py: a small loader file of each kind is whole, and any damage in what counts is found."""
from pathlib import Path
import random
import runpy
import struct
import zlib

REPO = Path(__file__).resolve().parents[3]
TOOL = runpy.run_path(str(REPO / "firmware/bird-uboot-check.py"))
check, Broken, COPY, BEHIND = (TOOL[name] for name in ("check", "Broken", "COPY", "BEHIND"))
rng = random.Random(7)


def stage(length, places=b""):
    data = bytearray(b"\x16\0\0\xeaeGON.BT0" + struct.pack("<2I", 0x5f0a6c39, length) + rng.randbytes(length - 20))
    data[4096:4096 + len(places)] = places
    struct.pack_into("<I", data, 12, sum(struct.unpack(f"<{length // 4}I", data)) & 0xffffffff)
    return bytes(data)


def tree(nodes):
    """nodes: (depth, name, {property: value})"""
    names, body, depth = b"", b"", 0
    for level, name, keys in nodes:
        body += struct.pack(">I", 2) * (depth - level + 1) if depth >= level else b""
        body += struct.pack(">I", 1) + (name.encode() + b"\0").ljust(len(name) + 4 & ~3, b"\0")
        depth = level
        for key, value in keys.items():
            body += struct.pack(">3I", 3, len(value), len(names)) + value.ljust(-(-len(value) // 4) * 4, b"\0")
            names += key.encode() + b"\0"
    body += struct.pack(">I", 2) * depth + struct.pack(">I", 9)
    size = 40 + 16 + len(body) + len(names)
    return struct.pack(">10I", 0xd00dfeed, size, 56, 56 + len(body), 40, 17, 16, 0, len(names), len(body)) + bytes(16) + body + names


def package(images):
    offset, nodes, body = 0, [(1, "", {}), (2, "images", {})], b""
    for name, data in images.items():
        nodes.append((3, name, {"data-offset": struct.pack(">I", len(body)), "data-size": struct.pack(">I", len(data))}))
        body += data.ljust(-(-len(data) // 512) * 512, b"\0")
    size = len(tree(nodes))
    nodes[0] = (1, "", {"fill": bytes(-(size + 17) % 512 // 4 * 4)})    # the images begin at a sector
    head = tree(nodes)
    return head.ljust(-(-len(head) // 512) * 512, b"\0"), body


def loader(places, words):
    """bird-boot with U-Boot behind it: with checksums in the first stage and a second copy, or without."""
    proper = rng.randbytes(20000) + tree([(1, "", {"model": b"a tree\0"})])
    total = zlib.crc32(proper) ^ (0xffffffff if words else 0)
    number = struct.pack("<I", total) if not words else struct.pack("<2I", 0x52800003 | (total & 0xffff) << 5, 0x72a00003 | (total >> 16) << 5)
    program = rng.randbytes(4000) + number + (b"bird.start=1" if places else b"bird-boot 1\0") + rng.randbytes(100)
    small, bl31 = tree([(1, "", {"model": b"small\0"})]), rng.randbytes(9001)
    if places:
        head, body = package({"uboot": program + small, "atf": bl31, "fdt-1": small})
        size = TOOL["images"](head + body)[0]["uboot"][0]
        base = (32768 + size - 28672) // 512
        assert (32768 + size) % 512 == 0
        two = program + small
        list_ = b"BPLC" + struct.pack("<7I", len(program), base + -(-len(two) // 512), len(bl31), zlib.crc32(bl31), base, len(two), zlib.crc32(two))
        front = stage(28672, list_).ljust(32768, b"\0") + head + body
        return front, front.ljust(COPY, b"\0") + front.ljust(BEHIND - COPY, b"\0") + proper, proper
    head, body = package({"uboot": program, "atf": bl31, "fdt-1": small})
    front = stage(40960) + head + body
    return front, front.ljust(200 * 512, b"\0") + proper, proper


def broken(data):
    try:
        check(data)
    except Broken as why:
        return str(why)
    return ""


for places, words in ((True, True), (True, False), (False, True)):
    front, file, proper = loader(places, words)
    assert broken(file) == "", broken(file)
    assert ("no checksum" in check(file)) is not places
    full = file.ljust(1 << 20, b"\xa5")
    assert broken(full) == "", "a backup is longer than its loader"
    must = [(0, 28672 if places else 40960), (len(file) - len(proper), len(file))]
    if places:      # everything the first stage loads, and all of the copy
        must += [(TOOL["images"](front[32768:])[0]["uboot"][0] + 32768, 32768 + TOOL["images"](front[32768:])[0]["uboot"][0] + 4000), (COPY, COPY + len(front) - 512)]
    for first, end in must:
        for at in [first + 4, end - 1, *(rng.randrange(first, end) for _ in range(40))]:
            bad = bytearray(full)
            bad[at] ^= 1 << rng.randrange(8)
            assert broken(bytes(bad)), (places, at)
    for size in [0, 11, 512, 28672, 40960, len(front) - 600, len(front), len(file) - 1, len(file) - 512, *(rng.randrange(len(file)) for _ in range(60))]:
        assert broken(file[:size]), (places, size)
# From before bird-boot: said to be partly checked. One of ours is known, and nothing else may begin like it.
head, body = package({"uboot": rng.randbytes(3000), "atf": rng.randbytes(2000), "fdt-1": tree([(1, "", {})])})
file = stage(40960) + head + body
assert "not a file known here" in check(file)
total, = struct.unpack_from("<I", file, 12)
check.__globals__["KNOWN"][total] = len(file), __import__("hashlib").sha256(file).hexdigest()
assert check(file.ljust(1 << 20, b"\0")) == ""
assert "is not that file" in broken(file[:-9] + b"?" + file[-8:])
print("ok - a loader file that is damaged or cut short is told from a whole one")
