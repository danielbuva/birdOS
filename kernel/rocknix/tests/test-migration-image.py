#!/usr/bin/env python3
"""Ordinary FAT32 image round-trip for the desktop migration prototype.

No mounts, physical cards, block device paths or production image needed.
The files are authored dummy bytes; no ROM/game is executed.  The
regular-file target starts as a byte copy of a known, simulated seed.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "tools/migration/migrate.py"

TOOLS = ("mkfs.fat", "mcopy", "fsck.fat")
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


if __name__ == "__main__":
    if MISSING:
        print("SKIP: simulated FAT migration needs " + ", ".join(MISSING))
        raise SystemExit(77)
    unittest.main()
