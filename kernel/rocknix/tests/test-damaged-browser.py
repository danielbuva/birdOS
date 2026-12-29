#!/usr/bin/env python3
"""What the browser keeps (apps/browser/kept.h): bookmarks and settings, damaged or not readable."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("browser", {
    "bookmarks and settings": (0, 600),
})
