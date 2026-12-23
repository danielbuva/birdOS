#!/usr/bin/env python3
"""Read-only inventory of all supported extents in an already verified backup."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("migration_knulli_fixture",
                                              Path(__file__).with_name("test-migration-knulli.py"))
dual = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dual)
CLI = dual.CLI.with_name("inventory_volumes.py")
RECOVERY = CLI.with_name("recover_volume.py")
from desktop import Workflow, call_cli


class VolumeInventory(unittest.TestCase):
    def test_verified_pair_separate_equal_names_and_unknown_extents(self):
        fixture = dual.DualKnulli(methodName="test_external_uuid_and_stale_internal")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.prepare(f"DEV {dual.EXTERNAL}")
        result = fixture.run_driver()
        self.assertEqual(result.returncode, 0, result.stderr)
        archive_hashes = {p.name: dual.f.digest(p) for p in fixture.backup.glob("*.img")}
        workspace = fixture.root / "private"
        workspace.mkdir()
        workflow = Workflow(backup=str(fixture.backup), volume_workspace=str(workspace))
        workflow.completed("verify", call_cli(workflow.arguments("verify")))
        report = call_cli(workflow.arguments("volume-inventory")[1:], cli=CLI)
        workflow.completed("volume-inventory", report)
        self.assertEqual(report["backup_kind"], "knulli-pair")
        self.assertFalse(report["installed"])
        self.assertFalse(report["all_partition_regular_files_inventoried"])
        volumes = {(v["role"], v["partition_number"]): v for v in report["volumes"]}
        self.assertTrue(volumes["SD2", 1]["selected_data"])
        self.assertFalse(volumes["SD1", 3]["selected_data"])
        self.assertEqual(volumes["SD1", 1]["status"], "unsupported_filesystem")
        self.assertNotIn("files", volumes["SD1", 1])
        self.assertEqual(volumes["SD1", 2]["status"], "unknown_firmware")
        self.assertEqual(volumes["SD1", 2]["files"][0]["category"], "unknown")
        for role, number in (("SD1", 3), ("SD2", 1)):
            volume = volumes[role, number]
            paths = {r["path"]: r for r in volume["files"]}
            self.assertEqual(paths[dual.SAVE]["category"], "save")
            self.assertEqual(paths[dual.SAVE]["sha256"], hashlib.sha256(dual.CONTENT[role][dual.SAVE]).hexdigest())
            self.assertNotIn("destination", paths[dual.SAVE])
        self.assertNotEqual(
            next(r["sha256"] for r in volumes["SD1", 3]["files"] if r["path"] == dual.SAVE),
            next(r["sha256"] for r in volumes["SD2", 1]["files"] if r["path"] == dual.SAVE))
        self.assertEqual(archive_hashes, {p.name: dual.f.digest(p) for p in fixture.backup.glob("*.img")})
        fixture.unchanged()

        # The inactive SD1 SHARE can be recovered independently. A preview
        # never creates the output, and applying never copies SD2's progress.
        import subprocess
        target = fixture.root / "old-share"
        command = [sys.executable, "-B", str(RECOVERY), str(fixture.backup), str(target),
                   "--workdir", str(fixture.root), "--role", "SD1", "--partition", "3",
                   "--extent-sha256", volumes["SD1", 3]["extent_sha256"]]
        different = subprocess.run(command[:-1] + [volumes["SD2", 1]["extent_sha256"], "--apply"],
                                   capture_output=True, text=True)
        self.assertNotEqual(different.returncode, 0)
        self.assertFalse(target.exists())
        workflow.volume_selection = next(choice for choice in workflow.volume_options
                                         if choice[:2] == ("SD1", 3))
        workflow.volume_target = str(target)
        self.assertFalse(workflow.ready("volume-apply"))
        preview = call_cli(workflow.arguments("volume-preview")[1:], cli=RECOVERY)
        workflow.completed("volume-preview", preview)
        self.assertFalse(target.exists())
        self.assertFalse(preview["selected_data"])
        self.assertTrue(workflow.ready("volume-apply"))
        report = call_cli(workflow.arguments("volume-apply")[1:], cli=RECOVERY)
        workflow.completed("volume-apply", report)
        self.assertFalse(workflow.ready("volume-apply"))
        self.assertFalse(report["selected_data"])
        self.assertFalse(report["installed"])
        self.assertEqual({str(p.relative_to(target)): p.read_bytes()
                          for p in target.rglob("*") if p.is_file()}, dual.CONTENT["SD1"])
        for row in report["original_recovery"]["files"]:
            self.assertEqual(row["status"], "restored")
        existing = subprocess.run(command + ["--apply"], capture_output=True, text=True)
        self.assertNotEqual(existing.returncode, 0)
        self.assertEqual(archive_hashes, {p.name: dual.f.digest(p) for p in fixture.backup.glob("*.img")})
        fixture.unchanged()

    def test_incomplete_receipt_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup = root / "backup"
            backup.mkdir()
            import subprocess
            result = subprocess.run([sys.executable, "-B", CLI, backup, "--workdir", root],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(backup.iterdir()), [])


if __name__ == "__main__":
    if (sys.platform != "linux" or dual.mixed.MISSING
            or importlib.util.find_spec("FATtools") is None):
        print("SKIP: simulated volume inventory needs Linux/FATtools/filesystem tools")
        raise SystemExit(77)
    unittest.main()
