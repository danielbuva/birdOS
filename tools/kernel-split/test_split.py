#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""needed.py on a small start, and split.py's sum against known answers and its whole blocks."""
import re
import runpy
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
needed = runpy.run_path(str(HERE / 'needed.py'))['needed']


class Needed(unittest.TestCase):
    symbols = sorted([(0x1000, 'start'), (0x2000, 'bird_late'), (0x2000, 'one'), (0x2000, 'one_too'), (0x2100, 'two'),
                      (0x2200, 'three'), (0x3000, 'bird_late_end'), (0x3000, 'mount')])

    def test_until_the_mount(self):
        trace = [0x1000, 0x2104, 0x2008, 0x2100, 0x1010, 0x3004, 0x2200]
        self.assertEqual(needed(self.symbols, trace, 'mount'), ['two', 'bird_late', 'one', 'one_too'])

    def test_a_start_that_ends_early(self):
        with self.assertRaises(SystemExit):
            needed(self.symbols, [0x1000, 0x2104], 'mount')


class Split(unittest.TestCase):
    def test_sum(self):
        try:
            split = runpy.run_path(str(HERE / 'split.py'))
        except ModuleNotFoundError as error:
            self.skipTest(str(error))
        # From the reference implementation, seed 0.
        self.assertEqual(split['xxh64'](bytes(range(40))), 0xf5da40f1b11741e9)
        self.assertEqual(split['xxh64'](bytes(64)), 0x257b09a147b82a19)

    def test_as_in_the_kernel(self):
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        tool = (HERE / 'split.py').read_text()
        self.assertRegex(patch, r'\+#define BLOCK\s+SZ_128K')
        self.assertRegex(patch, r'\+#define BLOCKS\s+64\n')
        self.assertIn('BLOCK, BLOCKS, PAGE = 128 << 10, 64, 4096', tool)
        # A probe that order.py would follow would come to the front and test nothing.
        self.assertTrue(re.search(r'REPORTS = .*bird_probe_', (HERE / 'order.py').read_text()))


if __name__ == '__main__':
    unittest.main()
