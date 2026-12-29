#!/usr/bin/env python3
"""The first menu of a start (launcher/bird-launcher.c), which gets a damaged card while it is open."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("menu-early", {
    "any files damaged, under any buttons": (0, 60),
    "a damaged list of games, also one that comes while the menu is open": (1, 40),
    "a card that fails": (4, 60),
})
