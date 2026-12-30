#!/usr/bin/env python3
"""Q4: repeat actual local display routes, not media playback or networking."""
from pathlib import Path
import subprocess
import sys

raise SystemExit(subprocess.run(
    [sys.executable, Path(__file__).with_name("test-app-render-memory.py"), "--media-display"]
).returncode)
