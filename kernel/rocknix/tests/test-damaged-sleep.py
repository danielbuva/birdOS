#!/usr/bin/env python3
"""What a sleeping handheld reads from the card (tools/system/bird-gain.c, bird-standby.c), damaged: it doesn't wake up silent, and the game that ran is the one to come back to."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("sleeping", {
    "the volume to wake up with": (0, 500),
    "the game that runs": (1, 500),
    "a lost last line or short read": (2, 1),
})
