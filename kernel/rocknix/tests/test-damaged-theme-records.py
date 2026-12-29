#!/usr/bin/env python3
"""Themes that read what other programs keep (play times, a made theme, the clock's zone), damaged or not to be read."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/looks"))
import clock  # noqa: E402
import host  # noqa: E402

# Look: (kind of case, count and, where a rare one is wanted, seed).
host.check({
    "treecreeper": ((0, 12, 11),),
    "lifelist": ((0, 12, 11),),
    "plumage": ((0, 8, 20), (0, 1, 11)),
})
print(clock.run(600))
