#!/usr/bin/env python3
"""Original, bounded, ordinary multi-file save workload; no interruption tests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

SLOTS = 4
PARTS = 4
PART_BYTES = 1024
WIDTH, HEIGHT = 400, 60
FONT = json.loads(Path(__file__).with_name("font.json").read_text())


def file_bytes(slot, position):
    return bytes((31 * position + 17 * slot + 19 * i + 7 * (i // 256)) & 255
                 for i in range(PARTS * PART_BYTES))


def save(root, slot, position, delay):
    target = root / f"slot-{slot}.sav"
    temporary = root / f"slot-{slot}.next"
    expected = file_bytes(slot, position)
    with temporary.open("xb") as stream:
        for part in range(PARTS):
            chunk = expected[part * PART_BYTES:(part + 1) * PART_BYTES]
            if stream.write(chunk) != len(chunk):
                raise RuntimeError("ordinary write did not complete")
            if delay:
                time.sleep(delay)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, target)
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def draw(root, position, digest):
    # Original 5x7 bitmap font, doubled pixels; each row 33 cells.
    pixels = bytearray(WIDTH * HEIGHT)
    rows = (f"P {position:08X}", digest[:32].upper(), digest[32:].upper())
    for row, line in enumerate(rows):
        for col, glyph in enumerate(line):
            for v, mask in enumerate(FONT[glyph]):
                for u in range(5):
                    if mask & (16 >> u):
                        x, y = 4 + 12 * col + u * 2, 4 + 18 * row + v * 2
                        for offset in (0, 1):
                            base = (y + offset) * WIDTH + x
                            pixels[base:base + 2] = b"\xff\xff"
    # PGM has no dependency on a windowing or graphics implementation.
    temporary = root / "position.next"
    with temporary.open("xb") as stream:
        stream.write(f"P5\n{WIDTH} {HEIGHT}\n255\n".encode("ascii"))
        stream.write(pixels)
    os.replace(temporary, root / "position.pgm")


def publish(root, position, wait):
    # Digest the actual final bytes in a fixed, documented order.
    digest = hashlib.sha256()
    for slot in range(SLOTS):
        digest.update((root / f"slot-{slot}.sav").read_bytes())
    value = digest.hexdigest()
    draw(root, position, value)
    print(json.dumps({"position": position, "sha256": value}), flush=True)
    if wait and sys.stdin.readline() != "next\n":
        raise RuntimeError("expected ordinary step acknowledgement")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new disposable directory (must not exist)")
    parser.add_argument("--rounds", type=int, default=120)
    parser.add_argument("--part-delay-ms", type=int, default=25)
    parser.add_argument("--step", action="store_true", help="wait for 'next' after each completed frame")
    args = parser.parse_args()
    if not 1 <= args.rounds <= 10000 or not 0 <= args.part_delay_ms <= 250:
        parser.error("rounds must be 1..10000; delay must be 0..250 ms")
    if args.rounds * PARTS * args.part_delay_ms > 3_600_000:
        parser.error("requested delays exceed one hour")
    args.output.mkdir()  # Never use or overwrite an existing directory.
    delay = args.part_delay_ms / 1000
    for slot in range(SLOTS):
        save(args.output, slot, 0, 0)
    publish(args.output, 0, args.step)
    for position in range(1, args.rounds + 1):
        save(args.output, (position - 1) % SLOTS, position, delay)
        publish(args.output, position, args.step)


if __name__ == "__main__":
    main()
