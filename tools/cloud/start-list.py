#!/usr/bin/env python3
"""The functions that a recorded run used, as lines for start-order.awk.

start-list.py CALLGRIND BINARY OBJECTS: CALLGRIND is what valgrind --tool=callgrind
--demangle=no wrote, BINARY the program or library in it with its symbols, and OBJECTS the
folder with its .o files, built with -ffunction-sections. How the two lists of tools/system
were made is in docs/SD_CARD.md, "Programs laid out by use".
"""
import collections
import pathlib
import re
import subprocess
import sys

record, binary, objects = map(pathlib.Path, sys.argv[1:])


def plain(name):
    """Without what the compiler adds to a copy of a function that it changed."""
    return re.sub(r"\.(isra|part|constprop|cold)\b.*", "", name)


names, files, ran, current = {}, {}, set(), ""
for line in record.open(errors="replace"):
    m = re.match(r"(c?ob|c?fn)=\((\d+)\)(?: (.*))?", line)
    if m:
        known = files if "ob" in m[1] else names
        if m[3]:
            known[m[2]] = m[3].strip()
        if m[1] == "ob":
            current = known[m[2]]
        elif m[1] == "fn" and pathlib.Path(current).name == binary.name:
            ran.add(plain(re.sub(r"'\d+$", "", known[m[2]])))

# One address can have several names, a constructor for example, and only one names the section.
at, where = collections.defaultdict(set), collections.defaultdict(set)
for line in subprocess.run(["nm", binary], capture_output=True, text=True, check=True).stdout.splitlines():
    f = line.split()
    if len(f) == 3 and f[1] in "tTwW":
        at[f[0]].add(plain(f[2]))
        where[plain(f[2])].add(f[0])
sections = set()
for file in objects.rglob("*.o"):
    for line in subprocess.run(["objdump", "-hw", file], capture_output=True, text=True).stdout.splitlines():
        f = line.split()
        if len(f) > 2 and f[1].startswith(".text."):
            sections.add(plain(f[1][6:]))
found = set()
for name in ran:
    found |= {name}.union(*(at[a] for a in where[name])) & sections
print("\n".join(sorted(found)))
