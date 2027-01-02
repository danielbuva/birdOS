#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""needed.py on a small start, split.py's sum against known answers and its whole blocks, what a recording kernel is told and says,
and which two early archives fit together."""
import gzip
import hashlib
import re
import runpy
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
needed = runpy.run_path(str(HERE / 'needed.py'))['needed']


class Trail(unittest.TestCase):
    reader = runpy.run_path(str(HERE / 'read-trail.py'))
    log = (b'1 0 setup 3000 20 4 6\n1f 2 needs 3aa000 a 1\n20 2 own read 9010 44 0 1\n'
           b'2b 3 needs 403f00 11\n2c 2 own read 9010 100 0 1\n2d 3 own read 9020 4004\n')
    filed = log + reader['END']
    raw = reader['START'] + filed

    def test_a_request_on_another_core_does_not_replace_the_first(self):
        answer = self.reader['report'](self.filed)
        self.assertEqual(answer.count('sector 0x9010'), 2)
        self.assertIn('32 us  core 2', answer)
        self.assertIn('response CRC', answer)
        self.assertIn('response timeout', answer)
        self.assertIn('offset 0x3aa000, block 10', answer)
        self.assertNotIn('0x403f00', answer)
        self.assertNotIn('0x9020', answer)

    def test_cleared_memory_needs_the_filed_record(self):
        report = self.reader['report']
        live = b'DBGC' + struct.pack('<II', 0, len(self.raw)) + self.raw
        old = b'DBGC' + bytes(8) + self.raw
        self.assertEqual(report(live), report(self.filed + b'ECC report\n', old))
        for bad in (old, live[:-1], b'DBGC', self.raw[:-1], self.filed.replace(b' 100 ', b' x '),
                    self.filed.replace(b' 0 1\n', b'\n')):
            with self.assertRaises(ValueError):
                report(bad)
        with self.assertRaisesRegex(ValueError, 'differ'):
            report(self.filed, old.replace(b' 9010 ', b' 9011 '))


class Needed(unittest.TestCase):
    symbols = sorted([(0x1000, 'start'), (0x2000, 'bird_late'), (0x2000, 'one'), (0x2000, 'one_too'), (0x2100, 'two'),
                      (0x2200, 'three'), (0x3000, 'bird_late_end'), (0x3000, 'mount')])

    def test_until_the_mount(self):
        trace = [0x1000, 0x2104, 0x2008, 0x2100, 0x1010, 0x3004, 0x2200]
        self.assertEqual(needed(self.symbols, trace, 'mount'), ['two', 'bird_late', 'one', 'one_too'])

    def test_same_name_at_two_addresses(self):
        qualify = runpy.run_path(str(HERE / 'needed.py'))['qualified']
        symbols = sorted(self.symbols + [(0x2000, 'check'), (0x2100, 'check.isra.0')])
        ranges = [(0x2000, 0x2100, 'a/start.o'), (0x2100, 0x2200, 'b/start.o')]
        names = qualify(symbols, ranges)
        self.assertEqual(needed(symbols, [0x2104, 0x3000], 'mount', copies=names), ['check.isra.0@b/start.o', 'two'])
        self.assertEqual(qualify(symbols, []), {})

    def test_a_start_that_ends_early(self):
        with self.assertRaises(SystemExit):
            needed(self.symbols, [0x1000, 0x2104], 'mount')


class Order(unittest.TestCase):
    def order(self):
        try:
            return runpy.run_path(str(HERE / 'order.py'))
        except ModuleNotFoundError as error:
            self.skipTest(str(error))

    def test_file_of_a_function(self):
        order = self.order()
        names = order['copies']({1: ['check'], 2: ['check'], 3: []}, {1: 'a/start.o', 2: 'b/start.o'})
        ran = order['ran']
        self.assertEqual(ran(set(names), names, {'check'}), {1, 2, 3})
        self.assertEqual(ran(set(names), names, {order['base']('check.isra.0@b/start.o')}), {2, 3})
        self.assertNotEqual(order['label'](1, '.text.check'), order['label'](2, '.text.check'))
        self.assertEqual(order['label'](2, '.text'), '.text')

    def test_pools(self):
        order = self.order()

        class Section(dict):
            def __init__(self, name):
                super().__init__(sh_size=8)
                self.name = name

        files = ['drivers/input/buttons.o', 'arch/arm64/mm/bird-late.o', 'lib/zstd/decompress/zstd_decompress.o',
                 'drivers/mmc/host/sunxi-mmc.o', 'kernel/panic.o', 'fs/pstore/ram.o']
        code = [Section('.text.check'), Section('.text.check')]
        text = ' .text.check 0x0 0x8 a.o\n .text.check 0x0 0x8 b.o\n'
        self.assertEqual(order['inputs'](code, text, r'\.text\.\S+'), {0: 'a.o', 1: 'b.o'})
        with self.assertRaises(ValueError):
            order['inputs'](code, text.replace('0x8 b.o', '0x4 b.o'), r'\.text\.\S+')
        for name in ('.rodata', '.rodata.str1.8', '.rodata.str1.1'):
            parts = [Section(name) for path in files]
            rows = [f' {name}\n                0x0000 0x8 {path}\n' for path in files]
            keep = order['pools'](parts, ''.join(rows))
            self.assertEqual(keep, set(range(1, len(parts))))
            self.assertNotEqual(order['label'](0, name), order['label'](1, name))
            self.assertEqual(order['with_tables']({20: (1,)}, {0: {20}, 1: {20}}, set(), keep),
                             {20: (1,), 0: (1, 0)})
            with self.assertRaises(ValueError):
                order['pools'](parts, ''.join(rows[1:]))
            with self.assertRaises(ValueError):
                order['pools'](parts, ''.join(rows).replace('0x8', '0x9', 1))
        for name in ('.init.rodata', '__param', '__bug_table', '__ksymtab_strings', '.rodata.key'):
            self.assertEqual(order['label'](1, name), name)

    def test_first_block(self):
        order = self.order()
        code = {1: (0,), 2: (1,), 3: (2,)}
        readers = {4: {2}, 5: {3}, 6: {4}}
        place = order['with_tables'](code, readers, set(), set())
        keep = order['early_pools'](place, {1: 65532, 2: 4, 3: 4}, {4, 5})
        self.assertEqual(keep, {4})
        self.assertEqual(order['with_tables'](code, readers, set(), keep), {**code, 5: (2, 5)})

    def test_writable_readers(self):
        order = self.order()
        writable = order['WRITABLE']
        for name in ('.data.driver', '.data.rel.ro.driver'):
            self.assertTrue(writable.fullmatch(name))
        for name in ('.data', '.data.rel.ro', '.data..percpu', '.init.data.driver', '__param', '.data..ro_after_init'):
            self.assertFalse(writable.fullmatch(name))
        # Registration (1) names a driver (3), which names a table (4)
        # and its strings (5). The probe (2) runs later.
        seq = {1: (0, 1), 2: (0, 9)}
        users = {3: {1, 4}, 4: {2, 3}, 5: {4}, 6: {7}, 7: {6}}

        def place(protected=()):
            return order['with_tables'](seq, users, {3}, set(protected))

        self.assertEqual(place(), {**seq, 4: (0, 1, 4), 5: (0, 1, 5)})
        self.assertEqual(place({3}), seq)
        self.assertEqual(place({4}), seq)
        users[3].add(7)  # a cycle with no known user also names the driver
        self.assertEqual(place(), seq)
        users[3].remove(7)
        users[3].add(8)  # a front reader anywhere in the cycle
        self.assertEqual(place(), seq)

    def test_cold_code(self):
        order = self.order()
        for name in ('.text', '.text.unlikely', '.text.hot.foo', '.init.text.foo', '.entry.text'):
            self.assertFalse(order['COLD'].fullmatch(name))
        self.assertTrue(order['COLD'].fullmatch('.text.unlikely.worker.constprop.0'))
        move = order['cold_parts']
        users = {2: {1}, 3: {2}, 4: set(), 5: {5}}
        self.assertEqual(move({2, 3, 4, 5}, users, {1}, set()), {2, 3})
        for pinned in ({1}, {2}):
            self.assertEqual(move({2, 3}, users, {1}, pinned), set())
        self.assertEqual(move({2, 3}, {2: {3}, 3: {2}}, {1}, set()), set())
        users[2].add(6)   # a pointer in an early table
        self.assertEqual(move({2, 3}, users, {1}, set()), set())

    def test_start_code(self):
        late = self.order()['late_start']
        # Files 1 to 5. 2 is named by 1 only, 3 by a function in front (9), 4 by 3, and 5 by itself.
        users = {2: {1}, 3: {9}, 4: {3}, 5: {5}, 1: set()}
        self.assertEqual(late({1, 2, 3, 4, 5}, users), {1, 2, 5})
        self.assertEqual(late({2, 4, 5}, users), {5})       # 1 stays in front, and so does what it names

    def test_who_names_start_code(self):
        order = self.order()
        for own in '.init.text.drivers/mmc/host/sunxi-mmc.c', '.exit.text.fs/ext4/super.c':
            self.assertTrue(order['START'].fullmatch(own))
        for other in '.init.text', '.exit.text', '.text.init', '.init.data.x', '.meminit.text.x':
            self.assertFalse(order['START'].fullmatch(other), other)
        for table in '.initcall1.init', '.initcall6s.init', '.initcallrootfs.init', '.exitcall.exit', '__bug_table', '.discard.addressable':
            self.assertTrue(order['CALLED_LATE'].fullmatch(table), table)
        # These run, or are read, before anybody could bring missing code in.
        for table in ('.initcallearly.init', '.initcall0.init', '.initcall0s.init', '.con_initcall.init', '.init.setup', '__param', '__irqchip_of_table',
                      '__timer_of_table', '__clk_of_table', '__reservedmem_of_table', '__earlycon_table', '.init.data', '.init.rodata', '__ex_table',
                      '.altinstructions', '.data', '.ref.text', '.text.driver_probe_device'):
            self.assertFalse(order['CALLED_LATE'].fullmatch(table), table)

    def test_the_names_that_modules_look_up(self):
        exported = self.order()['exported']
        tables = [f'__{kind}{gpl} : AT(ADDR(__{kind}{gpl}) - 0) {{ __start___{kind}{gpl} = .; KEEP(*(SORT(___{kind}{gpl}+*))) }}'
                  for kind in ('ksymtab', 'kcrctab') for gpl in ('', '_gpl')] + ['__ksymtab_strings : AT(0) { *(__ksymtab_strings) }']
        rest, found = exported(f'a = .; {" ".join(tables)} __param : AT(0) {{ *(__param) }}')
        self.assertEqual(rest.split(), 'a = .; __param : AT(0) { *(__param) }'.split())
        self.assertEqual([x.split()[0] for x in found.splitlines()],
                         ['__start___ksymtab', '__start___ksymtab_gpl', '__start___kcrctab', '__start___kcrctab_gpl', '*(__ksymtab_strings)'])
        with self.assertRaisesRegex(SystemExit, '4 tables'):
            exported(' '.join(tables[1:]))

    def test_what_no_recording_shows(self):
        order = self.order()
        unit = ['probe', 'mark', 'clock', 'card', 'late']
        text = '# why\nafter probe\nhandler thread clock\nprobe late\n\nafter card\nplug\n'
        self.assertEqual(order['with_cases'](unit, text), ['probe', 'handler', 'thread', 'clock', 'late', 'mark', 'card', 'plug'])
        self.assertEqual(unit, ['probe', 'mark', 'clock', 'card', 'late'])
        with self.assertRaises(SystemExit):
            order['with_cases'](unit, 'after gone\nhandler\n')
        # The files fit together, and none of these waits for Linux's own reads.
        read = lambda name: (HERE / name).read_text()
        unit = read('handheld-ran.txt').splitlines()
        both = order['with_cases'](unit, read('handheld-cases.txt'))
        cases = {x for line in read('handheld-cases.txt').splitlines() if line[:1] != '#' and line[:6] != 'after ' for x in line.split()}
        self.assertEqual({x for x in both if x[:1] != '#'}, {x for x in unit if x[:1] != '#'} | cases)
        self.assertLess(max(map(both.index, cases)), both.index(order['ITSELF']))
        # This callee exists only with probe_later. Keep it ready for the
        # first read of /sys/kernel/files_later, even on a quiet start.
        self.assertLessEqual(both.index('probe_later_wait'), both.index('files_later_show') + 1)
        self.assertIn('regmap_irq_thread', order['handlers']('ret = request_threaded_irq(irq, NULL, regmap_irq_thread, flags, name, d);'))

    def test_the_middle_part(self):
        order = self.order()
        soon = ['early', 'both', order['MAPS'], 'both', 'tree', 'first@a.o', 'smp_init', 'later', 'first']
        names = {1: ['early'], 2: ['both'], 3: ['first', 'first@a.o'], 4: ['tree'], 5: ['later'], 6: ['never'], 7: ['first', 'first@b.o']}
        # A second copy that ran later, and what no list has, stay where they are.
        self.assertEqual(order['middle_part'](set(names), names, soon), [4, 3])
        self.assertEqual(order['middle_part']({3, 5}, names, soon), [3])

    def test_onward_order(self):
        order = self.order()
        unit = (HERE / 'handheld-ran.txt').read_text().splitlines()
        cases = (HERE / 'handheld-cases.txt').read_text()
        trial = order['with_cases'](unit, cases)
        names = ('__arm64_sys_setpgid security_task_setpgid cgroup_enter_frozen '
                 'cgroup_update_frozen cgroup_update_frozen_flag cgroup_leave_frozen '
                 'input_close_device input_dev_poller_stop gamepad_close drm_gem_vm_close '
                 'fb_release drm_fbdev_dma_fb_release vfs_fsync_range __input_release_device '
                 'put_fb_info str_to_user input_grab_device __arm64_sys_close_range '
                 'netlink_release __arm64_sys_pidfd_open mas_wr_spanning_store '
                 'rumble_enable_show wb_update_bandwidth sync_blockdev_range').split()
        for name in names:
            self.assertEqual(trial.count(name), 1, name)
            self.assertLess(trial.index(name), trial.index(order['ITSELF']), name)
        # A trace that used the function earlier must keep its place.
        before = [names[0], order['STORAGE'], order['ITSELF']]
        example = 'after ' + order['STORAGE'] + '\n' + ' '.join(names)
        self.assertEqual(order['with_cases'](before, example), before[:2] + names[1:] + before[2:])

    def test_middle_tables(self):
        move = self.order()['middle_tables']
        sizes = {1: 65532, 2: 12, 3: 4, 4: 4}
        # 6 is code in a later block, 9 is a table already there.
        # The first piece of code and an outside reader both pin data.
        readers = {7: {2, 3}, 8: {3, 4, 6, 9}, 9: {6}, 10: {8, 11},
                   11: {10}, 12: {4}, 13: {3, 5}, 14: {13}, 15: {6},
                   16: {3, 15}, 17: {18}, 18: {17}}
        def part(*keep):
            return move(list(sizes), {6, 9}, readers, sizes, set(keep))

        self.assertEqual(part(), [1, 2, 3, 8, 10, 11, 4, 12])
        self.assertEqual(part(8), [1, 2, 3, 4, 12])
        self.assertEqual(part(11), [1, 2, 3, 8, 4, 12])
        readers[8].add(1)
        self.assertEqual(part(), [1, 2, 3, 4, 12])
        sizes[1] = 1
        self.assertEqual(part(), [1, 2, 3, 4])

    def test_more_of_the_middle_part(self):
        order = self.order()
        # Whole functions in their order, until the next one doesn't fit
        sizes = {'a': 100, 'b': 50, 'c': 30, 'd': 10}
        self.assertEqual(order['longer'](['a'], ['b', 'c', 'd'], sizes, 185), (['a', 'b', 'c'], ['d']))
        self.assertEqual(order['longer'](['a'], ['b', 'c', 'd'], sizes, 120), (['a'], ['b', 'c', 'd']))
        self.assertEqual(order['longer'](['a'], ['b', 'c', 'd'], sizes, 90), (['a'], ['b', 'c', 'd']))
        self.assertEqual(order['longer'](['a'], ['b', 'c', 'd'], sizes, 1000), (['a', 'b', 'c', 'd'], []))

    def test_cut_clear_of_tables_and_cold_code(self):
        longer = self.order()['longer']
        late = ['one', 'two', 'table', 'literal', 'cold', 'three']
        trailing = {'table', 'literal', 'cold'}
        sizes = dict.fromkeys(late + ['must'], 8)
        for limit in range(16, 48):
            self.assertEqual(longer(['must'], late, sizes, limit, trailing),
                             (['must', 'one'], late[1:]))
        self.assertEqual(longer(['must'], late, sizes, 48, trailing),
                         (['must'] + late[:5], ['three']))
        self.assertEqual(longer(['must'], late, sizes, 8, trailing), (['must'], late))

    def test_the_lines_that_divide_the_list(self):
        order = self.order()
        lines = (HERE / 'before-mount.txt').read_text().splitlines()
        self.assertEqual([lines.count(order[name]) for name in ('MAPS', 'ARRIVES', 'OWN')], [1, 1, 1])
        self.assertLess(lines.index('bird_late_setup'), lines.index(order['MAPS']))
        self.assertLess(lines.index(order['MAPS']), lines.index(order['OTHERS']))
        self.assertLess(lines.index(order['OTHERS']), lines.index(order['ARRIVES']))
        self.assertLess(lines.index(order['ARRIVES']), lines.index(order['OWN']))
        self.assertLess(lines.index('rht_unlock@fs/pidfs.o'), lines.index(order['ARRIVES']))
        self.assertLess(lines.index('sched_init_smp'), lines.index(order['ARRIVES']))    # Its threads begin right after that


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

    def test_the_first_blocks_stand_alone(self):
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        self.assertEqual(int(re.search(r'\+#define ALONE\s+(\d+)\s', patch)[1]), self.split()['ALONE'])
        # Not before there is a second core, and before every list that order.py takes late start code from.
        self.assertTrue(re.search(r'\n sched_init_smp\(\);\n\+bird_late_begin\(\);\n', patch.replace('\t', '')))

    def test_the_table_of_the_second_archive(self):
        """struct table in bird-late.c: two words and a sum, 64 rows of the same, then ARCHIVE bytes for the second archive."""
        patch = (HERE.parent / 'system/kernel-split.patch').read_text()
        tool = (HERE / 'split.py').read_text()
        self.assertTrue(re.search(r"struct\.pack\('<4IQ', place, len\(packed\), len\(second\), last, xxh64\(packed\)\)", tool))
        fields = re.search(r'\+\tstruct \{\n((?:\+\t\t.*\n)+)\+\t\} archive;', patch)[1]
        found = [(kind, name.strip()) for kind, names in re.findall(r'\t(u32|u64)\s+([\w, ]+);', fields) for name in names.split(',')]
        self.assertEqual(found, [('u32', 'at'), ('u32', 'bytes'), ('u32', 'size'), ('u32', 'behind'), ('u64', 'sum')])
        self.assertIn('\nARCHIVE = 24 ', tool)
        # Behind every block that the card's driver waits for, and in what START reads: rest() begins with the block after that.
        self.assertIn('for wanted in (soon, driver))', tool)
        self.assertIn('if second and i == last - 1:', tool)
        self.assertIn("driver = -(-at['bird_driver_end'] // BLOCK)", tool)

    def test_the_middle_part(self):
        self.split()
        middle = runpy.run_path(str(HERE / 'middle.py'))
        text = (HERE.parents[1] / 'kernel/bird-boot/middle.h').read_text()
        known = {name: int(number, 16 if number[:2] == '0x' else 10) for name, number in re.findall(r'#define MIDDLE_(\w+)\s+(\w+?)(?:UL)?\s', text)}
        self.assertEqual([known[x] for x in ('FILE', 'DATA', 'EACH', 'PIECE', 'PIECES', 'STEP')],
                         [middle[x] for x in ('FILE', 'DATA', 'EACH', 'PIECE', 'PIECES', 'STEP')])
        self.assertEqual(middle['HEAD'].size, 512)
        plain, second = bytes(range(256)) * 176, runpy.run_path(str(HERE / 'second.py'))
        archive = gzip.compress(b'behind', mtime=0)
        for size in (1, 3500, 64928, 64929, 200001):
            packed = hashlib.shake_128(b'packed').digest(size)
            head = middle['head'](4096 * 700, plain, packed)
            file = middle['wrap'](head + packed)
            fields, found, end = middle['unwrap'](file + archive)
            self.assertEqual((found, end, len(file) % 4096), (packed, len(file), 0))
            self.assertEqual(fields[:5], (b'BMIDDLE1', 4096 * 700, len(plain), size, 2))
            self.assertEqual(fields[6], middle['xxh64'](plain[:32768]))
            # For whoever takes the archives out it isn't there.
            self.assertTrue(second['plain'](file + archive).endswith(b'behind'))
            self.assertEqual(second['names'](second['plain'](file)), {})
            # A theme's program takes them apart and lays them behind each other again.
            sys.path.insert(0, str(HERE.parents[1] / 'kernel/rocknix/provision'))
            import themes
            parts = [stored for stored, _ in themes.pieces(file + archive)]
            self.assertEqual(b''.join(part + bytes(-len(part) % 512) for part in parts[:-1]) + parts[-1], file + archive)
        self.assertIsNone(middle['unwrap'](archive))
        # What split.py writes into the kernel's table, and what Linux reads there.
        patch = (HERE.parent / 'system/middle-part.patch').read_text()
        self.assertTrue(re.search(r'\+#define MIDDLE\s+SZ_32K', patch))
        fields = re.search(r'\+\tstruct \{\n((?:\+\t\t.*\n)+)\+\t\} middle;', patch)[1]
        found = [(kind, name.strip()) for kind, names in re.findall(r'\t(u32|u64)\s+([\w, ]+);', fields) for name in names.split(',')]
        self.assertEqual(found, [('u32', 'at'), ('u32', 'bytes'), ('u64', 'sum'), ('u64', 'head'), ('u32', 'before')])
        self.assertIn("struct.pack('<2I2Q2I', place, len(packed), xxh64(packed), xxh64(head), len(before), 0)", (HERE / 'split.py').read_text())
        with self.assertRaises(ValueError):
            middle['unwrap'](file[:65536] + bytes(len(file) - 65536))
        with self.assertRaises(ValueError):         # START would wait for this step for ever
            middle['wrap'](b'\x2d\xb1\xad\xde' * 5000)
        with self.assertRaises(ValueError):
            middle['head'](4096, bytes(61 << 15), b'')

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
        self.assertEqual(split['with_list'](b'abcdef', b'XY', 2), b'abXYef')
        with self.assertRaises(SystemExit):     # an address where an offset belongs put it behind the Image, and nothing was recorded
            split['with_list'](b'abcdef', b'XY', 0xffff800080000002)

    def test_what_a_start_used(self):
        self.split()
        uses = runpy.run_path(str(HERE / 'used.py'))['uses']
        log = ('[ 1.0] bird-late: 4 of 30011 functions used, number.us.core.how\n[ 1.0] bird-late: used 7502.1a4.00 0.fffffff0.35\n'
               '[ 1.0] bird-late: used a.20.18\n[ 1.0] bird-late: used b.0.20\n')
        self.assertEqual(uses(log), ([(0x7502, 420, 0, 0), (0, 404, 3, 5), (10, 436, 1, 8), (11, 436, 2, 0)], 30011))
        with self.assertRaisesRegex(SystemExit, 'no list'):
            uses('[ 1.0] bird-late: all 54 blocks in place')
        # A missing line changes all later times, which are stored as differences.
        for bad in (log+log, log.partition(' a.20.18')[0], log.replace('a.20.18', 'a.20.48'),
                    log.replace('b.0.20', 'a.0.20'), log.replace('7502', f'{30011:x}'), log.replace('1a4', '1'),
                    log.replace('b.0.20', 'b.0.2'), log.replace('4 of', '0 of')):
            with self.subTest(log=bad), self.assertRaises(SystemExit):
                uses(bad)

    def test_recorded_blocks_start_after_the_middle(self):
        block = runpy.run_path(str(HERE / 'used.py'))['block_of']
        at = dict(bird_late=0x200000, bird_middle_end=0x262000, bird_driver_end=0x2a1000)
        for address, name in ((0x200000, 'middle'), (0x261ffc, 'middle'), (0x262000, '0'),
                              (0x27fffc, '0'), (0x280000, '1'), (0x2bfffc, '2'), (0x2c0000, '3+')):
            self.assertEqual(block(at, address-at['bird_late']), name)
        del at['bird_middle_end']
        self.assertEqual(block(at, 0), '0')
        self.assertEqual(block(at, 0x62000), '3')

    def test_two_lists_of_a_handheld(self):
        self.split()
        used = runpy.run_path(str(HERE / 'used.py'))
        old, new = ['# A header', 'a', 'b', 'x', 'STORE', 'c', 'y', 'SELF', 'd'], ['b', 'a', 'STORE', 'x', 'd', 'SELF', 'c', 'e']
        both = [used['parts'](lines, ('STORE', 'SELF')) for lines in (old, new)]
        self.assertEqual(both, [[['a', 'b', 'x'], ['c', 'y'], ['d']], [['b', 'a'], ['x', 'd'], ['c', 'e']]])
        self.assertEqual(used['joined'](both[1], both[0]), [['b', 'x', 'a'], ['c', 'y', 'd'], ['e']])

    def test_which_switches_can_move(self):
        first = runpy.run_path(str(HERE / "order.py"))["first_part"]
        # An early caller, a miss handler and a timer all contain switches.
        # The timer is reached only through another function that can move.
        sites = {"early", "miss", "later", "timer"}
        calls = {"later": {"timer"}, "timer": {"wake"}}

        def front(early):
            return first(early, {"miss"}, sites, {"timer", "wake"},
                         lambda some: set().union(*(calls.get(n, set()) for n in some)))

        self.assertEqual(front({"early"}), {"early", "miss", "timer", "wake"})
        self.assertNotIn("early", front(set()))
        # A later patch alone no longer brings the timer forward. An
        # early caller or a caller serving a miss still does.
        for early, waiter, expected in [(set(), set(), set()), ({"later"}, set(), {"later", "timer", "wake"}),
                                        (set(), {"later"}, {"later", "timer", "wake"})]:
            self.assertEqual(first(early, waiter, {"later"}, {"timer", "wake"},
                                   lambda some: set().union(*(calls.get(n, set()) for n in some)), {"later"}), expected)

    def test_whole_start_is_not_all_early(self):
        order = runpy.run_path(str(HERE / "order.py"))
        before = ["fault", order["MOUNT"], "only_old", "driver", "both"]
        soon = ["both", order["ARRIVES"], "driver", "fault", "both"]
        self.assertEqual(order["early_names"](before, soon), {"only_old", "fault", "both"})
        with self.assertRaises(ValueError):
            order["early_names"](["driver"], soon)
        self.assertIn("bird_archive_wait", order["early_names"](
            (HERE / "verbose-ran.txt").read_text().splitlines(), (HERE / "before-mount.txt").read_text().splitlines()))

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
        for name in ('bird_late_call', 'bird_archive_finish', 'sched_set_fifo_low', 'sched_set_normal', 'enqueue_task_rt', 'switched_to_fair',
                     '__pte_alloc_kernel'):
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

    def test_early_reader_stops_at_the_first_trailer(self):
        one = newc(('usr/bin/a', self.FILE, b'a'))
        two = newc(('usr/bin/b', self.FILE, b'b'))
        # Linux unpacks everything in FIRST. Our reader handles only
        # one newc archive in SECOND and needs its end marker.
        self.tool['fit'](self.first + one, two)
        self.tool['fit'](self.first, one + bytes(20))
        for bad in (one + two, one + newc(), one[:one.index(b'TRAILER!!!') - 110],
                    one.replace(b'usr/bin/a', b'usr\\0bin/a')):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                self.tool['fit'](self.first, bad)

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
