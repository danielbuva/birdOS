"""Authored source/target fixtures for conservative MinUI-family save review."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from adapters import classifier
from core import MigrationError, backup, inventory, verify_backup
from minarch_import import import_minarch
from minarch_preview import preview_minarch

SCRIPT = b"authored stock-launch identity fixture"


class MinarchPreview(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        root = Path(fixture.name)
        self.source, self.archive, self.target = (root / name for name in ("source", "backup", "target"))
        self.source.mkdir()
        self.target.mkdir()
        self.route = root / "core-routes.tsv"
        self.route.write_text("bird-core-routes\t1\tdisposable-fixture\n"
                              f"GB\tgambatte\tcore-gambatte\t{'9'*64}\t{'a'*64}\t{'b'*64}\n")
        self.put(self.target, "Bird/layout", b"bird-layout-v1-A\n")
        self.put(self.source, "Roms/Game Boy (GB)/Folder/Game.gb", b"original game")
        self.put(self.target, "ROMS/GB/Folder/Game.gb", b"original game")
        self.put(self.source, "Saves/GB/Game.gb.sav", b"raw SRAM")
        self.put(self.source, "Saves/GB/Game.gb.rtc", b"raw RTC")
        pin = ("gambatte", hashlib.sha256(SCRIPT).hexdigest())
        patcher = patch.dict("minarch_preview.STOCK_PAKS", {
            ("rg35xxplus", "GB"): pin, ("h700", "GB"): pin})
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, root, relative, contents):
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
        return path

    def prepare(self, kind):
        platform = "rg35xxplus" if kind == "minui" else "h700"
        self.put(self.source, f".system/{platform}/paks/Emus/GB.pak/launch.sh", SCRIPT)
        self.put(self.source, f".system/{platform}/cores/gambatte_libretro.so", b"authored core identity")
        manifest = inventory(self.source, classifier(kind), firmware=kind)
        backup(self.source, self.archive, manifest)
        return manifest

    def test_minui_raw_full_name_requires_historical_provider(self):
        manifest = self.prepare("minui")
        without = preview_minarch(self.archive, self.target, self.route)
        self.assertEqual({row["status"] for row in without["items"]}, {"retained"})
        self.assertTrue(all("historical writer" in row["reason"] for row in without["items"]))
        report = preview_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        rows = {row["source_path"]: row for row in report["items"]}
        self.assertEqual({row["status"] for row in rows.values()}, {"reviewable"})
        self.assertEqual(rows["Saves/GB/Game.gb.sav"]["proposed_save"],
                         "Saves/gambatte_p2/GB/Folder/Game.gb/Game.srm")
        self.assertEqual(rows["Saves/GB/Game.gb.rtc"]["proposed_save"],
                         "Saves/gambatte_p2/GB/Folder/Game.gb/Game.rtc")
        self.assertFalse(report["applied"])
        self.assertFalse((self.target / "Saves").exists())
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_custom_override_never_falls_back(self):
        self.put(self.source, "Emus/rg35xxplus/GB.pak/launch.sh", b"different custom launch")
        self.prepare("minui")
        report = preview_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        self.assertEqual({row["status"] for row in report["items"]}, {"retained"})
        self.assertTrue(all("custom" in row["reason"] for row in report["items"]))

    def test_nextui_unreviewed_srm_and_plain_full_name(self):
        self.put(self.source, "Saves/GB/Game.srm", b"opaque save format")
        self.put(self.source, "Saves/GB/Game.sav", b"generic stripped name")
        self.prepare("nextui")
        report = preview_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        rows = {row["source_path"]: row for row in report["items"]}
        self.assertEqual(rows["Saves/GB/Game.gb.sav"]["status"], "reviewable")
        self.assertEqual(rows["Saves/GB/Game.srm"]["status"], "retained")
        self.assertEqual(rows["Saves/GB/Game.sav"]["status"], "retained")

    def test_declared_or_target_provider_conflict_is_held(self):
        self.prepare("minui")
        wrong = preview_minarch(self.archive, self.target, self.route, {"GB": "mgba"})
        self.assertTrue(all("historical writer" in row["reason"] for row in wrong["items"]))
        self.route.write_text(self.route.read_text().replace("gambatte", "mgba"))
        report = preview_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        self.assertTrue(all(row["status"] == "retained" and "different provider" in row["reason"]
                            for row in report["items"]))

    def prepare_save_target(self):
        (self.target / "Saves").mkdir()
        (self.target / "States").mkdir()
        self.put(self.target, "Bird/state/save-profile", b"bird-saves-v1\n")

    def test_confirmed_minui_raw_copy_and_retry(self):
        self.prepare_save_target()
        manifest = self.prepare("minui")
        unconfirmed = import_minarch(self.archive, self.target, self.route, {})
        self.assertTrue(all(row["status"] == "retained" for row in unconfirmed["items"]))
        plan = import_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        self.assertEqual({row["status"] for row in plan["items"]}, {"planned"})
        result = import_minarch(self.archive, self.target, self.route, {"GB": "gambatte"},
                                apply=True, expected_plan=plan["plan_sha256"])
        self.assertEqual({row["status"] for row in result["items"]}, {"copied"})
        root = self.target / "Saves/gambatte_p2/GB/Folder/Game.gb"
        self.assertEqual((root / "Game.srm").read_bytes(), b"raw SRAM")
        self.assertEqual((root / "Game.rtc").read_bytes(), b"raw RTC")
        self.assertEqual({row["status"] for row in import_minarch(
            self.archive, self.target, self.route, {"GB": "gambatte"})["items"]}, {"unchanged"})
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_nextui_raw_only_and_stale_plan_refusal(self):
        self.prepare_save_target()
        self.put(self.source, "Saves/GB/Game.srm", b"opaque save")
        self.prepare("nextui")
        plan = import_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        self.assertEqual({row["status"] for row in plan["items"]}, {"planned", "retained"})
        old = self.put(self.target, "Saves/gambatte_p2/GB/Folder/Game.gb/Game.srm", b"new progress")
        with self.assertRaisesRegex(MigrationError, "plan changed"):
            import_minarch(self.archive, self.target, self.route, {"GB": "gambatte"},
                           apply=True, expected_plan=plan["plan_sha256"])
        self.assertEqual(old.read_bytes(), b"new progress")
        self.assertFalse(old.with_suffix(".rtc").exists())

    def test_same_basename_different_folders_held(self):
        self.put(self.source, "Roms/Game Boy (GB)/Other/Game.gb", b"other game")
        self.prepare("minui")
        report = preview_minarch(self.archive, self.target, self.route, {"GB": "gambatte"})
        self.assertEqual({row["status"] for row in report["items"]}, {"retained"})
        self.assertTrue(all("unique" in row["reason"] for row in report["items"]))


if __name__ == "__main__":
    unittest.main()
