#!/usr/bin/env python3
import hashlib
from pathlib import Path
import tempfile
import unittest

from core import Mapping, MigrationError, backup, inventory, verify_backup
from settings import DESTINATION, import_settings


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def classify(path):
    return Mapping("settings", None, "preserve original setting")


class SettingsMigration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"source"
        self.source.mkdir()
        self.storage = self.root/"storage"
        self.storage.mkdir()
        self.archive = self.root/"archive"
        self.put(self.storage, ".bird-storage", b"bird-storage-v1\n")

    def put(self, root, path, data):
        file = root/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def make_backup(self, data=None, firmware="knulli"):
        if data is not None:
            self.put(self.source, "system/knulli.conf", data)
        manifest = inventory(self.source, classify, firmware=firmware)
        backup(self.source, self.archive, manifest)
        return manifest

    def test_preview_apply_retry_and_backup_immutability(self):
        manifest = self.make_backup(b"# quiet\naudio.volume=28\nbrightness=90\nlanguage=fr\n")
        source_before = tree(self.source)
        archive_before = tree(self.archive)
        target_before = tree(self.storage)
        self.source.rename(self.root/"source-away")
        preview = import_settings(self.archive, self.storage)
        self.assertEqual(preview["status"], "planned")
        self.assertEqual(preview["proposed"], {"audio.volume": 28})
        self.assertTrue(preview["review_pending"])
        self.assertFalse(preview["acoustic_equivalence"])
        self.assertFalse(preview["high_volume_review"])
        self.assertEqual(tree(self.storage), target_before)
        self.assertFalse((self.storage/".config").exists())
        apply = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(apply["status"], "restored")
        self.assertEqual((self.storage/DESTINATION).read_bytes(), b"audio.volume=28\n")
        retry = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(retry["status"], "unchanged")
        self.assertEqual(retry["existing_volume"], 28)
        self.assertEqual(tree(self.archive), archive_before)
        self.assertEqual(verify_backup(self.archive), manifest)
        self.assertEqual(tree(self.root/"source-away"), source_before)

    def test_zero_and_high_volume_explicit(self):
        self.make_backup(b"audio.volume=0\n")
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["proposed"], {"audio.volume": 0})
        self.assertFalse(result["high_volume_review"])
        self.assertEqual((self.storage/DESTINATION).read_bytes(), b"audio.volume=0\n")
        high_source, high_backup = self.root/"high-source", self.root/"high-backup"
        high_source.mkdir()
        self.put(high_source, "system/knulli.conf", b"audio.volume=100\n")
        backup(high_source, high_backup, inventory(high_source, classify, firmware="knulli"))
        high_target = self.root/"high-storage"
        high_target.mkdir()
        self.put(high_target, ".bird-storage", b"bird-storage-v1\n")
        preview = import_settings(high_backup, high_target)
        self.assertTrue(preview["high_volume_review"])
        self.assertTrue(preview["review_required"])
        self.assertFalse((high_target/DESTINATION).exists())
        result = import_settings(high_backup, high_target, apply=True)
        self.assertTrue(result["high_volume_review"])
        self.assertEqual((high_target/DESTINATION).read_bytes(), b"audio.volume=100\n")

    def test_existing_volume_precedence_agreement_and_conflict(self):
        self.make_backup(b"audio.volume=30\n")
        unchanged = b"audio.volume=91\nsystem.audio.volume=030\nglobal.audio.volume=80\nother.setting=keep\n"
        config = self.put(self.storage, DESTINATION, unchanged)
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "unchanged")
        self.assertEqual(result["existing_volume"], 30)
        self.assertEqual(config.read_bytes(), unchanged)
        different = b"audio.volume=30\nsystem.audio.volume=45\nother.setting=keep\n"
        config.write_bytes(different)
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(result["existing_volume"], 45)
        self.assertEqual(config.read_bytes(), different)
        unrelated = b"other.setting=keep\n"
        config.write_bytes(unrelated)
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "conflict")
        self.assertIsNone(result["existing_volume"])
        self.assertEqual(config.read_bytes(), unrelated)

    def test_stale_source_configuration_not_translated(self):
        self.put(self.source, "system/batocera.conf", b"audio.volume=20\n")
        self.make_backup()
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "retained")
        self.assertIn("no stale fallback", result["reason"])
        self.assertEqual([r["path"] for r in result["retained"]], ["system/batocera.conf"])
        self.assertFalse((self.storage/DESTINATION).exists())

    def test_mixed_source_configurations_review(self):
        self.put(self.source, "system/batocera.conf", b"audio.volume=20\n")
        self.make_backup(b"audio.volume=30\n")
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "retained")
        self.assertEqual(len(result["retained"]), 2)
        self.assertFalse((self.storage/DESTINATION).exists())

    def test_duplicate_source_and_invalid_source_volume(self):
        for n, data in enumerate((b"audio.volume=30\naudio.volume=30\n",
                                  b"audio.volume=101\n",
                                  b"audio.volume=30%\n",
                                  b"system.audio.volume=30\n",
                                  b"audio.volume =30\n")):
            with self.subTest(data=data):
                source = self.root/f"source-{n}"
                archive = self.root/f"backup-{n}"
                source.mkdir()
                self.put(source, "system/knulli.conf", data)
                backup(source, archive, inventory(source, classify, firmware="knulli"))
                result = import_settings(archive, self.storage, apply=True)
                self.assertEqual(result["status"], "retained")
                self.assertFalse((self.storage/DESTINATION).exists())

    def test_unknown_firmware_and_target_marker(self):
        self.make_backup(b"audio.volume=20\n", firmware="unknown")
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "unsupported")
        self.assertFalse((self.storage/DESTINATION).exists())
        (self.storage/".bird-storage").unlink()
        before = tree(self.storage)
        with self.assertRaises(MigrationError):
            import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(tree(self.storage), before)

    def test_target_alias_refused_even_if_empty(self):
        self.make_backup(b"audio.volume=20\n")
        (self.storage/".CONFIG").mkdir()
        result = import_settings(self.archive, self.storage, apply=True)
        self.assertEqual(result["status"], "conflict")
        self.assertFalse((self.storage/DESTINATION).exists())
        self.assertEqual(list((self.storage/".CONFIG").iterdir()), [])

    def test_changed_backup_cannot_be_applied(self):
        manifest = self.make_backup(b"audio.volume=20\n")
        (self.archive/"objects"/manifest["files"][0]["sha256"]).write_bytes(b"changed")
        with self.assertRaises(MigrationError):
            import_settings(self.archive, self.storage, apply=True)
        self.assertFalse((self.storage/DESTINATION).exists())


if __name__ == "__main__":
    unittest.main()
