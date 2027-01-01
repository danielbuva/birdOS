#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The part of the early archive that a start needs only after its menu (docs/KERNEL_SPLIT.md#the-archive-in-two).

    second.py FIRST SECOND      refuse two archives (newc, plain or gzip) that don't fit together

The first has the small /init, the menu and its picture, and Linux unpacks it as any other. The second arrives behind the
menu's code, and that /init makes its files once the menu runs. So nothing in it may be there already, or lie where /init has
mounted something by then, or be more than a folder, a plain file or a link.
"""
from pathlib import Path
import stat
import sys
import zlib

MOUNTED = 'dev', 'proc', 'sys', 'run'     # bird-early-mounts.h
LONGEST = 256                             # a name or a link's target with its zero, as in bird-early-init.c


def plain(data):
    """The newc archives in data, unpacked and one behind the other."""
    out = b''
    while data[:2] == b'\x1f\x8b':
        part = zlib.decompressobj(31)
        out += part.decompress(data)
        data = part.unused_data.lstrip(b'\0')
    return out + data


def names(archive, *, single=False):
    """{path: (mode, links, content)} of what plain() gave, in its order."""
    found, at = {}, 0
    while at < len(archive):
        if archive[at:at + 6] != b'070701':
            if archive[at:].strip(b'\0'):
                raise ValueError('not a newc archive')
            break
        field = [int(archive[at + 6 + 8 * i:at + 14 + 8 * i], 16) for i in range(13)]
        if single:
            raw = archive[at + 110:at + 110 + field[11]]
            if not raw.endswith(b'\0') or b'\0' in raw[:-1]:
                raise ValueError('a broken name in the second archive')
        name = archive[at + 110:at + 109 + field[11]].decode()
        data = at + 110 + field[11] + 3 & ~3
        at = data + field[6] + 3 & ~3
        if at > len(archive):
            raise ValueError('a cut archive')
        if name == 'TRAILER!!!':
            # Linux accepts stacked archives. bird-early-init returns at
            # the first trailer, so it would never unpack the rest.
            if single:
                if field[6] or archive[at:].strip(b'\0'):
                    raise ValueError('data after the second archive')
                return found
            at += -at % 4
            while archive[at:at + 1] == b'\0':
                at += 1
            continue
        path = name.removeprefix('./').strip('/') or '.'
        found.setdefault(path, []).append((field[1], field[4], archive[data:data + field[6]]))
    if single and found:
        raise ValueError('the second archive has no trailer')
    return found


def fit(first, second):
    """Raise ValueError unless SECOND may be laid over what FIRST has made. Both as plain() gives them; FIRST may be None."""
    here, there = names(first) if first is not None else {}, names(second, single=True)
    if not there:
        raise ValueError('the second archive is empty')
    for path, entries in there.items():
        if len(entries) != 1:
            raise ValueError(f'{path} is twice in the second archive')
        mode, links, content = entries[0]
        kind = stat.S_IFMT(mode)
        parts = path.split('/')
        if kind not in (stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK) or kind == stat.S_IFREG and links != 1:
            raise ValueError(f'{path} is neither a folder nor a plain file nor a link')
        if '..' in parts or len(path) + 3 > LONGEST or kind == stat.S_IFLNK and not 0 < len(content) < LONGEST:
            raise ValueError(f'{path}: no such name')
        if parts[0] in MOUNTED and (len(parts) > 1 or kind != stat.S_IFDIR):
            raise ValueError(f'{path} would lie below a mount of /init')
        if '/' in path and stat.S_IFMT(there.get(path.rpartition('/')[0], here.get(path.rpartition('/')[0], [(0,)]))[-1][0]) != stat.S_IFDIR:
            raise ValueError(f'{path} has no folder')
        for other, *_ in here.get(path, ()):
            if kind != stat.S_IFDIR or stat.S_IFMT(other) != stat.S_IFDIR:
                raise ValueError(f'{path} is in both archives')
            if other != mode:
                raise ValueError(f'the folder {path} has two modes: {other:o} and {mode:o}')


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        fit(*(plain(Path(name).read_bytes()) for name in sys.argv[1:]))
    except ValueError as wrong:
        sys.exit(str(wrong))
