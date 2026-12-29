#!/usr/bin/env python3
"""Damaged small files that many programs read (docs/SECURITY.md): the choices of the performance display, and the look and language of the app kit."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("choices", {
    "choices of the display": (0, 200),
    "look, layout and language": (1, 150),
    "a look's sounds": (2, 120),
})
