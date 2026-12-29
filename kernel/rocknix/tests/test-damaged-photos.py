#!/usr/bin/env python3
"""Damaged pictures in the photo viewer (apps/photos): what a decoder leaves in the shared memory, and the viewer with its workers."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("photos", {
    "a picture as the viewer gets it": (0, 260),
    "moving a zoomed picture": (2, 20),
    "the viewer under any buttons": (1, 35),
})
