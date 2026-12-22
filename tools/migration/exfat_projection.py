"""Optional exFAT extent projection for ordinary disposable image files.

Reuses birdOS's existing FATtools image construction and full byte readback.
No block devices, mounts, partition edits or production image authentication.
"""
from pathlib import Path, PurePosixPath
import argparse
import importlib.util
import json
import os
import stat
import sys
import tempfile

from core import _key, _portable
from ext4_projection import Ext4ProjectionError, _publish_new
import simulate_image as images

REPO = Path(__file__).resolve().parents[2]


def _library(repo):
    # Reuse the exact independent image builder's bounded writer + fill.
    provision = repo / "kernel/rocknix/provision"
    sys.path.insert(0, str(provision))
    try:
        from FATtools import Volume, disk, mkfat
        name = "bird_migration_image_builder"
        image = sys.modules.get(name)
        if image is None:
            spec = importlib.util.spec_from_file_location(name, provision / "image.py")
            image = sys.modules[name] = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(image)
            except Exception:
                sys.modules.pop(name, None)
                raise
    finally:
        sys.path.remove(str(provision))
    return Volume, disk, mkfat, image


def _no_pseudo(path):
    if any(base == path or base in path.parents for base in
           (Path("/dev"), Path("/proc"), Path("/sys"))):
        raise images.SimulationError("physical and kernel paths are forbidden")


def _clean(path):
    images._run("fsck.exfat", "-n", path)


def _checked_tree(tree):
    root = Path(tree)
    if not root.is_dir() or root.is_symlink():
        raise images.SimulationError("source must be a real projected directory")
    names = {}
    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        if not _portable(relative):
            raise images.SimulationError("nonportable projected filename")
        key = tuple(_key(part) for part in PurePosixPath(relative).parts)
        if key in names and names[key] != relative:
            raise images.SimulationError("projected names collide under portable case rules")
        names[key] = relative
        if not (stat.S_ISREG(path.lstat().st_mode) or stat.S_ISDIR(path.lstat().st_mode)):
            raise images.SimulationError("projected tree includes nonregular data")
    return images._tree(root)


def _walk(volume):
    dirs, files = set(), set()
    for prefix, directories, filenames in volume.walk():
        parts = PurePosixPath(prefix.replace("\\", "/").lstrip("/")).parts
        if parts:
            dirs.add("/".join(parts))
        for names, group in ((directories, dirs), (filenames, files)):
            for name in names:
                if name in (".", "..") or "/" in name or "\\" in name:
                    raise images.SimulationError("ambiguous exFAT filename")
                relative = "/".join((*parts, name))
                if not _portable(relative):
                    raise images.SimulationError("nonportable exFAT filename")
                group.add(relative)
    keys = {}
    for relative in sorted(dirs | files):
        key = tuple(_key(part) for part in PurePosixPath(relative).parts)
        if key in keys and keys[key] != relative:
            raise images.SimulationError("exFAT inventory contains equivalent names")
        keys[key] = relative
    if dirs & files:
        raise images.SimulationError("exFAT entry appears as file and directory")
    return sorted(dirs, key=lambda name: (name.count("/"), name)), sorted(files)


