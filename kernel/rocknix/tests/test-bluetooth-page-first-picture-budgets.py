#!/usr/bin/env python3
"""V3: isolated native Bluetooth menu page full paint, no service or bus."""
from pathlib import Path
import runpy
import sys
sys.argv.append("--served-page")
runpy.run_path(str(Path(__file__).with_name("test-launcher-first-picture-budgets.py")),run_name="__main__")
