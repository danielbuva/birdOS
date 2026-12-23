#!/usr/bin/env python3
"""Names from System.map in a kernel message without them."""
from pathlib import Path
import runpy
import unittest

TOOL = runpy.run_path(str(Path(__file__).resolve().parents[3] / "tools/system/kernel-names.py"))
MAP = """ffff800080000000 T _text
ffff800080010000 T _stext
ffff800080010000 t first
ffff800080010040 T vfs_read
ffff800080010040 t $x
ffff800080020000 D some_data
ffff800080030000 t late_init
ffff800080030100 T _einittext
ffff800080040000 D table
"""


class Names(unittest.TestCase):
    def test_names(self):
        table = TOOL["read_map"](MAP)
        for text, want in (
                ("pc : 0xffff800080010096\n", "pc : 0xffff800080010096 [vfs_read+0x56]\n"),
                (" ffff80008001003c x", " ffff80008001003c [first+0x3c] x"),
                ("lr : 0xffff800080030004", "lr : 0xffff800080030004 [late_init+0x4]"),
                # Data, a module, a stack and a longer number keep their form.
                ("x0 : ffff800080040010 x1 : ffff80007a001000", None),
                ("sp : ffff8000815a3d00", None), ("0xffff80008001009612", None)):
            self.assertEqual(TOOL["name"](text, table), want or text)

    def test_wrong_map(self):
        for text in ("", "ffff800080000000 D x\n"):
            with self.assertRaises(ValueError):
                TOOL["read_map"](text)


if __name__ == "__main__":
    unittest.main()
