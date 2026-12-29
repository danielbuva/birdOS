#!/usr/bin/env python3
"""TV with damaged lists, links and guides (apps/tv/README.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("tv", {
    "damaged lists and guides": (0, 150),
    "a link removed": (1, 300),
    "the screens": (2, 100),
})
