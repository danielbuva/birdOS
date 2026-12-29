#!/usr/bin/env python3
"""A change to the person's files that a power cut or the card stopped (docs/TRANSFER.md#writing-a-file)."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("files", {
    "stopped at any step": (0, 150),
    "and the journal damaged": (1, 120),
    "and the recovery stopped": (2, 120),
    "asked for saves on a card that fails": (3, 250),
})
