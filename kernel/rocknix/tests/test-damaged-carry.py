#!/usr/bin/env python3
"""A game changes its emulator (tools/system/bird-carry.c) with damaged saves, on a card that fails or is full, and with power cuts: every save that was there is still in its folder."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("carry", {
    "a save goes to another emulator": (0, 350),
    "the list of copied positions": (1, 400),
})
