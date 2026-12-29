#!/usr/bin/env python3
"""Unlocks that wait, those of each game and the list of games, damaged (docs/ACHIEVEMENTS.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("achievements", {
    "the queue damaged": (0, 100),
    "a game's unlocks damaged": (1, 100),
    "the list of games damaged": (2, 60),
    "the card fails or the power goes": (3, 200),
    "a file with half a million lines": (4, 1),
})
