#!/usr/bin/env python3
import pathlib
import subprocess
import sys

subprocess.run([sys.executable, "-B", pathlib.Path(__file__).resolve().parents[1] / "flock/card.py", sys.argv[1]],
               check=True)
# Pictures of the games in play too: Rook lays one behind a game.
(pathlib.Path(sys.argv[1]) / "bird-data/Bird/want-snaps").write_bytes(b"")
