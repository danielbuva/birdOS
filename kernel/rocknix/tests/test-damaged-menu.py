#!/usr/bin/env python3
"""The menu (launcher/bird-launcher.c): any of the files it reads damaged, and a card that fails under it."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("menu", {
    "any files damaged, under any buttons": (0, 50),
    "a damaged list of games, also one that comes while the menu is open": (1, 50),
    "a damaged language, also with texts too long": (2, 60),
    "damaged pictures": (3, 30),
    "a card that fails": (4, 50),
    "Home's tiles are changed: damaged, or on a card that fails": (6, 70),
    "a favorite is added and one taken off, the same way": (5, 50),
    "a collection is changed, the same way": (7, 50),
    "a game gets another power mode, the same way": (8, 50),
    "the log of what was played is made shorter, the same way": (9, 50),
})
