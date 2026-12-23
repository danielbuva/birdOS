#!/usr/bin/env python3
"""Run the desktop migration engine's independently scoped host fixtures."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
raise SystemExit(subprocess.call([sys.executable, "-B", "-m", "unittest", "discover",
                                  "-s", str(ROOT / "tools/migration"), "-p", "test_*.py"]))
