#!/usr/bin/env python3
"""A release compiles the launcher in a private folder that payload.py fills by
name. A header left off that list stops the build there and nowhere else, so
every header of launcher/ that the launchers include, also through another
header, must be in it."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
payload = (ROOT / "kernel/rocknix/provision/payload.py").read_text()
listed = re.search(r'for name in \(("bird-launcher\.c".*?)\):\s*shutil\.copyfile\(ROOT/"launcher"',
                   payload, re.S)
assert listed, "payload.py no longer copies the launcher's files by a list: update this test"
listed = set(re.findall(r'"([^"]+)"', listed.group(1)))
# payload.py writes these two into the folder itself. A release never defines
# BIRD_LOOK, which alone brings in the last one.
made = {"bird-device-contract.h", "catalog.generated.h", "bird-look-run.h"}

seen, todo, missing = set(), ["bird-launcher.c", "slot-launcher.c"], []
while todo:
    name = todo.pop()
    text = (ROOT / "launcher" / name).read_text()
    for header in re.findall(r'^[ \t]*#[ \t]*include[ \t]+"([^"/]+)"', text, re.M):
        if header in seen or header in made or not (ROOT / "launcher" / header).exists():
            continue
        seen.add(header)
        todo.append(header)
        if header not in listed:
            missing.append(f"{header} (included by {name})")
assert seen, "no header found: the search is broken"
assert not missing, "not in payload.py's list of launcher files: " + ", ".join(sorted(missing))
print(f"ok - a release has all {len(seen)} headers the launchers include from their folder")
