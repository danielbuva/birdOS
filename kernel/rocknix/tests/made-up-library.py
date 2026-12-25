#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Writes a catalogue header of made-up games and media for host tests.

The committed launcher/catalog.generated.h is empty. Tests that need a full
library compile the menu with -DBIRD_CATALOG_HEADER naming this output.
Nothing here may come from a real card.
usage: made-up-library.py OUTPUT.h [OUTPUT.catalog]
"""
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
FIRST = ("Amber", "Brass", "Cedar", "Dusty", "Ember", "Flint", "Gilded", "Hollow", "Ivory", "Jade",
         "Kettle", "Lunar", "Marble", "Mossy", "Nimble", "Ochre", "Paper", "Quiet", "Rusty", "Silver", "Tidal",
         "Umber", "Velvet", "Wicker", "Yonder", "Zephyr")
SECOND = ("Anchor", "Beacon", "Comet", "Drum", "Engine", "Falcon", "Garden", "Harbor", "Island", "Jetty",
          "Kite", "Lantern", "Meadow", "Needle", "Orchard", "Pebble", "Quarry", "River", "Saddle", "Tunnel",
          "Umbrella", "Valley", "Window", "Yarn", "Ziggurat")
# (system, ROM folder, extension, games)
SYSTEMS = (("ATARI 2600", "A2600", "a26", 100), ("GAME BOY", "GB", "gb", 400),
           ("GAME BOY ADVANCE", "GBA", "gba", 250), ("GAME BOY COLOR", "GBC", "gbc", 350),
           ("GAME GEAR", "GG", "gg", 300), ("MEGA DRIVE", "MD", "md", 500),
           ("MSX", "MSX", "rom", 300), ("NES FAMICOM", "FC", "nes", 400),
           ("PC ENGINE", "PCE", "pce", 300), ("SNES", "SNES", "sfc", 2000),
           ("FINALBURN NEO", "FBNEO", "zip", 400), ("MAME", "MAME", "zip", 400),
           ("PSP", "PSP", "iso", 60), ("NINTENDO DS", "NDS", "nds", 20))
# Names a few tests look up by path. They sort first, in this order.
FIXED = {"ATARI 2600": ("2005 Made Up Multicart (Test) (Unl)",
                        "3-D Made Up Game")}


def names(count):
    pairs = [f"{first} {second}" for second in SECOND for first in FIRST]
    for number in range(count):
        round_, pair = divmod(number, len(pairs))
        yield f"{pairs[pair]} {round_ + 1}" if round_ else pairs[pair]


def rows():
    yield "section\tcategory\tdisplay_name\trelative_path\tlauncher\tcore"
    for system, folder, extension, count in SYSTEMS:
        fixed = FIXED.get(system, ())
        for name in sorted([*fixed, *names(count - len(fixed))], key=str.casefold):
            yield f"PLAY\t{system}\t{name.upper()}\tROMS/{folder}/{name}.{extension}\t-\t-"
    media = (("LISTEN", "TALKS", "LISTEN/talks", "mp3", 3), ("LISTEN", "MUSIC", "LISTEN/music", "opus", 40),
             ("READ", "ALL", "READ", "epub", 5), ("WATCH", "MOVIES", "WATCH/movies", "mkv", 8))
    for section, category, folder, extension, count in media:
        titles = [f"talk {number}" for number in range(1, count + 1)] if category == "TALKS" else names(count)
        for name in sorted(titles, key=str.casefold):
            yield f"{section}\t{category}\t{name.upper()}\tMEDIA/{folder}/{name}.{extension}\t-\t-"


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: made-up-library.py OUTPUT.h [OUTPUT.catalog]")
    with tempfile.TemporaryDirectory() as tmp:
        inventory = pathlib.Path(tmp) / "inventory.tsv"
        inventory.write_text("\n".join(rows()) + "\n", encoding="utf-8")
        subprocess.run([sys.executable, str(ROOT / "generate-launcher-catalog.py"), "--from-inventory",
                        str(inventory), "--output", sys.argv[1],
                        *(["--binary-output", sys.argv[2]] if len(sys.argv) == 3 else [])], check=True, stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
