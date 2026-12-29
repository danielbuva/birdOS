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
        # The list of games is made with it: the handheld's own and the card's other folder.
        spec = importlib.util.spec_from_file_location("index_tests", HERE/"test-bird-library-index.py")
        index = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(index)
        own = index.IndexerTests()
        own.setUp()
        self.addCleanup(own.doCleanups)
        self.addCleanup(own.tearDown)
        index.touch(own.card/"ROMS/SNES/A.sfc")
        index.run_index(f"--second={case.slot.state}", str(own.card))
        inventory = (own.card/"Bird/library/inventory.tsv").read_text(errors="surrogateescape")
        for name in ("SNES/A.sfc", "sfc/Zelda.sfc"):
            self.assertIn(name, inventory)


if __name__ == "__main__":
    unittest.main()
