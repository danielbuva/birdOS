#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Our skin, packed into launcher/warbler/skin.generated.h: the menu's first
picture must not wait for the card. Runs of one colour, 0.3 percent of the block.
--check fails if the file is not current."""
import array
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/warbler-deck"))
sys.dont_write_bytecode = True
import skin  # noqa: E402


def header():
    words = array.array("I", skin.block(skin.load()))
    if sys.byteorder != "little":
        words.byteswap()
    colours, runs = {}, []
    for word in words:
        index = colours.setdefault(word, len(colours))
        if runs and runs[-1][1] == index and runs[-1][0] < 255:
            runs[-1][0] += 1
        else:
            runs.append([1, index])
    assert len(colours) <= 256
    lines = ["/* Made by tools/warbler/generate.py: do not edit. */",
             f"static const u32 wb_colour[{len(colours)}] = {{"]
    values = [f"0x{c:x}U" for c in colours]
    lines += [" " + ",".join(values[i:i + 8]) + "," for i in range(0, len(values), 8)]
    lines += ["};", "/* count, colour */", f"static const u8 wb_run[{len(runs) * 2}] = {{"]
    values = [str(v) for run in runs for v in run]
    lines += [" " + ",".join(values[i:i + 24]) + "," for i in range(0, len(values), 24)]
    lines += ["};", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    target = ROOT / "launcher/warbler/skin.generated.h"
    text = header()
    if sys.argv[1:] == ["--check"]:
        sys.exit(0 if target.read_text() == text else "skin.generated.h is out of date")
    target.write_text(text)
    print(f"{target.name}: {len(text)} bytes")
