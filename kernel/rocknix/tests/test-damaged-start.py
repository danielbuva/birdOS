#!/usr/bin/env python3
"""What the start of a game reads and copies on the card (tools/system/bird-scope.c), damaged, on a card that fails or is full, and with power cuts: no older save is lost, no game gets another one's, and whole lines of the lists still count."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("scope", {
    "saves of older builds": (0, 300),
    "a damaged note of whose saves they are": (1, 300),
    "the emulators that were chosen": (2, 500),
    "the last games": (3, 300),
})
