#!/usr/bin/env python3
"""Files that tools/system only reads, damaged: a game that comes in while it starts (bird-arrive.h), the film of the last session (bird-recap.h) and the packages of the apps with their list (bird-store.h)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("readers", {
    "a game comes in": (0, 200),
    "a film of the last session": (1, 200),
    "the packages of the apps": (2, 600),
    "an unreadable package after an update": (3, 1),
})
