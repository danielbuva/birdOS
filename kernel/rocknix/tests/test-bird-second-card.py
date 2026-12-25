#!/usr/bin/env python3
"""bird-second-card.py with the kernel's part played by links: which card is
attached when, and that nothing is ever written to it."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("second_card", ROOT/"bird-second-card.py")
CARD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CARD)


class Kernel:
    """A mount is a folder replaced by a link, a card is a folder."""
    def __init__(self, cards):
        self.cards, self.list = cards, []

    def attach(self, source, target, kind, options):
        wanted, folder = self.cards.get(os.path.basename(source), (None, None))
        if kind != wanted:
            raise OSError(22, "not this one")
        self.show(folder, target)

    def show(self, source, target):
        target = Path(target)
        target.rmdir()
        target.symlink_to(source)
        self.list.append(str(target))

    def detach(self, target):
        Path(target).unlink()
        Path(target).mkdir()
        self.list.remove(str(target))

    def mounts(self):
        return list(self.list)


class SecondCard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.top = Path(temp.name)
        (self.top/"run").mkdir()
        (self.top/"block").mkdir()
        for system in ("SNES", "GB"):
            (self.top/"data/ROMS"/system).mkdir(parents=True)
        (self.top/"data/MEDIA").mkdir()
        (self.top/"app").mkdir()
        (self.top/"app/roms").symlink_to(self.top/"data/ROMS")
        (self.top/"app/media").symlink_to(self.top/"data/MEDIA")
        self.cards = {}
        self.kernel = Kernel(self.cards)
        self.slot = CARD.Slot(self.kernel, self.top/"run", self.top/"data", self.top/"app", self.top/"block")

    def insert(self, seq, cid, parts):
        device = self.top/f"devices/{CARD.HOST}/mmc_host/mmc1/{seq}"
        for part, (kind, files) in parts.items():
            card = self.top/f"cards/{cid}/{part}"
            for name in files:
                (card/name).parent.mkdir(parents=True, exist_ok=True)
                (card/name).write_bytes(name.encode())
            self.cards[part] = kind, card
            (device/part).mkdir(parents=True, exist_ok=True)
            if part != "mmcblk1":
                (device/part/"partition").write_text(part[-1])
                (self.top/"block"/part).symlink_to(device/part)
        (device/"mmcblk1/device").mkdir(parents=True, exist_ok=True)
        (device/"mmcblk1/diskseq").write_text(f"{seq}\n")
        (device/"mmcblk1/device/cid").write_text(f"{cid}\n")
        (self.top/"block/mmcblk1").symlink_to(device/"mmcblk1")

    def pull(self):
        for link in (self.top/"block").iterdir():
            link.unlink()
        self.cards.clear()

    def state(self):
        return json.loads(self.slot.state.read_text())

    def said(self):
        return self.slot.said.read_text().strip()

    def test_a_card_comes_goes_and_is_swapped(self):
        self.slot.settle()              # nothing in the slot
        self.assertEqual(self.kernel.list, [])
        self.insert(7, "aa", {"mmcblk1p1": ("vfat", ["boot.img"]),
                              "mmcblk1p2": ("exfat", ["roms/sfc/Zelda.sfc", "roms/snes/Mario.sfc"])})
        before = sorted((self.top/"cards").rglob("*"))
        self.slot.settle()
        sub = self.top/"app/roms/SNES/.sd2"
        self.assertEqual((sub/"sfc/Zelda.sfc").read_bytes(), b"roms/sfc/Zelda.sfc")
        self.assertTrue((sub/"snes/Mario.sfc").exists())
        self.assertEqual({tuple(r[:3]) for r in self.state()["roots"]},
                         {("ROMS", "SNES", "sfc"), ("ROMS", "SNES", "snes")})
        self.assertNotIn(str(self.slot.top/"card0"), self.kernel.list)      # no games there
        self.assertEqual(sorted((self.top/"cards").rglob("*")), before)
        mounted = list(self.kernel.list)
        self.slot.settle()                              # the same card: nothing moves
        self.assertEqual(self.kernel.list, mounted)
        self.assertEqual(self.said(), "reading")        # until the index is through

        self.pull()
        self.slot.settle()
        self.assertEqual(self.said(), "none")
        self.assertEqual(self.kernel.list, [])
        self.assertIsNone(self.slot.known())
        self.assertEqual(list(sub.iterdir()), [])

        # Pulled and another put in before anyone looked.
        self.insert(8, "bb", {"mmcblk1": ("ext4", ["snes/Other.sfc", "Loose.gb"])})
        self.slot.settle()
        self.assertEqual([p.name for p in sub.iterdir()], ["snes"])
        self.assertTrue((self.top/"app/roms/GB/.sd2/files/Loose.gb").exists())
        self.pull()
        self.insert(9, "cc", {"mmcblk1": ("vfat", ["roms/gb/Tetris.gb"])})
        self.slot.settle()
        self.assertEqual(self.state()["id"], "cc")
        self.assertEqual([p.name for p in (self.top/"app/roms/GB/.sd2").iterdir()], ["gb"])
        self.assertEqual(list(sub.iterdir()), [])

    def test_partitions_that_come_after_the_disk(self):
        card = {"mmcblk1p1": ("vfat", ["boot.img"]), "mmcblk1p2": ("exfat", ["roms/gb/Tetris.gb"])}
        self.insert(3, "aa", card)
        late = [self.top/"block"/part for part in card]
        for missing in late, late[1:]:      # none found yet, or not all
            self.slot.state.unlink(missing_ok=True)
            where = [(link, link.readlink()) for link in missing]
            for link in missing:
                link.unlink()
            self.slot.settle()
            self.assertEqual(self.state()["roots"], [])
            for link, target in where:
                link.symlink_to(target)
            self.slot.settle()
            self.assertEqual([r[1] for r in self.state()["roots"]], ["GB"])
            mounted = list(self.kernel.list)
            self.slot.settle()
            self.assertEqual(self.kernel.list, mounted)
            self.slot.detach()

    def test_unreadable_card(self):
        self.insert(3, "aa", {"mmcblk1p1": ("ntfs", ["roms/gb/Tetris.gb"])})
        self.slot.settle()
        self.assertEqual(self.kernel.list, [])
        self.assertIs(self.state()["readable"], False)
        self.assertEqual(self.said(), "format")

    def test_card_without_games_and_damaged_card(self):
        self.insert(3, "aa", {"mmcblk1p1": ("exfat", ["DCIM/holiday.jpg"])})
        self.slot.settle()
        self.assertEqual(self.said(), "empty")
        self.pull()
        self.insert(4, "bb", {"mmcblk1p1": ("exfat", ["roms/gb/Tetris.gb"])})
        with patch.object(self.slot.index, "find_libraries", side_effect=OSError(5, "I/O error")):
            self.slot.settle()
        self.assertEqual(self.said(), "damaged")

    def test_folder_that_cannot_be_shown_leaves_the_rest(self):
        self.insert(3, "aa", {"mmcblk1p1": ("exfat", ["roms/gb/Tetris.gb", "roms/snes/Mario.sfc"])})
        (self.top/"data/ROMS/SNES/.sd2").write_text("a file in the way")
        self.slot.settle()
        self.assertEqual([r[1] for r in self.state()["roots"]], ["GB"])


if __name__ == "__main__":
    unittest.main()
