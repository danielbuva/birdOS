#!/usr/bin/env python3
"""Opt-in TF2 content for the running trial. No startup hook."""
import argparse
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import uuid

DATA = Path("/storage/bird-data")
MOUNT = Path("/run/bird-tf2")
DEVICE = "/dev/mmcblk1p1"
INDEX = Path("/flash/bird/bird-library-index.py")


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def mark(root):
    check(root.is_dir() and not root.is_symlink() and not (root/"Bird").is_symlink(),
          "expected a data directory")
    check(not (root/"Bird/layout").exists() and not (root/"Bird/runtime").exists(),
          "refusing an OS volume")
    check((root/"ROMS").is_dir() or (root/"MEDIA").is_dir(), "create ROMS or MEDIA first")
    (root/"Bird").mkdir(exist_ok=True)
    with (root/"Bird/library-id").open("x") as out:
        out.write("bird-tf2-v1 "+uuid.uuid4().hex+"\n")
        out.flush()
        os.fsync(out.fileno())


def plan(catalog, root, data):
    marker = root/"Bird/library-id"
    check(marker.is_file() and not marker.is_symlink() and marker.stat().st_size < 80,
          "missing TF2 library identity")
    match = re.fullmatch(r"bird-tf2-v1 ([0-9a-f]{32})\n", marker.read_text())
    check(match, "invalid TF2 identity")
    group = "TF2-"+match.group(1)
    paths = [("ROMS", item.directory, "roms") for item in catalog.SYSTEMS
             if item.launcher == "RETROARCH"]
    paths += [("MEDIA", item.directory, "media") for item in catalog.MEDIA_KINDS
              if item.launcher == "MPV"]
    for public, directory, app in paths:
        source = root/public/directory
        if source.is_dir() and not source.is_symlink():
            dest = data/public/directory/group
            yield source, dest, data.parent/app/directory/group


def mounted():
    return {fields[1]:fields[0] for fields in
            (line.split() for line in Path("/proc/mounts").read_text().splitlines())}


def run(*cmd):
    subprocess.run(cmd, check=True)


def detach():
    # Never unmount a filesystem just because its folder has a reserved name.
    mounts = mounted()
    check(mounts.get(str(MOUNT)) == DEVICE, "no attached TF2 library")
    for path, source in mounts.items():
        if source == DEVICE and re.fullmatch(
                r"/storage/(bird-data/(ROMS|MEDIA)|roms|media)/[^/]+/TF2-[a-f0-9]{32}", path):
            if mounted().get(path) == DEVICE:
                run("umount", path)
    run("umount", MOUNT)


def attach(catalog):
    node = Path("/sys/class/block/mmcblk1p1")
    check(node.exists() and "4022000.mmc" in node.resolve().parts, "TF2 partition unavailable")
    mounts = mounted()
    check(DEVICE not in mounts.values() and str(MOUNT) not in mounts, "already mounted")
    MOUNT.mkdir(exist_ok=True)
    run("mount", "-t", "exfat", "-o", "ro,nodev,nosuid,noexec,noatime", DEVICE, MOUNT)
    try:
        views = list(plan(catalog, MOUNT, DATA))
        check(views, "no supported folders")
        for source, dest, app in views:
            dest.mkdir(parents=True, exist_ok=True)
            check(not any(dest.iterdir()) and os.path.samefile(dest, app),
                  "TF2 destination occupied or missing application bind")
            for target in (dest, app):
                # A shared mount may propagate the first bind.
                if os.path.samefile(source, target):
                    continue
                run("mount", "--bind", source, target)
                check(os.path.samefile(source, target), "incorrect bind")
    except BaseException:
        detach()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--mark", type=Path)
    group.add_argument("--attach", action="store_true")
    group.add_argument("--detach", action="store_true")
    args = parser.parse_args()
    if args.mark:
        mark(args.mark)
        return
    check(Path("/run/bird/application-contract-ready").exists()
          and not list(Path("/run/bird").glob("content-runner-*.state")), "requires idle menu")
    check((DATA/"Bird/state/save-profile").read_text() == "bird-saves-v1\n", "requires TF1 saves")
    check(mounted().get(str(DATA), "").startswith("/dev/mmcblk0p"), "missing TF1")
    (DATA/"Bird/library").mkdir(exist_ok=True)
    index = runpy.run_path(str(INDEX))
    lock = index["acquire_lock"](index["Paths"](DATA, None))
    check(lock, "index busy")
    with lock:
        if args.attach:
            attach(index["CATALOG"])
        else:
            detach()
    run(sys.executable, "-B", INDEX, "--no-normalize", "--force", DATA)
    print("Reload with B on the main page.")


if __name__ == "__main__":
    main()
