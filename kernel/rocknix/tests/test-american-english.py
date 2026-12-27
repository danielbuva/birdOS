#!/usr/bin/env python3
"""Text people read is in American English (docs/WORDING.md)."""
import pathlib
import subprocess
import sys

root = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "tools"))
import american

assert american.american("Colour, FAVOURITES and a grey centred licence") == "Color, FAVORITES and a gray centered license"
assert american.american("An optimist cancels a programmed analysis") == "An optimist cancels a programmed analysis"
assert american.rewritten("a.md", "A colour in `colour.h`, [colour](colour.md)") == "A color in `colour.h`, [color](colour.md)"
assert american.rewritten("apps/a/a.c", '/* colour */ f("colour", "THE COLOUR");') == '/* colour */ f("colour", "THE COLOR");'
assert american.rewritten("apps/a/a.py", 'A = "MUOS/info/catalogue", "The catalogue / list"') == 'A = "MUOS/info/catalogue", "The catalog / list"'
assert american.rewritten("site/a.json", '{"licence": "A licence"}') == '{"licence": "A license"}'

run = subprocess.run([sys.executable, "-B", root / "tools/american.py"], capture_output=True, text=True)
assert run.returncode == 0, "British spelling (python3 -B tools/american.py --fix):\n" + run.stdout + run.stderr
print("ok: text people read is in American English")
