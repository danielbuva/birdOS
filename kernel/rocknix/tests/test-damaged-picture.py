#!/usr/bin/env python3
"""Shape and frame of the picture (apps/picture): system.cfg and the list of looks, damaged or on a card that fails."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("picture", {
    "a choice is stored": (0, 600),
    "the screens under any buttons": (1, 110),
})
