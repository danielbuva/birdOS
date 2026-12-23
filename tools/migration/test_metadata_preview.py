"""Portable metadata proposals; no runtime installation."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adapters import classifier
from core import backup, inventory, verify_backup
from metadata_preview import preview_metadata

CLI = Path(__file__).with_name("migrate.py")


class PortableMetadata(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.archive = self.root / "archive"

    def put(self, path, value):
        target = self.source / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(value)

    def prepare(self, firmware):
        manifest = inventory(self.source, classifier(firmware), firmware=firmware)
        backup(self.source, self.archive, manifest)
        self.source.rename(self.root / "source-unavailable")
        return manifest

    def test_knulli_ordered_collections_and_scraped_assets(self):
        self.put("system/knulli.conf", b"# config")
        self.put("roms/gb/A/Test.gb", b"first")
        self.put("roms/gb/B/Test.gb", b"second")
        self.put("roms/gb/notes.txt", b"ordinary sidecar")
        self.put("roms/gb/images/A.png", b"original art")
        self.put("roms/gb/videos/A.mp4", b"original video")
        coll = ("# original list\n./roms/gb/B/Test.gb\n./roms/gb/A/Test.gb\n"
                "/userdata/roms/gb/B/Test.gb\n./roms/gb/Test.gb\n./roms/gb/notes.txt\n")
        self.put("system/configs/emulationstation/collections/custom-My Order.cfg", coll.encode())
        gamelist = (b"<gameList><game><path>./A/Test.gb</path><name>My Name</name>"
                    b"<image>./images/A.png</image><video>/userdata/roms/gb/videos/A.mp4</video>"
                    b"<thumbnail>./images/missing.png</thumbnail></game></gameList>")
        self.put("roms/gb/gamelist.xml", gamelist)
        manifest = self.prepare("knulli")
        report = preview_metadata(self.archive)
        self.assertFalse(report["installed"])
        entries = report["collections"][0]["entries"]
        self.assertEqual([row["status"] for row in entries],
                         ["comment", "proposed", "proposed", "duplicate", "unresolved", "retained"])
        self.assertEqual(entries[1]["logical_path"], "GB/B/Test.gb")
        self.assertEqual(entries[2]["logical_path"], "GB/A/Test.gb")
        self.assertEqual(entries[1]["source_sha256"], hashlib.sha256(b"second").hexdigest())
        self.assertEqual(entries[2]["source_sha256"], hashlib.sha256(b"first").hexdigest())
        game = report["gamelists"][0]["games"][0]
        self.assertEqual(game["metadata"]["name"], ["My Name"])
        self.assertEqual([asset["status"] for asset in game["assets"]],
                         ["proposed", "proposed", "unresolved"])
        self.assertEqual(game["assets"][0]["source_sha256"], hashlib.sha256(b"original art").hexdigest())
        self.assertEqual(verify_backup(self.archive), manifest)
        cli = subprocess.run([sys.executable, "-B", CLI, "metadata", self.archive],
                             check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(cli.stdout), report)
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_minui_collections_and_display_map(self):
        self.put("Roms/Game Boy (GB)/A.gb", b"game A")
        self.put("Roms/Game Boy (GB)/B.gb", b"game B")
        self.put("Roms/Game Boy (GB)/map.txt", b"A.gb\tFirst Game\nB.gb\t.Hidden\nMissing.gb\tUnknown\n")
        self.put("Collections/Order.txt", b"/Roms/Game Boy (GB)/B.gb\n/Roms/Game Boy (GB)/A.gb\n")
        manifest = self.prepare("minui")
        report = preview_metadata(self.archive)
        self.assertEqual([row["logical_path"] for row in report["collections"][0]["entries"]],
                         ["GB/B.gb", "GB/A.gb"])
        entries = report["display_maps"][0]["entries"]
        self.assertEqual(entries[0]["display_name"], "First Game")
        self.assertTrue(entries[1]["hidden"])
        self.assertEqual(entries[2]["status"], "unresolved")
        self.assertEqual(verify_backup(self.archive), manifest)


if __name__ == "__main__":
    unittest.main()
