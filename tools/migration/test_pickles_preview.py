"""Source-backed current Pickles progress review on ordinary authored data."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zlib

from adapters import classifier
from core import MigrationError, backup, inventory, verify_backup
from desktop import Workflow, call_cli, report_lines
from pickles_preview import preview_pickles
from pickles_import import import_pickles

CLI = Path(__file__).with_name("migrate.py")


class PicklesPreview(unittest.TestCase):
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
        self.put(self.source, "ROMS/GB/Sub/Game.gb", b"original game")
        self.put(self.target, "ROMS/GB/Sub/Game.gb", b"original game")

    def put(self, root, path, payload):
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(payload)
        return p

    def save(self, provider, parent, stem, suffix, payload, checksum=True):
        path = f"MUOS/pickles/sram/{provider}/{parent}/{stem}{suffix}"
        self.put(self.source, path, payload)
        if checksum:
            self.put(self.source, path + ".sum",
                     f"{zlib.crc32(payload):08X} {len(payload)} 0 0 1".encode())
        return path

    def prepare(self):
        manifest = inventory(self.source, classifier("muos"), firmware="muos")
        backup(self.source, self.archive, manifest)
        return manifest

    def test_exact_source_checksum_rom_and_route_review(self):
        sram = self.save("gambatte", "GB/Sub", "Game", ".srm", b"battery")
        rtc = self.save("gambatte", "GB/Sub", "Game", ".rtc", b"clock")
        self.put(self.source, sram + ".bk0", b"older progress")
        self.put(self.source, "MUOS/pickles/state/gambatte/GB/Sub/Game/slot.state", b"unconverted state")
        self.put(self.source, "MUOS/save/file/Gambatte/Game.srm", b"legacy progress")
        manifest = self.prepare()
        report = preview_pickles(self.archive, self.target, self.route)
        rows = {row["source_path"]: row for row in report["items"]}
        self.assertEqual({row["status"] for row in rows.values()}, {"reviewable"})
        self.assertEqual(rows[sram]["source_rom"], "ROMS/GB/Sub/Game.gb")
        self.assertEqual(rows[sram]["rom_sha256"], hashlib.sha256(b"original game").hexdigest())
        self.assertEqual(rows[sram]["proposed_save"], "Saves/gambatte_p2/GB/Sub/Game.gb/Game.srm")
        self.assertEqual(rows[rtc]["proposed_save"], "Saves/gambatte_p2/GB/Sub/Game.gb/Game.rtc")
        self.assertIn(sram + ".bk0", {row["source_path"] for row in report["other_retained"]})
        self.assertIn("MUOS/save/file/Gambatte/Game.srm", {row["source_path"] for row in report["other_retained"]})
        self.assertFalse(report["applied"])
        self.assertFalse((self.target / "Saves").exists())
        self.assertEqual(verify_backup(self.archive), manifest)
        cli = subprocess.run([sys.executable, "-B", str(CLI), "pickles-preview",
                              str(self.archive), str(self.target), str(self.route)],
                             check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(cli.stdout), report)

    def test_missing_checksum_wrong_provider_and_ambiguous_parent_held(self):
        missing = self.save("gambatte", "GB/Sub", "Game", ".srm", b"battery", checksum=False)
        changed = self.save("gambatte", "GB/Sub", "Game", ".rtc", b"clock")
        self.put(self.source, changed, b"stale")
        wrong = self.save("mgba", "GB/Sub", "Game", ".srm", b"other provider")
        ambiguous = self.save("gambatte", "GB/Other", "Twin", ".srm", b"progress")
        self.put(self.source, "ROMS/GB/Other/Twin.gb", b"one")
        self.put(self.source, "ROMS/GB/Other/Twin.gbc", b"two")
        manifest = self.prepare()
        rows = {row["source_path"]: row for row in preview_pickles(self.archive, self.target, self.route)["items"]}
        self.assertEqual({row["status"] for row in rows.values()}, {"retained"})
        self.assertIn("absent", rows[missing]["reason"])
        self.assertIn("does not match", rows[changed]["reason"])
        self.assertIn("same core provider", rows[wrong]["reason"])
        self.assertIn("unique exact source ROM", rows[ambiguous]["reason"])
        self.assertFalse((self.target / "Saves").exists())
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_existing_different_managed_save_held(self):
        sram = self.save("gambatte", "GB/Sub", "Game", ".srm", b"battery")
        original = self.put(self.target, "Saves/gambatte_p2/GB/Sub/Game.gb/Game.srm", b"new progress")
        self.prepare()
        result = preview_pickles(self.archive, self.target, self.route)["items"][0]
        self.assertEqual(result["source_path"], sram)
        self.assertEqual(result["status"], "retained")
        self.assertIn("existing managed save differs", result["reason"])
        self.assertEqual(original.read_bytes(), b"new progress")

    def prepare_save_target(self):
        (self.target / "Saves").mkdir()
        (self.target / "States").mkdir()
        self.put(self.target, "Bird/state/save-profile", b"bird-saves-v1\n")

    def test_explicit_owner_import_and_repeat_no_merge(self):
        self.prepare_save_target()
        self.put(self.target, "ROMS/GB/Else/Game.gb", b"other same-named game")
        sram = self.save("gambatte", "GB/Sub", "Game", ".srm", b"current battery")
        rtc = self.save("gambatte", "GB/Sub", "Game", ".rtc", b"current clock")
        self.put(self.source, sram + ".bk0", b"old battery")
        self.put(self.source, "MUOS/save/file/Gambatte/Game.srm", b"older legacy")
        self.put(self.source, "MUOS/pickles/state/gambatte/GB/Sub/Game/slot.state", b"state")
        manifest = self.prepare()
        wizard = Workflow(backup=str(self.archive), target=str(self.target), routes=str(self.route))
        wizard.completed("verify", call_cli(wizard.arguments("verify")))
        self.assertFalse(wizard.ready("pickles-save-apply"))
        preview = call_cli(wizard.arguments("pickles-save-preview"))
        wizard.completed("pickles-save-preview", preview)
        self.assertEqual({row["status"] for row in preview["items"]}, {"planned"})
        self.assertEqual(list((self.target / "Saves").iterdir()), [])
        self.assertTrue(wizard.ready("pickles-save-apply"))
        self.assertEqual(wizard.arguments("pickles-save-apply")[-2:], ["--expected-plan", preview["plan_sha256"]])
        self.assertIn("Saves/gambatte_p2/GB/Sub/Game.gb/Game.srm",
                      "\n".join(report_lines("pickles-save-preview", preview)))
        report = call_cli(wizard.arguments("pickles-save-apply"))
        wizard.completed("pickles-save-apply", report)
        self.assertFalse(wizard.ready("pickles-save-apply"))
        self.assertEqual({row["status"] for row in report["items"]}, {"copied"})
        files = {p.relative_to(self.target).as_posix(): p.read_bytes()
                 for p in (self.target / "Saves").rglob("*") if p.is_file()}
        self.assertEqual(files, {"Saves/gambatte_p2/GB/Sub/Game.gb/Game.srm": b"current battery",
                                 "Saves/gambatte_p2/GB/Sub/Game.gb/Game.rtc": b"current clock"})
        self.assertEqual(list((self.target / "States").iterdir()), [])
        self.assertEqual({row["status"] for row in import_pickles(
            self.archive, self.target, self.route, apply=True)["items"]}, {"unchanged"})
        self.assertEqual(verify_backup(self.archive), manifest)

    def test_changed_plan_refuses_all_new_publication(self):
        self.prepare_save_target()
        self.save("gambatte", "GB/Sub", "Game", ".srm", b"current battery")
        self.save("gambatte", "GB/Sub", "Game", ".rtc", b"current clock")
        self.prepare()
        plan = import_pickles(self.archive, self.target, self.route)
        old = self.put(self.target, "Saves/gambatte_p2/GB/Sub/Game.gb/Game.srm", b"newest battery")
        with self.assertRaisesRegex(MigrationError, "plan changed"):
            import_pickles(self.archive, self.target, self.route, apply=True, expected_plan=plan["plan_sha256"])
        self.assertEqual(old.read_bytes(), b"newest battery")
        self.assertFalse(old.with_suffix(".rtc").exists())

    def test_owner_conflict_holds_other_managed_progress(self):
        self.prepare_save_target()
        self.save("gambatte", "GB/Sub", "Game", ".srm", b"current battery")
        old = self.put(self.target, f"Saves/gambatte_p1_{'1'*64}_{'2'*64}/GB/Sub/Game.gb/Game.srm",
                       b"existing progress")
        self.prepare()
        review = preview_pickles(self.archive, self.target, self.route)
        self.assertEqual(review["items"][0]["status"], "reviewable")
        report = import_pickles(self.archive, self.target, self.route, apply=True)
        self.assertEqual(report["items"][0]["status"], "retained")
        self.assertEqual(report["items"][0]["owner_status"], "conflict")
        self.assertEqual(old.read_bytes(), b"existing progress")
        self.assertFalse((self.target / "Saves/gambatte_p2").exists())

    def test_different_restored_rom_held(self):
        sram = self.save("gambatte", "GB/Sub", "Game", ".srm", b"battery")
        self.put(self.target, "ROMS/GB/Sub/Game.gb", b"different game")
        self.prepare()
        result = preview_pickles(self.archive, self.target, self.route)["items"][0]
        self.assertEqual(result["source_path"], sram)
        self.assertEqual(result["status"], "retained")
        self.assertIn("target ROM bytes differ", result["reason"])


if __name__ == "__main__":
    unittest.main()
