#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The faults of fsck.fat 4.2 that lose data, each on a FAT32 image of its own
(dosfstools-*.patch). Only Python is needed beside the program under test.

usage: check-fsck.py FSCK.FAT
"""
import pathlib
import struct
import subprocess
import sys
import tempfile

SECTOR = 512
RESERVED = 32
END = 0x0FFFFFFF
FILE, FOLDER = 0x20, 0x10


class Card:
    """A FAT32 volume with the clusters a case names; the rest is a hole."""

    def __init__(self, path, clusters=4096, per_cluster=1):
        self.path = path
        self.size = per_cluster * SECTOR
        fat = -(-(clusters + 2) * 4 // SECTOR)
        total = RESERVED + 2 * fat + clusters * per_cluster
        self.fats = [RESERVED * SECTOR, (RESERVED + fat) * SECTOR]
        self.data = (RESERVED + 2 * fat) * SECTOR
        boot = bytearray(SECTOR)
        boot[:11] = b"\xeb\x58\x90MSWIN4.1"
        struct.pack_into("<HBHBHHBHHHII", boot, 11, SECTOR, per_cluster, RESERVED, 2, 0, 0, 0xF8, 0, 32, 64, 0, total)
        struct.pack_into("<IHHIHH", boot, 36, fat, 0, 0, 2, 1, 6)
        struct.pack_into("<BBBI11s8s", boot, 64, 0x80, 0, 0x29, 1, b"NO NAME    ", b"FAT32   ")
        boot[510:] = b"\x55\xaa"
        info = bytearray(SECTOR)
        info[:4], info[484:488] = b"RRaA", b"rrAa"
        struct.pack_into("<II", info, 488, 0xFFFFFFFF, 0xFFFFFFFF)
        struct.pack_into("<I", info, 508, 0xAA550000)
        with open(path, "wb") as image:
            image.truncate(total * SECTOR)
        self.write(0, boot + info)
        self.write(6 * SECTOR, boot + info)
        self.chain([0], first=0x0FFFFFF8)
        self.chain([1])
        self.chain([2])  # The root folder.

    def write(self, offset, data):
        with open(self.path, "r+b") as image:
            image.seek(offset)
            image.write(data)

    def read(self, offset, size):
        with open(self.path, "rb") as image:
            image.seek(offset)
            return image.read(size)

    def chain(self, clusters, first=None):
        links = list(zip(clusters, clusters[1:] + [END]))
        for table in self.fats:
            for cluster, value in links:
                self.write(table + cluster * 4, struct.pack("<I", first or value))

    def offset(self, cluster):
        return self.data + (cluster - 2) * self.size

    def folder(self, chain, entries):
        """Writes a folder's slots over its clusters, in chain order."""
        self.chain(chain)
        data = b"".join(entries)
        assert len(data) <= self.size * len(chain)
        for number, cluster in enumerate(chain):
            self.write(self.offset(cluster), data[number * self.size:(number + 1) * self.size].ljust(self.size, b"\0"))

    def slots(self, chain):
        data = b"".join(self.read(self.offset(cluster), self.size) for cluster in chain)
        return [data[i:i + 32] for i in range(0, len(data), 32)]

    def names(self, chain):
        """Each entry of a folder: (long name or None, short name, its slot)."""
        out, parts = [], []
        for slot in self.slots(chain):
            if not slot[0]:
                break
            if slot[0] == 0xE5:
                parts = []
            elif slot[11] == 0x0F:
                parts.append(slot)
            else:
                long = None
                if parts and all(part[13] == checksum(slot[:11]) for part in parts):
                    raw = b"".join(p[1:11] + p[14:26] + p[28:32] for p in reversed(parts))
                    long = raw.decode("utf-16-le").split("\0")[0]
                out.append((long, slot[:11], slot))
                parts = []
        return out


def checksum(short):
    total = 0
    for byte in short:
        total = (((total & 1) << 7) + (total >> 1) + byte) & 0xFF
    return total


def entry(short, attribute=FILE, cluster=0, size=0, case=0):
    return struct.pack("<11sBB7xH4xHI", short, attribute, case, cluster >> 16, cluster & 0xFFFF, size)


