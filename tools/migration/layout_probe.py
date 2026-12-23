#!/usr/bin/env python3
"""Read-only layout inventory for regular simulated card image files (Linux).

No device enumeration, mounts, image writes, firmware inference or flashing.
Uses the util-linux sfdisk and blkid probes, rather than parsing disk structures.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import shutil
import stat
import subprocess
import sys


class LayoutProbeError(RuntimeError):
    """The image cannot be safely inspected in this environment."""


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            info.st_ctime_ns)


def _run(args, fd):
    try:
        return subprocess.run(
            args, pass_fds=(fd,), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", timeout=30,
            env=dict(os.environ, LC_ALL="C"), check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise LayoutProbeError(f"read-only probe failed: {Path(args[0]).name}: {exc}") from exc


def _fs_probe(program, path, fd, offset, size):
    result = _run([program, "-p", "-o", "export", "-O", str(offset),
                   "-S", str(size), path], fd)
    # blkid --probe uses 2 for no matching signature and 8 for ambivalence.
    if result.returncode == 8:
        return {"status": "ambiguous", "type": None, "label": None}
    if result.returncode == 2:
        return {"status": "unrecognized", "type": None, "label": None}
    if result.returncode != 0:
        raise LayoutProbeError(f"blkid read-only probe exited {result.returncode}")
    fields = {}
    for line in result.stdout.splitlines():
        name, sep, value = line.partition("=")
        if sep and name in {"TYPE", "LABEL", "USAGE", "VERSION", "PTTYPE", "UUID"}:
            fields[name] = value
    return {"status": "identified" if fields.get("TYPE") else "unrecognized",
            "type": fields.get("TYPE"), "label": fields.get("LABEL"),
            "usage": fields.get("USAGE"), "version": fields.get("VERSION"),
            "uuid": fields.get("UUID"),
            "partition_table_hint": fields.get("PTTYPE")}


def _table_probe(program, path, fd):
    result = _run([program, "--json", path], fd)
    if result.returncode == 1 and "does not contain a recognized partition table" in result.stderr:
        return None
    if result.returncode != 0:
        raise LayoutProbeError(f"sfdisk JSON probe exited {result.returncode}")
    try:
        table = json.loads(result.stdout)["partitiontable"]
    except (ValueError, KeyError, TypeError) as exc:
        raise LayoutProbeError("sfdisk did not return a recognized JSON table") from exc
    if not isinstance(table, dict):
        raise LayoutProbeError("sfdisk did not return a recognized JSON table")
    return table


def _layout_for_fd(fd, size, sfdisk, blkid):
    path = f"/proc/self/fd/{fd}"
    if not os.path.exists(path):
        raise LayoutProbeError("regular-image probing requires Linux procfs and inherited descriptors")
    table = _table_probe(sfdisk, path, fd)
    whole = _fs_probe(blkid, path, fd, 0, size)
    report = {"schema": 1, "size_bytes": size, "status": "unknown",
              "firmware": "unknown", "partition_table": None,
              "partitions": [], "whole_image": whole, "notes": []}

    def note(message):
        report["notes"].append(message)

    if table is None or not table.get("partitions"):
        # An ordinary FAT boot sector may look like an empty DOS table to
        # sfdisk. blkid's positive whole-filesystem result disambiguates it.
        if (whole["status"] == "identified" and whole.get("usage") == "filesystem"
                and not whole.get("partition_table_hint")):
            report["status"] = "single_filesystem"
            if table:
                note("Empty apparent table ignored because a whole-image filesystem was identified.")
        elif whole["status"] == "ambiguous" or (whole["status"] == "identified" and table):
            report["status"] = "ambiguous"
            note("Whole-image signatures do not establish a single layout.")
        elif whole["status"] == "identified":
            note("Whole-image signature is not a supported filesystem; no layout inferred.")
        elif table and table.get("label") in {"dos", "gpt"}:
            report["partition_table"] = "mbr" if table["label"] == "dos" else "gpt"
            report["status"] = "empty_partition_table"
        else:
            note("No supported partition layout or whole-image filesystem was identified.")
        return report

    label = table.get("label")
    if label not in {"dos", "gpt"}:
        note("Partition table is not one of the supported MBR/GPT layouts.")
        return report
    sector = table.get("sectorsize")
    parts = table["partitions"]
    if table.get("unit") != "sectors" or type(sector) is not int or sector <= 0:
        raise LayoutProbeError("sfdisk omitted usable partition geometry")
    if not isinstance(parts, list) or any(not isinstance(part, dict) for part in parts):
        raise LayoutProbeError("sfdisk did not report usable partition records")
    report["partition_table"] = "mbr" if label == "dos" else "gpt"
    report["sector_size_bytes"] = sector
    report["status"] = "partitioned"
    if whole["status"] in {"identified", "ambiguous"}:
        report["status"] = "ambiguous"
        note("A nonempty partition table and whole-image filesystem signatures coexist.")

    for index, part in enumerate(parts, 1):
        start, count = part.get("start"), part.get("size")
        ptype = part.get("type")
        # sfdisk can omit unused MBR entries. Preserve the actual number
        # from its inherited-descriptor node name, not our record index.
        node = part.get("node")
        match = re.fullmatch(re.escape(path) + r"p([1-9][0-9]*)", node or "")
        number = int(match.group(1)) if match else None
        row = {"index": index, "partition_number": number, "start_sector": start, "sectors": count,
               "partition_type": ptype, "partition_name": part.get("name"),
               "offset_bytes": None, "size_bytes": None, "filesystem": None}
        report["partitions"].append(row)
        if type(start) is not int or type(count) is not int or start < 0 or count <= 0:
            report["status"] = "ambiguous"
            note(f"Partition record {index} has unusable geometry; not probed.")
            continue
        offset, extent = start * sector, count * sector
        row.update(offset_bytes=offset, size_bytes=extent)
        if offset + extent > size:
            report["status"] = "ambiguous"
            note(f"Partition record {index} is outside the image; not probed.")
            continue
        # MBR extended entries describe containers, not data filesystems.
        if label == "dos" and str(ptype).lower().lstrip("0") in {"5", "f", "85"}:
            row["filesystem"] = {"status": "container", "type": None, "label": None}
            continue
        if whole["status"] in {"identified", "ambiguous"}:
            continue
        row["filesystem"] = _fs_probe(blkid, path, fd, offset, extent)
        if row["filesystem"]["status"] == "ambiguous":
            report["status"] = "ambiguous"
            note(f"Partition record {index} has ambiguous filesystem signatures.")
    return report


def probe_image(image):
    """Return a layout inventory for a single regular file. Never write it."""
    sfdisk, blkid = (shutil.which(name) for name in ("sfdisk", "blkid"))
    if not sfdisk or not blkid:
        raise LayoutProbeError("sfdisk and blkid from util-linux must be available on PATH")
    if sys.platform != "linux" or not hasattr(os, "O_NOFOLLOW"):
        raise LayoutProbeError("this image-only prototype requires Linux")
    image = Path(image)
    try:
        if not stat.S_ISREG(image.lstat().st_mode):
            raise LayoutProbeError("input must be a regular image file, not a special file or symlink")
        absolute = image.resolve(strict=True)
        if any(Path(base) == absolute or Path(base) in absolute.parents
               for base in ("/dev", "/proc", "/sys")):
            raise LayoutProbeError("device and kernel pseudo-filesystem paths are not supported")
        fd = os.open(image, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise LayoutProbeError(f"cannot open regular image file: {exc}") from exc
    try:
        initial = os.fstat(fd)
        if not stat.S_ISREG(initial.st_mode):
            raise LayoutProbeError("input must be a regular image file")
        if initial.st_size <= 0:
            raise LayoutProbeError("image file is empty")
        report = _layout_for_fd(fd, initial.st_size, sfdisk, blkid)
        if _identity(initial) != _identity(os.fstat(fd)):
            raise LayoutProbeError("image changed during inspection; nothing was written")
        return report
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="ordinary simulated image file (not a device)")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(probe_image(args.image), indent=2, ensure_ascii=False))
    except LayoutProbeError as exc:
        parser.exit(1, f"layout-probe: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
