#!/usr/bin/env python3
"""Read-only classification of the two original fictional save generations."""
import argparse
import hashlib
import json
from pathlib import Path


def expected(start):
    row = bytearray()
    value = start
    for _ in range(256):
        row.append(value)
        value = (value + 17) & 255
    return bytes(row) * 64


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_file", type=Path)
    path = parser.parse_args().synthetic_file
    with path.open("rb") as stream:
        observed = stream.read(16385)
    generation = next((i for i, start in enumerate((11, 84))
                       if observed == expected(start)), None)
    print(json.dumps({"generation": generation, "length_matches": len(observed) == 16384,
                      "sha256": hashlib.sha256(observed).hexdigest()
                      if len(observed) == 16384 else None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
