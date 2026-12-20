#!/usr/bin/env python3
"""Assemble the pinned ROCKNIX test inputs from unpacked official trees.

    test_inputs.py assemble SYSTEM_ROOT INITRAMFS_ROOT [WORK]
    test_inputs.py check [WORK]

SYSTEM_ROOT is an unpacked ROCKNIX-H700 20260701 SYSTEM squashfs (it holds
usr/). INITRAMFS_ROOT is that release's unpacked initramfs (it holds init).
Every path, byte, executable bit and link target must match
test-inputs.manifest, whose own SHA-256 is the tree digest bootstrap.sh pins.
WORK defaults to kernel/work in this checkout.
"""
import hashlib
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "test-inputs.manifest"
SYSTEM, INITRAMFS = "rocknix-system-exact-20260701", "rocknix-official-initramfs-20260701"


def rows():
    for line in MANIFEST.read_text().splitlines():
        kind, rest = line.split(" ", 1)
        if kind == "D":
            yield kind, None, rest
        else:
            value, path = rest.split(" ", 1)
            yield kind, value, path


def source(path, system_root, initramfs_root):
    top, _, rel = path.partition("/")
    if top == SYSTEM:
        return Path(system_root) / rel
    if top == INITRAMFS and rel.startswith("ramdisk"):
        return Path(initramfs_root) / rel[len("ramdisk"):].lstrip("/")
    raise SystemExit(f"unexpected manifest path {path}")


def assemble(system_root, initramfs_root, work):
    stage = Path(work) / ".test-inputs"
    shutil.rmtree(stage, ignore_errors=True)
    bad = []
    for kind, value, path in rows():
        target, origin = stage / path, source(path, system_root, initramfs_root)
        if kind == "D":
            target.mkdir(parents=True, exist_ok=True)
        elif kind == "L":
            target.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(value, target)
        else:
            data = origin.read_bytes() if origin.is_file() else None
            if data is None or hashlib.sha256(data).hexdigest() != value:
                bad.append(path)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(0o755 if kind == "X" else 0o644)
    if bad:
        shutil.rmtree(stage)
        raise SystemExit(f"{len(bad)} files missing or different, first: {bad[:5]}")
    for name in (SYSTEM, INITRAMFS):
        shutil.rmtree(Path(work) / name, ignore_errors=True)
        (stage / name).rename(Path(work) / name)
    stage.rmdir()
    check(work)


def check(work):
    sys.path.insert(0, str(HERE))
    import tree_digest
    want = hashlib.sha256(MANIFEST.read_bytes()).hexdigest()
    got = tree_digest.digest(str(work), [SYSTEM, INITRAMFS])
    if got != want:
        raise SystemExit(f"test inputs differ: {got} != {want}")
    print(f"test inputs match {want}")


if __name__ == "__main__":
    default = HERE.parents[1] / "kernel/work"
    if sys.argv[1:2] == ["assemble"] and len(sys.argv) in (4, 5):
        assemble(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) == 5 else default)
    elif sys.argv[1:2] == ["check"] and len(sys.argv) in (2, 3):
        check(sys.argv[2] if len(sys.argv) == 3 else default)
    else:
        raise SystemExit(__doc__)
