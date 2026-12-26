#!/usr/bin/env python3
"""The tour's card: Lorikeet's box art and facts for some games, and a longer list
of games without art, to show the folded letters.
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import pathlib
import runpy
import sys

card = pathlib.Path(sys.argv[1])
names = ["30 Years of Nintendont", "Barbarian", "Demons of Asteborg", "Devwill Too MD", "FoxyLand", "Gluf",
         "Irena", "L'Abbaye des Morts", "Misplaced", "Papi Commando", "Rick Dangerous", "Sacred Line",
         "Uwol - Quest for Money", "Xeno Crisis"]
(card / "roms/MD").mkdir(parents=True, exist_ok=True)
for name in names:
    (card / "roms/MD" / f"{name}.md").write_bytes(b"\0" * 512)
sys.argv = [sys.argv[0], str(card)]
runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "lorikeet/card.py"), run_name="__main__")
