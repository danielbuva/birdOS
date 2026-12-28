#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""needed.py on a small start, split.py's sum against known answers and its whole blocks, and what a recording kernel is told and says."""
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

    def test_a_late_part_that_is_too_large(self):
        fits = self.split()['fits']
        fits(0x3f0000, 0xa8a000, 54)
        fits(0x3f0000, 0xc00000, 64)
        for much in ((0x3f0000, 0xc01000, 64), (0x400000, 0xc00000, 65)):
            with self.assertRaisesRegex(SystemExit, 'too large for this kernel'):
                fits(*much)

    def test_as_in_the_kernel(self):
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        tool = (HERE / 'split.py').read_text()
        self.assertTrue(re.search(r'\+#define BLOCK\s+SZ_128K', patch))
        self.assertTrue(re.search(r'\+#define BLOCKS\s+64\n', patch))
        self.assertTrue(re.search(r'\+#define HEAD\s+64\s', patch))
        self.assertIn('BLOCK, BLOCKS, PAGE = 128 << 10, 64, 4096', tool)
        self.assertIn('TABLES, TABLE = 5, 2 << 20', tool)
        self.assertIn('+#define EARLY_SEGMENT_EXTRA_PAGES (KERNEL_SEGMENT_COUNT + 7) /* 5: late code */', patch)
        self.assertIn('(at >> PMD_SHIFT) + 1 > 5)', patch)
        self.assertIn('HEAD, NAME = 64, ', tool)
        # A probe that order.py would follow would come to the front and test nothing.
        self.assertTrue(re.search(r'REPORTS = .*bird_probe_', (HERE / 'order.py').read_text()))

    def test_the_list_of_functions(self):
        """As record_setup() in bird-late.c reads it."""
        split = self.split()
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        self.assertIn('+		at += (further == FURTHER ? FURTHER - 1 : further) * 4;', patch)
        self.assertIn('+#define FURTHER 0xffff', patch)
        for places in ([0, 4, 8, 400], [16, 20, 4 * 0xfffe, 4 * 0xfffe * 2, 4 * (0xfffe * 2 + 0xffff), 4 * (0xfffe * 7 + 5)]):
            data, at, found = split['listed'](places, 100), 0, []
            words = [int.from_bytes(data[i:i + 2], 'little') for i in range(0, len(data), 2)] + [0]
            for i, further in enumerate(words):
                if i and not further:
                    break
                at += (0xfffe if further == 0xffff else further) * 4
                if further != 0xffff:
                    found.append(at)
            self.assertEqual((found, i), (places, len(words) - 1))
        with self.assertRaisesRegex(SystemExit, 'raise FUNCTIONS'):
            split['listed']([0, 4, 8], 3)

    def test_what_a_start_used(self):
        self.split()
        uses = runpy.run_path(str(HERE / 'used.py'))['uses']
        log = ('[ 1.0] bird-late: 4 of 30011 functions used, number.us.core.how\n[ 1.0] bird-late: used 7502.1a4.00 0.fffffff0.35\n'
               '[ 1.0] bird-late: used a.20.18\n[ 1.0] bird-late: used b.0.20\n')
        self.assertEqual(uses(log), ([(0x7502, 420, 0, 0), (0, 404, 3, 5), (10, 436, 1, 8), (11, 436, 2, 0)], 30011))
        with self.assertRaisesRegex(SystemExit, 'no list'):
            uses('[ 1.0] bird-late: all 54 blocks in place')

    def test_the_list_of_a_start(self):
        mark, = re.findall(r"^ARRIVES = '(.*?)'", (HERE / 'order.py').read_text(), re.M)
        lines = (HERE / 'before-mount.txt').read_text().splitlines()
        self.assertEqual(lines.count(mark), 1)
        names = [x for x in lines if x and x[0] != '#']
        self.assertEqual(len(names), len(set(names)))
        unit = (HERE / 'handheld-ran.txt').read_text().splitlines()
        marks = [unit.index(x) for x in re.findall(r"^(?:STORAGE|ITSELF) = '(.*?)'", (HERE / 'order.py').read_text(), re.M)]
        self.assertEqual((len(marks), marks), (2, sorted(marks)))
        self.assertEqual(len(unit), len(set(unit)))
        # What brings the late code in can't come with it.
        front = lines[:lines.index(mark)]
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        for name in ('bird_late_call', 'bird_archive_finish', 'sched_set_fifo_low', 'sched_set_normal', 'enqueue_task_rt'):
            self.assertIn(name, front)
        self.assertEqual(patch.count('+	PROVIDE(bird_soon_end = _etext)'), 1)
        self.assertIn("'bird_soon_end'", (HERE / 'split.py').read_text())


if __name__ == '__main__':
    unittest.main()
