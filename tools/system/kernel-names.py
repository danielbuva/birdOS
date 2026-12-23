#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Put function names into a kernel message from a kernel built without KALLSYMS.

    kernel-names.py SYSTEM_MAP [LOG ...]    or the log on standard input

SYSTEM_MAP is the System.map that kernel.sh keeps beside that Image. The
address stays, and the name and the distance from its start follow in brackets:

    pc : 0xffff800080123456 [vfs_read+0x56]

Addresses in modules stay bare: they are placed anew at each load. Check that
the log and the map are of one build. The log's "Linux version" line names it.
"""
import bisect
from pathlib import Path
import re
import sys

ADDRESS = re.compile(r"(?<![0-9a-fA-F])(?:0x)?(ffff[0-9a-f]{12})(?![0-9a-fA-F])")


def read_map(text):
    rows = [line.split() for line in text.splitlines()]
    rows = sorted((int(a, 16), name) for a, kind, name in rows
                  if kind in "tTwW" and not name.startswith("$"))    # code, without the assembler's marks
    end = next((int(line.split()[0], 16) for line in text.splitlines() if line.endswith(" _einittext")), None)
    if not rows or end is None:
        raise ValueError("this is no System.map of an arm64 kernel")
    return [a for a, _ in rows], [n for _, n in rows], end


def name(text, table):
    starts, names, end = table

    def one(match):
        address = int(match[1], 16)
        i = bisect.bisect_right(starts, address) - 1
        if i < 0 or address >= end:
            return match[0]
        return f"{match[0]} [{names[i]}+{address - starts[i]:#x}]"
    return ADDRESS.sub(one, text)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    table = read_map(Path(sys.argv[1]).read_text())
    for log in [Path(p).read_text(errors="replace") for p in sys.argv[2:]] or [sys.stdin.read()]:
        sys.stdout.write(name(log, table))
