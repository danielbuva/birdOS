#!/usr/bin/env python3
"""Whole simulated card migration through ordinary FAT32 partition images."""
import hashlib
import errno
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CLI = Path(__file__).resolve().with_name("simulate_card.py")
if not CLI.is_file():
    CLI = Path(__file__).resolve().parents[3] / "tools/migration/simulate_card.py"
MIGRATE = CLI.with_name("migrate.py")
TOOLS = ("mkfs.fat", "fsck.fat", "mcopy", "mmd", "sfdisk", "blkid")
MISSING = [t for t in TOOLS if not shutil.which(t)]

MIB = 1 << 20
DATA_SIZE = 34 * MIB    # with sectors of 512 bytes a cluster, about the smallest that is FAT32
DATA_OFFSET = MIB + DATA_SIZE
CARD_SIZE = DATA_OFFSET + DATA_SIZE + 3 * MIB
SOURCE = {"system/knulli.conf": b"# simulated marker\n",
          "roms/gb/Test Game.gb": b"authored test data",
          "bios/TestBIOS.bin": b"authored test firmware bytes",
          "saves/gb/Test Game.srm": b"provider-specific progress"}
SEED = {"Bird/layout": b"bird-layout-v1-A\n",
        "Bird/seed.txt": b"original seed bytes",
        "ROMS/GB/Existing.gb": b"existing seed game fixture"}
PORTABLE = {"ROMS/GB/Test Game.gb": SOURCE["roms/gb/Test Game.gb"],
            "ROMS/bios/TestBIOS.bin": SOURCE["bios/TestBIOS.bin"]}
BOOT = {"boot/readme.txt": b"independent simulated boot partition data"}
PREFIX = b"authored pre-partition bytes; not a loader"
TRAILER = b"authored unallocated tail bytes"
FILE_MTIME = 1_700_000_000  # exactly representable in normal FAT timestamp precision


