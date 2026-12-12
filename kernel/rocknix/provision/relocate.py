#!/usr/bin/env python3
"""Repair v1 references after an explicit ROM rename on an offline DATA tree."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import unicodedata


def check(condition, message):
    if not condition:
        raise ValueError(message)


def safe(root, relative):
    result = root
    for part in relative.split("/"):
        check(part not in ("", ".", "..") and not part.endswith((" ", "."))
              and not any(ord(c) < 32 or c in '<>:"\\|?*' for c in part), "unsafe name")
        result = result/part
        check(not result.is_symlink(), "unexpected symlink")
    return result


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.digest()


def sync(directory):
    fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            check(tmp.read_bytes() == data, "short metadata write")
            os.replace(tmp, path)
            sync(path.parent)
        finally:
            tmp.unlink(missing_ok=True)


def relocate(root, old, new, *, apply=False, checkpoint=lambda stage: None):
    check(root.is_dir() and not root.is_symlink(), "missing DATA")
    old_path = safe(root, "ROMS/"+old)
    new_path = safe(root, "ROMS/"+new)
    check("/" in old and old.split("/")[0] == new.split("/")[0] and "/" in new,
          "cross-system move")
    check(unicodedata.normalize("NFC", old).casefold() != unicodedata.normalize("NFC", new).casefold(),
          "ambiguous case-only rename")
    check(not old_path.exists() and new_path.is_file(), "expected one relocated game")
    check(old_path.suffix.lower() == new_path.suffix.lower(), "changed content type")
    check(max(len(s.encode()) for s in (old,new)) + len("/storage/roms/") <= 4095, "path too long")
    state = safe(root, "Bird/state")
    check(safe(state, "save-profile").read_bytes() == b"bird-saves-v1\n", "wrong profile")
    sources = [safe(root, "Saves")]
    states = safe(root, "States")
    if states.exists():
        for core in states.iterdir():
            check(not core.is_symlink(), "linked core")
            if core.is_dir():
                sources.append(core)
    copies, changes = [], []
    for base in sources:
        src, dest = safe(base, old), safe(base, new)
        if not src.exists():
            continue
        check(src.is_dir() and (not dest.exists() or dest.is_dir()), "unexpected save path")
        expected = {}
        for file in src.iterdir():
            check(file.is_file() and not file.is_symlink(), "unknown nested save layout")
            # A new game name also changes RetroArch's file stem.
            prefix = old_path.stem+"."
            check(file.name.startswith(prefix), "unrecognized save basename")
            name = new_path.stem+file.name[len(old_path.stem):]
            safe(dest, name)
            expected[name] = (file, digest(file))
        if dest.exists():
            check(set(p.name for p in dest.iterdir()) == set(expected)
                  and all((dest/n).is_file() and digest(dest/n) == sha
                          for n, (_, sha) in expected.items()), "destination save conflict")
        elif expected:
            copies.append((dest, expected))
    for name in ("favorites.txt", "recent.txt"):
        file = safe(state, name)
        if not file.exists():
            continue
        raw = file.read_bytes()
        before, after = (b"/storage/roms/"+s.encode() for s in (old, new))
        lines = raw.split(b"\n")
        result = b"\n".join(after+line[len(before):] if line in (before, before+b"\r")
                            else line for line in lines)
        if raw != result:
            changes.append((file, result))
    plan = [str(p.relative_to(root)) for p, _ in copies+changes]
    if not apply:
        return plan
    # A resumed operation can reuse an exact copy. Never delete the old
    # saves or merge an independently edited destination.
    for dest, files in copies:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            staged = Path(tmp)/"saves"
            staged.mkdir()
            for name, (file, sha) in files.items():
                with file.open("rb") as inp, (staged/name).open("xb") as out:
                    shutil.copyfileobj(inp, out)
                    out.flush()
                    os.fsync(out.fileno())
                check(digest(staged/name) == sha, "copy failed")
            sync(staged)
            check(not os.path.lexists(dest), "destination changed")
            staged.rename(dest)
            sync(dest.parent)
        checkpoint("copy")
    for file, data in changes:
        publish(file, data)
        checkpoint("reference")
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("old", help="old path relative to ROMS")
    parser.add_argument("new", help="new path relative to ROMS")
    parser.add_argument("--apply", action="store_true")
    for path in relocate(**vars(parser.parse_args())):
        print(path)
