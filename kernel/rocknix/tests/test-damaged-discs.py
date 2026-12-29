#!/usr/bin/env python3
"""Damaged games as the achievements app looks at them (docs/ACHIEVEMENTS.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("discs", {
    "ZIP": (0, 120),
    "ZIP that the card can't read to the end": (1, 60),
    "CSO": (2, 100),
    "the tracks of a CHD": (3, 250),
})
