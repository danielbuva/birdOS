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


class VolumeInventory(unittest.TestCase):
    def test_verified_pair_separate_equal_names_and_unknown_extents(self):
        fixture = dual.DualKnulli(methodName="test_external_uuid_and_stale_internal")
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.prepare(f"DEV {dual.EXTERNAL}")
        result = fixture.run_driver()
        self.assertEqual(result.returncode, 0, result.stderr)
        archive_hashes = {p.name: dual.f.digest(p) for p in fixture.backup.glob("*.img")}
        report = json.loads(dual.f.command(sys.executable, "-B", CLI, fixture.backup,
                                           "--workdir", fixture.root).stdout)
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
