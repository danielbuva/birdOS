#!/usr/bin/env python3
"""BF1: independent arithmetic and raster oracles for extended valid memory use."""
import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance/long-memory"))
from adapter import run  # noqa: E402

# This visible hex font is a fixture specification, not derived from the
# producer's bytes. Rows describe an independently typed 4 by 5 glyph.
HEX = dict(zip("0123456789abcdef", (
    (".##.", "#..#", "#..#", "#..#", ".##."),
    ("..#.", ".##.", "..#.", "..#.", ".###"),
    (".##.", "#..#", "..#.", ".#..", "####"),
    ("###.", "...#", ".##.", "...#", "###."),
    ("..#.", ".##.", "#.#.", "####", "..#."),
    ("####", "#...", "###.", "...#", "###."),
    (".##.", "#...", "###.", "#..#", ".##."),
    ("####", "...#", "..#.", ".#..", ".#.."),
    (".##.", "#..#", ".##.", "#..#", ".##."),
    (".##.", "#..#", ".###", "...#", ".##."),
    (".##.", "#..#", "####", "#..#", "#..#"),
    ("###.", "#..#", "###.", "#..#", "###."),
    (".###", "#...", "#...", "#...", ".###"),
    ("###.", "#..#", "#..#", "#..#", "###."),
    ("####", "#...", "###.", "#...", "####"),
    ("####", "#...", "###.", "#...", "#..."),
)))


def expected_checksum(n, step):
    # Sum of an arithmetic series of n uint32 words; modular reduction
    # distributes over addition. No memory-copy implementation involved.
    first = 0x31415926 + step * 0x85EBCA77
    return (n * first + 0x9E3779B1 * n * (n - 1) // 2) & 0xffffffff


def expected_image(step, checksum):
    rows = []
    for number, ink in ((step, 220), (checksum, 170)):
        rows.append(bytes([16]) * 42)
        digits = f"{number:08x}"
        for y in range(5):
            row = "." + ".".join(HEX[c][y] for c in digits) + ".."
            assert len(row) == 42
            rows.append(bytes(ink if dot == "#" else 16 for dot in row))
        rows.append(bytes([16]) * 42)
        if ink == 220:
            rows.append(bytes([16]) * 42)
    # 8 top rows plus seven bottom rows.
    assert len(rows) == 15
    return b"P5\n42 15\n255\n" + b"".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, default=16,
                        choices=range(1, 33), help="MiB per buffer, two buffers")
    parser.add_argument("--steps", type=int, default=32, choices=range(1, 513))
    parser.add_argument("--delay-ms", type=int, default=15, choices=range(201))
    args = parser.parse_args()
    n = args.mib * 1024 * 1024 // 4
    with tempfile.TemporaryDirectory(prefix="bird-long-memory-") as tmp:
        try:
            lines, frames = run(Path(tmp), args.mib, args.steps, args.delay_ms)
        except FileNotFoundError as exc:
            print(f"SKIP: configured compiler or runner unavailable: {exc}")
            return 77
        if len(lines) != args.steps:
            raise AssertionError("position count differs")
        expected_names = {f"progress-{i:04d}.pgm" for i in range(1, args.steps + 1)}
        if {p.name for p in frames.iterdir()} != expected_names:
            raise AssertionError("frame inventory differs")
        for step, line in enumerate(lines, 1):
            checksum = expected_checksum(n, step)
            expected_line = f"step={step} words={n} checksum={checksum:08x}"
            if line != expected_line:
                raise AssertionError(f"step {step}: position or checksum differs")
            if (frames / f"progress-{step:04d}.pgm").read_bytes() != expected_image(step, checksum):
                raise AssertionError(f"step {step}: exact progress pixels differ")
        print(lines[-1])
        print(f"PASS {args.steps} ordered checksum/picture checkpoints, "
              f"{2 * args.mib} MiB allocated, {args.mib * args.steps} MiB copied; "
              f"{2 * n * args.steps} ordinary word observations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
