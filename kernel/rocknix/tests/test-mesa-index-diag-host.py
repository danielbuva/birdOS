#!/usr/bin/env python3
"""Archive-free host check; the actual Mesa patch remains unselected."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[3]
subprocess.run([sys.executable, "-B", root / "tools/cloud/check-mesa-index-diag.py",
                "--host-only"], check=True)
