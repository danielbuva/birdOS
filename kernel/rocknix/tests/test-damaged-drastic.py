#!/usr/bin/env python3
"""DraStic saves (tools/system/drastic-save.c) that are damaged, cut short or empty, on a card that fails: the old bytes stay somewhere and the game can save again."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("drastic", {"a save, damaged or not": (0, 900)})
