#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Less work before a program's first shader and window (docs/MESA_FIRST.md): off, whole when switched on, every function reachable."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
compose = (SYSTEM / "compose.sh").read_text()
assert re.findall(r"^mesa_few=(.*)$", compose, re.M) == ["0"]
assert compose.count("if [[ $mesa_few = 1 ]]; then") == 2  # the fingerprint and the copy
assert "/recipe/mesa-few-{builtins,configs,steps}.patch" in compose
for name in ("builtins", "configs", "steps"):
    text = (SYSTEM / f"mesa-few-{name}.patch").read_text()
    head, _, body = text.partition("\n---\n")
    assert head and re.match(r"--- a/src/\S+\n\+\+\+ b/src/", body), name
    # A hunk whose counts are wrong is cut off by patch without a word.
    for old, new, part in re.findall(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*\n((?:[ +\-\\].*\n|\n)*?)(?=@@ |--- a/|\Z)", body, re.M):
        lines = part.splitlines()
        assert sum(x[:1] in ("", " ", "-") for x in lines) == int(old or 1), name
        assert sum(x[:1] in ("", " ", "+") for x in lines) == int(new or 1), name
builtins = (SYSTEM / "mesa-few-builtins.patch").read_text()
# Whoever looks for a built-in function has to go through get(), or finds nothing. get() itself looks twice.
added = [line for line in builtins.splitlines() if line.startswith("+") and "symbols->get_function(" in line]
removed = [line for line in builtins.splitlines() if line.startswith("-") and "symbols->get_function(" in line]
assert len(added) == 2 and len(removed) == 18, (len(added), len(removed))

part = compose[compose.index("    if [[ $mesa_few = 1 ]]; then\n        cp"):compose.index("    cp /recipe/sdl2-wayland.patch")]
for switch, names in (("0", []), ("1", ["0120-bird-few-builtins.patch", "0121-bird-few-configs.patch", "0122-bird-few-steps.patch"])):
    with tempfile.TemporaryDirectory() as d:
        package = Path(d) / "fresh/package/mesa3d"
        package.mkdir(parents=True)
        subprocess.run(["bash", "-euc", f"mesa_few={switch}\n" + part.replace("/recipe/", f"{SYSTEM}/")], cwd=d, check=True)
        assert sorted(f.name for f in package.iterdir()) == names
print("PASS: a program makes only the built-in functions it calls, and only when switched on")
