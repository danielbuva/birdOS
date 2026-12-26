#!/usr/bin/env python3
"""What the tour of Condor wants on its made-up card besides: names that break
huge text, and a list of two pages."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
NAMES = ["Super Mario Bros. 3", "Battle Kid", "Blade Buster", "D-Pad Hero", "Driar", "Jim Power", "Lan Master", "Mega Man 2",
         "Metroid", "Mystic Origins", "Castlevania", "Owlia", "Sir Ababol", "Spacegulls", "Streemerz",
         "Super Painter", "The Mad Wizard", "The Legend of Zelda", "Twin Dragons"]
LONG = ["SYDNEY HUNTER AND THE SACRED TRIBE", "DON'T CALL ME MAMA BUT YES I AM YOUR MAMA", "2048"]


def main():
    card = pathlib.Path(sys.argv[1])
    folder = card / "roms/FC"
    folder.mkdir(parents=True, exist_ok=True)
    for name in NAMES + LONG:
        (folder / f"{name}.nes").write_bytes(b"\0" * 512)
    subprocess.run([sys.executable, "-B", ROOT / "bird-library-index.py", "--no-normalize", card / "bird-data"],
                   check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
