#!/usr/bin/env python3
"""Moonlight's screens (apps/moonlight): the files of paired PCs, damaged or on a card that fails, and what a PC says."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("moonlight", {
    "a PC's file on a failing card": (0, 600),
    "damaged answers": (1, 150),
    "the app under any buttons": (2, 400),
})
