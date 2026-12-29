#!/usr/bin/env python3
"""The small game player (apps/player) with damaged states, ZIPs, settings and saves: what a session could not read is still on the card after it."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("player", {
    "states and ZIPs": (0, 250),
    "a session with damaged saves or a failing card": (1, 250),
    "settings": (2, 150),
})
