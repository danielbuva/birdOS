#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Repairs of the graphics driver (docs/MESA_REPAIRS.md): off, whole when switched on, each with its origin and its test."""
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SYSTEM = ROOT / "tools/system"
compose = (SYSTEM / "compose.sh").read_text()
page = (ROOT / "docs/MESA_REPAIRS.md").read_text()
assert re.findall(r"^mesa_repairs=(.*)$", compose, re.M) in (["0"], ["1"])
assert compose.count("if [[ $mesa_repairs = 1 && $1 != *armhf ]]; then") == 2  # the fingerprint and the copy

patches = sorted((SYSTEM / "mesa-repairs").iterdir())
assert [p.name[:2] for p in patches] == [f"{i}-" for i in range(1, 10)]
for p in patches:
    head, _, body = p.read_text().partition("\n---\n")
    assert head and re.match(r"--- a/src/\S+\n\+\+\+ b/src/", body), p.name
    # A hunk whose counts are wrong is cut off by patch without a word.
    for old, new, text in re.findall(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@.*\n((?:[ +\-\\].*\n|\n)*?)(?=@@ |--- a/|\Z)", body, re.M):
        lines = text.splitlines()
        assert sum(x[:1] in ("", " ", "-") for x in lines) == int(old or 1), p.name
        assert sum(x[:1] in ("", " ", "+") for x in lines) == int(new or 1), p.name
    assert re.search(rf"^\| {p.name[0]} \|", page, re.M), p.name
    for commit in re.findall(r"\b[0-9a-f]{11}\b", head):
        assert f"`{commit}`" in page, (p.name, commit)
for name in re.findall(r"`(mesa-[\w-]+\.c)`", page):
    assert (ROOT / "tools/cloud/frame-path" / name).is_file(), name

part = compose[compose.index("    if [[ $mesa_repairs = 1 && $1 != *armhf ]]; then\n        for"):compose.index("    if [[ $mesa_few = 1 && $1 != *armhf ]]; then\n        cp")]
for switch, names in (("0", []), ("1", [f"011{p.name}" for p in patches])):
    with tempfile.TemporaryDirectory() as d:
        package = Path(d) / "fresh/package/mesa3d"
        package.mkdir(parents=True)
        subprocess.run(["bash", "-euc", f"mesa_repairs={switch}\n" + part.replace("/recipe/", f"{SYSTEM}/"), "compose.sh", "system"], cwd=d, check=True)
        assert sorted(f.name for f in package.iterdir()) == names
print("PASS: nine repairs of the graphics driver, whole when they are switched on")
