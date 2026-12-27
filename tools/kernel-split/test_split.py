#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""needed.py on a small start, and split.py's sum against known answers and its whole blocks."""
import hashlib
import re
import runpy
import sys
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
    def split(self):
        try:
            return runpy.run_path(str(HERE / 'split.py'))
        except ModuleNotFoundError as error:
            self.skipTest(str(error))

    def test_the_updater_takes_both_apart(self):
        split = self.split()
        sys.path.insert(0, str(HERE.parents[1] / 'kernel/rocknix/provision'))
        import offline
        late = split['named'](b'kernel', b'late' * 3000)
        self.assertEqual((offline.LATE, offline.LATE_HEAD, offline.LATE_PAGE), (split['NAME'], split['HEAD'], split['PAGE']))
        for size in (0, 1, 4031, 4032, 4033, 4096, 9000):
            both = split['join'](b'\x1f' * size, late)
            self.assertEqual((len(both) - 12000) % 4096, 0)
            start, found = offline.apart(both)
            self.assertEqual((start[:size], start[size:].strip(b'\0'), found), (b'\x1f' * size, b'', late))
            self.assertEqual(offline.together(b'\x1f' * size, late), both)
            self.assertEqual(found[16:48], hashlib.sha256(b'kernel').digest())
            for bad in (both[:-1], both + b'\0', both[:-1] + b'x'):
                with self.assertRaisesRegex(ValueError, 'damaged start archive'):
                    offline.apart(bad)
        self.assertEqual(offline.apart(b'\x1f' * 9000), (b'\x1f' * 9000, None))
        self.assertEqual(offline.together(b'x', None), b'x')

    def test_sum(self):
        split = self.split()
        # From the reference implementation, seed 0.
        self.assertEqual(split['xxh64'](bytes(range(40))), 0xf5da40f1b11741e9)
        self.assertEqual(split['xxh64'](bytes(64)), 0x257b09a147b82a19)

    def test_as_in_the_kernel(self):
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        tool = (HERE / 'split.py').read_text()
        self.assertTrue(re.search(r'\+#define BLOCK\s+SZ_128K', patch))
        self.assertTrue(re.search(r'\+#define BLOCKS\s+64\n', patch))
        self.assertTrue(re.search(r'\+#define HEAD\s+64\s', patch))
        self.assertIn('BLOCK, BLOCKS, PAGE = 128 << 10, 64, 4096', tool)
        self.assertIn('HEAD, NAME = 64, ', tool)
        # A probe that order.py would follow would come to the front and test nothing.
        self.assertTrue(re.search(r'REPORTS = .*bird_probe_', (HERE / 'order.py').read_text()))


if __name__ == '__main__':
    unittest.main()
