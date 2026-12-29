#!/usr/bin/env python3
"""Settings > Profiles (tools/system/bird-players.c) with a damaged list of players and a failing card: nobody's line is lost, and a new player never gets a folder that somebody has."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("people", {
    "someone is added to a damaged list": (0, 600),
    "the number of a new player": (1, 400),
    "the screen and the start": (2, 40),
})
