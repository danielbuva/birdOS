#!/usr/bin/env python3
"""AA2: compare native app recipes for equivalent facts, specialized SP, and geometry controls."""
from pathlib import Path
import subprocess
import sys

raise SystemExit(subprocess.run([sys.executable, "-B",
    Path(__file__).with_name("test-default-device-builds.py"), "--cross-device"]).returncode)
