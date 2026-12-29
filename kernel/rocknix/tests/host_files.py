# SPDX-License-Identifier: GPL-2.0-or-later
"""Copies for tests whose card holds a large, nearly empty image."""
import errno
import hashlib
import os
import shutil

PIECE = 1 << 16


def copy(source, target):
    """shutil.copy2, but what the source never wrote is not written here either.
    Both read the same, and the storage image's empty 256 MB cost nothing."""
    if not hasattr(os, "SEEK_DATA"):
        return shutil.copy2(source, target)
    with open(source, "rb") as old, open(target, "wb") as new:
        size, at = os.fstat(old.fileno()).st_size, 0
        while at < size:
            try:
                at = os.lseek(old.fileno(), at, os.SEEK_DATA)
            except OSError as error:
                if error.errno != errno.ENXIO:
                    raise
                break  # Nothing but a hole is left.
            end = os.lseek(old.fileno(), at, os.SEEK_HOLE)
            old.seek(at)
            new.seek(at)
            while at < end:
                block = old.read(min(end - at, 1 << 20))
                if not block:
                    raise OSError(errno.EIO, "the source became shorter", source)
                new.write(block)
                at += len(block)
        new.truncate(size)
    shutil.copystat(source, target)
    return target


def copytree(source, target, **more):
    return shutil.copytree(source, target, copy_function=copy, **more)


def digest(path):
    """[size, sum] of a file: every byte counts, empty stretches at the cost of a look."""
    said, size = hashlib.sha256(), 0
    with open(path, "rb") as file:
        size = os.fstat(file.fileno()).st_size
        at = 0
        while at < size:
            if hasattr(os, "SEEK_DATA"):
                try:
                    at = os.lseek(file.fileno(), at, os.SEEK_DATA) // PIECE * PIECE
                except OSError as error:
                    if error.errno != errno.ENXIO:
                        raise
                    break  # Nothing but a hole is left.
            block = os.pread(file.fileno(), PIECE, at)
            if block.count(0) != len(block):  # Zeros that were written are a hole's zeros.
                said.update(b"%d:%d:" % (at, len(block)) + block)
            at += PIECE
    return [size, said.hexdigest()]


def inventory(offline, root):
    """offline.inventory(root), to compare with another one of these."""
    return {name: digest(path) for name, path in offline.inventory_paths(root)}
