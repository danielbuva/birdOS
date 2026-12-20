#!/usr/bin/env python3
"""Print one SHA-256 over directory trees: paths, file bytes, the
executable bit and symlink targets. Ownership, times and directory modes are
ignored so a tar from any host gives the same answer.

    tree_digest.py ROOT NAME...   digest ROOT/NAME for each NAME
"""
import hashlib
import os
import stat
import sys


def digest(root, names):
    total = hashlib.sha256()
    for name in sorted(names):
        for top, dirs, files in os.walk(os.path.join(root, name)):
            dirs.sort()
            entries = sorted(dirs + files)
            for entry in entries:
                path = os.path.join(top, entry)
                rel = os.path.relpath(path, root)
                info = os.lstat(path)
                if stat.S_ISLNK(info.st_mode):
                    line = f"L {os.readlink(path)} {rel}"
                elif stat.S_ISREG(info.st_mode):
                    with open(path, "rb") as handle:
                        body = hashlib.sha256(handle.read()).hexdigest()
                    kind = "X" if info.st_mode & stat.S_IXUSR else "F"
                    line = f"{kind} {body} {rel}"
                elif stat.S_ISDIR(info.st_mode):
                    line = f"D {rel}"
                else:
                    raise SystemExit(f"unexpected file type: {rel}")
                total.update(line.encode() + b"\n")
    return total.hexdigest()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    print(digest(sys.argv[1], sys.argv[2:]))
