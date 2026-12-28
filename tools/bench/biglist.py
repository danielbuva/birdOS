#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The same long game list for every system: one free ROM under many made-up names.

    biglist.py ROM FOLDER [COUNT]

For timing how fast a system scrolls. Writes COUNT (default 300) copies of ROM into FOLDER, which
must not hold them yet. Use a ROM that may be copied.
"""
import itertools
import sys
from pathlib import Path

FIRST = ("Amber", "Blue", "Copper", "Dusty", "Early", "Fern", "Grey", "Hollow", "Ivory", "Jade",
         "Little", "Misty", "North", "Old", "Pale", "Quiet", "Red", "Silver", "Tall", "Wild")
SECOND = ("Acorn", "Brook", "Cliff", "Dune", "Ember", "Field", "Grove", "Harbor", "Isle", "Lantern",
          "Meadow", "Orchard", "Pebble", "Ridge", "Summit", "Thicket", "Valley", "Willow")


def names(count):
    made = sorted(f"{a} {b}" for a, b in itertools.product(FIRST, SECOND))
    if not 0 < count <= len(made):
        raise SystemExit(f"biglist: 1 to {len(made)} names")
    step = len(made) / count  # spread over the alphabet
    return [made[int(i * step)] for i in range(count)]


def main(argv):
    if len(argv) not in (2, 3):
        raise SystemExit(__doc__)
    rom, folder = Path(argv[0]), Path(argv[1])
    data = rom.read_bytes()
    folder.mkdir(parents=True, exist_ok=True)
    for name in names(int(argv[2]) if len(argv) > 2 else 300):
        with open(folder / (name + rom.suffix), "xb") as out:
            out.write(data)


if __name__ == "__main__":
    main(sys.argv[1:])
