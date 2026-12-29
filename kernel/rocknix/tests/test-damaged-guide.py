#!/usr/bin/env python3
"""Places in the guides, damaged or on a card that fails, and damaged guides (apps/guide/README.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("guide", {
    "the places": (0, 200),
    "a guide under any buttons": (1, 150),
})
