#!/usr/bin/env python3
"""Repair v1 references after an explicit ROM rename on an offline DATA tree."""
import argparse
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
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
        check(not result.exists() or result.is_dir(), "unexpected parent")
        result = result/part
        check(not result.is_symlink(), "unexpected symlink")
    return result


def profile(root):
    check(root.is_dir() and not root.is_symlink(), "missing DATA")
    marker = safe(root, "Bird/state/save-profile")
    check(marker.is_file() and marker.read_bytes() == b"bird-saves-v1\n", "wrong profile")
    # image.py provisions both, even on an empty v1 card. A missing root
    # is not evidence that the user has never saved anything.
    for folder in ("Saves", "States"):
        check(safe(root, folder).is_dir(), "missing "+folder)
    return marker.parent


# Cartridge saves with a name of their own, and the one core that uses it.
CORE_FILES = {".flash": "beetle_ngp", ".eep": "pokemini", ".eeprom": "handy", ".dsv": "desmume"}


# What a game keeps to go back to (docs/DATA_V1.md) lies beside the file it belongs with.
KEPT = re.compile(r"(?<=\.srm)\.(before|was)-[0-9]|(?<=\.state)\.(unload|left)")


def save_kind(name, stem):
    check(name.startswith(stem+"."), "different title stem")
    suffix = name[len(stem):]
    if re.fullmatch(r"\.state([0-9]+|\.auto)?", suffix):
        return "States"
    check(suffix in (".srm", ".rtc", *CORE_FILES), "unrecognized save format")
    return "Saves"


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


@contextmanager
def staged_file(directory, prefix):
    with tempfile.NamedTemporaryFile(dir=directory, prefix=prefix, delete=False) as stream:
        path = Path(stream.name)
        try:
            yield stream, path
        finally:
            path.unlink(missing_ok=True)


def copy_file(source, out):
    with source.open("rb") as inp:
        shutil.copyfileobj(inp, out)
    out.flush()
    os.fsync(out.fileno())


def sync_parents(root, dest):
    # mkdir(parents=True) can add several levels on a first import.
    # Repeat even for exact copies: rename can succeed before fsync fails.
    for parent in dest.relative_to(root).parents:
        sync(root/parent)


def publish_copy(root, staged, dest):
    safe(root, dest.relative_to(root).as_posix())
    check(not os.path.lexists(dest), "destination changed")
    staged.rename(dest)
    sync_parents(root, dest)


def publish(path, original, data):
    with staged_file(path.parent, ".bird-reference-") as (stream, tmp):
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
        check(tmp.read_bytes() == data, "short metadata write")
        check(not path.is_symlink() and path.is_file() and path.read_bytes() == original,
              "reference changed")
        os.replace(tmp, path)
        sync(path.parent)


