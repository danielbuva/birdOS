#!/usr/bin/env python3
"""Derive the local core/MPV split fixture in the pinned Linux builder only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import components

SOURCE = "5b3c58214717e545173cd00cc2e0d048a8a0b7bc949790a01d5296d3a48af83a"
EPOCH = 1782889443


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory(folder):
    rows = subprocess.check_output(["/usr/local/libexec/inventory-rootfs.py", folder],
                                   text=True).splitlines()[1:]
    return {r[0]: r[1:] for r in (line.split("\t") for line in rows)}


def run(*cmd):
    subprocess.run(cmd, check=True)


def providers():
    files = {"usr/bin/mpv": "mpv"}
    for pack in json.loads(components.CATALOG.read_bytes())["packs"]:
        if pack.startswith("core-"):
            core = pack[5:].replace("-", "_")
            if not re.fullmatch("[a-z0-9_]+", core):
                raise ValueError("unsupported core name")
            for ext in ("so", "info"):
                files[f"usr/lib/libretro/{core}_libretro.{ext}"] = pack
    return files


def derive(source, output, release, options):
    if digest(source) != SOURCE or not re.fullmatch(r"v6\.23-[A-Za-z0-9-]+", release):
        raise ValueError("expected pinned Tier 1 source and versioned trial release")
    selected, packs = components.resolve(options)
    files = providers()
    if not set(packs) <= set(files.values()):
        raise ValueError("trial only routes RetroArch and MPV")
    output.mkdir()
    with tempfile.TemporaryDirectory() as d:
        work = Path(d)
        tree, check = work/"root", work/"check"
        run("unsquashfs", "-no-progress", "-d", tree, source)
        original = inventory(tree)
        # Pack the exact upstream bytes before replacing only the executable
        # and metadata leaves. Keep the wrapper and direct core paths identical.
        if packs:
            run(sys.executable, "-B", "/repo/configurator/build-packs.py",
                "--release", release, "--system-root", tree, "--out", work/"packs",
                "--only", *packs)
            components.assemble(work/"packs", output/"selection", release, selected)
        else:
            (output/"selection/packs").mkdir(parents=True)
            (output/"selection/components.json").write_text(json.dumps(
                dict(schema=1, release=release, options=[], packs=[]))+"\n")
        for path, pack in files.items():
            leaf = tree/path
            if not leaf.is_file() or leaf.is_symlink():
                raise ValueError(f"unexpected provider leaf {path}")
            if pack in packs:
                packed = output/"selection/packs"/(pack+".birdpack")
                content = subprocess.check_output(["unsquashfs", "-cat", packed, path])
                if hashlib.sha256(content).hexdigest() != digest(leaf):
                    raise ValueError(f"pack does not supply {path}")
            leaf.unlink()
            leaf.symlink_to(f"/run/bird/packs/{pack}/{path}")
            os.utime(leaf, (EPOCH, EPOCH), follow_symlinks=False)
        for folder in {Path(p).parent for p in files}:
            stamp = int(original[str(folder)][4])
            os.utime(tree/folder, ns=(stamp, stamp))
        # Disable the upstream default at its source as well as in the seed.
        shadow = tree/"usr/cache/shadow"
        if shadow.is_symlink() or not shadow.is_file():
            raise ValueError("unexpected default account file")
        rows = [line.split(":") for line in shadow.read_text().splitlines()]
        if [r[0] for r in rows].count("root") != 1 or any(len(r) != 9 for r in rows):
            raise ValueError("unexpected account layout")
        for row in rows:
            if row[0] == "root":
                row[1] = "*"
            elif not row[1].startswith(("!", "*")):
                raise ValueError("unexpected active provider account")
        shadow.write_text("".join(":".join(row)+"\n" for row in rows))
        os.utime(shadow, (EPOCH, EPOCH))
        expected = inventory(tree)
        diff = {k for k in original.keys() | expected.keys() if original.get(k) != expected.get(k)}
        if diff != set(files) | {"usr/cache/shadow"}:
            raise ValueError(f"unexpected SYSTEM delta: {diff ^ (set(files) | {'usr/cache/shadow'})}")
        system = work/"SYSTEM"
        run("mksquashfs", tree, system, "-noappend", "-no-progress", "-processors", "1",
            "-no-xattrs", "-comp", "zstd", "-Xcompression-level", "19", "-b", "131072",
            "-mkfs-time", str(EPOCH))
        run("unsquashfs", "-no-progress", "-d", check, system)
        if inventory(check) != expected:
            raise ValueError("split SYSTEM failed complete inventory readback")
        if digest(system) != components.SPLIT_SHA:
            raise ValueError("split SYSTEM differs from the reproducible build")
        shutil.copyfile(system, output/"SYSTEM")
        if digest(output/"SYSTEM") != digest(system):
            raise ValueError("split SYSTEM copy failed")
        print("Verified split SYSTEM", system.stat().st_size, digest(system), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("release")
    parser.add_argument("options", nargs="*")
    derive(**vars(parser.parse_args()))
