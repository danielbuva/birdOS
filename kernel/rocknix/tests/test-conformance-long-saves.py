#!/usr/bin/env python3
"""Exercise the independent normal multi-file save witness through its public output."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

SUPPORT = Path(__file__).resolve().parent / "conformance/long-saves"
sys.path.insert(0, str(SUPPORT))
from adapter import advance, observe, run

# Fixed authored font is data, not the implementation that paints it.
FONT = json.loads((SUPPORT / "font.json").read_text())
DECODE = {tuple(rows): letter for letter, rows in FONT.items()}
WIDTH, HEIGHT = 400, 60
HEADER = b"P5\n400 60\n255\n"


def expected_file(slot, generation):
    # Independently derive 16 groups of 256 bytes by modular recurrence.
    blocks = []
    base = (generation * 31 + slot * 17) % 256
    for _ in range(16):
        block = bytearray()
        value = base
        for _ in range(256):
            block.append(value)
            value = (value + 19) % 256
        blocks.append(bytes(block))
        base = (base + 7) % 256
    return b"".join(blocks)


def expected_state(position):
    chunks = []
    for slot in range(4):
        # Largest positive completed position for this slot, or zero.
        last = max(0, position - ((position - 1 - slot) % 4))
        chunks.append(expected_file(slot, last))
    return chunks


def read_frame(path):
    frame = path.read_bytes()
    assert frame.startswith(HEADER), "invalid original frame header"
    pixels = frame[len(HEADER):]
    assert len(pixels) == WIDTH * HEIGHT, "invalid frame size"
    used = set()
    lines = []
    for row in range(3):
        line = []
        for col in range(32):
            cell_rows = []
            for glyph_y in range(7):
                mask = 0
                for glyph_x in range(5):
                    # Read each 2x2 cell, verifying its complete coverage.
                    x = 4 + col * 12 + glyph_x * 2
                    y = 4 + row * 18 + glyph_y * 2
                    offsets = ((y + j) * WIDTH + x + i
                               for i in (0, 1) for j in (0, 1))
                    offsets = tuple(offsets)
                    values = {pixels[o] for o in offsets}
                    assert values in ({0}, {255}), "inconsistent drawn cell"
                    mask = mask * 2 + int(values == {255})
                    used.update(offsets)
                cell_rows.append(mask)
            letter = DECODE.get(tuple(cell_rows))
            assert letter is not None, "unrecognized drawn glyph"
            line.append(letter)
        lines.append("".join(line).rstrip())
    assert all(value == 0 for i, value in enumerate(pixels) if i not in used), "draw outside text cells"
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=64)
    parser.add_argument("--part-delay-ms", type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.rounds <= 10000 or not 0 <= args.part_delay_ms <= 250:
        parser.error("rounds must be 1..10000; delay must be 0..250 ms")
    if args.rounds * 4 * args.part_delay_ms > 3_600_000:
        parser.error("requested delays exceed one hour")
    rounds = args.rounds
    updates = 0
    with tempfile.TemporaryDirectory(prefix="bird-long-saves-") as temp:
        root = Path(temp) / "original-workload"
        with run(root, rounds, args.part_delay_ms) as process:
            for position in range(rounds + 1):
                observation = json.loads(observe(process))
                expected = expected_state(position)
                actual = [(root / f"slot-{slot}.sav").read_bytes() for slot in range(4)]
                assert actual == expected, f"ordinary completed slots differ at {position}"
                digest = hashlib.sha256(b"".join(expected)).hexdigest()
                assert observation == {"position": position, "sha256": digest}
                assert read_frame(root / "position.pgm") == [
                    f"P {position:08X}", digest[:32].upper(), digest[32:].upper()]
                assert set(p.name for p in root.iterdir()) == {
                    *(f"slot-{slot}.sav" for slot in range(4)), "position.pgm"}
                advance(process)
                updates += 1
            assert process.wait(timeout=15) == 0
            assert process.stdout.read() == "", "unexpected extra checkpoint"
    print(f"PASS {updates} completed checkpoints: four files, independent byte oracle, printed SHA256, exact drawn position + digest")


if __name__ == "__main__":
    main()
