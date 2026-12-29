#!/usr/bin/env python3
"""Normal simulated dual-card KNULLI fixtures; never merge inactive SHARE data."""
import importlib.util
import errno
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("bird_mixed_fixture",
                                              Path(__file__).with_name("test-migration-mixed-card.py"))
mixed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mixed)
f = mixed.fixture
CLI = mixed.CLI.with_name("simulate_knulli.py")
from ext4_projection import project_ext4
from exfat_projection import project_exfat
import simulate_card as cards
from knulli_share import select_active_share

INTERNAL = "abcc3456-7890-4abc-9def-123456789abc"
EXTERNAL = "12aa3456-7890-4abc-9def-123456789abc"
MIB = 1 << 20
GAME = "roms/gb/Test Game.gb"
SAVE = "saves/gb/Test Game.srm"
DATA_SIZE = 32 * MIB
INTERNAL_OFFSET = 73 * MIB
EXTERNAL_OFFSET = MIB
CONTENT = {
    "SD1": {GAME: b"active or stale internal game", SAVE: b"internal saved progress",
            "system/knulli.conf": b"# internal simulation marker\n"},
    "SD2": {GAME: b"active or stale external game", SAVE: b"external saved progress",
            "system/knulli.conf": b"# external simulation marker\n"},
}


def data_volume(path, role, uuid):
    work = path.with_suffix(".tree")
    mixed.tree(work, CONTENT[role])
    with path.open("xb") as stream:
        stream.truncate(DATA_SIZE)
    f.command("mkfs.ext4", "-F", "-q", "-L", "SHARE", "-U", uuid, "-d", work, path)
    f.command("e2fsck", "-fn", path)


def put(card, partition, offset):
    with card.open("r+b") as dest, partition.open("rb") as source:
        dest.seek(offset)
        shutil.copyfileobj(source, dest)


