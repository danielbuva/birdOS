#!/usr/bin/env python3
"""Playtime counts every whole line of a damaged journal or damaged totals, once (docs/PLAYTIME.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("playtime", {
    "damaged journal": (0, 80),
    "damaged totals": (1, 60),
    "damaged totals, already counted": (2, 60),
    "the card fails or the power goes": (3, 100),
    "a folder in its place": (4, 8),
    "a clock that was ahead": (5, 2),
})
