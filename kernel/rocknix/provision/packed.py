#!/usr/bin/env python3
"""A release's bird/ folder as one read-only file, bird.sqfs (docs/BIRD_PACK.md).

usage: packed.py list PACK

make() is the last step of a build: it packs bird/ and removes the folder. The
menu's background goes beside the pack, because every start reads the pack and
nothing at a start needs the background's bytes. The manifest then has one
"file" row for each of the two, and a "packed" row for every file inside.

Building and signing need squashfs-tools. Where the host has none (the Mac),
they come from the volume of the running build. The handheld never opens a
pack here: the signed digest covers it.
"""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile

PACK = "bird.sqfs"
PICTURE = "launcher-base.xrgb"
IMAGE = "bird-source:2025.02.21"
EPOCH = "1767225600"  # 2026-01-01 UTC, as the early archive.
# One processor and a fixed order: the same files give the same bytes. BIRD is
# FAT, where every file may be run, so every file in the pack may be, too.
FLAGS = ("-noappend -no-progress -quiet -no-xattrs -all-root -no-exports -processors 1 -comp zstd "
         "-Xcompression-level 19 -b 128K "
         "-mkfs-time {0} -all-time {0} -root-time {0}").format(EPOCH).split()


def tool(name, folder, *args):
    """Run one of squashfs-tools in folder, whose files are named without a path."""
    if shutil.which(name):
        command = [name]
    elif os.environ.get("BIRD_SOURCE_VOLUME"):
        command = ["docker", "run", "--rm", "--network", "none", "--user", f"{os.getuid()}:{os.getgid()}",
                   "-v", os.environ["BIRD_SOURCE_VOLUME"] + ":/work:ro", "-v", f"{Path(folder).resolve()}:/pack", "-w", "/pack",
                   IMAGE, "/work/root/host/bin/" + name]
    else:
        raise ValueError(f"{name} is missing: install squashfs-tools or name the build's BIRD_SOURCE_VOLUME")
    done = subprocess.run(command + list(args), cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if done.returncode:
        raise ValueError(f"{name}: {done.stdout.strip()[-400:]}")
    return done.stdout


def make(card, rows, record):
    """Replace card/bird by the pack and rewrite its rows. record(path) is (size, sha256)."""
    bird = card/"bird"
    inside = [r for r in rows if r[0] == "file" and r[1].startswith("bird/")]
    names = {r[1][5:] for r in inside}
    if PICTURE not in names or len(names) != len(inside) or any(r[0] == "packed" for r in rows):
        raise ValueError("unexpected files for the pack")
    if names != {p.relative_to(bird).as_posix() for p in bird.rglob("*") if not p.is_dir()}:
        raise ValueError("bird/ differs from the manifest")
    os.replace(bird/PICTURE, card/PICTURE)
    (bird/PICTURE).touch()  # The place the start puts the real one over.
    with tempfile.TemporaryDirectory(dir=card.parent) as folder:
        os.replace(bird, Path(folder)/"bird")
        for path in (Path(folder)/"bird", *(Path(folder)/"bird").rglob("*")):
            path.chmod(0o755)
        tool("mksquashfs", folder, "bird", PACK, *FLAGS)
        os.replace(Path(folder)/PACK, card/PACK)
    (card/PACK).chmod(0o644)
    for row in inside:
        if row[1] == "bird/" + PICTURE:
            row[1] = PICTURE
        else:
            row[0] = "packed"
    size, sha = record(card/PACK)
    rows.append(["file", PACK, "644", str(size), sha])


def contents(pack):
    """Every file in a pack by its bird/ name. Refuses anything but plain files and folders."""
    with tempfile.TemporaryDirectory() as folder:
        shutil.copyfile(pack, Path(folder)/PACK)
        for line in tool("unsquashfs", folder, "-lln", PACK).splitlines():
            kind = line[:10]
            if len(kind) == 10 and kind[0] in "dlbcpsS-" and set(kind[1:]) <= set("rwxsStT-"):
                if kind not in ("drwxr-xr-x", "-rwxr-xr-x"):
                    raise ValueError(f"unexpected file in the pack: {line}")
        tool("unsquashfs", folder, "-quiet", "-no-progress", "-no-xattrs", "-strict-errors", "-processors", "1",
             "-d", "out", PACK)
        found = {}
        for path in sorted((Path(folder)/"out").rglob("*")):
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode):
                raise ValueError(f"unexpected file in the pack: {path.name}")
            found["bird/" + path.relative_to(Path(folder)/"out").as_posix()] = path.read_bytes()
        return found


def check(pack, rows, digest):
    """The contents, after comparing them with the manifest's rows in both directions."""
    listed = {r[1]: (int(r[3]), r[4]) for r in rows if r[0] == "packed"}
    found = contents(pack)
    if found.pop("bird/" + PICTURE, None) != b"":
        raise ValueError("the pack has no place for the background")
    if {name: (len(body), digest(body)) for name, body in found.items()} != listed:
        raise ValueError("the pack differs from its manifest")
    return found


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "list":
        sys.exit(__doc__)
    for name, body in contents(Path(sys.argv[2])).items():
        print(len(body), name)
