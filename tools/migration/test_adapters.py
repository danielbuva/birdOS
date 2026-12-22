#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from adapters import classifier, detect

CLI = Path(__file__).with_name("migrate.py")


class Adapters(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        self.backup = self.root / "backup"
        self.target = self.root / "target"
        self.target.mkdir()
        self.write(self.target, "Bird/layout", b"bird-layout-v1-A\n")

    def write(self, root, path, data):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)

    def run_cli(self, *args, success=True):
        proc = subprocess.run([sys.executable, "-B", CLI, *map(str, args)],
                              capture_output=True, text=True)
        if success:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)
        self.assertNotEqual(proc.returncode, 0)
        return proc

    def test_knulli_detect_and_safe_copy(self):
        paths = {
            "system/knulli.conf": b"settings=original",
            "roms/sfc/My Game.sfc": b"game bytes",
            "roms/sfc/My Game.cue": b"sidecar bytes",
            "roms/sfc/images/My Game.png": b"art",
            "roms/sfc/gamelist.xml": b"catalog",
            "bios/BIOS.bin": b"bios bytes",
            "saves/sfc/My Game.srm": b"save bytes",
            "saves/sfc/My Game.state.auto": b"state bytes",
            "screenshots/game.png": b"capture bytes",
            "roms/ports/run.sh": b"not installed",
            "unknown/personal-notes.txt": b"notes",
        }
        for name, data in paths.items():
            self.write(self.source, name, data)
        self.assertEqual(detect(self.source)["firmware"], "knulli")
        planned = self.run_cli("plan", self.source)
        self.assertEqual(planned["summary"]["files"], len(paths))
        self.assertEqual(planned["summary"]["automatic"], 4)
        observed = self.run_cli("backup", self.source, self.backup)
        self.assertTrue(observed["verified"])
        manifest = json.loads((self.backup / "manifest.json").read_text())
        for row in manifest["files"]:
            self.assertEqual((self.backup / "objects" / row["sha256"]).read_bytes(),
                             paths[row["path"]])
        self.assertTrue(self.run_cli("verify", self.backup)["verified"])
        self.write(self.target, "ROMS/SNES/My Game.sfc", b"existing different save")
        restored = self.run_cli("restore", self.backup, self.target)
        statuses = {row["path"]: row["status"] for row in restored["files"]}
        self.assertEqual(statuses["roms/sfc/My Game.sfc"], "conflict")
        self.assertEqual(statuses["saves/sfc/My Game.srm"], "retained")
        self.assertEqual(statuses["roms/sfc/images/My Game.png"], "retained")
        self.assertEqual((self.target / "ROMS/SNES/My Game.sfc").read_bytes(),
                         b"existing different save")
        self.assertEqual((self.target / "ROMS/SNES/My Game.cue").read_bytes(), b"sidecar bytes")
        self.assertEqual((self.target / "ROMS/bios/BIOS.bin").read_bytes(), b"bios bytes")
        self.assertEqual((self.target / "ROMS/screenshots/game.png").read_bytes(), b"capture bytes")
        self.assertFalse((self.target / "Saves").exists())
        for name, data in paths.items():
            self.assertEqual((self.source / name).read_bytes(), data)
        self.assertTrue(self.run_cli("restore", self.backup, self.target)["files"])

    def test_muos_generations_and_conflicting_markers(self):
        (self.source / "MUOS/pickles").mkdir(parents=True)
        (self.source / "MUOS/wasabi").mkdir()
        self.assertEqual(detect(self.source)["firmware"], "muos")
        self.assertEqual(classifier("muos")("MUOS/bios/gb.bin").destination, "ROMS/bios/gb.bin")
        self.assertEqual(classifier("muos")("MUOS/pickles/game.state").category, "save_state")
        self.assertEqual(classifier("muos")("MUOS/wasabi/settings.cfg").destination, None)
        (self.source / "MUOS/save/file").mkdir(parents=True)
        self.assertEqual(detect(self.source)["firmware"], "muos")
        self.write(self.source, "system/knulli.conf", b"settings")
        self.assertEqual(detect(self.source)["firmware"], "unknown")
        self.run_cli("backup", self.source, self.backup, "--from", "muos", success=False)

    def test_ambiguous_rocknix_requires_explicit_source(self):
        self.write(self.source, ".config/retroarch/retroarch.cfg", b"custom")
        self.write(self.source, ".config/emulationstation/es_settings.cfg", b"settings")
        self.write(self.source, "roms/gb/Test.gb", b"game")
        self.write(self.source, "roms/gb/Test.srm", b"battery")
        record = self.run_cli("detect", self.source)
        self.assertEqual(record["firmware"], "unknown")
        self.assertTrue(record["hints"])
        self.assertEqual(self.run_cli("plan", self.source)["summary"]["automatic"], 0)
        plan = self.run_cli("plan", self.source, "--from", "rocknix")
        paths = {row["path"]: row for row in plan["manifest"]["files"]}
        self.assertEqual(paths["roms/gb/Test.gb"]["destination"], "ROMS/GB/Test.gb")
        self.assertIsNone(paths["roms/gb/Test.srm"]["destination"])

    def test_unknown_backup_preserves_all_regular_data(self):
        self.write(self.source, "ROMS/GB/test.gb", b"unknown card")
        self.assertEqual(self.run_cli("detect", self.source)["firmware"], "unknown")
        report = self.run_cli("backup", self.source, self.backup)
        self.assertEqual(report["summary"]["backup_only"], 1)
        digest = hashlib.sha256(b"unknown card").hexdigest()
        self.assertEqual((self.backup / "objects" / digest).read_bytes(), b"unknown card")
        self.assertEqual(self.run_cli("restore", self.backup, self.target)["files"][0]["status"],
                         "retained")


if __name__ == "__main__":
    unittest.main()
