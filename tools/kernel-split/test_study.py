# SPDX-License-Identifier: GPL-2.0-or-later
import struct
import unittest

from study import CUTS, closure, decode, signed


class TestStudy(unittest.TestCase):
    def test_forward_back_and_indirect(self):
        code = struct.pack('<5I', 0x94000003, 0x17ffffff, 0x54ffffc0, 0xd63f0100, 0xd65f03c0)
        self.assertEqual(list(decode(code, 0, len(code))), [
            (0, 12, 'P.BL'), (4, 0, 'P.B'), (8, 0, 'P.cond'), (12, -1, 'A.indirect')])

    def test_page_not_proof(self):
        code = struct.pack('<3I', 0x90000001, 0x91008020, 0xf9400820)
        self.assertEqual(list(decode(code, 0, len(code))), [
            (4, 32, 'A.page+add'), (8, 16, 'A.page+mem')])
        self.assertEqual(signed(0x3ffffff, 26), -1)

    def test_cycle_and_separate_root(self):
        self.assertEqual(closure({0: {8}, 8: {0, 12}, 16: {20}}, [0, 24]),
                         {0: None, 24: None, 8: 0, 12: 8})

    def test_no_double_charge(self):
        end = 0
        for a, b in sorted(pair for group in CUTS.values() for pair in group):
            self.assertLessEqual(end, a)
            self.assertLess(a, b)
            end = b


if __name__ == '__main__':
    unittest.main()
