#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""card_whole.py beside fsck.exfat on a small volume damaged one place at a time: what fsck.exfat
objects to must never be called whole. The volume is mkfs.exfat's, its files are written here."""
from pathlib import Path
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

for tool in ("mkfs.exfat", "fsck.exfat"):
    if not shutil.which(tool, path="/usr/sbin:/sbin:" + os.environ["PATH"]):
        print(f"SKIP: {tool} missing")
        sys.exit(77)
os.environ["PATH"] += ":/usr/sbin:/sbin"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import card_map  # noqa: E402
import card_whole  # noqa: E402

os.sync = lambda: None  # An image, no card.
ROUNDS = int(os.environ.get("ROUNDS", "6"))
R = random.Random(int(os.environ.get("SEED", "20261226")))
BLOCK = 4096


def seal(b, at):
    n = 32 * (b[at + 1] + 1)
    struct.pack_into("<H", b, at + 2, card_whole.turn(0, bytes(b[at:at + 2]) + bytes(b[at + 4:at + n])))


class Damage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.path = Path(folder.name)/"volume"
        with cls.path.open("wb") as f:
            f.truncate(16 << 20)
        subprocess.run(["mkfs.exfat", "-c", "4K", cls.path], check=True, capture_output=True)
        cls.image = bytearray(cls.path.read_bytes())
        fat, _, heap, cls.count, cls.root = struct.unpack_from("<IIIII", cls.image, 80)
        cls.fat, cls.heap = fat << cls.image[108], heap << cls.image[108]
        v = card_whole.Volume(cls.path)
        cls.upper, (cls.record, cls.table) = v.upper, (r[0][0] for _, r in v.fixed[1:])
        cls.used, cls.next = set(range(2, cls.root + 1)), cls.root + 1
        top = b""
        for name in ("Bird", "ROMS", "States", "A folder with a long name"):
            inner = b"".join(cls.add(f"game {i} " + "x" * R.randint(0, 30) + ".srm",
                                     R.randbytes(R.choice([0, 100, 5000, 32768, 70000]))) for i in range(R.randint(8, 25)))
            top += cls.add(name, inner.ljust((len(inner) // BLOCK + 1) * BLOCK, b"\0"), 16)
        free = cls.at(cls.root) + next(i for i in range(0, BLOCK, 32) if not cls.image[cls.at(cls.root) + i])
        cls.image[free:free + len(top)] = top
        for c in cls.used:
            cls.mark(cls.image, c, True)
        v = cls.look(cls.image)
        folders = [cls.root] + [c for p, (_, runs) in v.files.items() if p.count("/") == 1 for a, b in runs for c in range(a, b + 1)]
        cls.places = [cls.at(c) + i for c in folders for i in range(0, BLOCK, 32) if cls.image[cls.at(c) + i] == 0x85
                      and i + 32 * (cls.image[cls.at(c) + i + 1] + 1) <= BLOCK]
        cls.linked = [c for c in cls.used if struct.unpack_from("<I", cls.image, cls.fat + 4*c)[0]]

    @classmethod
    def at(cls, block):
        return cls.heap + (block - 2) * BLOCK

    @classmethod
    def mark(cls, b, block, on):
        at, bit = cls.at(cls.record) + (block - 2) // 8, 1 << (block - 2) % 8
        b[at] = b[at] | bit if on else b[at] & ~bit

    @classmethod
    def add(cls, name, data, attributes=32):
        blocks, whole = [], R.random() < .6
        while len(blocks) * BLOCK < len(data):
            cls.next += 0 if whole or not blocks else R.choice([0, 0, 1, 3])
            blocks.append(cls.next)
            cls.next += 1
        cls.used.update(blocks)
        for i, c in enumerate(blocks):
            part = data[i * BLOCK:(i + 1) * BLOCK]
            cls.image[cls.at(c):cls.at(c) + len(part)] = part
            if not whole:
                struct.pack_into("<I", cls.image, cls.fat + 4*c, [*blocks, 0xFFFFFFFF][i + 1])
        text = name.encode("utf-16-le")
        number = card_whole.turn(0, b"".join(struct.pack("<H", cls.upper[ord(c)]) for c in name))
        e = bytearray(struct.pack("<BBHHHIIIBBBBB7x", 0x85, 1 + (len(text) + 29) // 30, 0, attributes, 0,
                                  *[0x5B216000] * 3, 0, 0, 0x80, 0x80, 0x80))
        e += struct.pack("<BBBBHHQIIQ", 0xC0, 3 if whole and blocks else 1, 0, len(name), number, 0, len(data), 0,
                         blocks[0] if blocks else 0, len(data))
        for i in range(0, len(text), 30):
            e += b"\xc1\0" + text[i:i + 30].ljust(30, b"\0")
        seal(e, 0)
        return bytes(e)

    @classmethod
    def look(cls, image):
        cls.path.write_bytes(image)
        return card_whole.Volume(cls.path)

    def both(self, b):
        self.path.write_bytes(b)
        theirs = subprocess.run(["fsck.exfat", "-n", self.path], capture_output=True).returncode == 0
        try:
            ours = not card_whole.doubts(self.path)[0]
        except (ValueError, IndexError, struct.error):
            ours = False
        return theirs, ours

    def test_whole(self):
        self.assertEqual(self.both(self.image), (True, True))
        b = bytearray(self.image)
        b[106] |= card_whole.DIRTY
        self.assertEqual(self.both(b), (True, True))
        self.assertEqual(card_whole.doubts(self.path), ([], card_whole.DIRTY))
        b[106] |= card_whole.FAILED
        self.assertFalse(self.both(b)[1])

    def test_unused_allocation(self):
        """A successful read-only fsck can leave allocated space with no owner."""
        for dirty in (0, card_whole.DIRTY):
            b = bytearray(self.image)
            b[106] |= dirty
            empty = [c for c in range(2, self.count + 2) if c not in self.used]
            for block in empty[0], empty[2], empty[-1]:
                self.mark(b, block, True)
            self.path.write_bytes(b)
            self.assertEqual(card_map.look(self.path), [])
            self.assertEqual(card_whole.doubts(self.path),
                             (["unaccounted allocated clusters: 3"], dirty))
            # A bad cluster must not be offered for reuse either.
            struct.pack_into("<I", b, self.fat + 4 * empty[0], 0xFFFFFFF7)
            self.assertFalse(self.both(b)[1])

    def test_other_boot_region(self):
        b = bytearray(self.image)
        second = 12 * 512
        b[second + 106] ^= card_whole.DIRTY
        b[second + 112] = 0xFF
        self.assertTrue(self.both(b)[1])
        b[second + 84] ^= 1
        self.assertFalse(self.both(b)[1])
        b[second + 84] ^= 1
        b[second + 11 * 512] ^= 1
        self.assertFalse(self.both(b)[1])

    def test_moved_aside(self):
        """What the updater set aside is a reason to leave the mark alone."""
        keep = bytearray(self.image), set(self.used), self.next
        try:
            place = self.at(next(r for p, (_, r) in self.look(self.image).files.items() if p == "/Bird")[0][0])
            while self.image[place]:
                place += 32
            e = self.add(".lost-1", b"x" * 100)
            self.image[place:place + len(e)] = e
            self.mark(self.image, self.next - 1, True)
            self.assertEqual(card_map.look(self.path.write_bytes(self.image) and self.path), [])
            self.assertEqual(self.both(self.image), (True, False))
        finally:
            type(self).image, type(self).used, type(self).next = keep

    def test_nothing_fsck_objects_to_is_called_whole(self):
        def field(off, size, change=None, sealed=True, some=False):
            def f(b):
                at = R.choice([p for p in self.places if not some or struct.unpack_from("<I", b, p + 52)[0]])
                was = int.from_bytes(b[at + off:at + off + size], "little")
                b[at + off:at + off + size] = (change(was) if change else was ^ 1 << R.randrange(8 * size)).to_bytes(size, "little")
                if sealed:
                    seal(b, at)
            return f

        def link(change):
            def f(b):
                at = self.fat + 4 * R.choice(self.linked)
                struct.pack_into("<I", b, at, change(struct.unpack_from("<I", b, at)[0]))
            return f

        def bit(at, size):
            def f(b):
                b[at + R.randrange(size)] ^= 1 << R.randrange(8)
            return f

        def twice(b):
            a, c = R.sample([p for p in self.places if struct.unpack_from("<I", b, p + 52)[0]], 2)
            b[c + 33] = b[a + 33]
            b[c + 40:c + 48], b[c + 52:c + 64] = b[a + 40:a + 48], b[a + 52:a + 64]
            seal(b, c)

        def namesake(b):
            pairs = [(a, c) for a in self.places for c in self.places
                     if a != c and a // BLOCK == c // BLOCK and b[a + 1] == b[c + 1]]
            a, c = R.choice(pairs)
            b[c + 35:c + 38], b[c + 64:c + 32 * (b[c + 1] + 1)] = b[a + 35:a + 38], b[a + 64:a + 32 * (b[a + 1] + 1)]
            seal(b, c)

        def cut(b):
            at = R.choice(self.places)
            k, n = R.randint(1, b[at + 1]), b[at + 1] + 1
            b[at + 32*k:at + 32*n] = bytes(32 * (n - k))

        used, last = sorted(self.used), max(self.used)
        free = [c for c in range(2, self.count + 2) if c not in self.used]
        damage = {
            "a block in use marked free": lambda b: self.mark(b, R.choice(used), False),
            "two files on one block": twice, "one name twice": namesake, "a name in part": cut,
            "a chain cut short": link(lambda x: 0xFFFFFFFF), "a chain to nothing": link(lambda x: 0),
            "a chain to another file": link(lambda x: R.choice(used)), "a chain to a free block": link(lambda x: R.choice(free)),
            "a chain, one bit": link(lambda x: x ^ 1 << R.randrange(32)),
            "a checksum": field(2, 2, sealed=False), "a time": field(8, 4, sealed=False), "a name": field(66, 2),
            "a name's number": field(36, 2), "a name's length": field(35, 1), "a size": field(56, 3, some=True),
            "how much is written": field(40, 3, some=True), "written beyond the end": field(40, 3, lambda x: x + 9000, some=True),
            "the first block": field(52, 2, some=True), "in one piece or not": field(33, 1, lambda x: x ^ 2, some=True),
            "what kind it is": field(4, 2), "the first sector": bit(0, 512), "the first sectors": bit(0, 11 * 512),
            "their checksum": bit(11 * 512, 512), "the table of upper case": bit(self.at(self.table), 5836),
            "any link": bit(self.fat, 4 * last), "any mark": bit(self.at(self.record), last // 8),
            "any bit of a folder": lambda b: bit(R.choice(self.places), 160)(b),
        }
        for name, change in damage.items():
            objected = 0
            for n in range(ROUNDS):
                b = bytearray(self.image)
                change(b)
                theirs, ours = self.both(b)
                objected += not theirs
                with self.subTest(name, n=n):
                    self.assertFalse(ours and not theirs, "called whole")
            if name not in ("what kind it is", "any link"):
                self.assertTrue(objected, name)


unittest.main()
