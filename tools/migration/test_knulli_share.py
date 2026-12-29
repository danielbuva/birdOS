"""Ordinary KNULLI dual-card regular-image fixtures (read-only selection)."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from knulli_share import select_active_share, _read_config


EXTERNAL_UUID = "12aa3456-7890-4abc-9def-123456789abc"
INTERNAL_UUID = "abcc3456-7890-4abc-9def-123456789abc"
OTHER_UUID = "eeee3456-7890-4abc-9def-123456789abc"
SAVE_PATH = "saves/gb/Test.srm"
BOOT, SHARE = 34, 8  # MiB; about the smallest FAT32 there is, and any ext4
TOOLS = ("sfdisk", "blkid", "mkfs.fat", "fsck.fat", "mcopy",
         "mkfs.ext4", "debugfs", "e2fsck")


def command(*args, data=None):
    return subprocess.run([str(arg) for arg in args], input=data, check=True,
                          capture_output=True, text=True)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@unittest.skipUnless(sys.platform == "linux" and all(shutil.which(name) for name in TOOLS),
                     "requires rootless util-linux, mtools, dosfstools and e2fsprogs")
class KnulliShareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="knulli-share-fixture-",
                                                 dir=Path(__file__).parent)
        self.root = Path(self.temp.name).resolve()

    def tearDown(self):
        self.temp.cleanup()

    def image(self, name, size):
        path = self.root / name
        with path.open("xb") as stream:
            stream.truncate(size)
        return path

    def put(self, card, partition, offset):
        with card.open("r+b") as dest, partition.open("rb") as source:
            dest.seek(offset)
            shutil.copyfileobj(source, dest)

    def data_volume(self, name, uuid, data, *, marker=True):
        source = self.root / f"{name}-tree"
        save = source / SAVE_PATH
        save.parent.mkdir(parents=True)
        save.write_bytes(data)
        if marker:
            conf = source / "system/knulli.conf"
            conf.parent.mkdir()
            conf.write_text("# ordinary simulation marker\n")
        image = self.image(f"{name}.img", SHARE << 20)
        # Identical labels on both images; only exact filesystem UUID counts.
        command("mkfs.ext4", "-q", "-F", "-L", "SHARE", "-U", uuid,
                "-d", source, image)
        return image

    def make_sd1(self, contents):
        boot = self.image("boot.img", BOOT << 20)
        command("mkfs.fat", "-F", "32", "-n", "BOOT", boot)
        cfg = self.root / "knulli-boot.conf"
        cfg.write_text(contents, encoding="utf-8")
        command("mcopy", "-i", boot, cfg, "::/")
        internal = self.data_volume("internal", INTERNAL_UUID,
                                    b"internal test-only save bytes")
        sd1 = self.image("SD1.img", 9 + BOOT + SHARE + 1 << 20)
        # The actual boot partition is #2, not #1.
        command("sfdisk", "--no-reread", "--no-tell-kernel", sd1,
                data="label: dos\nunit: sectors\n\nstart=2048,size=16384,type=83\n"
                     f"start=18432,size={BOOT << 11},type=c\nstart={9 + BOOT << 11},size={SHARE << 11},type=83\n")
        self.put(sd1, boot, 18432 * 512)
        self.put(sd1, internal, 9 + BOOT << 20)
        return sd1, digest(internal)

    def make_sd2(self, uuid=EXTERNAL_UUID, *, marker=True):
        external = self.data_volume("external", uuid,
                                    b"external test-only different bytes", marker=marker)
        sd2 = self.image("SD2.img", 1 + SHARE + 1 << 20)
        command("sfdisk", "--no-reread", "--no-tell-kernel", sd2,
                data=f"label: dos\nunit: sectors\n\nstart=2048,size={SHARE << 11},type=83\n")
        self.put(sd2, external, 2048 * 512)
        return sd2, digest(external)

    def unchanged_select(self, sd1, sd2=None):
        inputs = [sd1] + ([sd2] if sd2 is not None else [])
        before = {path: digest(path) for path in inputs}
        result = select_active_share(sd1, sd2, workspace_parent=self.root)
        self.assertEqual(before, {path: digest(path) for path in inputs})
        self.assertTrue(all(row["unchanged"] for row in result["images"].values()))
        self.assertFalse(list(self.root.glob(".bird-knulli-share-*")))
        return result

    def assert_held(self, report):
        self.assertEqual(report["status"], "held")
        self.assertIsNone(report["selected"])
        self.assertTrue(report["reason"])

    def test_internal_uses_partition_after_actual_boot(self):
        sd1, internal = self.make_sd1("# sharedevice=DEV ignored\n\tsharedevice=DEV ignored\n"
                                      "  sharedevice=INTERNAL\n")
        sd2, external = self.make_sd2()
        result = self.unchanged_select(sd1, sd2)
        self.assertNotEqual(internal, external)
        self.assertEqual(result["status"], "selected", result["reason"])
        self.assertEqual(result["boot"]["partition"], 2)
        self.assertEqual((result["selected"]["role"], result["selected"]["partition"]),
                         ("SD1", 3))
        self.assertEqual(result["selected"]["extent_sha256"], internal)
        self.assertEqual(result["selected"]["filesystem"]["uuid"], INTERNAL_UUID)
        ext = next(row for row in result["partitions"] if row["role"] == "SD2")
        self.assertEqual(ext["selection"], "inactive_or_unselected")
        self.assertTrue(ext["data_marker"])

    def test_unique_external_device_uuid_selects_sd2(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {EXTERNAL_UUID}\n")
        sd2, external = self.make_sd2()
        result = self.unchanged_select(sd1, sd2)
        self.assertEqual(result["status"], "selected", result["reason"])
        self.assertEqual((result["selected"]["role"], result["selected"]["partition"]),
                         ("SD2", 1))
        self.assertEqual(result["selected"]["extent_sha256"], external)
        stale = next(row for row in result["partitions"]
                     if row["role"] == "SD1" and row["partition"] == 3)
        self.assertEqual(stale["selection"], "inactive_or_unselected")

    def test_cli_selects_configured_external_without_writes(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {EXTERNAL_UUID}\n")
        sd2, extent = self.make_sd2()
        before = (digest(sd1), digest(sd2))
        entry = Path(__file__).with_name("knulli_share.py")
        result = command(sys.executable, "-B", entry, sd1, sd2, "--workdir", self.root)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "selected")
        self.assertEqual(report["selected"]["role"], "SD2")
        self.assertEqual(report["selected"]["extent_sha256"], extent)
        self.assertEqual((digest(sd1), digest(sd2)), before)

    def test_missing_external_never_falls_back(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {EXTERNAL_UUID}\n")
        self.assert_held(self.unchanged_select(sd1))

    def test_mismatched_uuid_never_falls_back(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {OTHER_UUID}\n")
        sd2, _ = self.make_sd2()
        self.assert_held(self.unchanged_select(sd1, sd2))

    def test_duplicate_uuid_never_falls_back(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {INTERNAL_UUID}\n")
        sd2, _ = self.make_sd2(INTERNAL_UUID)
        result = self.unchanged_select(sd1, sd2)
        self.assert_held(result)
        self.assertIn("duplicate", result["reason"])

    def test_conflicting_boot_assignments_hold(self):
        sd1, _ = self.make_sd1(f"sharedevice=INTERNAL\nsharedevice=DEV {EXTERNAL_UUID}\n")
        sd2, _ = self.make_sd2()
        result = self.unchanged_select(sd1, sd2)
        self.assert_held(result)
        self.assertIn("conflicting", result["reason"])

    def test_anyexternal_holds(self):
        sd1, _ = self.make_sd1("sharedevice=ANYEXTERNAL\n")
        sd2, _ = self.make_sd2()
        self.assert_held(self.unchanged_select(sd1, sd2))

    def test_external_exact_uuid_without_data_marker_holds(self):
        sd1, _ = self.make_sd1(f"sharedevice=DEV {EXTERNAL_UUID}\n")
        sd2, _ = self.make_sd2(marker=False)
        result = self.unchanged_select(sd1, sd2)
        self.assert_held(result)
        self.assertIn("data marker", result["reason"])

    def test_exact_config_grammar_and_empty_value(self):
        cfg = self.root / "knulli-boot.conf"
        cfg.write_text("# sharedevice=INTERNAL\n\tsharedevice=INTERNAL\nsharedevice=\n")
        self.assertEqual(_read_config(cfg)[0], "held")
        cfg.write_text(" sharedevice=DEV  abc\n")
        self.assertEqual(_read_config(cfg)[1], ["DEV  abc"])
        cfg.write_text(" sharedevice=INTERNAL\nsharedevice=INTERNAL\n")
        self.assertEqual(_read_config(cfg)[0], "verified")

    def test_missing_setting_does_not_assume_internal(self):
        sd1, _ = self.make_sd1("# sharedevice=INTERNAL\n")
        result = self.unchanged_select(sd1)
        self.assert_held(result)
        self.assertIn("missing", result["reason"])


if __name__ == "__main__":
    unittest.main()
