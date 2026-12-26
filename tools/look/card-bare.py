#!/usr/bin/env python3
"""The made-up box art card of tools/bunting with the art taken away again, for
tools/look/home-covers.sh. usage: card-bare.py STORAGE."""
import pathlib
import shutil
import subprocess
import sys

subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[1] / "bunting/card.py", sys.argv[1]],
               check=True)
shutil.rmtree(pathlib.Path(sys.argv[1]) / "bird-data/Bird/app-files/scraper")
