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
from desktop import report_lines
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

    def test_paperplane_folder_media_precedence_and_ambiguity(self):
        self.put("PaperPlane/settings.txt", b"source marker")
        self.put("Roms/GB/A/Game.gb", b"game A")
        self.put("Roms/GB/B/Game.gb", b"game B")
        self.put("Roms/GB/A/boxart/game.PNG", b"preferred art")
        self.put("Roms/GB/A/boxart/Game.jpg", b"alternate art")
        self.put("Roms/GB/A/.media/Game.png", b"hidden fallback")
        self.put("Roms/GB/A/video/Game.mp4", b"preferred clip")
        self.put("Roms/GB/A/.videos/Game.mp4", b"alternate clip")
        self.put("Roms/GB/A/labels/Game.png", b"label")
        self.put("Roms/GB/A/screenshots/Game.png", b"scraped shot")
        self.put("Roms/GB/B/.media/Game.png", b"other folder art")
        self.put("Roms/GB/B/boxart/Unused.png", b"unmatched art")
        self.put("Roms/GB/Tie.gb", b"tie game")
        self.put("Roms/GB/boxart/Tie.png", b"candidate one")
        distinct = not (self.source / "Roms/GB/boxart/tie.PNG").exists()
        if distinct:
            self.put("Roms/GB/boxart/tie.PNG", b"candidate two")
        self.put("Roms/GB/Twin.gb", b"twin A")
        self.put("Roms/GB/Twin.gbc", b"twin B")
        self.put("Roms/GB/labels/Twin.jpg", b"ambiguous association")
        manifest = self.prepare("paperplane")
        for row in manifest["files"]:
            if "/labels/" in row["path"] or "/.videos/" in row["path"]:
                self.assertEqual(row["category"], "scraped_asset")
                self.assertIsNone(row["destination"])
        report = preview_metadata(self.archive)
        by_game = {row["source_path"]: row for row in report["paperplane_media"]}
        game_a = by_game["Roms/GB/A/Game.gb"]
        preferred = {row["kind"]: row["source_path"] for row in game_a["assets"] if row["status"] == "proposed"}
        self.assertEqual(preferred, {"picture": "Roms/GB/A/boxart/game.PNG",
                                     "video": "Roms/GB/A/video/Game.mp4",
                                     "label": "Roms/GB/A/labels/Game.png",
                                     "screenshot": "Roms/GB/A/screenshots/Game.png"})
        self.assertEqual(sum(row["status"] == "alternate" for row in game_a["assets"]), 3)
        self.assertEqual(by_game["Roms/GB/B/Game.gb"]["assets"][0]["source_sha256"],
                         hashlib.sha256(b"other folder art").hexdigest())
        with self.subTest("same precedence"):
            if not distinct:
                reason = "source filesystem aliases Tie.png and tie.PNG"
                print("skip -", self._testMethodName, reason)
                self.skipTest(reason)
            self.assertEqual(len(by_game["Roms/GB/Tie.gb"]["assets"]), 2)
            self.assertTrue(all(a["status"] == "retained" for a in by_game["Roms/GB/Tie.gb"]["assets"]))
        for name in ("Twin.gb", "Twin.gbc"):
            self.assertTrue(all(a["status"] == "retained" for a in by_game["Roms/GB/" + name]["assets"]))
        self.assertEqual([row["source_path"] for row in report["paperplane_unassociated"]],
                         ["Roms/GB/B/boxart/Unused.png"])
        self.assertIn("PaperPlane media: 5 game records", "\n".join(report_lines("metadata", report)))
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_coverplayer_separate_profiles_and_exact_audio(self):
        self.put("system/knulli.conf", b"# source")
        self.put("roms/ports/CoverPlayer/CoverPlayer", b"application bytes, not runnable")
        self.put("audiobooks/Book One/chapter.mp3", b"original audio fixture")
        self.put("audiobooks/Book One/cover.jpg", b"original cover fixture")
        state = "system/configs/coverplayer/CoverPlayer/CoverPlayer/"
        test = "system/configs/coverplayer-test/CoverPlayer/CoverPlayer/"
        audio = "/userdata/audiobooks/Book One/chapter.mp3"
        self.put(state + "progress-v1.txt", (
            f'COVERPLAYER_PROGRESS 3\nLAST "{audio}"\nROOT "/userdata/audiobooks"\n'
            f'"{audio}" 123.125 0\n"/userdata/audiobooks/Missing.mp3" 8 1\n'
            '"/mnt/external/track.mp3" 2 0\n').encode())
        self.put(state + "bookmarks-v1.txt", f'"{audio}" 5.5\n"{audio}" 123.125\n'.encode())
        self.put(state + "collections-v1.txt", b'"/userdata/audiobooks/Old"\n')
        self.put(state + "collections-v2.txt", b'"Book One" "/userdata/audiobooks/Book One" "audiobook"\n')
        self.put(state + "language-v1.txt", b"en\n")
        self.put(test + "progress-v1.txt", f'COVERPLAYER_PROGRESS 2\nLAST "{audio}"\n"{audio}" 9 1\n'.encode())
        manifest = self.prepare("knulli")
        records = {row["path"]: row for row in manifest["files"]}
        self.assertEqual(records[state + "progress-v1.txt"]["category"], "application_data")
        self.assertIsNone(records[state + "progress-v1.txt"]["destination"])
        self.assertEqual(records[audio.removeprefix("/userdata/")]["destination"],
                         "MEDIA/LISTEN/audiobooks/Book One/chapter.mp3")
        report = preview_metadata(self.archive)
        primary, experimental = report["coverplayer"]
        self.assertEqual((primary["profile"], experimental["profile"]), ("coverplayer", "coverplayer-test"))
        files = {row["name"]: row for row in primary["files"]}
        progress = files["progress-v1.txt"]
        self.assertEqual(progress["version"], 3)
        self.assertEqual(progress["last"]["source_sha256"], hashlib.sha256(b"original audio fixture").hexdigest())
        self.assertEqual([row["status"] for row in progress["entries"]], ["proposed", "unresolved", "retained"])
        self.assertEqual(progress["entries"][0]["position_seconds"], "123.125")
        self.assertFalse(progress["entries"][0]["completed"])
        self.assertEqual([row["position_seconds"] for row in files["bookmarks-v1.txt"]["entries"]], ["5.5", "123.125"])
        self.assertEqual(files["collections-v2.txt"]["entries"][0]["source_file_count"], 2)
        self.assertIn("prefers existing v2", files["collections-v1.txt"]["reason"])
        self.assertEqual(files["language-v1.txt"]["language"], "en")
        self.assertEqual(experimental["files"][0]["entries"][0]["position_seconds"], "9")
        self.assertTrue(experimental["files"][0]["entries"][0]["completed"])
        self.assertFalse(primary["installed"])
        self.assertIn("CoverPlayer (coverplayer): 5 state files", "\n".join(report_lines("metadata", report)))
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_coverplayer_legacy_and_empty_named_collection_precedence(self):
        state = "system/configs/coverplayer/CoverPlayer/CoverPlayer/"
        self.put("system/knulli.conf", b"# source")
        self.put("audiobooks/B/part.mp3", b"audio fixture")
        self.put(state + "progress-v1.txt", b'COVERPLAYER_PROGRESS 1\n"/userdata/audiobooks/B/part.mp3" 1e+02 0\n')
        self.put(state + "collections-v1.txt", b'"/userdata/audiobooks/B"\n')
        self.put(state + "collections-v2.txt", b"")
        self.prepare("knulli")
        files = {row["name"]: row for row in preview_metadata(self.archive)["coverplayer"][0]["files"]}
        self.assertEqual(files["progress-v1.txt"]["entries"][0]["position_seconds"], "1e+02")
        self.assertFalse(files["collections-v1.txt"]["entries"])
        self.assertFalse(files["collections-v2.txt"]["entries"])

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
