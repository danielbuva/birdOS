#!/usr/bin/env python3
"""Themes with a movement or pictures to finish sleep until there is something to do, also under a game's page or the panel."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/looks"))
import host  # noqa: E402

# Look: (kind of case, count). One that keeps waking runs into the limit of its processor time.
host.check({
    "bowerbird": ((0, 3),),
    "violetear": ((0, 3),),
    "dunnock": ((0, 3),),
    "artbook": ((0, 3),),
    "lorikeet": ((0, 2),),
})
