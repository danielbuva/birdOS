#!/usr/bin/env python3
"""What Pipit's tour wants on its made-up card: the looks' usual card, and box
art with facts for some of its games, drawn by Lorikeet's (free and homebrew
games, covers made here). usage: card.py STORAGE (run by tools/look/demo.py)."""
import pathlib
import subprocess
import sys

tools = pathlib.Path(__file__).resolve().parents[1]
for name in ("flock", "lorikeet"):
    subprocess.run([sys.executable, "-B", tools / name / "card.py", sys.argv[1]], check=True)
