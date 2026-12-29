#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The smaller Python programs on the handheld that read files of a card, with
those files damaged: Files' sorting of downloads, the card in the second slot,
port notices, the list of emulators, the free-space look, themes and what a link
put aside."""
import errno
import importlib.util
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import files  # noqa: E402
import readers  # noqa: E402


class DamagedReaders(unittest.TestCase):
    def check(self, part):
        for case, wrong in readers.work(random.Random(5), 2, part, most=6):
            with self.subTest(case):
                self.assertIsNone(wrong, wrong)

    def test_why_a_port_did_not_run(self):
        self.check("notice")

    def test_the_list_of_emulators(self):
        self.check("emulators")


if __name__ == "__main__":
    unittest.main()
