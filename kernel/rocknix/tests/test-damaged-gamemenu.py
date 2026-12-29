#!/usr/bin/env python3
"""The menu inside a game (apps/game-menu): cards with damaged pictures of the scraper, answers of a menu that mean nothing, and a damaged list of choices."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("gamemenu", {
    "cards of earlier games": (0, 400),
    "answers": (1, 150),
    "a game's power mode is kept": (2, 400),
})
