#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add a number for each game's name to FBNeo's list of games (fbneo-start.patch).

FBNeo finds a game by comparing its name with that of every driver, which reads 5 MB of
the core from the card. A number for each, in the order of the drivers, is 100 KB.
"""
import re
import sys
from pathlib import Path


def number(name):
    """FNV-1a, as BurnNameHash in burn.cpp."""
    value = 0x811C9DC5
    for byte in name.encode("latin-1"):
        value = (value ^ byte) * 0x01000193 & 0xFFFFFFFF
    return value


def table(text):
    # Both lists hold every driver in one order. Excluded ones are commented out in the first.
    _, _, rest = text.partition("static struct BurnDriver* pDriver[] = {\n")
    drivers, _, rest = rest.partition("\n};")
    names = re.findall(r'^\t\{ "([^"\\]+)", "[^"\\]+"\},$', rest, re.M)
    lines, debug = [], False
    for line in drivers.splitlines():
        if line.startswith("#"):
            debug = line.startswith("#if")
        elif match := re.match(r"(//)?\t&\w+,", line):
            lines.append(None if match[1] or debug else 0)
        else:
            raise SystemExit(f"fbneo-names: unexpected line {line!r}")
    if len(lines) != len(names) or lines.count(0) < 20000:
        raise SystemExit(f"fbneo-names: {len(lines)} drivers, {len(names)} names")
    return [number(name) for name, kept in zip(names, lines) if kept is not None]


if __name__ == "__main__":
    path = Path(sys.argv[1])
    text = path.read_text(encoding="latin-1")
    rows = "".join(f"\t0x{value:08x},\n" for value in table(text))
    path.write_text(f"{text}\nstatic const UINT32 nDriverNameHash[] = {{\n{rows}}};\n", encoding="latin-1")
