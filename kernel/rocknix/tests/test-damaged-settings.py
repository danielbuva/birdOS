#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A damaged system.cfg: its good copy stays, and so does every good line."""
from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"tools/damaged"))
import settings  # noqa: E402


class DamagedSettings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Each fixture tries the copy, repair and edit on separate fresh files.
        cls.results = tuple(settings.work(random.Random(3), 6))

    def check(self, only):
        checked = 0
        for case, wrong in self.results:
            if case.startswith(only):
                checked += 1
                with self.subTest(case):
                    self.assertIsNone(wrong, wrong)
        self.assertGreater(checked, 0)

    def test_the_copy_made_when_switching_off(self):
        self.check("save ")

    def test_the_fixed_settings_put_back_at_the_start(self):
        self.check("policy ")

    def test_one_setting_changed_or_all_sorted(self):
        self.check(("sort ", "set ", "delete "))


if __name__ == "__main__":
    unittest.main()
