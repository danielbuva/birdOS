#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compile PortMaster's Python files into the system, for a card's first opening
(portmaster-usercustomize.py). Run with the Python the system has.
usage: portmaster-seed.py PORTMASTER SEED"""
import pathlib
import py_compile
import sys

root, seed = map(pathlib.Path, sys.argv[1:])
count = 0
for folder in ("pylibs", "exlibs"):
    for source in sorted((root / folder).rglob("*.py")):
        name = source.relative_to(root)
        py_compile.compile(str(source), cfile=str(seed / name.parent / f"{name.stem}.{sys.implementation.cache_tag}.pyc"),
                           dfile=str(name), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.CHECKED_HASH)
        count += 1
assert count > 50, f"only {count} files"
print(f"compiled {count} of PortMaster's Python files")
