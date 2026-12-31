#!/usr/bin/env python3
"""V3: isolated native Wi-Fi menu picture, fictional names and bars only."""
from pathlib import Path
import runpy
import sys
sys.argv.append("--wifi-page")
runpy.run_path(str(Path(__file__).with_name("test-launcher-first-picture-budgets.py")),run_name="__main__")
