#!/usr/bin/env python3
"""Battery history (apps/battery): damaged journals, and a journal that is trimmed on a card that fails."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("battery", {
    "its pages": (0, 450),
    "a long journal is trimmed": (1, 150),
})
