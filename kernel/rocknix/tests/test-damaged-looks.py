#!/usr/bin/env python3
"""What themes remember (launcher/robin and others) on a damaged, failing or full card: the real menu runs their tours."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/looks"))
import host  # noqa: E402

# Look: (kind of case, count).
host.check({
    "robin": ((0, 8), (1, 8)),
    "magpie": ((0, 6), (1, 8)),
    "swift": ((0, 6), (1, 3)),
})
