#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which layer of Mesa's OpenGL ES driver a draw's instructions sit in.
  mesa-layers.py SMALL.txt LARGE.txt PICTURES DRAWS
SMALL and LARGE are `callgrind_annotate --auto=no --threshold=100` of mesa-draws.c run under
`valgrind --tool=callgrind` with a stand-in chip (Mesa's libpanfrost_noop_drm_shim.so, PAN_GPU_ID=7093), the same
way of drawing with two numbers of pictures; PICTURES is their difference. The start cancels out, what is left is
one draw. Mesa must be built with -g1 so that every function has its file. Counts are the host's instructions:
read the shares, not the numbers. The test program's own calls and the stand-in kernel are printed and left out
of the shares."""
import collections
import re
import sys

LAYERS = (
    ("OpenGL entry and checks", ("src/mesa/main", "src/mapi", "src/mesa/vbo", "glapi")),
    ("state tracker", ("src/mesa/state_tracker",)),
    ("Gallium helpers", ("gallium/auxiliary", "gallium/include", "gallium/frontends")),
    ("Panfrost", ("gallium/drivers/panfrost", "src/panfrost")),
    ("Mesa utilities", ("src/util", "src/compiler")),
    ("C library: allocation", ("malloc",)),
    ("C library: copies and clears", ("string/", "memmove", "memset", "memcpy")),
    ("stand-in kernel", ("drm-shim", "drm_shim")),
)


def load(path):
    cost = collections.Counter()
    for line in open(path):
        found = re.match(r"\s*([\d,]+) \(\s*[\d.]+%\)\s+(\S+?):(.+?)(?: \[.*\])?$", line)
        if found:
            cost[(found.group(2), found.group(3))] += int(found.group(1).replace(",", ""))
    return cost


def layer(source, function):
    if source == "???" and function.startswith("main"):
        return "the test program"
    for name, parts in LAYERS:
        if any(part in source for part in parts):
            return name
    return "other"


def main():
    small, large = load(sys.argv[1]), load(sys.argv[2])
    draws = int(sys.argv[3]) * int(sys.argv[4])
    per = collections.Counter()
    for key, count in large.items():
        per[layer(*key)] += (count - small.get(key, 0)) / draws
    outside = ("the test program", "stand-in kernel")
    total = sum(count for name, count in per.items() if name not in outside)
    print(f"{total:.0f} instructions a draw in the driver")
    for name, count in per.most_common():
        share = "" if name in outside else f"{100 * count / total:5.1f}%"
        print(f"{count:8.0f}  {share:6}  {name}")


if __name__ == "__main__":
    main()
