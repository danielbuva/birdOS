#!/usr/bin/env python3
"""Ordinary EGL / GLES second-pass texture sampling check."""
import sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "conformance/graphics"))
from check import run
if __name__ == "__main__":
    raise SystemExit(run("gles-second-pass"))
