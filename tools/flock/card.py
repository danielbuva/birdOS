#!/usr/bin/env python3
"""Made-up box art and facts on the tour's card: Lorikeet's, so that a place for
a game's details shows in the film. usage: card.py STORAGE."""
import pathlib
import subprocess
import sys

subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[1] / "lorikeet/card.py", sys.argv[1]],
               check=True)
