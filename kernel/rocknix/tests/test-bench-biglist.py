#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/bench/biglist.py: the same names every time, and nothing overwritten."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class BigList(unittest.TestCase):
    def test_same_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "a.gb").write_bytes(b"rom")

            def make(where):
                return subprocess.run([sys.executable, "-B", "tools/bench/biglist.py", tmp / "a.gb", tmp / where],
                                      capture_output=True)
            self.assertEqual(make("one").returncode, 0)
            self.assertEqual(make("two").returncode, 0)
            first = sorted(p.name for p in (tmp / "one").iterdir())
            self.assertEqual(len(first), 300)
            self.assertEqual(first, sorted(p.name for p in (tmp / "two").iterdir()))
            self.assertNotEqual(make("one").returncode, 0)


if __name__ == "__main__":
    unittest.main()
