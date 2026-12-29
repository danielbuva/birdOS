#!/usr/bin/env python3
"""Naming a collection (launcher/bird-collection-screen.h): a damaged list, and a card that fails or loses its power."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("naming", {
    "a collection is renamed or gets a game": (0, 400),
})
