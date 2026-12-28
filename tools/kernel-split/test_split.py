#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""needed.py on a small start, split.py's sum against known answers and its whole blocks, what a recording kernel is told and says,
and which two early archives fit together."""
import gzip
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

    def test_the_table_of_the_second_archive(self):
        """struct table in bird-late.c: two words and a sum, 64 rows of the same, then ARCHIVE bytes for the second archive."""
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        tool = (HERE / 'split.py').read_text()
        self.assertTrue(re.search(r"struct\.pack\('<4IQ', place, len\(packed\), len\(second\), first, xxh64\(packed\)\)", tool))
        fields = re.search(r'\+\tstruct \{\n((?:\+\t\t.*\n)+)\+\t\} archive;', patch)[1]
        found = [(kind, name.strip()) for kind, names in re.findall(r'\t(u32|u64)\s+([\w, ]+);', fields) for name in names.split(',')]
        self.assertEqual(found, [('u32', 'at'), ('u32', 'bytes'), ('u32', 'size'), ('u32', 'behind'), ('u64', 'sum')])
        self.assertIn('\nARCHIVE = 24 ', tool)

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


def newc(*files):
    """An archive of (name, mode, content) or (name, mode, content, links)."""
    out = b''
    for name, mode, data, *links in (*files, ('TRAILER!!!', 0, b'')):
        fields = 0, mode, 0, 0, *(links or [1]), 0, len(data), 0, 0, 0, 0, len(name) + 1, 0
        out += ('070701' + ''.join(f'{n:08x}' for n in fields)).encode() + name.encode() + b'\0'
        out += bytes(-len(out) % 4) + data
        out += bytes(-len(out) % 4)
    return out + bytes(-len(out) % 512)


class Second(unittest.TestCase):
    FOLDER, FILE, LINK = 0o40755, 0o100755, 0o120777
    tool = runpy.run_path(str(HERE / 'second.py'))
    first = newc(('.', FOLDER, b''), ('dev', FOLDER, b''), ('usr', FOLDER, b''), ('usr/bin', FOLDER, b''), ('init', FILE, b'small'))

    def fit(self, *files):
        self.tool['fit'](self.first, newc(*files))

    def test_what_fits(self):
        files = (('./dev', self.FOLDER, b''), ('usr/bin', self.FOLDER, b''), ('usr/bin/busybox', self.FILE, b'x' * 700),
                 ('usr/bin/sh', self.LINK, b'busybox'), ('usr/lib', self.FOLDER, b''), ('usr/lib/libc.so', self.FILE, b''))
        self.fit(*files)
        self.assertEqual(self.tool['names'](newc(*files))['usr/bin/busybox'], [(self.FILE, 1, b'x' * 700)])

    def test_what_does_not(self):
        for files, why in (
                ([('init', self.FILE, b'')], 'init is in both'),
                ([('init', self.FOLDER, b'')], 'init is in both'),
                ([('usr', self.LINK, b'elsewhere')], 'usr is in both'),
                ([('usr', 0o40700, b'')], 'two modes'),
                ([('dev/null', self.FILE, b'')], 'below a mount'),
                ([('run', self.LINK, b'var')], 'below a mount'),
                ([('opt/tool', self.FILE, b'')], 'has no folder'),
                ([('etc', self.FILE, b''), ('etc/hosts', self.FILE, b'')], 'has no folder'),
                ([('tool', self.FILE, b'')] * 2, 'is twice'),
                ([('tool', self.FILE, b'', 2)], 'neither a folder'),
                ([('tty', 0o20600, b'')], 'neither a folder'),
                ([('usr/../init', self.FILE, b'')], 'no such name'),
                ([('n' * 254, self.FILE, b'')], 'no such name'),
                ([('link', self.LINK, b'')], 'no such name'),
                ([], 'is empty')):
            with self.subTest(why=why, files=files), self.assertRaisesRegex(ValueError, why):
                self.fit(*files)

    def test_archives_behind_each_other(self):
        one, two = newc(('usr', self.FOLDER, b'')), newc(('usr/bin', self.FOLDER, b''))
        both = gzip.compress(one) + bytes(100) + gzip.compress(two)
        self.assertEqual(self.tool['plain'](both), one + two)
        self.assertEqual(list(self.tool['names'](one + two)), ['usr', 'usr/bin'])
        for bad in (one[:200], one + b'more'):
            with self.assertRaises(ValueError):
                self.tool['names'](bad)


if __name__ == '__main__':
    unittest.main()