def project_exfat(source, target, *, repo=REPO):
    """Project complete regular-file bytes and exact names, not DOS attributes."""
    if sys.platform != "linux":
        raise images.SimulationError("verified directory publication currently requires Linux")
    Volume, disk, _, _ = _library(repo)
    source, identity = images._image(source)
    _no_pseudo(source)
    target = images._new_path(target)
    _no_pseudo(target)
    original = images._read(source, identity)
    with tempfile.TemporaryDirectory(prefix=".bird-exfat-project-", dir=target.parent) as tmp:
        copy = Path(tmp) / "source.img"
        projected = Path(tmp) / "tree"
        images._copy_image(source, identity, original, copy)
        _clean(copy)
        drive = disk.disk(str(copy), "rb")
        try:
            part = disk.partition(drive, 0, copy.stat().st_size)
            part.mbr = None
            volume = Volume.openvolume(part)
            if isinstance(volume, str):
                raise images.SimulationError("cannot read ordinary exFAT extent")
            dirs, files = _walk(volume)
            projected.mkdir(mode=0o700)
            for relative in dirs:
                (projected / relative).mkdir()
            for relative in files:
                handle = volume.open(relative)
                if not handle.IsValid:
                    raise images.SimulationError("cannot open enumerated exFAT file")
                try:
                    with (projected / relative).open("xb") as out:
                        while chunk := handle.read(1024 * 1024):
                            out.write(chunk)
                finally:
                    handle.close()
            files_read, dirs_read = _checked_tree(projected)
            if set(files_read) != set(files) or set(dirs_read) != set(dirs):
                raise images.SimulationError("projection inventory differs")
            # Independently read back every copied file from the private input.
            import hashlib
            for relative in files:
                handle = volume.open(relative)
                if not handle.IsValid:
                    raise images.SimulationError("cannot verify projected file")
                try:
                    h = hashlib.sha256()
                    length = 0
                    while chunk := handle.read(1024 * 1024):
                        length += len(chunk)
                        h.update(chunk)
                    if files_read[relative] != (length, h.hexdigest()):
                        raise images.SimulationError("exFAT projection bytes differ")
                finally:
                    handle.close()
        finally:
            drive.close()
        if images._read(source, identity) != original:
            raise images.SimulationError("source image changed during projection")
        _publish_new(projected, target)
        images._sync_directory(target.parent)
    return {"verified": True, "source_sha256": original, "files": len(files),
            "directories": len(dirs), "metadata": "file bytes and names; not timestamps or DOS attributes"}


def build_exfat(tree, output, size, label="BIRD-DATA", *, repo=REPO):
    """Create and independently verify a NEW standalone disposable extent."""
    Volume, _, mkfat, image = _library(repo)
    tree = Path(tree)
    _no_pseudo(tree.resolve())
    before = _checked_tree(tree)
    tree = tree.resolve()
    output = images._new_path(output)
    _no_pseudo(output)
    if type(size) is not int or not 0 < size <= images.MAX_IMAGE_BYTES:
        raise images.SimulationError("unsupported disposable exFAT extent size")
    if tree == output or tree in output.parents:
        raise images.SimulationError("output must be separate from source tree")
    with tempfile.TemporaryDirectory(prefix=".bird-exfat-build-", dir=output.parent) as tmp:
        tmp = Path(tmp)
        staged = tmp / "staged.img"
        with staged.open("x+b") as stream:
            writer = image.DataImage(stream, size)
            if mkfat.exfat_mkfs(writer, size, params={}):
                raise images.SimulationError("cannot format new exFAT extent")
            volume = Volume.openvolume(writer)
            volume.label(label)
            image.fill(volume, tree)
            volume.close()
            stream.flush()
            os.fsync(stream.fileno())
        _clean(staged)
        projected = tmp / "verified"
        report = project_exfat(staged, projected, repo=repo)
        if _checked_tree(projected) != before or _checked_tree(tree) != before:
            raise images.SimulationError("new extent readback or source tree differs")
        digest = images._digest(staged)
        os.link(staged, output)
        images._sync_directory(output.parent)
    return {**report, "output_sha256": digest, "output": str(output), "source_tree_unchanged": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    project = sub.add_parser("project")
    project.add_argument("source", type=Path)
    project.add_argument("target", type=Path)
    build = sub.add_parser("build")
    build.add_argument("tree", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--mib", type=int, default=64)
    args = parser.parse_args(argv)
    try:
        if args.command == "project":
            report = project_exfat(args.source, args.target)
        else:
            report = build_exfat(args.tree, args.output, args.mib << 20)
        print(json.dumps(report, indent=2))
    except (images.SimulationError, Ext4ProjectionError, OSError, ValueError, ImportError) as exc:
        parser.exit(1, f"exfat-projection: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
