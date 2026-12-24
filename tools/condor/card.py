#!/usr/bin/env python3
"""What the tour of Condor wants on its made-up card besides: names that break
huge text, and a list of hundreds. Every title is invented."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FIRST = ["AMBER", "BRIGHT", "COPPER", "DISTANT", "EMBER", "FALLOW", "GOLDEN", "HOLLOW", "IVORY", "JADE",
         "KINDLED", "LONE", "MARBLE", "NORTHERN", "OPAL", "PALE", "QUIET", "RUSTED", "SILVER", "TIDAL",
         "UMBER", "VELVET", "WILD", "YONDER", "ZINC"]
LAST = ["ANCHOR", "BASTION", "CARAVAN", "DYNASTY", "EXPEDITION", "FRONTIER", "GARDEN", "HARBOUR",
        "ISLANDS", "JOURNEY", "KEEP", "LABYRINTH"]
LONG = ["SUPERCALIFRAGILISTIC ADVENTURES", "XYLOPHONE CHRONICLES II - THE RETURN OF THE CLOCKMAKER'S "
        "APPRENTICE TO THE DROWNED CITY (USA, EUROPE) (REV 2) (DISC 2)", "OX"]


def main():
    card = pathlib.Path(sys.argv[1])
    folder = card / "roms/FC"
    folder.mkdir(parents=True)
    for name in [f"{a} {b}" for a in FIRST for b in LAST] + LONG:
        (folder / f"{name}.nes").write_bytes(b"\0" * 512)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
