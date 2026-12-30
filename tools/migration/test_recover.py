#!/usr/bin/env python3
import hashlib
from pathlib import Path
import tempfile
import unittest

from core import Mapping, MigrationError, backup, inventory, verify_backup
from recover import recover_original


def mapping(path):
    if path.startswith("roms/"):
        return Mapping("game", "ROMS/GB/" + Path(path).name, "translated")
    return Mapping("unknown", None, "held by migration")


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and not p.is_symlink()}


class OriginalRecovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"old-card"
        self.source.mkdir()
        self.archive = self.root/"backup"
        self.output = self.root/"recovered"

    def put(self, root, path, data):
        file = root/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def prepare(self):
        manifest = inventory(self.source, mapping, firmware="knulli")
        backup(self.source, self.archive, manifest)
        return manifest

    def test_recover_original_including_held_progress_and_empty_dirs(self):
        files = {"roms/gb/sub/雪.gb": b"game", "saves/gb/雪.srm": b"held save",
                 "saves/gb/雪.state": b"held state", "system/knulli.conf": b"vendor config",
                 "applications/unknown.dat": b"application bytes", "unknown": b""}
        for path, data in files.items():
            self.put(self.source, path, data)
        (self.source/"empty/sub-empty").mkdir(parents=True)
        (self.source/"empty-other").mkdir()
        second_source, second_backup = self.root/"other-source", self.root/"other-backup"
        second_source.mkdir()
        self.put(second_source, "settings.dat", b"unrelated backup")
        other_manifest = inventory(second_source, mapping, firmware="unknown")
        backup(second_source, second_backup, other_manifest)
        manifest = self.prepare()
        source_before, archive_before, other_before = tree(self.source), tree(self.archive), tree(second_backup)
        self.source.rename(self.root/"old-card-away")
        preview = recover_original(self.archive, self.output)
        self.assertFalse(preview["applied"])
        self.assertFalse(self.output.exists())
        self.assertEqual({r["path"] for r in preview["files"] if r["status"] == "planned"}, set(files))
        self.assertEqual({r["path"] for r in preview["directories"]}, set(manifest["directories"]))
        result = recover_original(self.archive, self.output, apply=True)
        self.assertEqual({r["path"] for r in result["files"] if r["status"] == "restored"}, set(files))
        self.assertEqual({r["path"] for r in result["directories"] if r["status"] == "created"},
                         set(manifest["directories"]))
        self.assertFalse(result["review_pending"])
        self.assertEqual(tree(self.output), source_before)
        self.assertTrue((self.output/"empty/sub-empty").is_dir())
        self.assertTrue((self.output/"empty-other").is_dir())
        self.assertEqual(list((self.output/"empty/sub-empty").iterdir()), [])
        self.assertEqual({r["path"]: (self.output/r["path"]).stat().st_mtime_ns for r in manifest["files"]},
                         {r["path"]: r["mtime_ns"] for r in manifest["files"]})
        self.assertEqual(tree(self.archive), archive_before)
        self.assertEqual(verify_backup(self.archive), manifest)
        self.assertEqual(tree(second_backup), other_before)
        self.assertEqual(verify_backup(second_backup), other_manifest)
        self.assertEqual(tree(self.root/"old-card-away"), source_before)

    def test_case_collisions_unportable_and_link_metadata_held(self):
        self.put(self.source, "games/A.gb", b"one")
        if (self.source / "games/a.gb").exists():
            reason = "source filesystem cannot store names differing only in case"
            print("skip -", self._testMethodName, reason)
            self.skipTest(reason)
        self.put(self.source, "games/a.gb", b"two")
        self.put(self.source, "names/bad?.gb", b"unportable ordinary host filename")
        self.put(self.source, "Folders/first/file", b"nested")
        (self.source/"folders/empty").mkdir(parents=True)
        self.put(self.source, "ordinary.bin", b"safe")
        (self.source/"ordinary-link").symlink_to("ordinary.bin")
        manifest = self.prepare()
        before = tree(self.archive)
        result = recover_original(self.archive, self.output, apply=True)
        self.assertEqual({r["path"] for r in result["files"] if r["status"] == "restored"}, {"ordinary.bin"})
        self.assertEqual({r["path"] for r in result["files"] if r["status"] == "retained"},
                         {"games/A.gb", "games/a.gb", "names/bad?.gb", "Folders/first/file"})
        held_dirs = {r["path"] for r in result["directories"] if r["status"] == "retained"}
        self.assertEqual(held_dirs, {"Folders", "Folders/first", "folders", "folders/empty"})
        self.assertEqual(result["unsupported"][0]["status"], "retained")
        self.assertEqual(result["unsupported"][0]["target"], "ordinary.bin")
        self.assertFalse((self.output/"ordinary-link").exists())
        self.assertFalse((self.output/"Folders").exists())
        self.assertTrue(result["review_pending"])
        self.assertEqual((self.output/"ordinary.bin").read_bytes(), b"safe")
        self.assertEqual(tree(self.archive), before)
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_verify_mismatch_refuses_before_output_creation(self):
        self.put(self.source, "roms/gb/Test.gb", b"game")
        manifest = self.prepare()
        (self.archive/"objects"/manifest["files"][0]["sha256"]).write_bytes(b"changed")
        for apply in (False, True):
            with self.assertRaises(MigrationError):
                recover_original(self.archive, self.output, apply=apply)
            self.assertFalse(self.output.exists())

    def test_existing_empty_or_nonempty_output_refused_retry_separate(self):
        self.put(self.source, "roms/gb/Test.gb", b"game")
        self.prepare()
        self.output.mkdir()
        for apply in (False, True):
            with self.assertRaises(MigrationError):
                recover_original(self.archive, self.output, apply=apply)
        self.assertEqual(list(self.output.iterdir()), [])
        retry = self.root/"separate-recovery"
        recover_original(self.archive, retry, apply=True)
        original = tree(retry)
        with self.assertRaises(MigrationError):
            recover_original(self.archive, retry, apply=True)
        self.assertEqual(tree(retry), original)
        self.assertEqual((retry/"roms/gb/Test.gb").read_bytes(), b"game")

    def test_output_cannot_overlap_backup(self):
        self.put(self.source, "roms/gb/Test.gb", b"game")
        self.prepare()
        nested = self.archive/"new"
        with self.assertRaises(MigrationError):
            recover_original(self.archive, nested, apply=True)
        self.assertFalse(nested.exists())


if __name__ == "__main__":
    unittest.main()
