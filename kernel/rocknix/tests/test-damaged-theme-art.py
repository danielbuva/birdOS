#!/usr/bin/env python3
"""Themes with a file of pictures and letters (launcher/artbook, goshawk, phoebe) that is damaged or can't be read, in the real menu."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/looks"))
import host  # noqa: E402

# Look: (kind of case, count).
host.check({
    "artbook": ((0, 12),),
    "goshawk": ((0, 5),),
    "phoebe": ((0, 2),),
    "pipit": ((0, 1, 3),),
})
