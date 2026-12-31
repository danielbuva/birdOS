#!/usr/bin/env python3
"""V2b: generated original catalog-backed presses at all three sizes."""
from pathlib import Path
import subprocess
import sys

sys.exit(subprocess.call([sys.executable, "-B",
                         Path(__file__).with_name("test-launcher-sized-page-budgets.py"),
                         "--library"]))
