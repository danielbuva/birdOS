#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the code in the optional game launch patches without a GPU."""
from pathlib import Path
import os
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[3]
recipe = repo / "tools/system"
checks = repo / "tools/a53/first-picture"


def postimage(patch):
    """Keep additions and context. The patches carry each tested function whole."""
    return "\n".join(line[1:] if line.startswith((" ", "+")) and not line.startswith("+++ ")
                     else "@@" for line in patch.read_text().splitlines()
                     if not line.startswith("-")) + "\n"


def section(text, first, last=None):
    start = text.index("\n" + first) + 1
    end = text.index("\n}", text.index(last or first, start)) + 2
    assert "\n@@" not in text[start:end], first
    return text[start:end] + "\n"


def check(folder, name, code):
    (folder / (name + ".inc")).write_text(code)
    binary = folder / name
    command = [os.environ.get("CC", "cc"), "-std=gnu11", "-O2", "-Wall", "-Wextra",
               "-Werror", "-I", str(folder), str(checks / f"check-{name}.c"), "-o", str(binary)]
    subprocess.run(command, check=True)
    subprocess.run([binary], check=True)


def main():
    n64 = postimage(recipe / "parallel-first.patch")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        check(folder, "tables", section(n64, "void init_blocks(") + section(n64, "void poweron_tlb("))


if __name__ == "__main__":
    main()
