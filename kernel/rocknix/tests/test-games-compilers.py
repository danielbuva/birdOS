#!/usr/bin/env python3
"""Q10f: actual Free Games UI compile-only gate, no downloads or games."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
helper = runpy.run_path(str(HERE / "test-moonlight-compilers.py"))
with tempfile.TemporaryDirectory(prefix="bird-games-catalog-compile-") as tmp:
    at = Path(tmp)
    # Same metadata generator as the production build, no content is fetched.
    with (at / "games-catalog.h").open("w") as out:
        subprocess.run([sys.executable, "-B", ROOT / "apps/games/pack.py",
                        ROOT / "apps/games/catalog.tsv"], check=True, stdout=out)
    helper["compile_units"]([ROOT / "apps/games/games.c"], ["-I", at])
