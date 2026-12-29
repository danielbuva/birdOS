#!/usr/bin/env python3
"""Damaged lists, favorites and other small files of the radio app (apps/radio)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("radio", {
    "lists from the directory": (0, 300),
    "favorites on a failing card": (1, 250),
    "the app under any buttons": (2, 200),
})
