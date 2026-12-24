#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A release compiles the launcher from a private folder (payload.finalize_layout).
Every header it needs has to be copied there, or the last step of a build stops."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
MADE = {"bird-device-contract.h", "catalog.generated.h"}  # Written there for this card.
source = (ROOT/"kernel/rocknix/provision/payload.py").read_text()
listed = re.search(r'for name in \(("bird-launcher\.c".*?)\):', source, re.S)[1]
copied = set(re.findall(r'"([^"]+)"', listed)) | {"bird-art.h"} | MADE
missing, waiting, seen = set(), ["bird-launcher.c"], set()
while waiting:
    name = waiting.pop()
    if name in seen or not (ROOT/"launcher"/name).is_file():
        continue
    seen.add(name)
    text = (ROOT/"launcher"/name).read_text()
    # A look is compiled on its own (docs/FRONTENDS.md), never into a release.
    text = re.sub(r"^#ifdef BIRD_LOOK\n.*?^#(?:else|endif)", "", text, flags=re.S | re.M)
    for header in re.findall(r'^\s*#\s*include\s+"([^"/]+)"', text, re.M):
        waiting.append(header)
        if header not in copied:
            missing.add(f"{header} (from {name})")
assert "bird-look.h" in seen and not missing, f"payload.py doesn't copy {sorted(missing)}"
print(f"ok - a release copies every header its launcher needs ({len(seen)} files)")
