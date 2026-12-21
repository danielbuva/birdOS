#!/usr/bin/env python3
"""Inventory static systemd dependencies in a SYSTEM tree or SquashFS."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

NEEDED = re.compile(r"\(NEEDED\).*\[(libsystemd\.so(?:\.[^\]]+)?)\]")
IMPORT = re.compile(r"^[ \t]*\d+:.*[ \t]UND[ \t]+(\S+)", re.MULTILINE)
MARKERS = (b"/run/systemd", b"systemctl")
DBUS_DIRS = {f"{base}/dbus-1/{scope}" for base in ("etc", "usr/share")
             for scope in ("services", "system-services")}
UNIT_DIRS = {f"{base}/systemd/{scope}" for base in ("etc", "usr/lib", "lib")
             for scope in ("system", "user")}
UNIT_SUFFIXES = (".service", ".socket", ".target", ".mount", ".automount",
                 ".timer", ".path", ".slice", ".scope", ".device", ".swap")


def read_file(path):
    found = set()
    with path.open("rb") as handle:
        head = handle.read(4)
        data = head
        while True:
            chunk = handle.read(1024 * 1024)
            data += chunk
            found.update(marker for marker in MARKERS if marker in data)
            if not chunk or len(found) == len(MARKERS):
                break
            data = data[-(max(map(len, MARKERS)) - 1):]
    return head == b"\x7fELF", found


def inventory(root, readelf):
    result = dict(libsystemd={}, systemd_imports={}, syslog_imports={},
                  references={marker.decode(): [] for marker in MARKERS},
                  dbus_activation=[], unit_files=[], files=0, bytes=0)
    elfs = []

    def fail(error):
        raise error

    for directory, dirs, files in os.walk(root, onerror=fail, followlinks=False):
        dirs.sort()
        for name in sorted(files):
            path = Path(directory) / name
            rel = path.relative_to(root).as_posix()
            parent = path.parent.relative_to(root).as_posix()
            metadata = path.lstat()
            if not (stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode)):
                continue
            if parent in DBUS_DIRS and name.endswith(".service"):
                result["dbus_activation"].append(rel)
            if any(rel.startswith(base + "/") for base in UNIT_DIRS) and (
                name.endswith(UNIT_SUFFIXES) or (name.endswith(".conf") and parent.endswith(".d"))
            ):
                result["unit_files"].append(rel)
            if not stat.S_ISREG(metadata.st_mode):
                continue
            result["files"] += 1
            result["bytes"] += metadata.st_size
            elf, markers = read_file(path)
            for marker in markers:
                result["references"][marker.decode()].append(rel)
            if elf:
                elfs.append(rel)

    # Force a File: header on every output, even the final single ELF.
    # Batch invocations to avoid one new subprocess per library.
    for i in range(0, len(elfs), 64):
        batch = elfs[i:i + 64]
        if len(batch) == 1:
            batch = batch * 2
        names = ["./" + rel for rel in batch]
        outputs = subprocess.check_output(
            [readelf, "-W", "-d", "--dyn-syms", *names], cwd=root,
            env={**os.environ, "LC_ALL": "C"}, text=True, errors="replace",
        )
        entries = re.split(r"^File: (.*)\n", outputs, flags=re.MULTILINE)
        if entries[1::2] != names:
            raise ValueError("readelf did not enumerate each input ELF")
        for rel, entry in zip(batch, entries[2::2]):
            needed = sorted(set(NEEDED.findall(entry)))
            imports = {symbol.split("@", 1)[0] for symbol in IMPORT.findall(entry)}
            sd = sorted(s for s in imports if re.match(r"sd_(?:pid_)?notify(?:_|$)|sd_journal_", s))
            log = sorted(imports & {"syslog", "vsyslog", "__syslog_chk", "__vsyslog_chk"})
            for section, values in (("libsystemd", needed), ("systemd_imports", sd),
                                    ("syslog_imports", log)):
                if values:
                    result[section][rel] = values
    for collection in (result["dbus_activation"], result["unit_files"], *result["references"].values()):
        collection.sort()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("system", type=Path)
    args = parser.parse_args()
    readelf = shutil.which("readelf") or shutil.which("llvm-readelf")
    if not readelf:
        parser.error("readelf or llvm-readelf is required")
    try:
        source = args.system.resolve(strict=True)
        if source.is_dir():
            result = inventory(source, readelf)
        elif source.is_file():
            with tempfile.TemporaryDirectory(prefix="bird-systemd-") as scratch:
                root = Path(scratch) / "root"
                subprocess.run(["unsquashfs", "-no-progress", "-d", root, source],
                               stdout=subprocess.DEVNULL, check=True)
                result = inventory(root, readelf)
        else:
            raise ValueError("SYSTEM must be a directory or SquashFS image")
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"check-systemd-users: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
