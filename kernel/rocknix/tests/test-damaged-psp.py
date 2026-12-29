#!/usr/bin/env python3
"""PSP saves (tools/system/bird-psp.h) that a power cut or a failing card stopped in the middle, and then a damaged note: all files of a save are old or new, or what is left of the note stays."""
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/damaged/apps"))
import host  # noqa: E402

# What happens: kind of case, count.
host.check("psp", {"a save of several files": (0, 450)})
