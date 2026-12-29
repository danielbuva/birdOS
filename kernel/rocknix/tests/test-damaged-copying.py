#!/usr/bin/env python3
"""The Files app (apps/files) on a card that fails: what it calls done is whole, and nothing is lost."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("copying", {
    "copying and moving": (0, 350),
    "the screens under any buttons": (1, 120),
})
