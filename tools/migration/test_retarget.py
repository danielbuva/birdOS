#!/usr/bin/env python3
import hashlib
from pathlib import Path
import tempfile
import unittest

from adapters import classifier
from core import MigrationError, backup, inventory, restore, verify_backup
from retarget import retarget


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


class ReverseRoute(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root/"birdos-source"
        self.source.mkdir()
        self.target = self.root/"knulli-target"
        self.target.mkdir()
        self.archive = self.root/"backup"
        self.put(self.source, "Bird/layout", b"bird-layout-v1-A\n")
        self.put(self.target, "system/knulli.conf", b"gb.core=gambatte\n")
        for path in ("roms/gb", "roms/genesis", "bios", "screenshots"):
            (self.target/path).mkdir(parents=True)

    def put(self, root, path, data):
        file = root/path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def prepare(self):
        manifest = inventory(self.source, classifier("birdos"), firmware="birdos")
        backup(self.source, self.archive, manifest)
        return manifest

    def test_roundtrip_content_and_backup_immutability(self):
        portable = {
            "ROMS/GB/sub/雪.gb": ("roms/gb/sub/雪.gb", b"game"),
            "ROMS/GB/sub/雪.txt": ("roms/gb/sub/雪.txt", b"manual"),
            "ROMS/MD/Example.md": ("roms/genesis/Example.md", b"second game"),
            "ROMS/bios/example.bin": ("bios/example.bin", b"synthetic bios"),
            "ROMS/screenshots/Test.png": ("screenshots/Test.png", b"synthetic capture"),
        }
        for original, (_, data) in portable.items():
            self.put(self.source, original, data)
        self.put(self.source, "ROMS/GBA/NoFolder.gba", b"other game")
        self.put(self.source, "MEDIA/WATCH/private.mkv", b"media")
        self.put(self.source, "Saves/gambatte_p2/GB/sub/雪.gb/雪.srm", b"progress")
        self.put(self.source, "States/gambatte/GB/sub/雪.gb/雪.state", b"state")
        self.put(self.source, "Bird/state/favorites.txt", "/storage/roms/GB/sub/雪.gb\n".encode("utf-8"))
        self.put(self.source, "Bird/state/custom", b"settings")
        self.put(self.source, "unclassified.dat", b"unknown")
        manifest = self.prepare()
        before_source, before_archive, before_target = tree(self.source), tree(self.archive), tree(self.target)

        preview = retarget(self.archive, self.target)
        self.assertEqual(preview["target_firmware"], "knulli")
        self.assertEqual(preview["original_target_firmware"], "birdos")
        self.assertFalse(preview["applied"])
        self.assertEqual(tree(self.target), before_target)
        statuses = {r["path"]: r["status"] for r in preview["files"]}
        self.assertEqual({p for p, status in statuses.items() if status == "planned"}, set(portable))
        self.assertEqual(statuses["ROMS/GBA/NoFolder.gba"], "retained")
        self.assertEqual(statuses["MEDIA/WATCH/private.mkv"], "retained")
        self.assertTrue(preview["review_pending"])

        result = retarget(self.archive, self.target, apply=True)
        self.assertEqual({r["path"] for r in result["files"] if r["status"] == "restored"}, set(portable))
        self.assertFalse((self.target/"roms/gba").exists())
        for _, (mapped, data) in portable.items():
            self.assertEqual((self.target/mapped).read_bytes(), data)
        self.assertEqual({r["path"] for r in retarget(self.archive, self.target, apply=True)["files"]
                          if r["status"] == "unchanged"}, set(portable))
        self.assertEqual(tree(self.archive), before_archive)
        self.assertEqual(verify_backup(self.archive), manifest)
        self.assertEqual(tree(self.source), before_source)

        # Re-inventory the new card with the independently existing forward
        # adapter. The original archive remains available for unsupported data.
        second = self.root/"knulli-backup"
        back_to_birdos = self.root/"recovered-birdos"
        back_to_birdos.mkdir()
        self.put(back_to_birdos, "Bird/layout", b"bird-layout-v1-A\n")
        next_manifest = inventory(self.target, classifier("knulli"), firmware="knulli")
        backup(self.target, second, next_manifest)
        applied = restore(second, back_to_birdos)
        self.assertEqual(sum(r["status"] == "restored" for r in applied["files"]), len(portable))
        for original, (_, data) in portable.items():
            self.assertEqual((back_to_birdos/original).read_bytes(), data)
        self.assertFalse((back_to_birdos/"MEDIA/WATCH/private.mkv").exists())
        self.assertEqual(tree(self.archive), before_archive)

    def test_duplicate_target_platform_aliases_are_held(self):
        (self.target/"roms/gameboy").mkdir()
        self.put(self.source, "ROMS/GB/Example.gb", b"game")
        self.prepare()
        before = tree(self.target)
        result = retarget(self.archive, self.target, apply=True)
        row = next(row for row in result["files"] if row["path"] == "ROMS/GB/Example.gb")
        self.assertEqual(row["status"], "retained")
        self.assertIn("multiple", row["reason"])
        self.assertEqual(tree(self.target), before)

    def test_existing_different_file_and_identical_file(self):
        self.put(self.source, "ROMS/GB/Conflict.gb", b"source")
        self.put(self.source, "ROMS/GB/Identical.gb", b"same")
        self.put(self.target, "roms/gb/Conflict.gb", b"target")
        self.put(self.target, "roms/gb/Identical.gb", b"same")
        self.prepare()
        before = tree(self.target)
        for apply in (False, True):
            result = retarget(self.archive, self.target, apply=apply)
            rows = {r["path"]: r for r in result["files"]}
            self.assertEqual(rows["ROMS/GB/Conflict.gb"]["status"], "conflict")
            self.assertEqual(rows["ROMS/GB/Identical.gb"]["status"], "unchanged")
            self.assertEqual(tree(self.target), before)

    def test_case_equivalent_source_mapping_collision(self):
        self.put(self.source, "ROMS/GB/Example.gb", b"one")
        if (self.source / "ROMS/GB/example.gb").exists():
            reason = "source filesystem cannot store names differing only in case"
            print("skip -", self._testMethodName, reason)
            self.skipTest(reason)
        self.put(self.source, "ROMS/GB/example.gb", b"two")
        self.prepare()
        result = retarget(self.archive, self.target, apply=True)
        rows = [r for r in result["files"] if r["category"] == "game"]
        self.assertEqual([r["status"] for r in rows], ["conflict", "conflict"])
        self.assertEqual(list((self.target/"roms/gb").iterdir()), [])

    def test_unverified_backup_refuses_before_writing(self):
        self.put(self.source, "ROMS/GB/Example.gb", b"game")
        manifest = self.prepare()
        game = next(row for row in manifest["files"] if row["category"] == "game")
        (self.archive/"objects"/game["sha256"]).write_bytes(b"modified backup")
        before = tree(self.target)
        with self.assertRaises(MigrationError):
            retarget(self.archive, self.target, apply=True)
        self.assertEqual(tree(self.target), before)

    def test_target_marker_required(self):
        self.put(self.source, "ROMS/GB/Example.gb", b"game")
        self.prepare()
        (self.target/"system/knulli.conf").unlink()
        before = tree(self.target)
        with self.assertRaises(MigrationError):
            retarget(self.archive, self.target, apply=True)
        self.assertEqual(tree(self.target), before)


if __name__ == "__main__":
    unittest.main()
