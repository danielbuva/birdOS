#!/usr/bin/env python3
"""The tour's made-up card: Lorikeet's, with the scraper's box art and facts for
invented games, for both Shearwater and Albatross.
usage: card.py STORAGE  (run by tools/look/demo.py). Needs Pillow."""
import pathlib
import runpy
import sys

sys.argv = [sys.argv[0], sys.argv[1]]
runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "lorikeet/card.py"), run_name="__main__")
