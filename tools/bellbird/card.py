#!/usr/bin/env python3
"""The tour's made-up card: box art for some invented games and none for the
others, so that both are filmed. The pictures are Lorikeet's tour's.
usage: card.py STORAGE  (run by tools/look/demo.py)"""
import pathlib
import runpy
import subprocess
import sys

runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "lorikeet/card.py"))
# And names that test the letters: a very long one, and one with accents.
card = pathlib.Path(sys.argv[1])
for name in ("The Very Long Voyage of the Paper Lighthouse and Its Keeper (Disc 1).chd",
             "Cañón de Señales.chd"):
    (card / "roms/PS" / name).write_bytes(b"\0" * 512)
subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[2] / "bird-library-index.py",
                "--no-normalize", card / "bird-data"], check=True, stdout=subprocess.DEVNULL)
