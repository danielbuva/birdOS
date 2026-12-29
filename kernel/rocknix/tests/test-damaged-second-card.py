#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A card of another system with one damaged file still gives its other saves,
favorites and collections, and birdOS's damaged notes about such a card bring
nothing back that was taken out. tools/damaged/second.py makes the damage."""
from pathlib import Path
import random
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import second  # noqa: E402


class DamagedSecondCard(unittest.TestCase):
    COUNT = 3

    def clean(self, *names):
        for name in names:
            tried = 0
            for case, wrong in second.work(random.Random(7), self.COUNT, name):
                tried += 1
                with self.subTest(case):
                    self.assertIsNone(wrong, wrong)
            self.assertTrue(tried, name)

    def test_lists(self):
        self.clean("nothing wrong", "card 2, MUOS/info", "card 2, Collections", "gamelist", "custom-Trip", "Bird/state/collections")

    def test_the_note_of_lists(self):
        self.clean("other-lists", "card-art")

    def test_saves(self):
        self.clean("card 2, MUOS/save", "card 2, saves", "card 2, ROMS", "card 2, a zipped game", "settings", "batocera.conf",
                   "this card, Saves")

    def test_the_note_of_saves(self):
        self.clean("other-saves")

    def test_import_from_settings(self):
        """The same saves by the owner's own request, which used to end at the first bad one."""
        ios, damage = second.ios, second.damage
        with tempfile.TemporaryDirectory() as top:
            data, card = Path(top, "data"), Path(top, "card")
            for folder in ("Saves", "States"):
                (data/folder).mkdir(parents=True)
            second.put(data/"Bird/state/save-profile", b"bird-saves-v1\n")
            second.second(data)
            store = card/"MUOS/save/file"
            for name, size in (("Gambatte/Tetris", 8), ("Gambatte/Red", 8), ("mGBA/Wars", 64), ("PicoDrive/Sonic", 8)):
                second.put(store/f"{name}.srm", second.full(size*second.KB, name.encode()))
            routes = ios.read_routes(second.ROUTES)

            def go(at, dest):
                report, imports = ios.plan(data, [(card, "muos")], routes, index=second.INDEX)
                done = ios.apply(data, imports, report)
                left = [i["reason"] for s in ("review", "conflict") for i in report.items.get(s, []) if at in i["source"]]
                self.assertTrue(left, report.items)
                self.assertFalse((data/dest).is_file())
                return {Path(d).name for d in done}
            # One that can't be read. A damaged game is no proof for a save of another emulator.
            zipped = data/"ROMS/megadrive/Sonic.zip"
            whole = zipped.read_bytes()
            zipped.write_bytes(whole[:38] + b"\xff"*30 + whole[68:])
            with damage.broken(store/"Gambatte/Tetris.srm"):
                self.assertEqual(go("Tetris.srm", "Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm"), {"Red.srm", "Wars.srm"})
            # A file here where the folder of one belongs.
            zipped.write_bytes(whole)
            second.put(data/"Saves/gambatte_p2/GB/Tetris.gb", b"x")
            self.assertEqual(go("Tetris.srm", "Saves/gambatte_p2/GB/Tetris.gb/Tetris.srm"), {"Sonic.srm"})


if __name__ == "__main__":
    unittest.main()
