"""Host-only simulated regular-image fixtures; no mounts or actual cards."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from layout_probe import LayoutProbeError, probe_image


def command(*args, data=None):
    return subprocess.run(args, input=data, check=True, capture_output=True,
                          text=True, env=dict(os.environ, LC_ALL="C"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@unittest.skipUnless(sys.platform == "linux" and all(shutil.which(name) for name in ("sfdisk", "blkid")),
                     "util-linux sfdisk and blkid are required")
class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def image(self, name, size):
        path = self.root / name
        with path.open("xb") as stream:
            stream.truncate(size)
        return path

    def unchanged_probe(self, path):
        before = digest(path)
        result = probe_image(path)
        self.assertEqual(before, digest(path), "probe must not modify image bytes")
        self.assertEqual(result["firmware"], "unknown")
        return result

    def put(self, card, filesystem, offset):
        # Fixture authoring only: ordinary regular files in a temporary folder.
        with card.open("r+b") as dest, filesystem.open("rb") as source:
            dest.seek(offset)
            shutil.copyfileobj(source, dest)

    @unittest.skipUnless(shutil.which("mkfs.fat"), "mkfs.fat is required")
    def test_single_fat_volume(self):
        image = self.image("single data volume.img", 64 << 20)
        command("mkfs.fat", "-n", "BIRD-DATA", str(image))
        result = self.unchanged_probe(image)
        self.assertEqual(result["status"], "single_filesystem")
        self.assertIsNone(result["partition_table"])
        self.assertEqual(result["whole_image"]["type"], "vfat")
        self.assertEqual(result["whole_image"]["label"], "BIRD-DATA")
        self.assertTrue(result["whole_image"]["uuid"])

    @unittest.skipUnless(shutil.which("mkfs.fat") and shutil.which("mkfs.ext4"),
                         "mkfs.fat and mkfs.ext4 required")
    def test_mbr_fat_ext4(self):
        card = self.image("two partition MBR.img", 128 << 20)
        command("sfdisk", "--no-reread", "--no-tell-kernel", str(card),
                data="label: dos\nunit: sectors\n\nstart=2048,size=65536,type=c\n"
                     "start=67584,size=65536,type=83\n")
        fat = self.image("fat.img", 32 << 20)
        command("mkfs.fat", "-F", "16", "-n", "SHARE", str(fat))
        ext4 = self.image("ext4.img", 32 << 20)
        command("mkfs.ext4", "-q", "-F", "-L", "STORAGE", str(ext4))
        self.put(card, fat, 2048 * 512)
        self.put(card, ext4, 67584 * 512)
        result = self.unchanged_probe(card)
        self.assertEqual(result["status"], "partitioned")
        self.assertEqual(result["partition_table"], "mbr")
        self.assertEqual(result["sector_size_bytes"], 512)
        self.assertEqual([p["partition_number"] for p in result["partitions"]], [1, 2])
        self.assertTrue(all(p["filesystem"]["uuid"] for p in result["partitions"]))
        self.assertEqual([(p["start_sector"], p["sectors"],
                           p["filesystem"]["type"], p["filesystem"]["label"])
                          for p in result["partitions"]],
                         [(2048, 65536, "vfat", "SHARE"),
                          (67584, 65536, "ext4", "STORAGE")])
        self.assertEqual([p["size_bytes"] for p in result["partitions"]], [32 << 20] * 2)

    @unittest.skipUnless(shutil.which("mkfs.exfat"), "mkfs.exfat required")
    def test_gpt_exfat(self):
        card = self.image("GPT.img", 128 << 20)
        command("sfdisk", "--no-reread", "--no-tell-kernel", str(card),
                data="label: gpt\nunit: sectors\n\n"
                     "start=2048,size=131072,type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7,"
                     'name="External Data"\n')
        exfat = self.image("exfat.img", 64 << 20)
        command("mkfs.exfat", "-L", "MEDIA", str(exfat))
        self.put(card, exfat, 2048 * 512)
        result = self.unchanged_probe(card)
        self.assertEqual((result["status"], result["partition_table"]),
                         ("partitioned", "gpt"))
        part, = result["partitions"]
        self.assertEqual(part["offset_bytes"], 1 << 20)
        self.assertEqual(part["size_bytes"], 64 << 20)
        self.assertEqual(part["partition_name"], "External Data")
        self.assertEqual(part["filesystem"]["type"], "exfat")
        self.assertEqual(part["filesystem"]["label"], "MEDIA")

    def test_unknown_and_nonregular(self):
        blank = self.image("blank.img", 8 << 20)
        result = self.unchanged_probe(blank)
        self.assertEqual(result["status"], "unknown")
        link = self.root / "symlink.img"
        link.symlink_to(blank)
        fifo = self.root / "not-a-regular-image"
        os.mkfifo(fifo)
        for path in (link, self.root, fifo):
            with self.assertRaises(LayoutProbeError):
                probe_image(path)


if __name__ == "__main__":
    unittest.main()
