#!/usr/bin/env python3
"""V4: full ARM64 guest memory of the isolated Bluetooth menu picture."""
from pathlib import Path
import runpy
import sys
sys.argv.append("--served-page")
runpy.run_path(str(Path(__file__).with_name("test-first-picture-guest-memory.py")),run_name="__main__")
