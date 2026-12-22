"""Simulated exFAT extent reproduction, no mounts or devices."""
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from exfat_projection import build_exfat, project_exfat
from ext4_projection import project_ext4
import simulate_image as images

ROOT = Path(__file__).resolve().parents[2]
if not (ROOT / "tools/migration/migrate.py").is_file():
    ROOT = Path(__file__).resolve().parent.parent / "bird-222035"
CLI = ROOT / "tools/migration/migrate.py"
AVAILABLE = bool(sys.platform == "linux" and importlib.util.find_spec("FATtools") and shutil.which("fsck.exfat"))


@unittest.skipUnless(AVAILABLE, "optional FATtools and fsck.exfat required")
class ExfatProjection(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="bird-exfat-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def put(self, tree, path, contents):
        path = tree / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)

    def run_cli(self, *args):
        out = subprocess.run([sys.executable, "-B", CLI, *map(str,args)], check=True,
                             text=True, capture_output=True)
        return json.loads(out.stdout)

    def test_exfat_source_to_new_birdos_extent(self):
        source = self.root / "original-tree"
        source.mkdir()
        (source / "empty").mkdir()
        data = {"system/knulli.conf": b"audio.volume=40\n",
                "roms/gb/雪 é.gb": b"authored ordinary test ROM",
                "bios/BIOS.bin": b"dummy data",
                "saves/gb/雪 é.srm": b"original progress",
                ".hidden": b"dot-prefixed data"}
        for path, value in data.items():
            self.put(source, path, value)
        original = self.root / "original.img"
        source_report = build_exfat(source, original, 64 << 20, "SHARE", repo=ROOT)
        projected = self.root / "projected"
        projected_report = project_exfat(original, projected, repo=ROOT)
        self.assertEqual(projected_report["source_sha256"], source_report["output_sha256"])
        self.assertEqual(images._tree(source), images._tree(projected))
        self.assertTrue((projected / "empty").is_dir())
        backup = self.root / "verified-backup"
        self.run_cli("backup", projected, backup)
        target = self.root / "target"
        self.put(target, "Bird/layout", b"bird-layout-v1-A\n")
        self.run_cli("restore", backup, target)
        output = self.root / "new.img"
        entry = CLI.with_name("exfat_projection.py")
        built = subprocess.run([sys.executable, "-B", entry, "build", target, output],
                               check=True, capture_output=True, text=True)
        self.assertTrue(json.loads(built.stdout)["verified"])
        readback = self.root / "readback"
        projected_output = subprocess.run([sys.executable, "-B", entry, "project", output, readback],
                                          check=True, capture_output=True, text=True)
        self.assertTrue(json.loads(projected_output.stdout)["verified"])
        self.assertEqual(images._tree(target), images._tree(readback))
        self.assertEqual((readback / "ROMS/GB/雪 é.gb").read_bytes(), data["roms/gb/雪 é.gb"])
        self.assertEqual((readback / "ROMS/bios/BIOS.bin").read_bytes(), data["bios/BIOS.bin"])
        self.assertFalse((readback / "Saves").exists())
        self.assertTrue(self.run_cli("verify", backup)["verified"])
        self.assertEqual(images._digest(original), source_report["output_sha256"])

    @unittest.skipUnless(all(shutil.which(name) for name in ("mkfs.ext4", "debugfs", "e2fsck", "blkid")),
                         "optional ext4 tools required")
    def test_ext4_source_to_new_birdos_exfat(self):
        tree = self.root / "ext4-fixture"
        self.put(tree, "system/knulli.conf", b"gb.core=gambatte\n")
        self.put(tree, "roms/gb/Test.gb", b"authored game")
        self.put(tree, "saves/gb/Test.srm", b"authored progress")
        self.put(tree, "bios/BIOS.bin", b"authored firmware bytes")
        source = self.root / "source.img"
        with source.open("xb") as stream:
            stream.truncate(32 << 20)
        subprocess.run(["mkfs.ext4", "-q", "-F", "-L", "SHARE", "-d", str(tree), str(source)],
                       check=True, capture_output=True)
        original = images._digest(source)
        projected = self.root / "ext4-projected"
        report = project_ext4(source, projected)
        self.assertTrue(report["source_unchanged"])
        backup = self.root / "ext4-backup"
        self.assertTrue(self.run_cli("backup", projected, backup)["verified"])
        target = self.root / "birdos"
        self.put(target, "Bird/layout", b"bird-layout-v1-A\n")
        self.run_cli("restore", backup, target)
        output = self.root / "exfat-output.img"
        build_exfat(target, output, 64 << 20, repo=ROOT)
        readback = self.root / "readback"
        project_exfat(output, readback, repo=ROOT)
        self.assertEqual(images._tree(target), images._tree(readback))
        self.assertEqual((readback / "ROMS/GB/Test.gb").read_bytes(), b"authored game")
        self.assertEqual((readback / "ROMS/bios/BIOS.bin").read_bytes(), b"authored firmware bytes")
        self.assertFalse((readback / "Saves").exists())
        self.assertTrue(self.run_cli("verify", backup)["verified"])
        self.assertEqual(images._digest(source), original)

    def test_existing_output_not_replaced(self):
        tree = self.root / "tree"
        self.put(tree, "Game.gb", b"original")
        output = self.root / "exists.img"
        output.write_bytes(b"existing bytes")
        with self.assertRaises(images.SimulationError):
            build_exfat(tree, output, 64<<20, repo=ROOT)
        self.assertEqual(output.read_bytes(), b"existing bytes")

    def test_portable_name_collision_held(self):
        tree = self.root / "tree"
        self.put(tree, "Game.gb", b"one")
        self.put(tree, "game.gb", b"two")
        if len(list(tree.iterdir())) != 2:
            self.skipTest("case-insensitive host")
        output = self.root / "new.img"
        with self.assertRaises(images.SimulationError):
            build_exfat(tree, output, 64<<20, repo=ROOT)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
