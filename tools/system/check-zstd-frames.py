#!/usr/bin/env python3
"""check-zstd-frames.py OUT: 1,500 frames of many sizes, levels and shapes for check-zstd.c.

The same frames every time. The shapes aim at what a decoder treats apart: short and
repeated offsets, long literals and matches, streams that end soon, more than one block."""
import random
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

rng = random.Random(5)
COUNT = 1500


def short_offsets(n):
    out = bytearray(rng.randbytes(40))
    while len(out) < n:
        back = rng.randrange(1, 40)
        for _ in range(rng.randrange(3, 90)):
            out.append(out[-back])
        out += rng.randbytes(rng.randrange(4))
    return out


def long_runs(n):
    out = bytearray(rng.randbytes(300))
    while len(out) < n:
        out += rng.randbytes(rng.choice((0, 1, 15, 16, 17, 31, 33, 200, 3000)))
        tail = bytes(out[-rng.randrange(1, len(out)):])
        length = rng.choice((3, 4, 15, 16, 17, 32, 33, 64, 500, 70000))
        out += (tail * (length // len(tail) + 1))[:length]
    return out


def repeated_offsets(n):
    words = [rng.randbytes(rng.randrange(4, 20)) for _ in range(6)]
    out = bytearray()
    while len(out) < n:
        out += rng.choice(words)
        if rng.random() < .4:
            out.append(rng.randrange(3))
    return out


def letters(n):
    return bytes(rng.choices(b"aabbbbcde \n", k=n))


def code(n):
    """Like machine code: four-byte words from a small, skewed set with changing fields."""
    words = [rng.randrange(1 << 32) for _ in range(300)]
    out = bytearray()
    while len(out) < n:
        word = words[min(int(rng.expovariate(.02)), 299)]
        out += struct.pack("<I", word ^ (rng.randrange(32) << rng.choice((0, 5, 10)) if rng.random() < .5 else 0))
    return out


def main():
    zstd = shutil.which("zstd") or sys.exit("check-zstd-frames: no zstd")
    rows = []
    for _ in range(COUNT):
        size = int(2 ** rng.uniform(4, 17)) if rng.random() < .93 else rng.randrange(1 << 17, 1 << 20)
        data = bytes(rng.choice((code, code, short_offsets, long_runs, repeated_offsets, letters))(size)[:size])
        rows.append((data, rng.choice(("--fast=5", "-1", "-2", "-3", "-5", "-7", "-9", "-12", "-16", "-19", "-19", "-19"))))

    def pack(row):
        data, level = row
        return subprocess.run([zstd, "-q", "--no-check", f"--stream-size={len(data)}", level, "-c"], input=data, stdout=subprocess.PIPE, check=True).stdout

    with ThreadPoolExecutor(4) as pool:
        frames = list(pool.map(pack, rows))
    offset, head = 4 + 12 * COUNT, struct.pack("<I", COUNT)
    for frame, (data, _) in zip(frames, rows):
        assert len(frame) <= 1 << 20
        head += struct.pack("<III", offset, len(frame), len(data))
        offset += len(frame)
    Path(sys.argv[1]).write_bytes(head + b"".join(frames))


main()
