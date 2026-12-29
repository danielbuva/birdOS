#!/usr/bin/env python3
"""The cartridge menu (launcher/slot-launcher.c): its pack of drawings and labels damaged, and the favorites it writes."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("cartridges", {
    "carts are drawn": (0, 400),
    "a favorite is added": (1, 150),
})
