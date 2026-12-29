#!/usr/bin/env python3
"""Warbler Deck (apps/warbler-deck): what it keeps, damaged or on a card that fails, its skin, and what the player says of a damaged song."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("deck", {
    "what it keeps": (0, 700),
    "playing": (1, 200),
})
