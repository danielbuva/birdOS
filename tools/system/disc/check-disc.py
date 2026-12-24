#!/usr/bin/env python3
"""check-disc.py PROGRAM... : read a made-up disc image through an emulator's libchdr.

PROGRAM is check-disc.c linked with the emulator's objects, with a loader in front if it
needs one. The image has sectors packed as chdman packs them (LZMA and deflate), so the
error correction bytes are missing from the file and come from the reader. Here they are
worked out the slow way. Some blocks are damaged and have to be refused.
"""
import lzma
import random
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

SYNC = b"\0" + b"\xff" * 10 + b"\0"
FRAMES = 8


def crc16(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = (crc << 1 ^ (0x1021 if crc & 0x8000 else 0)) & 0xFFFF
    return crc


def twice(value):
    return value << 1 & 0xFF ^ (0x1D if value & 0x80 else 0)


THIRD = {twice(value) ^ value: value for value in range(256)}


def code(data):
    """The two bytes that make a column of sector bytes a code word."""
    a = b = 0
    for byte in data:
        a = twice(a ^ byte)
        b ^= byte
    a = THIRD[twice(a) ^ b]
    return a, a ^ b


def ecc(sector):
    """ECMA-130, annex A: P goes down 86 columns, Q down 52 diagonals."""
    sector = bytearray(sector)
    data = sector[12:]
    if sector[15] == 2:
        data[:4] = bytes(4)
    for at in range(86):
        data[2064 + at], data[2150 + at] = code(data[at + 86 * row] for row in range(24))
    for at in range(52):
        data[2236 + at], data[2288 + at] = code(
            data[(at // 2 * 86 + 88 * step) % 2236 + at % 2] for step in range(43))
    sector[0x81C:] = data[2064:]
    return bytes(sector)


def hunk(rng, number, kind):
    """What the disc has, what chdman leaves for the packer, and which sectors to mend."""
    whole, bare, mend = b"", b"", 0
    for frame in range(FRAMES):
        if kind == "random":
            body = rng.randbytes(2048)
        elif kind == "zero":
            body = bytes(2048)
        else:
            words = [rng.randbytes(rng.randrange(1, 40)) for _ in range(12)]
            body = b"".join(rng.choice(words) for _ in range(2048))[:2048]
        mode = rng.choice((1, 1, 2))
        head = SYNC + struct.pack(">I", (number * FRAMES + frame) << 8 | mode)
        sector = head + body + rng.randbytes(12)
        if rng.randrange(6):
            sector = ecc(sector + bytes(276))
            left = bytes(12) + sector[12:0x81C] + bytes(276)
            mend |= 1 << frame
        else:           # sound, or a sector with an error of its own
            left = sector = sector + rng.randbytes(276)
        whole += sector + bytes(96)
        bare += left
    return whole, bare, mend


def pack(bare, mend, how):
    if how:
        packer = zlib.compressobj(9, zlib.DEFLATED, -15)
        base = packer.compress(bare) + packer.flush()
    else:
        base = lzma.compress(bare, lzma.FORMAT_RAW, filters=[
            {"id": lzma.FILTER_LZMA1, "dict_size": 1 << 15, "lc": 3, "lp": 0, "pb": 2}])
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    return bytes([mend]) + struct.pack(">H", len(base)) + base + packer.compress(bytes(96 * FRAMES)) + packer.flush()


def image(path, seed, count):
    rng = random.Random(seed)
    body, bits, rows, want = b"", "", b"", []
    start = 124
    # The types' code: 1 bit each for "LZMA" and "deflate", none for the other 14.
    for value, width in ((1, 4), (1, 4), (1, 4), (1, 4), (1, 4), (0, 4), (11, 4)):
        bits += f"{value:0{width}b}"
    types = [rng.randrange(2) for _ in range(count)]
    bits += "".join(str(how) for how in types)
    for number, how in enumerate(types):
        whole, bare, mend = hunk(rng, number, rng.choice(("words", "words", "random", "zero")))
        data = pack(bare, mend, how)
        crc = crc16(whole)
        rows += struct.pack(">I", how << 24 | len(data)) + (start + len(body)).to_bytes(6, "big") + struct.pack(">H", crc)
        bits += f"{len(data):020b}{crc:016b}"
        damaged = number % 5 == 4
        if damaged:
            data = bytearray(data)
            data[rng.randrange(3 + len(data) // 8, len(data) * 3 // 4)] ^= 1 << rng.randrange(8)
        body += data
        want.append("refused" if damaged else f"{zlib.crc32(whole):08x}")
    packed = int(bits.ljust((len(bits) + 7) // 8 * 8, "0"), 2).to_bytes((len(bits) + 7) // 8, "big")
    size = FRAMES * 2448
    # The last 64 bytes are only there because a map may not end with the file.
    path.write_bytes(
        b"MComprHD" + struct.pack(">II4s4sIIQQQII", 124, 5, b"cdlz", b"cdzl", 0, 0,
                                   size * count, start + len(body), 0, size, 2448) + b"\1" * 40 + bytes(20)
        + body + struct.pack(">I", len(packed)) + start.to_bytes(6, "big") + struct.pack(">HBBBB", crc16(rows), 20, 0, 0, 0)
        + packed + bytes(64))
    return want


def main():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "disc.chd"
        for seed in range(3):
            want = image(path, seed, 60)
            got = subprocess.run([*sys.argv[1:], path], stdout=subprocess.PIPE, text=True, check=True).stdout.split()
            if got != want:
                raise SystemExit("check-disc: " + "; ".join(
                    f"block {n}: {b}, not {a}" for n, (a, b) in enumerate(zip(want, got)) if a != b)
                    + f" ({len(got)} of {len(want)} blocks)")
    print("check-disc: 180 blocks read as they should, 36 of them damaged and refused")


if __name__ == "__main__":
    main()