def long_entry(name, short, **kwargs):
    units = (name + "\0").encode("utf-16-le")
    if len(name) % 13 == 0:
        units = units[:-2]
    count = -(-len(units) // 26)
    units = units.ljust(count * 26, b"\xff")
    slots = []
    for number in range(count, 0, -1):
        part = units[(number - 1) * 26:number * 26]
        slots.append(struct.pack("<B10sBBB12sH4s", number | (0x40 if number == count else 0), part[:10], 0x0F, 0,
                                 checksum(short), part[10:22], 0, part[22:]))
    return slots + [entry(short, **kwargs)]


def dots(cluster):
    return [entry(b".          ", FOLDER, cluster), entry(b"..         ", FOLDER, 0)]


def fsck(program, card, *flags, answers=None):
    done = subprocess.run([program, *flags, str(card.path)], input=answers, capture_output=True, text=True)
    assert done.returncode in (0, 1), f"fsck.fat failed ({done.returncode}):\n{done.stdout}{done.stderr}"
    return done.stdout


def clean(program, card):
    done = subprocess.run([program, "-n", str(card.path)], capture_output=True, text=True)
    assert done.returncode == 0, "a second check still finds faults:\n" + done.stdout


LONG = "A long name that needs three slots.sav"
SHORT = b"SAME    SAV"


def spanning(path):
    """A folder in clusters 3 and 5, with a long name across the two and a file
    of its own between them on the card, in cluster 4."""
    card = Card(path)
    fill = [entry(f"F{number:<7}   ".encode()) for number in range(11)]
    named = long_entry(LONG, SHORT)
    card.folder([2], [entry(b"DIR        ", FOLDER, 3), entry(b"BETWEEN BIN", FILE, 4, card.size)])
    card.folder([3, 5], dots(3) + [entry(SHORT)] + fill + named)
    assert len(dots(3) + [entry(SHORT)] + fill) == 14 and len(named) == 4  # Two slots in each cluster.
    card.chain([4])
    between = bytes(range(256)) * 2
    card.write(card.offset(4), between)
    return card, between


def long_name_spanning_removed(program, path):
    card, between = spanning(path)
    fsck(program, card, "-r", answers="2\n1\n1\n")  # Drop second, set the free count, write.
    assert card.read(card.offset(4), card.size) == between, "the file between the two clusters was overwritten"
    assert all(name != LONG for name, _, _ in card.names([3, 5]))
    clean(program, card)


def long_name_spanning_renamed(program, path):
    card, between = spanning(path)
    fsck(program, card, "-a")
    assert card.read(card.offset(4), card.size) == between, "the file between the two clusters was overwritten"
    assert any(name == LONG and short != SHORT for name, short, _ in card.names([3, 5])), "the long name is gone"
    clean(program, card)


def two_long_names_one_short_name(program, path):
    card = Card(path)
    card.folder([2], long_entry("First save of two.sav", SHORT) + long_entry("Second save of two.sav", SHORT))
    fsck(program, card, "-a")
    found = card.names([2])
    assert [name for name, _, _ in found] == ["First save of two.sav", "Second save of two.sav"], found
    assert found[0][1] != found[1][1]
    clean(program, card)


def file_of_four_gib(program, path):
    card = Card(path, clusters=131200, per_cluster=64)
    whole = list(range(3, 3 + 131072))
    card.folder([2], [entry(b"FILM    MKV", FILE, 3, 0xFFFFFFFF)])
    card.chain(whole)
    fsck(program, card, "-a")
    assert struct.unpack_from("<I", card.names([2])[0][2], 28)[0] == 0xFFFFFFFF, "the file was cut"
    clean(program, card)


def folder_as_windows_marks_it(program, path):
    """Windows keeps its own notes in the case byte; 4.2 took bit 32 to mean
    that there is no short name, and made the folder a file."""
    card = Card(path)
    names = [f"SAVES{number}     ".encode()[:11] for number in range(3)]
    card.folder([2], [entry(name, FOLDER, 3 + number, case=0x20) for number, name in enumerate(names)])
    for number in range(3):
        card.folder([3 + number], dots(3 + number) + [entry(b"GAME    SAV")])
    fsck(program, card, "-a")
    found = card.names([2])
    assert [short for _, short, _ in found] == names, [short for _, short, _ in found]
    assert all(slot[11] == FOLDER for _, _, slot in found), "a folder became a file"


CASES = (long_name_spanning_removed, long_name_spanning_renamed, two_long_names_one_short_name,
         file_of_four_gib, folder_as_windows_marks_it)


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    failed = 0
    with tempfile.TemporaryDirectory() as folder:
        for case in CASES:
            try:
                case(sys.argv[1], pathlib.Path(folder) / case.__name__)
                print("ok -", case.__name__.replace("_", " "))
            except AssertionError as error:
                failed += 1
                print("FAIL -", case.__name__.replace("_", " "), "-", error)
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