def game_identity(root, old, new):
    old_path = safe(root, "ROMS/"+old)
    new_path = safe(root, "ROMS/"+new)
    check(not old_path.exists() and new_path.is_file(), "expected one relocated game")
    info = new_path.stat()
    check(info.st_size > 0, "empty game")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def inspect_move(root, old, new):
    state = profile(root)
    old_path, new_path = Path(old), Path(new)
    check("/" in old and old.split("/")[0] == new.split("/")[0] and "/" in new,
          "cross-system move")
    check(unicodedata.normalize("NFC", old).casefold() != unicodedata.normalize("NFC", new).casefold(),
          "ambiguous case-only rename")
    check(old_path.suffix.lower() == new_path.suffix.lower(), "changed content type")
    check(max(len(s.encode()) for s in (old,new)) + len("/storage/roms/") <= 4095, "path too long")
    game = game_identity(root, old, new)
    # Other players keep the same folders and lists under their own (docs/PLAYERS.md).
    others = safe(root, "Bird/players")
    players = [p for p in sorted(others.iterdir()) if p.is_dir()] if others.exists() else []
    sources = []
    for home in [root, *players]:
        check(not home.is_symlink(), "linked player")
        batteries, states = home/"Saves", home/"States"
        if batteries.exists():
            sources.append(batteries)
        # Neither managed RAM nor a state depends on the other existing,
        # including after a failed write. Older builds left _p1_ folders.
        for provider in sorted(batteries.iterdir()) if batteries.exists() else ():
            if re.fullmatch(r"[A-Za-z0-9_]+(_p2|_p1_[0-9a-f]{64}_[0-9a-f]{64})", provider.name):
                check(not provider.is_symlink() and provider.is_dir(), "unexpected save provider")
                sources.append(provider)
        for core in sorted(states.iterdir()) if states.exists() else ():
            check(not core.is_symlink(), "linked core")
            if core.is_dir():
                sources.append(core)
    saves, copies, changes = {}, [], []
    for base in sources:
        src, dest = safe(base, old), safe(base, new)
        if not src.exists() and not dest.exists():
            continue
        snapshots = base.parent.name == "States"
        check(not snapshots or re.fullmatch(r"[a-zA-Z0-9_]+", base.name), "unknown core layout")
        check((not src.exists() or src.is_dir()) and (not dest.exists() or dest.is_dir()),
              "unexpected save path")
        expected = {}
        for file in src.iterdir() if src.exists() else ():
            check(file.is_file() and not file.is_symlink() and file.stat().st_size,
                  "unknown or empty save")
            check(save_kind(KEPT.sub("", file.name), old_path.stem) == ("States" if snapshots else "Saves"),
                  "unexpected save format for directory")
            name = new_path.stem+file.name[len(old_path.stem):]
            safe(dest, name)
            expected[name] = (file, digest(file))
        if expected:
            saves[dest] = expected
        if dest.exists():
            # A target-only save, including one under a different core,
            # cannot be evidence of a completed copy.
            check(set(p.name for p in dest.iterdir()) == set(expected)
                  and all((dest/n).is_file() and digest(dest/n) == sha
                          for n, (_, sha) in expected.items()), "destination save conflict")
        elif expected:
            copies.append(dest)
    for file in (safe(home, name) for home in [state, *players] for name in ("favorites.txt", "recent.txt")):
        if not file.exists():
            continue
        check(file.is_file(), "unexpected reference path")
        raw = file.read_bytes()
        before, after = (b"/storage/roms/"+s.encode() for s in (old, new))
        lines = raw.split(b"\n")
        result = b"\n".join(after+line[len(before):] if line in (before, before+b"\r")
                            else line for line in lines)
        if raw != result:
            changes.append((file, raw, result))
    return game, saves, copies, changes


def relocate(root, old, new, *, apply=False, checkpoint=lambda stage: None):
    game, saves, copies, changes = inspect_move(root, old, new)
    plan = [str(p.relative_to(root)) for p in copies+[p for p, _, _ in changes]]
    if not apply:
        return plan
    # A resumed operation can reuse an exact copy. Never delete the old
    # saves or merge an independently edited destination.
    for dest in saves.keys() - set(copies):
        sync_parents(root, dest)
    for dest in copies:
        profile(root)
        safe(root, dest.relative_to(root).as_posix())
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".bird-rename-") as tmp:
            # Rename the staging directory itself. A disposable wrapper
            # remained on exFAT if the VM stopped after publication.
            staged = Path(tmp)
            for name, (file, sha) in saves[dest].items():
                with (staged/name).open("xb") as out:
                    copy_file(file, out)
                check(digest(staged/name) == sha, "copy failed")
            sync(staged)
            check(game_identity(root, old, new) == game, "game changed")
            publish_copy(root, staged, dest)
        checkpoint("copy")
    # Reconcile only this title and its lists, not the whole card.
    # Include already completed copies and detect new or missing providers.
    if copies:
        check(inspect_move(root, old, new) == (game, saves, [], changes), "move inputs changed")
    if not changes:
        sync(profile(root))  # Retry a failed flush of the last list replacement.
    for file, original, data in changes:
        # Guard the next list individually without rehashing every save
        # once per reference. The card must remain exclusively mounted.
        profile(root)
        check(game_identity(root, old, new) == game, "game changed")
        publish(file, original, data)
        checkpoint("reference")
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("old", help="old path relative to ROMS")
    parser.add_argument("new", help="new path relative to ROMS")
    parser.add_argument("--apply", action="store_true")
    try:
        for path in relocate(**vars(parser.parse_args())):
            print(path)
    except (OSError, ValueError) as error:
        parser.exit(1, f"relocate: {error}\n")
