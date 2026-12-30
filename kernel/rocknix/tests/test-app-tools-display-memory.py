#!/usr/bin/env python3
"""Q5: local tools render-only loops, no service or credential operations."""
from pathlib import Path
import subprocess
import sys
raise SystemExit(subprocess.run(
    [sys.executable, Path(__file__).with_name("test-app-render-memory.py"), "--tools-display"]
).returncode)
