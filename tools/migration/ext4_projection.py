#!/usr/bin/env python3
"""Read-only ext4 data projection for small, simulated regular images (Linux).

Uses e2fsck -fn and debugfs without -w on a private verified copy. No device
enumeration, mounts, production images or writes to the supplied image.
Only regular files and safe directories are published; symlinks and specials
are inventoried as metadata, never followed.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile


MAX_SIZE = 512 * 1024 * 1024
MAX_ENTRIES = 100_000


class Ext4ProjectionError(RuntimeError):
    """Cannot establish a read-only, verified ext4 projection."""


def _identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def _hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _fd_hash(fd):
    with os.fdopen(os.dup(fd), "rb") as stream:
        stream.seek(0)
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _open_source(image):
    if sys.platform != "linux" or not hasattr(os, "O_NOFOLLOW"):
        raise Ext4ProjectionError("this prototype requires Linux")
    try:
        if not stat.S_ISREG(image.lstat().st_mode):
            raise Ext4ProjectionError("input must be a regular simulated image, not a symlink or device")
        absolute = image.resolve(strict=True)
        if any(Path(base) == absolute or Path(base) in absolute.parents
               for base in ("/dev", "/proc", "/sys")):
            raise Ext4ProjectionError("device and kernel pseudo-filesystem paths are not supported")
        return os.open(image, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise Ext4ProjectionError(f"cannot open regular simulated image: {exc}") from exc


def _run(args, cwd):
    try:
        return subprocess.run(
            args, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, check=False, timeout=90,
            env=dict(os.environ, LC_ALL="C", TMPDIR=str(cwd)))
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Ext4ProjectionError(f"read-only ext4 tool failed: {Path(args[0]).name}: {exc}") from exc


def _text(data):
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Ext4ProjectionError("debugfs inventory is not unambiguous UTF-8; retain the original") from exc


def _debugfs_messages(stderr, allow_ownership=False):
    warnings = []
    for line in _text(stderr).splitlines():
        if re.fullmatch(r"debugfs [0-9].*", line):
            continue
        if allow_ownership and re.fullmatch(
                r"rdump: (Invalid argument|Operation not permitted|Permission denied) while changing ownership of .+",
                line):
            warnings.append(line)
            continue
        if line:
            raise Ext4ProjectionError("debugfs reported an incomplete or unsupported operation: " + line)
    return warnings


def _read_inventory(debugfs, copy, private):
    """List by validated numeric directory inode; never interpolate a filename."""
    pending = [(2, PurePosixPath("."))]
    visited = set()
    records = {}
    while pending:
        inode, parent = pending.pop()
        if inode in visited:
            raise Ext4ProjectionError("directory inventory is not a tree")
        visited.add(inode)
        if type(inode) is not int or inode <= 0:
            raise Ext4ProjectionError("invalid inode in debugfs inventory")
        result = _run([debugfs, "-R", f"ls -p <{inode}>", str(copy)], private)
        _debugfs_messages(result.stderr)
        if result.returncode != 0:
            raise Ext4ProjectionError("debugfs directory listing failed")
        names = set()
        seen_self = False
        for line in _text(result.stdout).rstrip("\n").splitlines():
            # debugfs lists unallocated directory slots (not real entries).
            if line == "/0/000000/0/0//0/":
                continue
            fields = line.split("/")
            if len(fields) != 8 or fields[0] or fields[-1]:
                raise Ext4ProjectionError("debugfs listing could not be parsed without ambiguity")
            _, ino, mode, uid, gid, name, size, _ = fields
            try:
                ino, mode, uid, gid = int(ino), int(mode, 8), int(uid), int(gid)
                count = int(size) if size else None
            except ValueError as exc:
                raise Ext4ProjectionError("debugfs listing omitted usable metadata") from exc
            if ino <= 0 or uid < 0 or gid < 0 or (count is not None and count < 0):
                raise Ext4ProjectionError("debugfs listing omitted usable metadata")
            if name == ".":
                seen_self = ino == inode and stat.S_ISDIR(mode)
                continue
            if name == "..":
                continue
            if not name or "\x00" in name or name in names:
                raise Ext4ProjectionError("debugfs listing contains ambiguous names")
            names.add(name)
            path = parent / name
            relative = path.as_posix()
            file_type = stat.S_IFMT(mode)
            kind = {stat.S_IFDIR: "directory", stat.S_IFREG: "file",
                    stat.S_IFLNK: "symlink", stat.S_IFIFO: "fifo",
                    stat.S_IFSOCK: "socket", stat.S_IFCHR: "character_device",
                    stat.S_IFBLK: "block_device"}.get(file_type, "special")
            if kind == "file" and count is None:
                raise Ext4ProjectionError("debugfs regular file size is unavailable")
            records[relative] = {"path": relative, "kind": kind, "inode": ino,
                                 "mode": format(mode & 0o7777, "04o"),
                                 "uid": uid, "gid": gid, "size": count}
            if kind == "directory":
                pending.append((ino, path))
            if len(records) > MAX_ENTRIES:
                raise Ext4ProjectionError("image inventory exceeds the prototype entry limit")
        if not seen_self:
            raise Ext4ProjectionError("debugfs directory listing missing self entry")
    return records


def _inventory_projection(tree, records):
    """Verify rdump file types/sizes against source; strip links from output."""
    found = set()
    # rdump may preserve restrictive permissions, including the root's mode.
    # Keep the private parent at 0700 and normalize projection modes only.
    tree.chmod(0o700)
    pending = [tree]
    while pending:
        parent = pending.pop()
        for path in parent.iterdir():
            relative = path.relative_to(tree).as_posix()
            row = records.get(relative)
            if row is None:
                raise Ext4ProjectionError("rdump emitted an entry not present in source inventory")
            info = path.lstat()
            kind = row["kind"]
            found.add(relative)
            if kind == "directory" and stat.S_ISDIR(info.st_mode):
                path.chmod(0o700)
                pending.append(path)
            elif kind == "file" and stat.S_ISREG(info.st_mode):
                if info.st_size != row["size"]:
                    raise Ext4ProjectionError("rdump regular file size differs from source inventory")
                path.chmod(0o600)
                row["sha256"] = _hash(path)
            elif kind == "symlink" and stat.S_ISLNK(info.st_mode):
                row["link_target"] = os.readlink(path)
                path.unlink()
            elif kind not in {"directory", "file", "symlink"} and not (
                    stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)
                    or stat.S_ISLNK(info.st_mode)):
                # Unprivileged debugfs commonly omits these. Never publish
                # actual special files even if a tool supplied one.
                path.unlink()
            else:
                raise Ext4ProjectionError("rdump entry type differs from source inventory")
    missing = [r["path"] for r in records.values()
               if r["kind"] in {"file", "directory", "symlink"} and r["path"] not in found]
    if missing:
        raise Ext4ProjectionError("rdump omitted an inventoried file, directory or symlink")
    for row in records.values():
        row["projected"] = row["kind"] in {"file", "directory"}


def _publish_new(source, destination):
    # Linux renameat2(RENAME_NOREPLACE) avoids replacing even an empty
    # existing output directory if it appears after the preflight.
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as exc:
        raise Ext4ProjectionError("non-overwriting directory publication is unavailable") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p,
                       ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def project_ext4(image, destination):
    """Project a clean standalone ext4 volume image into a new directory."""
    image, destination = Path(image), Path(destination)
    debugfs, e2fsck, blkid = (shutil.which(n) for n in ("debugfs", "e2fsck", "blkid"))
    if not all((debugfs, e2fsck, blkid)):
        raise Ext4ProjectionError("debugfs, e2fsck and blkid are required on PATH")
    try:
        parent = destination.parent.resolve(strict=True)
        if any(Path(base) == parent or Path(base) in parent.parents
               for base in ("/dev", "/proc", "/sys")):
            raise Ext4ProjectionError("device and kernel pseudo-filesystem paths are not supported")
        if os.path.lexists(destination):
            raise Ext4ProjectionError("destination must be new")
    except OSError as exc:
        raise Ext4ProjectionError(f"invalid destination: {exc}") from exc
    fd = _open_source(image)
    try:
        initial = os.fstat(fd)
        if not stat.S_ISREG(initial.st_mode) or not 0 < initial.st_size <= MAX_SIZE:
            raise Ext4ProjectionError("input must be a regular simulated image within the 512 MiB limit")
        with tempfile.TemporaryDirectory(prefix=".bird-ext4-", dir=destination.parent.resolve()) as name:
            private = Path(name).resolve()
            copy = private / "verified-copy.img"
            sha = _fd_hash(fd)
            with os.fdopen(os.dup(fd), "rb") as source, copy.open("xb") as target:
                source.seek(0)
                shutil.copyfileobj(source, target)
            if initial.st_size != copy.stat().st_size or sha != _hash(copy):
                raise Ext4ProjectionError("private copy differs from source image")
            if _identity(initial) != _identity(os.fstat(fd)):
                raise Ext4ProjectionError("source changed while copying")
            result = _run([blkid, "-p", "-s", "TYPE", "-o", "value", str(copy)], private)
            if result.returncode != 0 or result.stdout.strip() != b"ext4":
                raise Ext4ProjectionError("image is not an identified standalone ext4 filesystem")
            check = _run([e2fsck, "-fn", str(copy)], private)
            if check.returncode != 0:
                raise Ext4ProjectionError(
                    f"e2fsck -fn did not establish a clean filesystem (exit {check.returncode}); retain image")
            records = _read_inventory(debugfs, copy, private)
            tree = private / "projection"
            tree.mkdir(mode=0o700)
            dump = _run([debugfs, "-R", "rdump / .", str(copy)], tree)
            warnings = _debugfs_messages(dump.stderr, allow_ownership=True)
            if dump.returncode != 0:
                raise Ext4ProjectionError("debugfs extraction failed")
            _inventory_projection(tree, records)
            if _hash(copy) != sha:
                raise Ext4ProjectionError("private image changed during read-only tools")
            if (_fd_hash(fd) != sha or _identity(initial) != _identity(os.fstat(fd))
                    or _identity(initial) != _identity(image.lstat())):
                raise Ext4ProjectionError("original image changed during inspection; no projection published")
            # New output only. This is a local directory copy, not a disk image.
            # Rename is used only inside the explicitly selected parent directory.
            if os.path.lexists(destination):
                raise Ext4ProjectionError("destination already exists")
            _publish_new(tree, destination)
            return {"schema": 1, "filesystem": "ext4", "image_sha256": sha,
                    "image_size_bytes": initial.st_size, "fsck": "clean",
                    "source_unchanged": True, "records": sorted(records.values(), key=lambda r: r["path"]),
                    "metadata_warnings": warnings, "limitations": [
                        "Projected file/dir modes normalized to 0600/0700; source uid/gid/modes recorded, not restored.",
                        "No special files or symlinks published; link targets recorded without following.",
                        "Extended attributes, ACLs, hard-link identity and exact timestamps are not promised."]}
    except OSError as exc:
        raise Ext4ProjectionError(f"read-only projection did not finish: {exc}") from exc
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(project_ext4(args.image, args.destination), indent=2, ensure_ascii=False))
    except Ext4ProjectionError as exc:
        parser.exit(1, f"ext4-projection: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
