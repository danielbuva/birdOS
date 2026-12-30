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
from host_requirements import bash_has_mapfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import files  # noqa: E402
import readers  # noqa: E402


class DamagedReaders(unittest.TestCase):
    def test_downloads(self):
        for case, wrong in files.work(random.Random(7), 2, most=7):
            with self.subTest(case):
                self.assertIsNone(wrong, wrong)

    def check(self, part):
        for case, wrong in readers.work(random.Random(5), 2, part, most=6):
            with self.subTest(case):
                self.assertIsNone(wrong, wrong)

    def test_why_a_port_did_not_run(self):
        self.check("notice")

    def test_the_list_of_emulators(self):
        self.check("emulators")

    def test_the_look_at_the_cards_free_space(self):
        self.check("card")

    def test_what_themes_reads(self):
        self.check("themes")

    def test_where_a_resume_point_goes_back(self):
        if not bash_has_mapfile():
            reason = "bird-link needs Bash mapfile -d and process substitution waits"
            print("skip -", reason)
            self.skipTest(reason)
        self.check("link")

    def test_a_folder_name_that_is_not_utf8(self):
        """On a card of another system. Its other folders are shown."""
        spec = importlib.util.spec_from_file_location("second_card_tests", HERE/"test-bird-second-card.py")
        tests = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tests)
        case = tests.SecondCard()
        case.setUp()
        self.addCleanup(case.doCleanups)
        odd = os.fsdecode(b"Gam\xe9 Boy (GB)")
        case.insert(1, "one", {"mmcblk1p1": ("ext4", ["ROMS/sfc/Zelda.sfc"])})
        folder = case.top/"cards/one/mmcblk1p1/ROMS"/odd
        try:
            folder.mkdir()
        except OSError as error:
            if error.errno == errno.EILSEQ:
                self.skipTest("the host filesystem refuses names outside UTF-8")
            raise
        (folder/"Odd.gb").write_bytes(b"odd")
        case.slot.settle()
        said = json.loads(case.slot.state.read_text())
        self.assertEqual(sorted(root[2] for root in said["roots"]), sorted([odd.casefold(), "sfc"]))


if __name__ == "__main__":
    unittest.main()
