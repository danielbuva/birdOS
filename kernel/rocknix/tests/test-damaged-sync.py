#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Backup and the rules every sync shares, with one damaged file: the other
saves are copied, no save is gone, and a record that can't be read is not
written over. tools/damaged/backup.py makes the damage."""
import io
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import backup  # noqa: E402
from backup import damage, people, screen  # noqa: E402


class DamagedSync(unittest.TestCase):
    COUNT = 1

    def clean(self, *names):
        for name in names:
            tried = 0
            for case, wrong in backup.work(random.Random(7), self.COUNT, name, most=9):
                tried += 1
                with self.subTest(case):
                    self.assertIsNone(wrong, wrong)
            self.assertTrue(tried, name)

    def test_records(self):
        self.clean("nothing wrong", "sign-in.json", "agreed.json", "cores.json", "backup.json", "sums.json", "players/2/key", "calls itself")

    def test_the_names_of_the_players(self):
        """Somebody comes back from another card: every line that is there stays."""
        odd = b"1\tDANI\tplayer\n2\tSA\xff\tplayer\nnonsense\n\0\0\0\n3\tKIM\tkid\n"
        new = people.Person("", "NEW", "player", "7"*16)

        def write(path, data, _when):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with tempfile.TemporaryDirectory() as top:
            names = Path(top, people.PLACE, "names")
            write(names, odd, None)
            self.assertEqual(people.bring(Path(top), new, write).id, "4")
            self.assertEqual(names.read_bytes(), odd + b"4\tNEW\tplayer\n")
            before = names.read_bytes()
            with damage.broken(names):
                self.assertIn("can't be read", people.room_for(Path(top), new))
                with self.assertRaises(OSError):
                    people.bring(Path(top), new, write)
            self.assertEqual(names.read_bytes(), before)

    def test_the_name_of_the_handheld(self):
        with tempfile.TemporaryDirectory() as top:
            home, file = Path(top), Path(top, "handheld")
            name = screen.handheld(home)
            self.assertEqual(screen.handheld(home), name)
            for bad in (b"", bytes(23), name.encode()[:-3], name.encode() + b"\0"):
                file.write_bytes(bad)
                new = screen.handheld(home)
                self.assertRegex(new, "^birdos-[0-9a-f]{16}$")
                self.assertEqual(file.read_text(), new)
            with damage.broken(file), self.assertRaises(OSError):
                screen.handheld(home)
            self.assertEqual(file.read_text(), new)

    def test_one_save_of_many(self):
        self.clean("data/Saves/mgba_p2/GBA/One", "Drop.rtc", "players/2/Saves", "birdOS/saves/GBA/One", "birdOS/saves/PSP",
                   "data/ROMS/NDS/Farm.dsv", "/States/", "/states/", "player.json", "inventory.tsv", "vmu_save", "PARAM.SFO")

    def test_formats(self):
        """A packed save, a memory card, one save of it, a PSP save's label and a game file: a ValueError
        that says so, or nothing found."""
        cards, rng, made = backup.C.cards, random.Random(5), Path(tempfile.mkdtemp(dir=damage.MEMORY))
        self.addCleanup(shutil.rmtree, made)
        warnings.simplefilter("ignore")
        self.addCleanup(warnings.resetwarnings)

        def vmu(data):
            card = cards.Vmu(data)
            for name in card.files:
                cards.vmu_title(card.get(name)), cards.vmu_when(card.get(name))

        def disc(data):
            (made/"x").write_bytes(data)
            cards.disc_id(made/"x")
        label, one, iso = backup.C.sfo(CATEGORY="MS", TITLE="Rally"), backup.C.dci("SKYCITY_SYS", 3), backup.C.iso("ULUS-10064")
        tries = [(cards.sfo, label), (vmu, cards.with_save(cards.vmu_blank(), one)), (disc, iso), (disc, backup.C.cso(iso)),
                 (lambda data: cards.with_save(cards.vmu_blank(), data), one)]
        for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", method) as pack:
                pack.writestr("ULUS10064DATA00/PARAM.SFO", label), pack.writestr("ULUS10064DATA00/DATA.BIN", bytes(range(256))*8)
            tries.append((cards.unpack, out.getvalue()))
        for read, data in tries:
            for what, spoiled in damage.spoil(data, rng, 150):
                with self.subTest(what, size=len(data)):
                    try:
                        read(spoiled)
                    except ValueError:
                        pass


if __name__ == "__main__":
    unittest.main()