class DualKnulli(unittest.TestCase):
    def setUp(self):
        scope = tempfile.TemporaryDirectory(prefix="bird-migrate-dual-knulli-")
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.sd1, self.sd2, self.seed = self.root / "sd1.img", self.root / "sd2.img", self.root / "seed.img"
        self.backup, self.output = self.root / "backup", self.root / "result.img"

    def prepare(self, setting, *, external_uuid=EXTERNAL, include_external=True, conflict=False):
        with self.sd1.open("xb") as image:
            image.truncate(128 * MIB)
        f.command("sfdisk", "--no-reread", "--no-tell-kernel", self.sd1,
                  data=("label: dos\nunit: sectors\n\nstart=2048,size=16384,type=83\n"
                        f"start=18432,size={f.DATA_SIZE // 512},type=c\nstart=149504,size=65536,type=83\n"))
        boot = self.root / "sd1-boot.img"
        f.make_fat(boot, {"knulli-boot.conf": f"sharedevice={setting}\n".encode()}, "BOOT")
        internal = self.root / "internal.img"
        data_volume(internal, "SD1", INTERNAL)
        put(self.sd1, boot, 9 * MIB)
        put(self.sd1, internal, INTERNAL_OFFSET)
        if include_external:
            with self.sd2.open("xb") as image:
                image.truncate(64 * MIB)
            f.command("sfdisk", "--no-reread", "--no-tell-kernel", self.sd2,
                      data="label: dos\nunit: sectors\n\nstart=2048,size=65536,type=83\n")
            external = self.root / "external.img"
            data_volume(external, "SD2", external_uuid)
            put(self.sd2, external, EXTERNAL_OFFSET)
        seed = dict(f.SEED)
        if conflict:
            seed["ROMS/GB/Test Game.gb"] = b"different non-overwritable seed game"
        mixed.mixed_card(self.seed, seed, "exfat")
        self.seed_contents = seed
        self.before = {p: f.digest(p) for p in (self.sd1, self.sd2, self.seed) if p.exists()}

    def run_driver(self):
        args = [sys.executable, str(CLI), str(self.sd1), str(self.seed),
                self.before[self.seed], str(self.backup), str(self.output),
                "--workdir", str(self.root)]
        if self.sd2.exists():
            args += ["--sd2", str(self.sd2)]
        return subprocess.run(args, capture_output=True, text=True)

    def unchanged(self):
        self.assertEqual(self.before, {p: f.digest(p) for p in self.before})

    def check_receipts(self, active):
        role = f.command(sys.executable, CLI, "verify-backup", self.backup, "--workdir", self.root)
        receipt = json.loads(role.stdout)["receipt"]
        selected = receipt["selection"]["selected"]
        self.assertEqual(selected["role"], active)
        self.assertEqual(selected["partition"], 3 if active == "SD1" else 1)
        self.assertEqual(selected["offset_bytes"], INTERNAL_OFFSET if active == "SD1" else EXTERNAL_OFFSET)
        f.command(sys.executable, mixed.CLI, "verify-backup", self.backup)
        for label, path in (("SD1", self.sd1), ("SD2", self.sd2)):
            archived = self.backup / receipt["images"][label]["filename"]
            self.assertEqual(f.digest(archived), self.before[path])
            self.assertEqual(archived.name, "source.img" if label == active
                             else "inactive-" + label.lower() + ".img")
            # Both raw images retain their own exact same-path progress.
            data = self.root / f"archived-{label}.img"
            projection = self.root / f"archived-{label}"
            f.extract(archived, INTERNAL_OFFSET if label == "SD1" else EXTERNAL_OFFSET,
                      DATA_SIZE, data)
            project_ext4(data, projection)
            self.assertEqual((projection / SAVE).read_bytes(), CONTENT[label][SAVE])
            self.assertEqual((projection / GAME).read_bytes(), CONTENT[label][GAME])
        manifest = json.loads((self.backup / "manifest.json").read_text())
        records = {r["path"]: r for r in manifest["files"]}
        for rel in (GAME, SAVE):
            self.assertEqual((self.backup / "objects" / records[rel]["sha256"]).read_bytes(),
                             CONTENT[active][rel])
        self.assertIsNone(records[SAVE]["destination"])

    def success(self, setting, active):
        self.prepare(setting)
        from desktop import Workflow, ImageRehearsal, call_cli
        private = self.root / "private"
        private.mkdir()
        wizard = Workflow(rehearsal=ImageRehearsal(str(self.sd1), str(self.seed), self.before[self.seed],
                                                   str(self.backup), str(self.output), knulli=True,
                                                   sd2=str(self.sd2), workspace=str(private)))
        receipt = call_cli(wizard.arguments("rehearse-knulli")[1:], cli=CLI)
        wizard.completed("rehearse-knulli", receipt)
        self.assertEqual(wizard.verified, str(self.backup))
        self.assertTrue(receipt["all_presented_roles_preserved"])
        self.assertTrue(receipt["inactive_data_not_merged"])
        self.assertEqual(receipt["selection"]["selected"]["role"], active)
        self.assertEqual(receipt["source_partition_number"], 3 if active == "SD1" else 1)
        self.assertTrue(receipt["outside_extent_byte_exact"])
        self.check_receipts(active)
        data = self.root / "result-data.img"
        projection = self.root / "result-data"
        f.extract(self.output, f.DATA_OFFSET, f.DATA_SIZE, data)
        f.command("fsck.exfat", "-n", data)
        project_exfat(data, projection)
        readback = {p.relative_to(projection).as_posix(): p.read_bytes()
                    for p in projection.rglob("*") if p.is_file()}
        self.assertEqual(readback, dict(self.seed_contents, **{
            "ROMS/GB/Test Game.gb": CONTENT[active][GAME]}))
        self.assertFalse((projection / SAVE).exists())
        with self.seed.open("rb") as old, self.output.open("rb") as new:
            for start, end in ((0, f.DATA_OFFSET), (f.DATA_OFFSET + f.DATA_SIZE, f.CARD_SIZE)):
                old.seek(start)
                new.seek(start)
                for position in range(start, end, MIB):
                    size = min(MIB, end - position)
                    self.assertEqual(old.read(size), new.read(size))
        self.unchanged()

    def test_internal_and_inactive_external(self):
        self.success("INTERNAL", "SD1")

    def test_external_uuid_and_stale_internal(self):
        self.success(f"DEV {EXTERNAL}", "SD2")

    def test_missing_external_holds_no_fallback(self):
        self.prepare(f"DEV {EXTERNAL}", include_external=False)
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("active SHARE held", result.stderr)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.unchanged()

    def test_duplicate_external_uuid_holds_no_fallback(self):
        self.prepare(f"DEV {INTERNAL}", external_uuid=INTERNAL)
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("duplicate", result.stderr)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.unchanged()

    def test_conflict_retains_both_roles_but_never_publishes(self):
        self.prepare(f"DEV {EXTERNAL}", conflict=True)
        result = self.run_driver()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("conflicts or failures", result.stderr)
        self.assertFalse(self.output.exists())
        self.check_receipts("SD2")
        self.unchanged()

    def test_inactive_raw_write_failure_stops_before_target_staging(self):
        self.prepare(f"DEV {EXTERNAL}")
        import simulate_knulli as driver
        original_copy = driver.fat._copy_image

        def fail_inactive(source, identity, expected, destination):
            if destination.name == "inactive-sd1.img":
                destination.write_bytes(b"partial private SD1 copy")
                raise OSError(errno.ENOSPC, "simulated inactive backup failure")
            return original_copy(source, identity, expected, destination)

        with patch.object(driver.fat, "_copy_image", side_effect=fail_inactive):
            with self.assertRaisesRegex(driver.fat.SimulationError, "role backup incomplete"):
                driver.simulate_knulli(self.sd1, self.seed, self.before[self.seed],
                                       self.backup, self.output, sd2=self.sd2,
                                       workspace_parent=self.root)
        self.assertFalse(self.output.exists())
        self.assertFalse((self.backup / "knulli-share-backup.json").exists())
        self.assertFalse((self.backup / "inactive-sd1.img").exists())
        # The active-card escrow is still a valid, separate local backup.
        f.command(sys.executable, mixed.CLI, "verify-backup", self.backup)
        result = subprocess.run([sys.executable, str(CLI), "verify-backup", str(self.backup)],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.unchanged()

    def test_stale_extent_selection_refused_before_content_backup(self):
        self.prepare("INTERNAL")
        report = select_active_share(self.sd1, self.sd2, workspace_parent=self.root)
        selected = report["selected"]
        expected = {k: selected[k] for k in ("partition", "offset_bytes", "size_bytes",
                                               "filesystem", "extent_sha256")}
        expected["sha256"] = report["images"]["SD1"]["sha256"]
        expected["firmware"] = "knulli"
        # Ordinary stale selection: a previously measured data digest no
        # longer agrees. This is not an alternate partition fallback.
        expected["extent_sha256"] = "0" * 64
        with self.assertRaisesRegex(cards.fat.SimulationError, "partition differs"):
            cards.simulate_card(self.sd1, self.seed, self.before[self.seed],
                                self.backup, self.output, expected_source_selection=expected)
        self.assertFalse(self.backup.exists())
        self.assertFalse(self.output.exists())
        self.unchanged()


if __name__ == "__main__":
    if sys.platform != "linux" or mixed.MISSING or importlib.util.find_spec("FATtools") is None:
        print("SKIP: simulated KNULLI dual-card migration needs Linux/FATtools and filesystem tools")
        raise SystemExit(77)
    unittest.main()
