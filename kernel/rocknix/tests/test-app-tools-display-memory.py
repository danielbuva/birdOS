#!/usr/bin/env python3
"""Q5: repeat actual local tools displays, never their services or data actions."""
from pathlib import Path
import subprocess
import sys

raise SystemExit(subprocess.run(
    [sys.executable, Path(__file__).with_name("test-app-render-memory.py"), "--tools-display"]
).returncode)
