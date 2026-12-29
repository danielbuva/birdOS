#!/usr/bin/env python3
"""Run the file browser and File sharing's common writer on made-up saves."""
# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def build(program):
    cc = os.environ.get("CC", "clang")
    if not shutil.which(cc):
        raise unittest.SkipTest(f"no {cc} on this host")
    subprocess.run([cc, "-std=gnu17", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                    "-I", ROOT/"tools/phone", HERE/"files-save-host.c", "-o", program], check=True)


class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.program = Path(work.name)/"files"
        build(cls.program)

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        self.card = self.work/"card"
        (self.work/"run").mkdir()
        self.card.mkdir()

    def put(self, name, data):
        path = self.card/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (1700000000, 1700000000))
        return path

    def act(self, job, fault="", code=0):
        done = subprocess.run([self.program, job, fault], cwd=self.work)
        self.assertEqual(done.returncode, code, (job, fault))

    def test_move(self):
        first = self.put("Downloads/A.srm", b"one")
        self.act("move")
        self.assertFalse(first.exists())
        self.assertEqual((self.card/"Downloads/B.srm").read_bytes(), b"one")

    def test_taken_name(self):
        for fault in ("lookup", "race"):
            with self.subTest(fault=fault):
                first = self.put("Downloads/A.srm", b"one")
                other = self.card/"Downloads/B.srm"
                if fault == "lookup":
                    self.put("Downloads/B.srm", b"two")
                else:
                    other.unlink(missing_ok=True)
                self.act("move", fault, 1)
                self.assertEqual(other.read_bytes(), b"two")
                self.assertEqual(first.read_bytes(), b"one")

    def test_a_card_that_cannot_say_is_asked_again(self):
        """After a cut the old game goes back. A lookup that fails doesn't mean that a new one is there."""
        kept = self.put("ROMS/GBA/B.srm.bird-1", b"old")
        self.put("Bird/incoming/journal", b"ROMS/GBA/B.srm\tROMS/GBA/B.srm.bird-1\n")
        self.act("open", "lookup")
        self.assertEqual(kept.read_bytes(), b"old")
        self.act("open")
        self.assertEqual((self.card/"ROMS/GBA/B.srm").read_bytes(), b"old")
        self.assertEqual((kept.exists(), list((self.card/"Bird/incoming").iterdir())), (False, []))

    def test_an_unfinished_move_survives_running_out_of_memory(self):
        first = self.put("Downloads/A.txt", b"one")
        second = self.put("Downloads/B.txt", b"two")
        self.act("batch", "memory")
        note = self.card/"Bird/incoming/journal"
        self.assertEqual(note.read_bytes(), b"Downloads/A.txt\tDownloads/A.txt.bird-1\n")
        self.assertFalse(first.exists())
        self.assertEqual(second.read_bytes(), b"two")
        self.act("open")
        self.assertEqual(first.read_bytes(), b"one")
        self.assertFalse(note.exists())

    def test_a_damaged_journal_with_an_unfinished_move_stays_live(self):
        kept = self.put("ROMS/GBA/B.srm.bird-1", b"old")
        text = b"cut\nROMS/GBA/B.srm\tROMS/GBA/B.srm.bird-1\n"
        note = self.put("Bird/incoming/journal", text)
        for fault in ("stream", "lookup"):
            with self.subTest(fault=fault):
                self.act("open", fault, 1)
                self.assertEqual(note.read_bytes(), text)
                self.assertEqual(kept.read_bytes(), b"old")
                self.assertFalse(note.with_name("journal.damaged").exists())
        self.act("open")
        self.assertEqual((self.card/"ROMS/GBA/B.srm").read_bytes(), b"old")
        self.assertEqual(note.with_name("journal.damaged").read_bytes(), text)
        self.assertFalse(note.exists())


if __name__ == "__main__":
    unittest.main()
