#!/usr/bin/env python3
"""V3: initial file list with the same modification time on every host."""
import os
from pathlib import Path

from app_first_picture_budget import ROOT, check_first_picture

# The budget includes the 14:13 timestamp drawn in the footer. The same
# epoch in a different time zone paints other digits. POSIX UTC8 is UTC−8.
os.environ.update(TZ="UTC8", LC_ALL="C")
check_first_picture("files", [Path(__file__).with_name("files-redraw-work-host.c")],
                    extra=["-I", ROOT / "tools/phone"])
