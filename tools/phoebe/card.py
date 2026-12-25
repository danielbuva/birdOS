#!/usr/bin/env python3
"""The paintings (make-art.py) and owlet's made-up box art on the tour's card.
usage: card.py STORAGE (tools/look/demo.py runs it). PHOEBE_ART names a folder
that keeps the downloads between films."""
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
card = pathlib.Path(sys.argv[1])
subprocess.run([sys.executable, "-B", HERE.parent / "owlet/card.py", card], check=True)
out = card / "bird-data/Bird/app-files/phoebe"
cache = os.environ.get("PHOEBE_ART", "/tmp/phoebe-art")
subprocess.run([sys.executable, "-B", HERE / "make-art.py", out, "--cache", cache], check=True)
