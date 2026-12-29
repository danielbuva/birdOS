#!/usr/bin/env python3
"""Notes of a game (apps/notes): a damaged file, and a card that fails while notes are added or come from a phone."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("notes", {
    "notes added": (0, 500),
    "the screens under any buttons": (1, 150),
})
