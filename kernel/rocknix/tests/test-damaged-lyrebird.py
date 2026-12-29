#!/usr/bin/env python3
"""Lyrebird (launcher/lyrebird): what it remembers and its photo on a damaged, failing or full card, in the real menu."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/looks"))
import host  # noqa: E402

# Look: (kind of case, count).
host.check({
    "lyrebird": ((0, 10), (1, 4)),
})
