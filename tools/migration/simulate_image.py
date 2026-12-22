#!/usr/bin/env python3
"""Run the migration engine on ordinary single-FAT-filesystem image files.

This is a disposable host simulation, not a flasher: no block-device
access, mounts, partitioned images, or production seed authentication.
Only a verified new regular-file result is published; input files are
opened read-only and never passed to filesystem tools.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

CHUNK = 1024 * 1024
# Keep this strictly a small simulation. Real card image handling has a
# separate, not-yet-implemented device/partition and authentication boundary.
MAX_IMAGE_BYTES = 512 * 1024 * 1024
CLI = Path(__file__).resolve().with_name("migrate.py")


class SimulationError(RuntimeError):
    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = report


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _image(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise SimulationError(f"only regular-file image inputs are supported: {path}")
    if not 0 < info.st_size <= MAX_IMAGE_BYTES:
        raise SimulationError("the simulation needs a nonempty image of at most 512 MiB")
    return path.resolve(), _identity(info)


def _read(path, expected_identity, output=None):
    digest = hashlib.sha256()
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or _identity(opened) != expected_identity:
            raise SimulationError(f"image changed before reading: {path}")
        while data := stream.read(CHUNK):
            digest.update(data)
            if output is not None:
                output.write(data)
        if _identity(os.fstat(stream.fileno())) != expected_identity:
            raise SimulationError(f"image changed while reading: {path}")
    if _identity(path.lstat()) != expected_identity:
        raise SimulationError(f"image changed during reading: {path}")
    return digest.hexdigest()


def _copy_image(source, identity, expected, destination):
    with destination.open("xb") as stream:
        actual = _read(source, identity, stream)
        stream.flush()
        os.fsync(stream.fileno())
    if actual != expected or _digest(destination) != expected:
        raise SimulationError("private image copy did not match source bytes")


def _digest(path):
    _, identity = _image(path)
    return _read(path, identity)


def _run(*args):
    try:
        return subprocess.run(
            [str(arg) for arg in args], check=True, capture_output=True,
            text=True, stdin=subprocess.DEVNULL, timeout=180
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise SimulationError(f"{Path(str(args[0])).name} failed: {detail}") from exc
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SimulationError(f"could not run {Path(str(args[0])).name}: {exc}") from exc


def _migrate(cli, *args):
    return json.loads(_run(sys.executable, cli, *args))


def _clean(image):
    _run("fsck.fat", "-n", image)


def _project(image, tree):
    tree.mkdir()
    _run("mcopy", "-s", "-m", "-i", image, "::/", tree)


def _tree(root):
    """Return a sorted relative directory inventory and regular-file hashes."""
    files = {}
    directories = set()
    for path in sorted(root.rglob("*")):
        mode = path.lstat().st_mode
        relative = path.relative_to(root).as_posix()
        if stat.S_ISDIR(mode):
            directories.add(relative)
        elif stat.S_ISREG(mode):
            with path.open("rb") as stream:
                files[relative] = (path.stat().st_size,
                                   hashlib.file_digest(stream, "sha256").hexdigest())
        else:
            raise SimulationError("only regular-file projection data is supported")
    return files, directories


def _add_projection(staged, root, old, new):
    old_files, old_dirs = old
    files, dirs = new
    if any(files.get(path) != identity for path, identity in old_files.items()) or not old_dirs <= dirs:
        raise SimulationError("restore unexpectedly changed the fixture seed's projected files")
    # Only copy newly restored data, not existing seed files or directories.
    for directory in sorted(dirs - old_dirs, key=lambda p: (p.count("/"), p)):
        _run("mmd", "-i", staged, "::/" + directory)
    for relative in sorted(set(files) - set(old_files)):
        _run("mcopy", "-m", "-i", staged, root / relative, "::/" + relative)


def _new_path(path):
    path = Path(path)
    # An existing path (including a dangling symlink) never authorizes overwrite.
    if os.path.lexists(path):
        raise SimulationError(f"destination already exists: {path}")
    if not path.parent.is_dir():
        raise SimulationError(f"destination parent must already exist: {path.parent}")
    return path.parent.resolve() / path.name


def _sync_directory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def simulate(source_img, seed_img, expected_seed_sha, backup_dir, new_output_img, *,
             cli=CLI, after_verified_backup=None):
    """Create a verified backup and a new simulated FAT image, never replacing an existing path.

    Backup directories successfully verified before a later failure are
    intentionally retained. A caller-provided seed digest checks byte identity,
    not provenance or authenticity. The optional local callback runs after
    verified backup, before any target staging (used by the whole-card
    simulation to retain its original source image).
    """
    if not re.fullmatch(r"[0-9a-f]{64}", expected_seed_sha):
        raise SimulationError("expected seed SHA-256 must be 64 lowercase hex digits")
    source, source_identity = _image(source_img)
    seed, seed_identity = _image(seed_img)
    if source_identity[:2] == seed_identity[:2]:
        raise SimulationError("source and seed must be distinct image files")
    backup, output = _new_path(backup_dir), _new_path(new_output_img)
    if backup == output:
        raise SimulationError("backup and output must be separate")
    source_sha = _read(source, source_identity)
    seed_sha = _read(seed, seed_identity)
    if seed_sha != expected_seed_sha:
        raise SimulationError("seed image SHA-256 does not match caller-supplied digest")

    # Never give source paths to FAT tools. An ordinary private image copy
    # is verified and checked before extracting a data projection.
    with tempfile.TemporaryDirectory(prefix="bird-migration-source-") as scratch:
        scratch = Path(scratch)
        copy = scratch / "source.img"
        _copy_image(source, source_identity, source_sha, copy)
        _clean(copy)
        projection = scratch / "source"
        _project(copy, projection)
        backup_result = _migrate(cli, "backup", projection, backup)
        verification = _migrate(cli, "verify", backup)
        if not (backup_result.get("verified") and verification.get("verified")):
            raise SimulationError("backup was not verified")
    # Check again before any destination-image staging.
    if _read(source, source_identity) != source_sha:
        raise SimulationError("source image changed after backup")
    if _read(seed, seed_identity) != seed_sha:
        raise SimulationError("seed image changed after backup")
    if after_verified_backup is not None:
        after_verified_backup(backup)

    # Stage in the output's filesystem so an exclusive hard link can publish
    # it without replacing any previous result. Unsupported files remain in
    # the verified backup, but actual conflicts or write failures stop output.
    with tempfile.TemporaryDirectory(prefix=".bird-migrate-image-", dir=output.parent) as scratch:
        scratch = Path(scratch)
        staged = scratch / "output.img"
        _copy_image(seed, seed_identity, seed_sha, staged)
        _clean(staged)
        target = scratch / "target"
        _project(staged, target)
        old = _tree(target)
        report = _migrate(cli, "restore", backup, target)
        unrecognized = [r for r in report["files"]
                        if r["status"] not in ("retained", "restored", "unchanged")]
        if unrecognized or report.get("all_mapped_files_verified") is not True:
            raise SimulationError("restore had conflicts or failures or unverified namespace; backup retained", report)
        try:
            new = _tree(target)
            _add_projection(staged, target, old, new)
            _clean(staged)
            readback = scratch / "readback"
            _project(staged, readback)
            if _tree(readback) != new:
                raise SimulationError("final image projection does not match restored bytes")
            if _read(source, source_identity) != source_sha or _read(seed, seed_identity) != seed_sha:
                raise SimulationError("an original image changed during the simulation")
            verification = _migrate(cli, "verify", backup)
            if not verification.get("verified"):
                raise SimulationError("backup no longer verifies")
            final_sha = _digest(staged)
            with staged.open("rb") as stream:
                os.fsync(stream.fileno())
            os.link(staged, output)  # no replace, including a concurrent existing destination
            _sync_directory(output.parent)
        except (SimulationError, OSError, ValueError) as exc:
            raise SimulationError(str(exc), report) from exc
    return {"simulated": True, "verified": True, "source_sha256": source_sha,
            "seed_sha256": seed_sha, "output_sha256": final_sha,
            "backup": str(backup), "output": str(output),
            "source_and_seed_unchanged": True, "restore": report}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_img", type=Path)
    parser.add_argument("seed_img", type=Path)
    parser.add_argument("expected_seed_sha", help="known SHA-256, not authentication")
    parser.add_argument("backup_dir", type=Path)
    parser.add_argument("new_output_img", type=Path)
    args = parser.parse_args(argv)
    try:
        result = simulate(args.source_img, args.seed_img, args.expected_seed_sha,
                          args.backup_dir, args.new_output_img)
    except (SimulationError, OSError, ValueError) as exc:
        failure = {"simulated": True, "error": str(exc)}
        if isinstance(exc, SimulationError) and exc.report is not None:
            failure["restore"] = exc.report
        print(json.dumps(failure, indent=2, sort_keys=True), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
