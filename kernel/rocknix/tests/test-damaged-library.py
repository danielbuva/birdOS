#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One damaged file on the card must not stop the library index, hide a game
or cost a line of a list. tools/damaged/library.py makes the damage; run it
with a larger count for a longer search."""
import errno
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import library  # noqa: E402


class DamagedLibrary(unittest.TestCase):
    COUNT, MOST = 3, 9

    def clean(self, *names):
        for name in names:
            tried = 0
            for case, wrong in library.work(random.Random(7), self.COUNT, name, self.MOST):
                tried += 1
                with self.subTest(case):
                    self.assertIsNone(wrong, wrong)
            self.assertTrue(tried, name)

    def test_nothing_wrong(self):
        self.clean("nothing wrong")

    def test_lists(self):
        self.clean("state/favorites.txt", "recent.txt", "Cozy.txt", "players/2/favorites.txt", "play-choices", ": 3 GB")

    def test_folders(self):
        self.clean("ROMS/PS: a", "ROMS/PS: can't", "ROMS/NDS:", "ROMS/NDS/a", "ROMS/megadrive", "ROMS/Mine", "MEDIA",
                   "ROMS/SCUMMVM")

    def test_folders_on_the_second_card(self):
        self.clean("second card")

    def test_names_no_list_can_hold(self):
        self.clean("name: a control character", "name: a line end", "two spellings")

    def test_names_outside_utf8(self):
        with tempfile.TemporaryDirectory() as top:
            try:
                (Path(top) / os.fsdecode(b"Odd\xff.gba")).touch()
            except OSError as error:
                if error.errno == errno.EILSEQ:
                    self.skipTest("the host filesystem refuses names outside UTF-8")
                raise
        self.clean("name: not UTF-8")

    def test_what_the_last_run_saw(self):
        self.clean("nothing new")

    def test_the_players_choice_of_a_console(self):
        self.clean("state/folder-consoles", "state/folder-systems")

    def test_favorites_of_another_system(self):
        self.clean("gamelist.xml")

    def test_notes_of_what_was_done(self):
        self.clean("es-de-imported.json", "cart-cores.json", "address-marks.json")

    def test_files_the_list_does_not_need(self):
        self.clean("patches.tsv", "folders-told", "moves.tsv", "library/es-media", "ES-DE", "unknown-folders", "report.txt",
                   "same-name", "inventory.tsv", "index-state.json: a", "index-state.json: can't", "library.catalog: a",
                   "library.catalog: can't", "Bird/players:", "state/collections:")

    def test_full_card_and_power_cut(self):
        self.clean("full at write", "cut at write")

    def test_folders_told_is_not_written_over(self):
        index = library.INDEX
        with tempfile.TemporaryDirectory() as top:
            paths = index.Paths(Path(top), None)
            told = Path(top, index.TOLD_FOLDERS)
            for folder in (paths.library, told.parent):
                folder.mkdir(parents=True)
            told.write_text("Other\n")
            with library.damage.broken(told), self.assertRaises(OSError):
                index.tell_unknown(paths, [index.Unknown("Mine", "", ("GBA",))], Path(top, "notice"))
            self.assertEqual(told.read_text(), "Other\n")
            self.assertFalse(Path(top, "notice").exists())


if __name__ == "__main__":
    unittest.main()
