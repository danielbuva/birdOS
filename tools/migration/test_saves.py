#!/usr/bin/env python3
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from core import Mapping, MigrationError, backup, inventory, verify_backup
import saves


def tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def mapping(path):
    if path.endswith((".state1", ".state.auto", ".state.auto.png")):
        return Mapping("save_state")
    if path.endswith((".srm", ".rtc", ".sav", ".dsv")):
        return Mapping("save")
    return Mapping("unknown")


class VerifiedSaveImport(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.archive = self.root / "backup"
        self.target = self.root / "target"
        self.target.mkdir()
        (self.target / "Saves").mkdir()
        (self.target / "States").mkdir()
        self.put(self.target, "Bird/state/save-profile", b"bird-saves-v1\n")
        self.put(self.target, "Bird/layout", b"bird-layout-v1-A\n")
        self.put(self.target, "ROMS/GB/Test.gb", b"synthetic game")
        self.put(self.target, "ROMS/GBA/Test Advance.gba", b"synthetic GBA game")
        self.put(self.target, "ROMS/SNES/Other.sfc", b"synthetic SNES game")
        self.route = self.root / "core-routes.tsv"
        self.route.write_text("bird-core-routes\t1\tdisposable-fixture\n"
                              f"GB\tgambatte\tcore-gambatte\t{'9'*64}\t{'a'*64}\t{'b'*64}\n"
                              f"GBA\tmgba\tcore-mgba\t{'8'*64}\t{'c'*64}\t{'d'*64}\n"
                              f"SNES\tsnes9x\tcore-snes9x\t{'7'*64}\t{'e'*64}\t{'f'*64}\n")
        if path := os.environ.get("BIRD_MIGRATION_TEST_REPO"):
            importer = Path(path) / "kernel/rocknix/provision/import_os_saves.py"
            patcher = patch.object(saves, "IMPORTER", importer)
            patcher.start()
            self.addCleanup(patcher.stop)

    def put(self, root, relative, data):
        file = root / relative
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return file

    def make_backup(self, firmware):
        manifest = inventory(self.source, mapping, firmware=firmware)
        backup(self.source, self.archive, manifest)
        return manifest

    def test_muos_preview_apply_retry_from_backup_only(self):
        battery = "MUOS/save/file/Gambatte/Test.srm"
        state = "MUOS/save/state/Gambatte/Test.state.auto"
        thumb = state + ".png"
        self.put(self.source, battery, b"synthetic progress")
        self.put(self.source, state, b"unconverted state")
        self.put(self.source, thumb, b"thumbnail")
        self.put(self.source, "MUOS/pickles/unknown.sav", b"new layout unreviewed")
        self.put(self.source, "MUOS/wasabi/settings.txt", b"unrelated")
        manifest = self.make_backup("muos")
        archived = tree(self.archive)
        original = tree(self.source)
        self.source.rename(self.root / "source-not-available")
        target_before = tree(self.target)

        preview = saves.import_saves(self.archive, self.target, self.route)
        self.assertEqual(tree(self.target), target_before)
        self.assertFalse(preview["applied"])
        self.assertEqual(preview["routes_sha256"], hashlib.sha256(self.route.read_bytes()).hexdigest())
        self.assertEqual(preview["items"]["import"][0]["source"], battery)
        self.assertEqual(preview["states_left"], 1)
        self.assertEqual({r["path"] for r in preview["retained"]},
                         {state, thumb, "MUOS/pickles/unknown.sav"})
        self.assertTrue(preview["review_pending"])
        apply = saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(apply["items"]["copied"][0]["source"], battery)
        result = self.target / "Saves/gambatte_p2/GB/Test.gb/Test.srm"
        self.assertEqual(result.read_bytes(), b"synthetic progress")
        self.assertEqual(list((self.target/"States").iterdir()), [])
        retry = saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(retry["items"]["done"][0]["source"], battery)
        self.assertEqual(tree(self.archive), archived)
        self.assertEqual(verify_backup(self.archive), manifest)
        self.assertEqual(tree(self.root/"source-not-available"), original)

    def test_knulli_mismatch_unknown_and_conflict(self):
        mismatch = "saves/gba/Test Advance.srm"
        unknown = "saves/snes/Other.srm"
        conflict = "saves/gb/Test.srm"
        self.put(self.source, mismatch, b"from different core")
        self.put(self.source, unknown, b"unknown core")
        self.put(self.source, conflict, b"old progress")
        self.put(self.source, "saves/gb/Test.state1", b"state")
        self.put(self.source, "system/knulli.conf", b"gba.core=gpsp\ngb.core=gambatte\n")
        self.make_backup("knulli")
        old_archive = tree(self.archive)
        target = self.put(self.target, "Saves/gambatte_p2/GB/Test.gb/Test.srm", b"new birdOS progress")
        before = tree(self.target)
        result = saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(result["importer_exit"], 3)
        self.assertEqual({r["source"] for r in result["items"]["review"]}, {unknown, mismatch})
        self.assertEqual(result["items"]["conflict"][0]["source"], conflict)
        self.assertTrue(result["review_pending"])
        self.assertEqual({r["path"] for r in result["retained"]},
                         {mismatch, unknown, conflict, "saves/gb/Test.state1"})
        self.assertEqual(target.read_bytes(), b"new birdOS progress")
        self.assertEqual(tree(self.target), before)
        self.assertEqual(tree(self.archive), old_archive)

    def test_rocknix_explicit_core_configuration(self):
        rom_path = "roms/gba/Test Advance.srm"
        self.put(self.source, rom_path, b"battery")
        self.put(self.source, ".config/system/configs/system.cfg", b"gba.core=mgba\n")
        self.make_backup("rocknix")
        result = saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(result["importer_exit"], 0)
        self.assertEqual(result["items"]["copied"][0]["source"], rom_path)
        self.assertEqual((self.target/"Saves/mgba_p2/GBA/Test Advance.gba/Test Advance.srm").read_bytes(), b"battery")

    def test_conflicting_knulli_configurations_held(self):
        path = "saves/gb/Test.srm"
        self.put(self.source, path, b"old progress")
        self.put(self.source, "system/batocera.conf", b"gb.core=mgba\n")
        self.put(self.source, "system/knulli.conf", b"gb.core=gambatte\n")
        self.make_backup("knulli")
        before = tree(self.target)
        result = saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(result["importer_exit"], 3)
        self.assertFalse(result["applied"])
        self.assertTrue(result["review_pending"])
        self.assertIn(path, {r["path"] for r in result["retained"]})
        self.assertEqual(tree(self.target), before)

    def test_unverified_backup_refused_before_apply(self):
        path = "MUOS/save/file/Gambatte/Test.srm"
        self.put(self.source, path, b"old progress")
        manifest = self.make_backup("muos")
        identity = next(row["sha256"] for row in manifest["files"] if row["path"] == path)
        (self.archive/"objects"/identity).write_bytes(b"changed outside migration")
        before = tree(self.target)
        with self.assertRaises(MigrationError):
            saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(tree(self.target), before)

    def test_hard_failure_wrong_target_profile(self):
        self.put(self.source, "MUOS/save/file/Gambatte/Test.srm", b"old progress")
        self.make_backup("muos")
        self.put(self.target, "Bird/state/save-profile", b"another-profile\n")
        before = tree(self.target)
        with self.assertRaisesRegex(MigrationError, "wrong profile"):
            saves.import_saves(self.archive, self.target, self.route, apply=True)
        self.assertEqual(tree(self.target), before)


if __name__ == "__main__":
    unittest.main()
