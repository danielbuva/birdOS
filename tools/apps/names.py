#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fails when an app file holds a list of games.

usage: names.py FILE.birdapp...

Looks built before c4d4a30b had the games and media of one person's card compiled
into both menu programs. tools/check-catalog.sh keeps the source empty; this looks into the
finished files, whatever they were built from. A name of a game ends the way
those lists write it, "(USA)" or "[!]", so nobody's names have to stand here."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

NAME = re.compile(rb"[A-Z0-9][A-Z0-9 ,.&'!-]{2,80} ?[(\[][A-Z][A-Za-z, ]{1,30}[)\]](?:\.[A-Za-z0-9]{2,4})?\0")
FEW = 8     # A look may show a made-up game or two in its own texts.


def count(data):
    return len(NAME.findall(data))


def empty(path):
    """The files of the app, or an error that says which one holds a list."""
    with tempfile.TemporaryDirectory(prefix="birdnames-") as tmp:
        folder = Path(tmp)/"app"
        subprocess.run(["unsquashfs", "-no-progress", "-quiet", "-no-xattrs", "-d", folder, path],
                       check=True, stdout=subprocess.DEVNULL)
        files = [p for p in sorted(folder.rglob("*")) if p.is_file() and not p.is_symlink()]
        if not files:
            raise ValueError(f"{path}: no files")
        for file in files:
            found = count(file.read_bytes())
            if found > FEW:
                raise ValueError(f"{path}: {file.relative_to(folder)} holds {found} names of games")
    return len(files)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    bad = 0
    for path in sys.argv[1:]:
        try:
            empty(Path(path))
        except ValueError as error:
            print(error)
            bad += 1
    print(f"{len(sys.argv) - 1} files, {bad} with a list of games")
    sys.exit(bool(bad))
