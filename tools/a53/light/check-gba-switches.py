#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Every selection of the GBA switches patches cleanly, or is refused when it lacks one it needs.

check-gba-switches.py MGBA_TGZ RECIPE

patch works on each file by itself, so it is enough to try, for each file, every selection of the
switches that touch it. The order comes from cores.sh and the needs from each patch's first line.
"""
import itertools
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile

archive, recipe = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
lines = (recipe / "cores.sh").read_text().split("\n        mgba)\n")[1].split(";;")[0]
order = []
for line in lines.splitlines():
    if found := re.search(r'light (mgba-[\w-]+)', line):
        order.append((found[1], True))
    elif found := re.search(r'recipe_patch "\$recipe/([\w-]+)\.patch"', line):
        order.append((found[1], "mgba_rest" in line))
parts, needs = {}, {}
for name, _ in order:
    text = (recipe / f"{name}.patch").read_text()
    needs[name] = set(re.findall(r"mgba-[\w-]+", text.split("\n--- ")[0].partition("Needs")[2])) - {"mgba-near"}
    for piece in re.split(r"(?m)^(?=--- )", text)[1:]:
        file = re.search(r"(?m)^\+\+\+ b/(\S+)", piece)[1]
        assert file not in parts.setdefault(name, {}), (name, file)
        parts[name][file] = re.sub(r"(?m)^(diff --git|index) .*\n", "", piece)
switches = [name for name, optional in order if optional]
refused = set()
tried = 0
with tarfile.open(archive) as tar, tempfile.TemporaryDirectory() as scratch:
    members = {member.name.partition("/")[2]: member for member in tar if member.isfile()}
    target = pathlib.Path(scratch) / "file"

    def step(source, piece):
        target.write_bytes(source)
        run = subprocess.run(["patch", "-s", "-f", "--fuzz=0", "--no-backup-if-mismatch", "-r", "-", str(target)],
                             input=piece.encode(), capture_output=True)
        return None if run.returncode else target.read_bytes()

    for file in sorted({file for piece in parts.values() for file in piece}):
        touching = [(name, optional) for name, optional in order if file in parts[name]]
        states = [(frozenset(), tar.extractfile(members[file]).read())]
        for name, optional in touching:
            following = []
            for chosen, source in states:
                if optional:
                    following.append((chosen, source))
                # What it needs may be in another file; only a missing one here can refuse it here.
                here = {need for need in needs[name] if file in parts[need]}
                result = step(source, parts[name][file])
                tried += 1
                if result is not None:
                    following.append((chosen | {name}, result))
                    if here <= chosen:
                        continue
                    print(f"{file}: {name} goes on without {', '.join(sorted(here - chosen))}")
                    sys.exit(1)
                if here <= chosen:
                    print(f"{file}: {name} fails after {', '.join(sorted(chosen)) or 'nothing'}")
                    sys.exit(1)
                refused |= {(name, need) for need in here - chosen}
            states = following
        print(f"{file}: {len(states)} selections")
for name in switches:
    for need in needs[name]:
        assert (name, need) in refused, f"Nothing refuses {name} without {need}"
print(f"{len(switches)} switches, {tried} patches tried, {len(refused)} missing needs refused")
