#!/usr/bin/env python3
"""Alarms in a damaged file still ring, and stay when something is changed (apps/clock/README.md)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("clock", {
    "damaged settings": (0, 200),
    "the card fails or the power goes": (1, 200),
    "the next alarm's file damaged": (2, 150),
    "the first alarm interrupted": (3, 60),
})
