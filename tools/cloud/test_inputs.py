#!/usr/bin/env python3
"""Assemble the pinned ROCKNIX test inputs from unpacked official trees.

    test_inputs.py assemble SYSTEM_ROOT INITRAMFS_ROOT [WORK]
    test_inputs.py from-image IMAGE SHA256 [WORK]
    test_inputs.py check [WORK]

SYSTEM_ROOT is an unpacked ROCKNIX-H700 20260701 SYSTEM squashfs (it holds
usr/). INITRAMFS_ROOT is that release's unpacked initramfs (it holds init).
Every path, byte, executable bit and link target must match
test-inputs.manifest, whose own SHA-256 is the tree digest bootstrap.sh pins.
WORK defaults to kernel/work in this checkout.
"""
import gzip
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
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


def fat_partition(image, output):
    """Copy only the first FAT partition, leaving free zero-filled blocks sparse."""
    sector = 512
    with gzip.open(image, "rb") as src, output.open("wb") as dst:
        mbr = src.read(sector)
        if len(mbr) != sector or mbr[510:] != b"\x55\xaa" or mbr[450] != 0x0C:
            raise ValueError("expected a ROCKNIX MBR with a first FAT32 LBA partition")
        start, count = struct.unpack_from("<II", mbr, 454)
        if not 0 < start <= 131072 or not 0 < count <= 6291456:
            raise ValueError("invalid ROCKNIX FAT extent")
        src.seek(start * sector)
        remaining = count * sector
        while remaining:
            data = src.read(min(remaining, 4 * 1024 * 1024))
            if not data:
                raise ValueError("short ROCKNIX FAT partition")
            if data.count(0) == len(data):
                dst.seek(len(data), os.SEEK_CUR)
            else:
                dst.write(data)
            remaining -= len(data)
        dst.truncate(count * sector)


def embedded_initramfs(kernel):
    """Ignore the embedded gzip Kconfig and require one complete gzip newc archive."""
    magic = b"\x1f\x8b\x08"
    found = []
    pos = -1
    while (pos := kernel.find(magic, pos + 1)) >= 0:
        unpack = zlib.decompressobj(31)
        try:
            head = unpack.decompress(memoryview(kernel)[pos:], 6)
            if head not in (b"070701", b"070702"):
                continue
            rest = unpack.decompress(unpack.unconsumed_tail, 32 * 1024 * 1024)
        except zlib.error:
            continue
        if unpack.eof and b"TRAILER!!!" in rest:
            found.append(head + rest)
    if len(found) != 1:
        raise ValueError("expected one complete embedded gzip initramfs")
    return found[0]


def from_image(image, digest, work):
    # Verify the official download before parsing or handing it to extractors.
    with image.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != digest:
            raise ValueError("ROCKNIX image SHA-256 does not match")
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".rocknix-image-", dir=work) as temp:
        root = Path(temp)
        fat = root / "rocknix.fat"
        fat_partition(image, fat)
        subprocess.run(["mcopy", "-i", fat, "::/SYSTEM", "::/KERNEL", root], check=True)
        fat.unlink()

        system, ramdisk = root / "system", root / "ramdisk"
        ramdisk.mkdir()
        system_paths, init_paths = [], []
        for kind, _, path in rows():
            if kind == "D":
                continue
            dest = source(path, system, ramdisk)
            if dest.is_relative_to(system):
                system_paths.append(str(dest.relative_to(system)))
            else:
                init_paths.append(str(dest.relative_to(ramdisk)))
        subprocess.run(["cpio", "--no-absolute-filenames", "--no-preserve-owner",
                        "-id", *init_paths], cwd=ramdisk, check=True,
                       input=embedded_initramfs((root / "KERNEL").read_bytes()))

        listed = root / "files"
        def extract(paths):
            listed.write_text("".join(path + "\n" for path in sorted(paths)))
            subprocess.run(["unsquashfs", "-f", "-no-progress", "-no-xattrs",
                            "-processors", "2", "-d", system, "-ef", listed,
                            root / "SYSTEM"], check=True)
        extract(system_paths)
        aliases = set()
        for kind, value, path in rows():
            origin = source(path, system, ramdisk)
            if kind == "L" and (not origin.is_symlink() or str(origin.readlink()) != value):
                raise ValueError(f"upstream link differs: {path}")
            if kind in ("F", "X") and origin.is_symlink():
                # The manifest intentionally materializes some versioned SONAME links.
                link = origin.readlink()
                if len(link.parts) != 1 or link.name in ("", ".", "..") or origin.parent != system / "usr/lib":
                    raise ValueError(f"unexpected upstream file alias: {path}")
                aliases.add(str((origin.parent / link).relative_to(system)))
        if aliases:
            extract(aliases)
        for kind, _, path in rows():
            if kind in ("F", "X"):
                origin = source(path, system, ramdisk)
                base = system if origin.is_relative_to(system) else ramdisk
                if not origin.resolve().is_relative_to(base):
                    raise ValueError(f"upstream file escapes extracted tree: {path}")
        assemble(system, ramdisk, work)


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
    elif sys.argv[1:2] == ["from-image"] and len(sys.argv) in (4, 5):
        from_image(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]) if len(sys.argv) == 5 else default)
    elif sys.argv[1:2] == ["check"] and len(sys.argv) in (2, 3):
        check(sys.argv[2] if len(sys.argv) == 3 else default)
    else:
        raise SystemExit(__doc__)
