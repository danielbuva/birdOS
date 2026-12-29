#!/usr/bin/env python3
"""The small settings files of our apps, damaged or on a card that fails: shortcuts in games and screen colors."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("shortcuts", {"shortcuts": (0, 300)})
host.check("screen", {"screen colors": (0, 250)})
