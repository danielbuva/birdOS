#!/usr/bin/env python3
"""Exercise a confirmed move with duplicate basenames and unavailable content."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"provision"))
from relocate import relocate


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class Relocation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = "GB/One/Before.gb"
        self.new = "GB/Two/鳥 & #2's.gb"
        self.args = self.root, self.old, self.new
        self.state = self.root/"Bird/state"
        put(self.state/"save-profile", b"bird-saves-v1\n")
        put(self.root/"ROMS"/self.new, b"new location")
        self.missing = b"/storage/roms/GB/Card2/Before.gb\n"
        self.before = b"/storage/roms/"+self.old.encode()
        self.after = b"/storage/roms/"+self.new.encode()
        put(self.state/"favorites.txt", self.before+b"\r\n"+self.missing)
        put(self.state/"recent.txt", self.before+b"\n")
        self.save = self.root/"Saves"/self.old/"Before.srm"
        self.dest = self.root/"Saves"/self.new/"鳥 & #2's.srm"
        put(self.save, b"save")
        put(self.root/"States/gambatte"/self.old/"Before.state.auto", b"state")

    def test_resume(self):
        plan = relocate(*self.args)
        self.assertEqual(len(plan), 4)
        self.assertFalse(self.dest.exists())
        def interrupt(step):
            if step == stop:
                raise InterruptedError
        for stop in ("copy","reference"):
            self.assertRaises(InterruptedError, relocate, *self.args, apply=True, checkpoint=interrupt)
            self.assertEqual(self.save.read_bytes(), b"save")
        relocate(*self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"save")
        self.assertEqual((self.root/"States/gambatte"/self.new/"鳥 & #2's.state.auto").read_bytes(), b"state")
        self.assertEqual((self.state/"favorites.txt").read_bytes(), self.after+b"\r\n"+self.missing)
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.after+b"\n")
        self.assertEqual(relocate(*self.args, apply=True), [])

    def test_conflict(self):
        put(self.dest, b"another game")
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"another game")
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")

    def test_missing_and_links(self):
        for name in ("GB/Card2/Missing.gb", "GB/../Before.gb", "GB/A\nB.gb", "NES/Before.gb"):
            self.assertRaises(ValueError, relocate, self.root, self.old, name, apply=True)
        (self.root/"Saves/GB/Two").symlink_to(self.state)
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertFalse((self.state/"鳥 & #2's.gb").exists())

    def test_ambiguous(self):
        put(self.root/"ROMS"/self.old, b"both present")
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertFalse(self.dest.exists())


if __name__ == "__main__":
    unittest.main()
