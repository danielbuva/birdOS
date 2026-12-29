#!/usr/bin/env python3
"""The scraper's tables, sign-ins, catalog and pictures, damaged (docs/SCRAPER.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("scraper", {
    "tables and pictures": (0, 150),
    "one system's table that is a folder": (4, 1),
    "sign-ins and settings": (1, 250),
    "a picture to make smaller": (2, 60),
    "the catalog and what lies beside the games": (3, 60),
})
