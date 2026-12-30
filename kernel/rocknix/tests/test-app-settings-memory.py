#!/usr/bin/env python3
"""Q3: run the shared ordinary resource loop for the settings-app group."""
from pathlib import Path
import subprocess
import sys

raise SystemExit(subprocess.run(
    [sys.executable, Path(__file__).with_name("test-app-render-memory.py"), "--settings"]
).returncode)
