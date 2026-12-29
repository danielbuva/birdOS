#!/usr/bin/env python3
"""Damaged translations and hacks (apps/patches): the queue, the lists and the games that are looked at, and the tracks of a packed disc."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("patches", {
    "queue of games to make": (0, 150),
    "screens under any buttons": (1, 400),
    "tracks of a packed disc": (2, 100),
})
