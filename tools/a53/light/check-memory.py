#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extract the actual short paths from two prepared mGBA memory.c files."""
from pathlib import Path
import re
import sys


def extract(root, prefix):
    source = (Path(root) / "src/gba/memory.c").read_text()
    jump = source.index("static void GBASetActiveRegion(struct ARMCore* cpu, uint32_t address) {")
    stall = source.index("static inline int32_t _memoryStall(")
    end = source.index("\nstatic ATTRIBUTE_NOINLINE uint32_t _loadAny32(", source.index("uint32_t GBALoadBad("))
    body = source[jump:source.index("#define LOAD_BAD", jump)] + source[stall:end]
    # Trap each fall through to the full bus. Both sides must make the
    # same decision and pass the same address, width, value and timer.
    names = r"\b(GBASetActiveRegion|_memoryStall|_workMemory|_cartridge|GBA(?:Load|Store)(?:Bad|8|16|32))\b"
    return re.sub(names, prefix + r"_\1", body)


if len(sys.argv) != 3:
    raise SystemExit("Usage: check-memory.py OLD_SOURCE NEW_SOURCE >memory-paths.h")
a = extract(sys.argv[1], "old")
b = extract(sys.argv[2], "new")
if a.replace("old_", "new_") == b:
    raise SystemExit("The memory paths are identical")
print(a, b, sep="\n")