def command(*args, data=None):
    return subprocess.run([str(a) for a in args], input=data, text=True,
                          check=True, capture_output=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def make_fat(path, files, label):
    with path.open("xb") as stream:
        stream.truncate(DATA_SIZE)
    command("mkfs.fat", "-F", "32", "-s", "1", "-n", label, path)
    tree = path.with_suffix(".contents")
    tree.mkdir()
    for relative, content in files.items():
        f = tree / relative
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(content)
        os.utime(f, (FILE_MTIME, FILE_MTIME))
    if files:
        command("mcopy", "-m", "-s", "-i", path, *sorted(tree.iterdir()), "::/")
    command("fsck.fat", "-n", path)


def make_card(path, boot_files, data_files, data_label, *, table="dos"):
    with path.open("xb") as card:
        card.truncate(CARD_SIZE)
    kind = "c" if table == "dos" else "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7"
    command("sfdisk", "--no-reread", "--no-tell-kernel", path, data=(
        f"label: {table}\nunit: sectors\n\n"
        f"start={MIB // 512},size={DATA_SIZE // 512},type={kind}\n"
        f"start={DATA_OFFSET // 512},size={DATA_SIZE // 512},type={kind}\n"))
    boot, data = path.with_suffix(".boot.img"), path.with_suffix(".data.img")
    make_fat(boot, boot_files, "BOOT")
    make_fat(data, data_files, data_label)
    with path.open("r+b") as card:
        for partition, offset in ((boot, MIB), (data, DATA_OFFSET)):
            card.seek(offset)
            with partition.open("rb") as source:
                shutil.copyfileobj(source, card)
        # Ordinary authored fixture markers in unused aligned space; GPT
        # metadata lies at the start/end, so keep markers far from it.
        card.seek(MIB // 2)
        card.write(PREFIX)
        card.seek(DATA_OFFSET + DATA_SIZE + MIB)
        card.write(TRAILER)


def extract(card, offset, count, to):
    with card.open("rb") as source, to.open("xb") as target:
        source.seek(offset)
        remaining = count
        while remaining:
            chunk = source.read(min(MIB, remaining))
            if not chunk:
                raise AssertionError("short fixture read")
            target.write(chunk)
            remaining -= len(chunk)


def project(image, tree):
    tree.mkdir()
    command("mcopy", "-s", "-m", "-i", image, "::/", tree)
    return {p.relative_to(tree).as_posix(): p.read_bytes()
            for p in tree.rglob("*") if p.is_file()}


class SimulatedCard(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="bird-migration-card-")
        self.addCleanup(scope.cleanup)
        self.base = Path(scope.name)
        self.backup = self.base / "backup"
        self.output = self.base / "result.img"

    def cards(self, source_boot=BOOT, source_data=SOURCE, seed_boot=BOOT,
              seed_data=SEED, *, table="dos"):
        self.source = self.base / "source.img"
        self.seed = self.base / "seed.img"
        make_card(self.source, source_boot, source_data, "SHARE", table=table)
        make_card(self.seed, seed_boot, seed_data, "BIRD-DATA", table=table)
        self.source_sha, self.seed_sha = digest(self.source), digest(self.seed)

    def run_driver(self):
        return subprocess.run([sys.executable, str(CLI), str(self.source), str(self.seed),
                               self.seed_sha, str(self.backup), str(self.output)],
                              text=True, capture_output=True)

    def unchanged(self):
        self.assertEqual(digest(self.source), self.source_sha)
        self.assertEqual(digest(self.seed), self.seed_sha)

    def card_verify(self):
        return subprocess.run([sys.executable, str(CLI), "verify-backup", str(self.backup)],
                              text=True, capture_output=True)

    def assert_escrow(self, receipt=None):
        verify = self.card_verify()
        self.assertEqual(verify.returncode, 0, verify.stderr)
        verified = json.loads(verify.stdout)
        self.assertTrue(verified["verified"])
        card_receipt = verified["receipt"]
        if receipt is not None:
            self.assertEqual(receipt, card_receipt)
        self.assertEqual(card_receipt["schema"], 1)
        self.assertEqual(card_receipt["source_image"], "source.img")
        self.assertEqual(card_receipt["size_bytes"], CARD_SIZE)
        self.assertEqual(card_receipt["sha256"], self.source_sha)
        self.assertEqual(card_receipt["data_manifest_sha256"], digest(self.backup / "manifest.json"))
        self.assertEqual(card_receipt["selected_data"]["index"], 2)
        self.assertEqual(card_receipt["selected_data"]["offset_bytes"], DATA_OFFSET)
        self.assertEqual(card_receipt["selected_data"]["size_bytes"], DATA_SIZE)
        raw = self.backup / card_receipt["source_image"]
        # Every original byte, including the unselected boot partition,
        # pre-partition prefix and tail, is recoverable from the local escrow.
        self.assertEqual(digest(raw), self.source_sha)
        with self.source.open("rb") as original, raw.open("rb") as preserved:
            for position in range(0, CARD_SIZE, MIB):
                size = min(MIB, CARD_SIZE - position)
                self.assertEqual(original.read(size), preserved.read(size))
        extract(raw, MIB, DATA_SIZE, self.base / "escrow-boot.img")
        self.assertEqual(project(self.base / "escrow-boot.img", self.base / "escrow-boot"), BOOT)

    def assert_outside_equal(self):
        self.assertEqual(self.output.stat().st_size, CARD_SIZE)
        with self.seed.open("rb") as old, self.output.open("rb") as new:
            for start, end in ((0, DATA_OFFSET), (DATA_OFFSET + DATA_SIZE, CARD_SIZE)):
                old.seek(start)
                new.seek(start)
                for position in range(start, end, MIB):
                    size = min(MIB, end - position)
                    self.assertEqual(old.read(size), new.read(size))

    def success(self, table="dos"):
        self.cards(table=table)
        result = self.run_driver()
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = json.loads(result.stdout)
        self.assertTrue(receipt["verified"])
        self.assertEqual(receipt["source_data_index"], 2)
        self.assertEqual(receipt["target_data_index"], 2)
        self.assertEqual(receipt["source_firmware"], "knulli")
        self.assertTrue(receipt["outside_extent_byte_exact"])
        self.assertTrue(receipt["source_other_extents_not_inventoried"])
        self.assertTrue(receipt["original_image_preserved"])
        self.assert_escrow(receipt["card_backup"])
        self.assertEqual(receipt["output_sha256"], digest(self.output))
        self.assertEqual({r["status"] for r in receipt["partition_restore"]["files"]},
                         {"restored", "retained"})
        command(sys.executable, MIGRATE, "verify", self.backup)
        self.assert_outside_equal()
        boot, data = self.base / "result-boot.img", self.base / "result-data.img"
        extract(self.output, MIB, DATA_SIZE, boot)
        extract(self.output, DATA_OFFSET, DATA_SIZE, data)
        for volume in (boot, data):
            command("fsck.fat", "-n", volume)
        self.assertEqual(project(boot, self.base / "boot-readback"), BOOT)
        readback = self.base / "data-readback"
        self.assertEqual(project(data, readback), dict(SEED, **PORTABLE))
        # Same-zone normal even-second FAT mtime survives this simulated
        # copy. Byte integrity is independently checked above; no guarantee
        # is made for finer timestamps or filesystem-specific metadata.
        for portable in PORTABLE:
            self.assertEqual(int((readback / portable).stat().st_mtime), FILE_MTIME)
        self.unchanged()

    def test_mbr_two_partitions(self):
        self.success()

    def test_gpt_two_partitions(self):
        self.success("gpt")

    def holds(self, *args, **kwargs):
        self.cards(*args, **kwargs)
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0, result.stdout)
        receipt = json.loads(result.stderr)
        self.assertIn("expected exactly one recognized", receipt["error"])
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.unchanged()
        return receipt["report"]

    def test_ambiguous_source(self):
        evidence = self.holds(source_boot=dict(BOOT, **{"system/knulli.conf": b"second marker"}))
        self.assertEqual([p["status"] for p in evidence["source_candidates"]],
                         ["recognized", "recognized"])

    def test_missing_source_marker(self):
        evidence = self.holds(source_data={"roms/gb/Test Game.gb": b"unattributed"})
        self.assertEqual([p["status"] for p in evidence["source_candidates"]],
                         ["no_recognized_marker", "no_recognized_marker"])

    def test_ambiguous_seed(self):
        evidence = self.holds(seed_boot=dict(BOOT, **{"Bird/layout": b"bird-layout-v1-A\n"}))
        self.assertEqual([p["status"] for p in evidence["seed_candidates"]],
                         ["recognized", "recognized"])

    def test_missing_seed_marker(self):
        evidence = self.holds(seed_data={"Bird/seed.txt": b"not a marked data volume"})
        self.assertEqual([p["status"] for p in evidence["seed_candidates"]],
                         ["no_recognized_marker", "no_recognized_marker"])

    def test_restore_conflict_never_publishes_whole_card(self):
        self.cards(seed_data=dict(SEED, **{"ROMS/GB/Test Game.gb": b"existing conflict"}))
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        receipt = json.loads(result.stderr)
        self.assertIn("conflicts or failures", receipt["error"])
        self.assertFalse(self.output.exists())
        command(sys.executable, MIGRATE, "verify", self.backup)
        self.assert_escrow()
        self.unchanged()

    def test_incomplete_escrow_does_not_publish_whole_card(self):
        self.cards()
        # Mock only the capacity check, not the backup mechanism or FAT data.
        # The ordinary content backup must still verify after escrow stops.
        sys.path.insert(0, str(CLI.parent))
        try:
            import simulate_card as driver
            with patch.object(driver.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
                with self.assertRaisesRegex(driver.fat.SimulationError, "insufficient space"):
                    driver.simulate_card(self.source, self.seed, self.seed_sha,
                                         self.backup, self.output, cli=MIGRATE)
        finally:
            sys.path.pop(0)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.backup / "card-backup.json").exists())
        self.assertFalse((self.backup / "source.img").exists())
        command(sys.executable, MIGRATE, "verify", self.backup)
        self.assertNotEqual(self.card_verify().returncode, 0)
        self.unchanged()

    def test_interrupted_escrow_write_leaves_only_content_backup(self):
        self.cards()
        sys.path.insert(0, str(CLI.parent))
        try:
            import simulate_card as driver
            copy = driver.fat._copy_image

            def no_space_during_escrow(source, identity, expected, destination):
                if destination.parent.name.startswith(".bird-card-escrow-"):
                    # Simulate a partial private scratch copy and ENOSPC;
                    # no real filesystem fault or malformed image is needed.
                    destination.write_bytes(b"partial temporary original copy")
                    raise OSError(errno.ENOSPC, "simulated escrow write failure")
                return copy(source, identity, expected, destination)

            with patch.object(driver.fat, "_copy_image", side_effect=no_space_during_escrow):
                with self.assertRaisesRegex(driver.fat.SimulationError, "data backup retained"):
                    driver.simulate_card(self.source, self.seed, self.seed_sha,
                                         self.backup, self.output, cli=MIGRATE)
        finally:
            sys.path.pop(0)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.backup / "card-backup.json").exists())
        self.assertFalse((self.backup / "source.img").exists())
        command(sys.executable, MIGRATE, "verify", self.backup)
        self.assertNotEqual(self.card_verify().returncode, 0)
        self.unchanged()

    def test_missing_changed_escrow_or_manifest_fails_verification(self):
        self.cards()
        result = self.run_driver()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.card_verify().returncode, 0)
        raw = self.backup / "source.img"
        parked = self.backup / "temporarily-parked-original.img"
        raw.rename(parked)
        result = self.card_verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("escrow missing", result.stderr)
        parked.rename(raw)

        # A normal JSON whitespace edit leaves ordinary manifest data valid,
        # but cannot satisfy the exact receipt's recorded manifest bytes.
        manifest = self.backup / "manifest.json"
        original_manifest = manifest.read_bytes()
        with manifest.open("ab") as stream:
            stream.write(b"\n")
        command(sys.executable, MIGRATE, "verify", self.backup)
        result = self.card_verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("manifest does not match", result.stderr)
        manifest.write_bytes(original_manifest)
        self.assertEqual(self.card_verify().returncode, 0)

        # Deliberate ordinary integrity check: modify only a dummy unallocated
        # fixture byte in the local backup copy; no filesystem parser sees
        # the changed image (the digest check refuses it).
        with raw.open("r+b") as stream:
            stream.seek(MIB // 2)
            stream.write(b"Z")
        result = self.card_verify()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not match its receipt", result.stderr)
        self.unchanged()

    def test_existing_backup_no_overwrite(self):
        self.cards()
        self.backup.mkdir()
        original = self.backup / "source.img"
        original.write_bytes(b"previous source bytes")
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(original.read_bytes(), b"previous source bytes")
        self.assertFalse(self.output.exists())
        self.unchanged()

    def test_no_overwrite(self):
        self.cards()
        self.output.write_bytes(b"existing result")
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"existing result")
        self.assertFalse(self.backup.exists())
        self.unchanged()


if __name__ == "__main__":
    if sys.platform != "linux" or MISSING:
        print("SKIP: requires Linux and util-linux/mtools/dosfstools: " + ", ".join(MISSING))
        raise SystemExit(77)
    unittest.main()
