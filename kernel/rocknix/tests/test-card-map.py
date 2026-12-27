#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""card_map.py on small exFAT volumes written here, byte by byte."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
import card_map as m

COUNT, SECTOR, HEAP = 200, 512, 16  # one sector a cluster


def entry(name, first, size, folder=False, contiguous=True):
    names = [name[i:i + 15] for i in range(0, len(name), 15)]
    out = bytearray(struct.pack("<BBHH26x", 0x85, 1 + len(names), 0, 16 if folder else 32))
    out += struct.pack("<BBxB4xQ4xIQ", 0xC0, 3 if contiguous else 1, len(name), size, first, size)
    for part in names:
        out += b"\xc1\0" + part.encode("utf-16-le").ljust(30, b"\0")
    return bytes(out)


class Card(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fat = [0] * (COUNT + 2)
        self.data, self.used = {}, set()
        self.top = []
        self.used |= {2, 3}  # the record and the root folder
        self.fat[2] = self.fat[3] = 0xFFFFFFFF

    def add(self, name, runs, into=None, contiguous=None, folder=False):
        """runs: [(first, last)]; into: the list the entry goes to."""
        blocks = [c for a, b in runs for c in range(a, b + 1)]
        contiguous = len(runs) == 1 if contiguous is None else contiguous
        self.used |= set(blocks)
        if not contiguous:
            for a, b in zip(blocks, [*blocks[1:], 0xFFFFFFFF]):
                self.fat[a] = b
        (self.top if into is None else into).append(
            entry(name, blocks[0], len(blocks) * SECTOR, folder, contiguous))

    def faults(self):
        bits = bytearray((COUNT + 7) // 8)
        for c in self.used:
            bits[(c - 2) >> 3] |= 1 << ((c - 2) & 7)
        root = struct.pack("<BB18xIQ", 0x81, 0, 2, len(bits)) + b"".join(self.top)
        self.assertLessEqual(len(root), SECTOR)
        image = bytearray((HEAP + COUNT) * SECTOR)
        image[3:11] = b"EXFAT   "
        struct.pack_into("<IIIII", image, 80, 4, 4, HEAP, COUNT, 3)
        image[108], image[109] = 9, 0
        struct.pack_into(f"<{COUNT + 2}I", image, 4 * SECTOR, *self.fat)
        for cluster, body in {2: bytes(bits), 3: root, **self.data}.items():
            at = (HEAP + cluster - 2) * SECTOR
            image[at:at + len(body)] = body
        path = self.root/"image"
        path.write_bytes(image)
        return m.look(path)

    def test_a_clean_card(self):
        inner = []
        self.add("a folder with a long name", [(10, 10)], folder=True)
        self.add("save.srm", [(11, 11)], inner)
        self.data[10] = b"".join(inner)
        self.add("game", [(20, 90)])
        self.add("pieces", [(12, 14), (100, 130), (8, 9)])
        self.assertEqual(self.faults(), [])

    def test_a_name_written_in_part(self):
        """A cut between the two sectors of one entry. The file made next has
        its entry right behind the first half, as Linux puts it there."""
        for whole in range(1, 4):
            with self.subTest(whole=whole):
                self.setUp()
                half = entry("a name of three parts, cut", 10, SECTOR)[:32*whole]
                self.add("save.srm", [(11, 11)])
                self.add("other.srm", [(11, 11)])
                self.top.insert(0, half)
                self.assertEqual(self.faults(), [("shared", "/other.srm", "/save.srm")])

    def test_what_happened_on_c(self):
        """A log without its mark, a system file on the same block, the log
        deleted, and an update file that takes the block and its chain."""
        self.add("old.log", [(30, 30)])
        self.used.discard(30)
        self.assertEqual(self.faults(), [("free", "/old.log")])
        self.top.clear()
        self.add("SYSTEM", [(20, 40)], contiguous=False)
        self.add("old.log", [(30, 30)], contiguous=True)
        self.assertEqual(self.faults(), [("shared", "/SYSTEM", "/old.log")])
        self.top.pop()
        self.used.discard(30)
        self.assertEqual(self.faults(), [("free", "/SYSTEM")])
        self.add("update", [(50, 52), (30, 30), (60, 69)])
        self.assertEqual(self.faults(), [("shared", "/SYSTEM", "/update")])

    def test_one_missing_mark_anywhere_in_a_run(self):
        self.add("game", [(17, 77)])
        for block in range(17, 78):
            self.used.discard(block)
            self.assertEqual(self.faults(), [("free", "/game")], block)
            self.used.add(block)
        self.assertEqual(self.faults(), [])

    def test_a_short_file_inside_a_long_one(self):
        self.add("long", [(20, 60)])
        self.add("inside", [(25, 26)])
        self.add("later", [(50, 51)])
        self.assertEqual(self.faults(), [("shared", "/inside", "/long"), ("shared", "/later", "/long")])

    def test_a_file_on_the_card_s_own_tables(self):
        self.add("bad", [(3, 3)])
        self.assertEqual(self.faults(), [("shared", "", "/bad")])

    def test_unreadable_volumes_are_not_called_clean(self):
        self.add("cut", [(20, 22)], contiguous=False)
        self.fat[21] = 0
        with self.assertRaises(ValueError):
            self.faults()
        self.top = [entry("outside", COUNT, 9 * SECTOR)]
        with self.assertRaises(ValueError):
            self.faults()
        (self.root/"fat").write_bytes(bytes(4096))
        with self.assertRaises(ValueError):
            m.look(self.root/"fat")

    def bird(self, name, runs, folder=True):
        """One entry in /Bird, which sits on block 10."""
        inner = []
        self.add("Bird", [(10, 10)], folder=True)
        self.add(name, runs, inner, folder=folder)
        self.data[10] = b"".join(inner)

    def test_a_kept_part_cut_while_written(self):
        """Ours to move aside, not a reason to refuse the next update."""
        self.bird("parts-kept", [(20, 22)])
        self.used.discard(21)
        ((_, path),) = self.faults()
        self.assertTrue(m.OURS.match(path), path)

    def test_an_update_s_folder_that_a_new_folder_shares(self):
        """Its mark was lost with the power, so the next folder got its block."""
        self.bird("incoming", [(11, 11)])
        inner = []
        self.add("save.srm", [(12, 12)], inner)
        self.data[11] = b"".join(inner)
        self.add("GBA", [(11, 11)], folder=True)
        self.assertEqual(self.faults(), [("shared", "/Bird/incoming", "/GBA")])
        self.bird(".lost-1", [(11, 11)])
        self.top.pop(0)
        self.assertEqual(self.faults(), [])

    def test_an_update_s_folder_with_nonsense_in_it(self):
        self.bird("incoming", [(11, 11)])
        for body in (b"\x85" * SECTOR, bytes(SECTOR - 32) + b"\x85\2" + bytes(30)):  # Linux opens neither.
            self.data[11] = body.replace(bytes(32), b"\5" + bytes(31))
            self.assertEqual(self.faults(), [])
        for body in (entry("cut", 20, 3 * SECTOR, contiguous=False), entry("far", COUNT, 9 * SECTOR)):
            self.data[11] = body.replace(bytes(32), b"\5" + bytes(31))
            self.assertEqual({(kind, name[:14]) for kind, name in self.faults()}, {("broken", "/Bird/incoming")})
        self.data[11] = entry("itself", 11, SECTOR, folder=True)
        self.assertEqual(self.faults(), [("shared", "/Bird/incoming", "/Bird/incoming/itself")])
        self.bird("apps", [(11, 11)])  # Not an update's.
        self.data[11] = entry("far", COUNT, 9 * SECTOR)
        self.top.pop(0)
        self.assertRaises(ValueError, self.faults)


class Aside(unittest.TestCase):
    def test_only_an_update_s_own_files_and_nothing_is_deleted(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            names = ("Bird/incoming/update/boot/KERNEL", "Bird/runtime/.v2.installing/SYSTEM",
                     "Bird/runtime/.bird-write", "Bird/runtime/v1/.bird-write", "Bird/runtime/.v0.deleting/SYSTEM", "Bird/runtime/v1/SYSTEM", "Bird/.lost-1/x", "Saves/a.srm",
                     "Bird/update/2-9.part", "Bird/log/.bird-write", "Bird/log/rescue.txt",
                     "Bird/apps/.bird-write", "Bird/apps/tern-1.birdapp", "Bird/languages/.bird-write", "Bird/state/.bird-write", "Bird/apps/.new-installed.tsv", "Bird/room-for-saves")
            for name in names:
                (root/name).parent.mkdir(parents=True, exist_ok=True)
                (root/name).write_text(name)
            self.assertEqual(m.aside([("free", "/Bird/runtime/v1/SYSTEM"), ("free", "/Bird/incoming2"),
                                      ("free", "/Bird/log/rescue.txt"), ("free", "/Bird/apps/tern-1.birdapp"), ("shared", "", "/Saves/a.srm")], root), [])
            moved = m.aside([("shared", "/Bird/incoming/update/boot/KERNEL", "/Saves/a.srm"),
                             ("free", "/Bird/incoming/update"), ("broken", "/Bird/runtime/.v2.installing/SYSTEM"),
                             ("free", "/Bird/runtime/.v0.deleting/SYSTEM"),
                             ("free", "/Bird/runtime/v1/.bird-write"), ("free", "/Bird/runtime/.bird-write"),
                             ("free", "/Bird/update"), ("free", "/Bird/log/.bird-write"),
                             ("free", "/Bird/apps/.new-installed.tsv"), ("shared", "/Bird/room-for-saves", "/Saves/a.srm"),
                             *(("free", f"/Bird/{name}/.bird-write") for name in ("apps", "languages", "state"))], root)
            self.assertEqual(moved, ["/Bird/apps/.bird-write", "/Bird/apps/.new-installed.tsv", "/Bird/incoming", "/Bird/languages/.bird-write", "/Bird/log/.bird-write", "/Bird/room-for-saves", "/Bird/runtime/.bird-write",
                                     "/Bird/runtime/.v0.deleting", "/Bird/runtime/.v2.installing", "/Bird/runtime/v1/.bird-write",
                                     "/Bird/state/.bird-write", "/Bird/update"])
            self.assertEqual({p.read_text() for p in root.rglob("*") if p.is_file()}, set(names))
            self.assertCountEqual([p.name for p in (root/"Bird").iterdir()],
                             [*(f".lost-{n}" for n in range(1, 14)), "apps", "languages", "log", "runtime", "state"])


class Heal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.keep = Path(folder.name)/"card", Path(folder.name)/"keep"
        (self.root/"Saves").mkdir(parents=True)
        self.save = self.root/"Saves/a.srm"
        self.save.write_bytes(b"progress")

    def test_only_small_files_that_share_nothing(self):
        (self.root/"b").write_bytes(b"b")
        with (self.root/"big").open("wb") as f:
            f.truncate(m.HEAL_BYTES + 1)
        before = self.save.stat()
        done = m.heal([("free", "/Saves/a.srm"), ("free", "/b"), ("free", "/big"), ("free", "/gone"),
                       ("free", "/Saves"), ("shared", "/b", "/c")], self.root, self.keep)
        self.assertEqual(done, ["/Saves/a.srm"])
        self.assertEqual(self.save.read_bytes(), b"progress")
        self.assertEqual(self.save.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(list(self.keep.iterdir()), [])

    def test_power_lost_at_any_step(self):
        """The next pass puts the file back, and never over a newer one."""
        real = m.put
        for stop in range(1, 4):
            self.save.write_bytes(b"progress")
            calls = []

            def put(path, data):
                calls.append(path)
                if len(calls) == stop:
                    if path.name == ".bird-heal":
                        path.write_bytes(data[:3])
                    raise OSError("power")
                real(path, data)
            m.put = put
            try:
                with self.assertRaises(OSError):
                    m.heal([("free", "/Saves/a.srm")], self.root, self.keep)
            finally:
                m.put = real
            m.restore(self.root, self.keep)
            self.assertEqual(self.save.read_bytes(), b"progress", stop)
            self.assertFalse((self.keep/"name").exists())
            self.assertEqual([p.name for p in self.save.parent.iterdir()], ["a.srm"])
        real(self.keep/"file", b"older")
        real(self.keep/"name", b"Saves/a.srm")
        m.restore(self.root, self.keep)
        self.assertEqual(self.save.read_bytes(), b"progress")


if __name__ == "__main__":
    unittest.main()
