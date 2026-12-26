#!/usr/bin/env python3
"""Stop a build whose compile lines lack the optimization its recipe wants.

usage: opt-check.py BUILD LEVEL [--last]

Buildroot's CMake toolchain file sets CMAKE_C_FLAGS to -O2 only when a recipe gives none,
and empties the Release flags. So a Release build gets -O2 in place of -O3, and one that
gives CMAKE_C_FLAGS without an -O gets no optimization at all. It was found in Box64 and
Box86 after many builds: nothing fails, the program is only slow.

BUILD holds compile_commands.json (export CMAKE_EXPORT_COMPILE_COMMANDS=ON). Each C and
C++ file must be given at least -O<LEVEL>. A project's own later, lower -O on some files
is its choice and passes; --last asks for the level that counts, the last one.
"""
import json
from pathlib import Path
import re
import shlex
import sys

LEVEL = {"0": 0, "": 1, "1": 1, "g": 1, "s": 2, "z": 2, "2": 2, "3": 3, "fast": 3}


def main(argv):
    last = "--last" in argv
    build, want = [a for a in argv if a != "--last"]
    short, lower, total = [], 0, 0
    for entry in json.loads((Path(build)/"compile_commands.json").read_text()):
        if not entry["file"].endswith((".c", ".cc", ".cpp", ".cxx", ".C", ".m", ".mm")):
            continue  # assembly
        words = entry.get("arguments") or shlex.split(entry["command"])
        given = [LEVEL[w[2:]] for w in words if re.fullmatch(r"-O([0-3gsz]|fast)?", w)]
        total += 1
        if not given or (given[-1] if last else max(given)) < int(want):
            short.append(entry["file"])
        elif given[-1] < int(want):
            lower += 1
    if not total:
        sys.exit(f"opt-check: {build} has no C or C++ file to check")
    if short:
        sys.exit(f"opt-check: {build}: {len(short)} of {total} files would be built below -O{want}, "
                 f"the first: {short[0]}")
    print(f"opt-check: {build}: {total} files at -O{want}" +
          (f", {lower} lowered again by the project itself" if lower else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
