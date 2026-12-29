#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which blocks of BIRD-DATA do its files use, and does the free-space record agree?

card_map.py DEVICE           print the faults, exit 1 if there are any
card_map.py DEVICE heal DIR  the same, and first rewrite small files whose
                             blocks are marked free (DIR: the mounted volume)

A sudden power loss can leave a file's name on the card without its "used"
mark. The next file then gets the same block, and deleting either one frees
it for a third (seen on unit C, 2026-12-23, docs/ONE_BUILD_UPDATE.md). Linux
does not notice. This reads the device only, so sync first and keep writers
quiet: a fault counts only if a second look finds it too.

An update's own temporary files and the room held for saves are never repaired
and, with a fault, never deleted: that could free the blocks of a save that has
them by now. aside() moves them to Bird/.lost-1, which nothing here reads or
deletes again.
"""
import os
from pathlib import Path
import re
import struct
import sys

HEAL_BYTES = 16 << 20
FOLDER_BYTES = 64 << 20  # Over 300,000 files in one folder. A damaged size would fill the memory.
END = 0xFFFFFFF8
OURS = re.compile(r"/Bird/(incoming|update|parts-kept|room-for-saves|choices\.txt\.new|runtime/\.[^/]+\.(?:installing|deleting)|(?:runtime/(?:[^/]+/)?|log/|state/|apps/|languages/)\.bird-write|apps/\.(?:new|get)-[^/]+)(?=/|$)")
LOST = re.compile(r"/Bird/\.lost-\d+")
WHOLE = re.compile(rb"\xc0\xc1+[\xe0-\xff]*")  # What follows a file's first entry.


class Volume:
    def __init__(self, device):
        self.fd = os.open(device, os.O_RDONLY)
        try:
            self.load()
        finally:
            os.close(self.fd)

    def read(self, at, size):
        out = bytearray()
        while len(out) < size:
            part = os.pread(self.fd, size - len(out), at + len(out))
            if not part:
                raise ValueError("the card ended early")
            out += part
        return bytes(out)

    def load(self):
        boot = self.read(0, 512)
        if boot[3:11] != b"EXFAT   ":
            raise ValueError("not an exFAT volume")
        fat, _, heap, self.count, root = struct.unpack_from("<IIIII", boot, 80)
        if not 9 <= boot[108] <= 12 or boot[108] + boot[109] > 25:
            raise ValueError("not an exFAT volume")
        sector = 1 << boot[108]
        self.cluster = sector << boot[109]
        self.heap = heap * sector
        if self.at(self.count + 2) > os.lseek(self.fd, 0, os.SEEK_END):
            raise ValueError("the card ended early")
        self.fat = memoryview(self.read(fat * sector, (self.count + 2) * 4)).cast("I")
        self.bitmap = None
        self.files = {}  # path: (bytes, [(first, last)])
        self.fixed = []  # the record itself, the case table and the root folder
        self.broken = set()  # temporary files whose entry makes no sense
        self.halves = 0  # entries written in part
        chain = self.chain(root, None)
        self.fixed.append(("", chain))
        self.walk(chain)
        if self.bitmap is None or len(self.bitmap) * 8 < self.count:
            raise ValueError("no free-space record")

    def at(self, cluster):
        return self.heap + (cluster - 2) * self.cluster

    def chain(self, first, size, contiguous=False):
        """Runs of a file. size None follows the chain to its end."""
        if size == 0 or not first:
            return []
        need = self.count if size is None else (size + self.cluster - 1) // self.cluster
        if not 2 <= first < self.count + 2 or need > self.count:
            raise ValueError("a file points outside the card")
        if contiguous:
            if first + need > self.count + 2:
                raise ValueError("a file points outside the card")
            return [(first, first + need - 1)]
        runs, start, at, starts = [], first, first, {first}
        while need > 1:
            following = self.fat[at]
            if following >= END and size is None:
                break
            if not 2 <= following < self.count + 2:
                raise ValueError("a file's chain is broken")
            if following != at + 1:
                if following in starts:  # It leads back to itself.
                    raise ValueError("a file's chain is broken")
                starts.add(following)
                runs.append((start, at))
                start = following
            at = following
            need -= 1
        return runs + [(start, at)]

    def content(self, runs):
        return b"".join(self.read(self.at(a), (b - a + 1) * self.cluster) for a, b in runs)

    def walk(self, top):
        waiting, seen = [("", top)], set()
        while waiting:
            folder, runs = waiting.pop()
            # Two folders on one block list the same files, or even each other.
            if not runs or runs[0][0] in seen:
                continue
            seen.add(runs[0][0])
            try:
                if sum(b - a + 1 for a, b in runs) * self.cluster > FOLDER_BYTES:
                    raise ValueError("a folder is too large")
                data = self.content(runs)
                self.entries(folder, data, waiting)
            except (ValueError, IndexError, struct.error) as error:
                # A new folder's entry can reach the card before its contents.
                if not OURS.match(folder):
                    raise ValueError(str(error)) from None
                self.broken.add(folder)

    def entries(self, folder, data, waiting):
        i = 0
        while i < len(data) and data[i]:
            kind = data[i]
            if kind in (0x81, 0x82):
                first, size = struct.unpack_from("<IQ", data, i + 20)
                found = self.chain(first, size)
                self.fixed.append(("", found))
                if kind == 0x81:
                    self.bitmap = self.content(found)[:size]
            elif kind == 0x85:
                more = data[i + 1]
                stream = i + 32
                kinds = data[stream:stream + 32*more:32]
                if len(kinds) != more or not WHOLE.fullmatch(kinds):
                    # Written in part. Linux never opens or deletes it, and gives
                    # the free places after it to the next file.
                    self.halves += 1
                    i += 32
                    continue
                first, = struct.unpack_from("<I", data, stream + 20)
                size, = struct.unpack_from("<Q", data, stream + 24)
                name = b"".join(data[stream + 32*k + 2:stream + 32*k + 32] for k in range(1, more))
                path = folder + "/" + name.decode("utf-16-le", "replace")[:data[stream + 3]]
                if LOST.fullmatch(path):
                    i += 32 * (more + 1)
                    continue
                try:
                    found = self.chain(first, size, bool(data[stream + 1] & 2))
                except ValueError:
                    if not OURS.match(path):
                        raise
                    self.broken.add(path)
                    found = []
                self.files[path] = size, found
                if data[i + 4] & 16:
                    waiting.append((path, found))
                i += 32 * more
            i += 32

    def all_used(self, first, last):
        first, last = first - 2, last - 2
        while first <= last and first & 7 or last - first < 8 and first <= last:
            if not self.bitmap[first >> 3] >> (first & 7) & 1:
                return False
            first += 1
        while last >= first and last & 7 != 7:
            if not self.bitmap[last >> 3] >> (last & 7) & 1:
                return False
            last -= 1
        whole = self.bitmap[first >> 3:(last >> 3) + 1] if last >= first else b""
        return whole.count(255) == len(whole)

    def faults(self):
        """{("shared", path, path)}, {("free", path)} and {("broken", path)}"""
        found = {("broken", path) for path in self.broken}
        runs = sorted((a, b, path) for path, listed in
                      (*self.fixed, *((p, r) for p, (_, r) in self.files.items())) for a, b in listed)
        end, owner = 0, ""
        for a, b, path in runs:
            if a <= end:
                found.add(("shared", *sorted((owner, path))))
            if b > end:
                end, owner = b, path
            if not self.all_used(a, b):
                found.add(("free", path))
        return found


def look(device):
    """Faults that two looks agree on."""
    os.sync()
    faults = Volume(device).faults()
    if faults:
        os.sync()
        faults &= Volume(device).faults()
    return sorted(faults)


def say(fault):
    return {"shared": "two files share a place: ", "free": "marked free but in use: ",
            "broken": "written in part: "}[fault[0]] + \
        " and ".join(name or "the card's own tables" for name in fault[1:])


def lost(root):
    """A new name for something that must not be deleted."""
    return next(p for p in (root/"Bird"/f".lost-{n}" for n in range(1, 1000)) if not os.path.lexists(p))


def aside(faults, root):
    """Move an update's temporary files that have a fault out of the way.
    A rename frees no block. Returns what was moved."""
    moved = sorted({m[0] for f in faults for name in f[1:] if (m := OURS.match(name))})
    for name in moved:
        os.rename(root/name.lstrip("/"), lost(root))
    if moved:
        os.sync()
    return moved


def device_of(folder):
    """The block device mounted at folder, None for an ordinary folder."""
    try:
        rows = [line.split() for line in open("/proc/self/mounts")]
    except OSError:
        return None
    return next((r[0] for r in reversed(rows) if r[1] == str(folder) and r[2] == "exfat"), None)


def heal(faults, root, keep):
    """Write small files whose mark is missing again, on blocks of their own.
    Removing the old name first cannot free anybody's block: only the mark that
    is missing would be cleared. keep holds the copy on the other file system
    until the new file is on the card."""
    shared = {name for f in faults if f[0] == "shared" for name in f[1:]}
    done = []
    for kind, *names in faults:
        path = root/names[0].lstrip("/")
        if kind != "free" or names[0] in shared or path.is_symlink() or not path.is_file():
            continue
        info = path.stat()
        if info.st_size > HEAL_BYTES:
            continue
        data = path.read_bytes()
        put(keep/"file", data)
        put(keep/"name", names[0].lstrip("/").encode())
        path.unlink()
        restore(root, keep, info)
        done.append(names[0])
    return done


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())


def restore(root, keep, info=None):
    """Also finishes a heal that lost power."""
    if not (keep/"name").is_file():
        return
    os.sync()  # The old name is gone before its blocks can be used again.
    path = root/(keep/"name").read_bytes().decode()
    if not path.exists():
        whole = path.with_name(".bird-heal")
        put(whole, (keep/"file").read_bytes())
        if info:
            os.utime(whole, ns=(info.st_atime_ns, info.st_mtime_ns))
        whole.rename(path)
        os.sync()
    (keep/"name").unlink()
    (keep/"file").unlink()


def main(argv):
    if len(argv) not in (1, 3, 4) or argv[1:2] not in ([], ["heal"]):
        sys.exit(__doc__)
    if argv[1:]:
        root, keep = Path(argv[2]), Path(argv[3] if argv[3:] else "/storage/.cache/bird-heal")
        restore(root, keep)
        faults = look(argv[0])
        for name in aside(faults, root):
            print("moved out of the way:", name)
            faults = look(argv[0])
        for name in heal(faults, root, keep):
            print("written again:", name)
    faults = look(argv[0])
    for fault in faults:
        print(say(fault))
    return bool(faults)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError) as error:
        print("the card could not be checked:", error)
        sys.exit(2)
