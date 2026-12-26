#!/usr/bin/env python3
"""The tour's card as a grown-up would leave it for a small child: a few
favorites, the menu locked in Kids, and made-up box art for one game.
usage: card.py STORAGE (tools/look/demo.py runs it)."""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
FAVORITES = ["/storage/roms/GBA/Metroid Fusion.gba", "/storage/roms/SNES/Chrono Trigger.sfc",
             "/storage/roms/GB/Pokemon Red Version.gb", "system:GAME BOY ADVANCE", "/storage/roms/MD/Gunstar Heroes.md",
             "listen:EVENING TAPES", "read:FIELD GUIDES", "watch:HOME FILMS"]


def main():
    card = pathlib.Path(sys.argv[1])
    subprocess.run([sys.executable, "-B", HERE.parent / "halcyon/card.py", card], check=True)
    state = card / "bird-data/Bird/state"
    (state / "favorites.txt").write_text("".join(line + "\n" for line in FAVORITES))
    if not (card / "no-lock").exists():
        (state / "lock").write_text("kids\n")


if __name__ == "__main__":
    main()
