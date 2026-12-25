#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""DraStic is closed software we may not hand out: no build or image holds a file
of it (docs/DSPERATE.md). The person adds their own copy to their card.

    check-no-drastic.py TREE

The build runs it on the finished SYSTEM, and check-card-image-privacy.py asks
found() about every file of a finished image."""
import os
from pathlib import Path
import sys

# Version 2.5.2.2's GNU build ID, which a stripped or renamed copy keeps.
BUILD_ID = bytes.fromhex("7a5e0e5fc6e52e6e8f5499c3d4d667ef51db0748")
# Names only its package has, wherever they lie.
NAMES = {"drastic_bios_arm7.bin", "drastic_bios_arm9.bin", "drastic_bios_readme.txt",
         "drastic_logo_0.raw", "drastic_logo_1.raw", "drastic_readme.txt", "drastic.tar.gz"}
# Names others use too, so only in a folder that says DraStic.
THERE = {"game_database.xml", "usrcheat.dat", "license.txt", "license.pdf"}
HEAD = 64 * 1024


def found(path, head) -> bool:
    """path: the file's place in the image. head(n): its first n bytes."""
    *folders, name = (part.lower() for part in Path(path).parts)
    if name in NAMES or (name in THERE and any("drastic" in f for f in folders)):
        return True
    start = head(HEAD)
    return start[:4] == b"\x7fELF" and (name == "drastic" or BUILD_ID in start)


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        raise SystemExit("usage: check-no-drastic.py TREE")
    root, hits = Path(sys.argv[1]), []
    for folder, _, names in os.walk(root):
        for name in names:
            file = Path(folder) / name
            if file.is_symlink() or not file.is_file():
                continue
            def head(n, file=file):
                with file.open("rb") as stream:
                    return stream.read(n)
            if found(file.relative_to(root), head):
                hits.append(str(file.relative_to(root)))
    if hits:
        raise SystemExit("REFUSED: this build holds DraStic files:\n  " + "\n  ".join(sorted(hits)))
    print("PASS: no DraStic files")


if __name__ == "__main__":
    main()
