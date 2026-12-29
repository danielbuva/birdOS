#!/usr/bin/env python3
"""A DOS game's ZIP of saves (tools/system/dos-save.h), damaged anywhere, on a card that fails or is full, and with power cuts: a file that DOSBox can no longer find is still in the copy beside it."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("dos", {"a game saves": (0, 350)})
