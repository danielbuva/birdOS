#!/usr/bin/env python3
"""Ordinary FAT32 image round-trip for the desktop migration prototype.

No mounts, physical cards, block device paths or production image needed.
The files are authored dummy bytes; no ROM/game is executed.  The
regular-file target starts as a byte copy of a known, simulated seed.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "tools/migration/migrate.py"

SIM = Path(__file__).resolve().with_name("simulate_image.py")
if not SIM.is_file():
    SIM = CLI.with_name("simulate_image.py")
TOOLS = ("mkfs.fat", "mcopy", "mmd", "fsck.fat")
MISSING = [name for name in TOOLS if not shutil.which(name)]

SOURCE = {
    "system/knulli.conf": b"# simulated settings\n",
    "roms/gb/Cloud Game.gb": b"original test-only game bytes",
    "roms/gb/Cloud Game.srm": b"original battery progress",
    "roms/gb/Cloud Game.state.auto": b"original incompatible state",
    "roms/gb/images/Cloud Game.png": b"original scraped artwork",
    "roms/gb/gamelist.xml": b"<gameList/>\n",
    "bios/CloudBIOS.bin": b"original test-only firmware bytes",
    "saves/gb/Another.srm": b"standalone battery progress",
    "system/collections/example.cfg": b"collection data",
    "roms/ports/example.sh": b"# data-only app fixture; never executed\n",
    "unknown-folder/Personal.txt": b"unclassified data",
}
SAFE = {
    "ROMS/GB/Cloud Game.gb": SOURCE["roms/gb/Cloud Game.gb"],
    "ROMS/bios/CloudBIOS.bin": SOURCE["bios/CloudBIOS.bin"],
}
SEED = {"Bird/layout": b"bird-layout-v1-A\n",
        "Bird/seed-note.txt": b"unchanged target setup\n"}


def command(*args):
    return subprocess.run(
        [str(arg) for arg in args], check=True, capture_output=True, text=True
    )


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def seed_tree(root, files):
    root.mkdir()
    for rel, data in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def pack(image, root):
    # Explicit arguments rather than shell expansion; all paths created
    # inside TemporaryDirectory and are ordinary files/directories.
    command("mcopy", "-s", "-o", "-i", image,
            *(sorted(root.iterdir())), "::/")


def make_image(path, root, label):
    with path.open("xb") as stream:
        stream.truncate(64 << 20)
    command("mkfs.fat", "-F", "32", "-s", "1", "-n", label, path)
    pack(path, root)
    command("fsck.fat", "-n", path)


def project(image, directory):
    directory.mkdir()
    command("mcopy", "-s", "-i", image, "::*", directory)


class ImageRoundTrip(unittest.TestCase):
    def test_read_backup_restore_fat_image(self):
        with tempfile.TemporaryDirectory(prefix="bird-migrate-fat-") as scratch:
            base = Path(scratch)
            original, seed, target = (base / n for n in
                                     ("source.img", "seed.img", "target.img"))
            src_tree, seed_tree_path = base / "source-fixture", base / "seed-fixture"
            seed_tree(src_tree, SOURCE)
            seed_tree(seed_tree_path, SEED)
            make_image(original, src_tree, "SHARE")
            make_image(seed, seed_tree_path, "BIRD-DATA")
            original_hash, seed_hash = digest(original), digest(seed)
            source, destination = base / "source-projection", base / "target-projection"
            project(original, source)
            backup = base / "verified-backup"
            command(sys.executable, CLI, "backup", source, backup)

            manifest = json.loads((backup / "manifest.json").read_text())
            self.assertEqual(manifest["firmware"], "knulli")
            self.assertEqual(manifest["target_firmware"], "birdos")
            records = {r["path"]: r for r in manifest["files"]}
            # Exact regular-file inventory and content-addressed bytes,
            # including everything deliberately refused for auto-restore.
            self.assertEqual(set(records), set(SOURCE))
            for rel, expected in SOURCE.items():
                record = records[rel]
                self.assertEqual(record["size"], len(expected))
                self.assertEqual(record["sha256"], hashlib.sha256(expected).hexdigest())
                self.assertEqual((backup / "objects" / record["sha256"]).read_bytes(), expected)
            mappings = {record["destination"] for record in records.values()
                        if record["destination"] is not None}
            self.assertEqual(mappings, set(SAFE))

            # Simulate flashing by making an independent new regular-file
            # target from the fixture seed. No block devices or real images.
            with target.open("xb") as output, seed.open("rb") as input_file:
                shutil.copyfileobj(input_file, output)
            self.assertEqual(digest(target), seed_hash)
            project(target, destination)
            command(sys.executable, CLI, "restore", backup, destination)
            # Re-running is safe and preserves the same projection.
            command(sys.executable, CLI, "restore", backup, destination)
            expected_files = dict(SEED, **SAFE)
            self.assertEqual(
                {p.relative_to(destination).as_posix(): p.read_bytes()
                 for p in destination.rglob("*") if p.is_file()}, expected_files
            )

            # Publish projected bytes back into the disposable target image
            # and independently read them all back through mtools.
            pack(target, destination)
            command("fsck.fat", "-n", target)
            recovered = base / "target-readback"
            project(target, recovered)
            self.assertEqual(
                {p.relative_to(recovered).as_posix(): p.read_bytes()
                 for p in recovered.rglob("*") if p.is_file()}, expected_files
            )
            for unchanged, expected in ((original, original_hash), (seed, seed_hash)):
                self.assertEqual(digest(unchanged), expected)
                command("fsck.fat", "-n", unchanged)


class SimulatedImageDriver(unittest.TestCase):
    def setUp(self):
        self.scope = tempfile.TemporaryDirectory(prefix="bird-image-driver-")
        self.addCleanup(self.scope.cleanup)
        self.base = Path(self.scope.name)
        self.source, self.seed = self.base / "source.img", self.base / "seed.img"
        self.backup, self.output = self.base / "backup", self.base / "result.img"
        source_tree = self.base / "fixture-source"
        seed_tree(source_tree, SOURCE)
        make_image(self.source, source_tree, "SHARE")
        self.source_sha = digest(self.source)
        self.seed_contents = dict(SEED)
        self.seed_contents["ROMS/GB/Existing.gb"] = b"untouched preinstalled seed fixture"
        self.make_seed(self.seed_contents)

    def make_seed(self, contents):
        tree = self.base / "fixture-seed"
        if tree.exists():
            shutil.rmtree(tree)
        if self.seed.exists():
            self.seed.unlink()
        seed_tree(tree, contents)
        make_image(self.seed, tree, "BIRD-DATA")
        self.seed_sha = digest(self.seed)

    def run_sim(self, *, sha=None, source=None):
        return subprocess.run([sys.executable, str(SIM), str(source or self.source),
                               str(self.seed), self.seed_sha if sha is None else sha,
                               str(self.backup), str(self.output)],
                              capture_output=True, text=True)

    def assert_originals(self):
        self.assertEqual(digest(self.source), self.source_sha)
        self.assertEqual(digest(self.seed), self.seed_sha)
        command("fsck.fat", "-n", self.source)
        command("fsck.fat", "-n", self.seed)

    def test_publish_verified_new_image(self):
        result = self.run_sim()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        parsed = json.loads(result.stdout)
        self.assertTrue(parsed["verified"])
        self.assertTrue(parsed["source_and_seed_unchanged"])
        self.assertEqual(parsed["output_sha256"], digest(self.output))
        self.assertEqual(parsed["seed_sha256"], self.seed_sha)
        self.assertEqual(parsed["source_sha256"], self.source_sha)
        self.assertEqual({r["status"] for r in parsed["restore"]["files"]},
                         {"restored", "retained"})
        command("fsck.fat", "-n", self.output)
        tree = self.base / "readback"
        project(self.output, tree)
        self.assertEqual({p.relative_to(tree).as_posix(): p.read_bytes()
                          for p in tree.rglob("*") if p.is_file()},
                         dict(self.seed_contents, **SAFE))
        command(sys.executable, CLI, "verify", self.backup)
        self.assert_originals()

    def test_wrong_seed_digest_never_creates_backup_or_output(self):
        result = self.run_sim(sha=("0" if self.seed_sha[0] != "0" else "1") + self.seed_sha[1:])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SHA-256", result.stderr)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.assert_originals()

    def test_existing_backup_never_creates_output(self):
        self.backup.mkdir()
        (self.backup / "previous.txt").write_text("previous backup")
        result = self.run_sim()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.backup / "previous.txt").read_text(), "previous backup")
        self.assertFalse(self.output.exists())
        self.assert_originals()

    def test_failed_backup_verification_never_stages_output(self):
        spec = importlib.util.spec_from_file_location("simulated_image_driver", SIM)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        run_migration = module._migrate
        calls = []

        def interrupted_verification(cli, *args):
            calls.append(args[0])
            if args[0] == "verify":
                raise module.SimulationError("simulated backup verification failure")
            return run_migration(cli, *args)

        with mock.patch.object(module, "_migrate", side_effect=interrupted_verification):
            with self.assertRaisesRegex(module.SimulationError, "verification failure"):
                module.simulate(self.source, self.seed, self.seed_sha,
                                self.backup, self.output, cli=CLI)
        self.assertEqual(calls, ["backup", "verify"])
        self.assertFalse(self.output.exists())
        # The finished backup is retained even though no output was published.
        command(sys.executable, CLI, "verify", self.backup)
        self.assert_originals()

    def test_unverified_target_namespace_never_publishes(self):
        spec = importlib.util.spec_from_file_location("simulated_image_driver", SIM)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        run_migration = module._migrate

        def changed_namespace(cli, *args):
            report = run_migration(cli, *args)
            if args[0] == "restore":
                report["namespace_verified"] = False
                report["all_mapped_files_verified"] = False
                report["namespace_issues"] = [{"directory": "ROMS/GB", "reason": "ordinary external change"}]
            return report

        with mock.patch.object(module, "_migrate", side_effect=changed_namespace):
            with self.assertRaisesRegex(module.SimulationError, "unverified namespace"):
                module.simulate(self.source, self.seed, self.seed_sha,
                                self.backup, self.output, cli=CLI)
        self.assertFalse(self.output.exists())
        command(sys.executable, CLI, "verify", self.backup)
        self.assert_originals()

    def test_existing_output_never_overwritten(self):
        self.output.write_bytes(b"existing result")
        result = self.run_sim()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"existing result")
        self.assertFalse(self.backup.exists())
        self.assert_originals()

    def test_symlink_source_refused(self):
        linked = self.base / "source-link.img"
        linked.symlink_to(self.source)
        result = self.run_sim(source=linked)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.assert_originals()

    def test_restore_conflict_retains_backup_and_refuses_output(self):
        self.make_seed(dict(self.seed_contents, **{
            "ROMS/GB/Cloud Game.gb": b"different existing seed bytes"
        }))
        result = self.run_sim()
        self.assertNotEqual(result.returncode, 0)
        parsed = json.loads(result.stderr)
        conflicts = [r for r in parsed["restore"]["files"] if r["status"] == "conflict"]
        self.assertEqual([r["destination"] for r in conflicts], ["ROMS/GB/Cloud Game.gb"])
        self.assertFalse(self.output.exists())
        command(sys.executable, CLI, "verify", self.backup)
        self.assert_originals()


if __name__ == "__main__":
    if MISSING:
        print("SKIP: simulated FAT migration needs " + ", ".join(MISSING))
        raise SystemExit(77)
    unittest.main()
