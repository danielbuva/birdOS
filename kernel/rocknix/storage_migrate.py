#!/usr/bin/env python3
"""Reclaim only known redundant assets in a NEW copy of offline STORAGE."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from storage_seed import ENV, HERE, SIZE, digest, usage


def debug(image, command, write=False):
    result = subprocess.run(["debugfs", *(["-w"] if write else []), "-R", command, image],
                            env=ENV, check=True, text=True, capture_output=True)
    if result.stderr.splitlines()[1:]:
        if not write and "File not found" in result.stderr:
            return ""
        raise ValueError(result.stderr)
    return result.stdout


def migrate(source, output):
    if source.is_symlink() or not source.is_file() or source.stat().st_size != SIZE:
        raise ValueError("expected offline 256 MiB regular file")
    before = digest(source)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        copy = Path(work) / "candidate"
        shutil.copyfile(source, copy)
        copy.chmod(0o600)
        if digest(copy) != before:
            raise ValueError("backup changed during copy")

        def verify():
            subprocess.run(["e2fsck", "-fn", copy], env=ENV, check=True,
                           stdout=subprocess.DEVNULL)
            if "Type: regular" not in debug(copy, "stat /.config/system/configs/system.cfg"):
                raise ValueError("missing system settings")

        verify()
        count = 0
        for row in (HERE/"storage-redundant.sha256").read_text().splitlines():
            expected, name = row.split("  ", 1)
            path = "/.config/" + name
            if not all("Type: directory" in debug(copy, f"stat {parent}")
                       for parent in Path(path).parents):
                continue
            info = debug(copy, "stat " + path)
            if "Type: regular" not in info or "Links: 1 " not in info:
                continue
            with tempfile.TemporaryFile() as data:
                subprocess.run(["debugfs", "-R", "cat " + path, copy], env=ENV,
                               check=True, stdout=data, stderr=subprocess.DEVNULL)
                data.seek(0)
                if hashlib.sha256(data.read()).hexdigest() != expected:
                    continue
            debug(copy, "rm " + path, True)
            if debug(copy, "stat " + path):
                raise ValueError("asset removal failed")
            count += 1
        verify()
        if digest(source) != before:
            raise ValueError("original changed")
        os.link(copy, output)
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print("Reclaimed files", migrate(args.backup, args.output))
    print(usage(args.output))
