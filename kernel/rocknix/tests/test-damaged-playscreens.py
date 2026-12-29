#!/usr/bin/env python3
"""The playtime pages (apps/playtime): damaged totals, pictures, names and limits under any buttons."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("playscreens", {
    "the pages": (0, 200),
    "the limits": (1, 250),
    "a code nobody can enter": (2, 30),
})
