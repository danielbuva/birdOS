#!/usr/bin/env python3
"""Run the 32-bit diagnostic; independently check every text record and pixel."""
import argparse
import hashlib
from pathlib import Path
import platform
import sys
import tempfile

FAMILY = Path(__file__).resolve().parent / "conformance" / "long-32bit"
sys.path.insert(0, str(FAMILY))
from adapter import build_and_run

A, C, SEED, M = 1664525, 1013904223, 0x12345678, 2**32
W, H = 32, 14
HEADER = b"P5\n32 14\n255\n"
# The independently authored visual oracle: literal glyph pictures, not
# the program's bit-packed renderer or its arithmetic prediction.
GLYPHS = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": (".#.", "##.", ".#.", ".#.", "###"),
    "2": ("###", "..#", "###", "#..", "###"),
    "3": ("###", "..#", "###", "..#", "###"),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "###", "..#", "###"),
    "6": ("###", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", ".#.", ".#.", ".#."),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "###"),
    "a": (".#.", "#.#", "###", "#.#", "#.#"),
    "b": ("##.", "#.#", "##.", "#.#", "##."),
    "c": ("###", "#..", "#..", "#..", "###"),
    "d": ("##.", "#.#", "#.#", "#.#", "##."),
    "e": ("###", "#..", "##.", "#..", "###"),
    "f": ("###", "#..", "##.", "#..", "#.."),
}


def value_after(n):
    # Exact geometric sum mod 2^32. Retain enough precision modulo
    # (A-1)*M before dividing by A-1. This is not the C jump algorithm.
    quotient = (pow(A, n, (A - 1) * M) - 1) // (A - 1)
    return (pow(A, n, M) * SEED + C * quotient) % M


def expected_frame(step, checksum):
    def rows(hexword):
        return ["".join(GLYPHS[d][y] + "." for d in hexword)
                for y in range(5)]

    blank = "." * W
    marker = "." * (step % W) + "#" + "." * (W - 1 - step % W)
    picture = (rows(f"{step:08x}") + [blank, blank]
               + rows(f"{checksum:08x}") + [blank, marker])
    assert len(picture) == H and all(len(row) == W for row in picture)
    return HEADER + bytes(255 if pixel == "#" else 0
                          for row in picture for pixel in row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target", choices=("auto", "arm32", "i386"), default="auto")
    p.add_argument("--steps", type=int, default=32)
    p.add_argument("--updates", type=int, default=65536,
                   help="ordinary arithmetic actions between checkpoints")
    p.add_argument("--timeout", type=int, default=120)
    args = p.parse_args()
    if not (1 <= args.steps <= 4096 and 1 <= args.updates <= 1048576
            and args.steps * args.updates <= 536870912
            and 1 <= args.timeout <= 600):
        p.error("choose 1..4096 steps, 1..1048576 updates, at most 536870912 "
                "total updates and timeout 1..600 seconds")
    if platform.system() != "Linux":
        print("SKIP: Linux 32-bit execution facilities are required")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-long32-") as name:
        try:
            target, pictures, report = build_and_run(
                FAMILY / "test.c", Path(name), args.target,
                args.steps, args.updates, args.timeout)
        except FileNotFoundError as exc:
            print(f"SKIP: {exc}")
            return 77
    lines = report.decode("ascii").splitlines()
    if len(lines) != args.steps:
        raise AssertionError(f"expected {args.steps} records, got {len(lines)}")
    size = len(HEADER) + W * H
    if len(pictures) != size * args.steps:
        raise AssertionError("missing or extra image bytes")
    for i, line in enumerate(lines, 1):
        checksum = value_after(i * args.updates)
        wanted = f"position={i:08x} checksum={checksum:08x}"
        if line != wanted:
            raise AssertionError(f"step {i}: record {line!r}, expected {wanted}")
        image = pictures[(i - 1) * size:i * size]
        if image != expected_frame(i, checksum):
            raise AssertionError(f"step {i}: independently calculated raster differs")
    print(f"PASS {target}: {args.steps} independently checked checkpoints, "
          f"{args.steps * args.updates} arithmetic updates, "
          f"{args.steps * W * H} exact pixels")
    print(f"final {lines[-1]} image-stream SHA256={hashlib.sha256(pictures).hexdigest()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
