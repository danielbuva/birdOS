#!/usr/bin/env python3
"""Made-up box art on the tour's card, the same as Halcyon's tour has, for the
Game Boy games only: the other games show what a list without pictures looks
like. usage: card.py STORAGE (tools/look/demo.py runs it)."""
import pathlib
import runpy

runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "halcyon/card.py"), run_name="__main__")
