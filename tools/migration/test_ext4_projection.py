"""Host-only ordinary regular-file ext4 projection (no mounts/devices)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ext4_projection import Ext4ProjectionError, project_ext4


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


FACILITIES = all(shutil.which(n) for n in ("debugfs", "e2fsck", "blkid", "mkfs.ext4"))
# Keep all scratch under the named draft directory rather than system /tmp.
@unittest.skipUnless(FACILITIES and sys.platform == "linux",
                     "requires Linux and e2fsprogs/util-linux")
class Ext4ProjectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ext4-fixture-", dir=Path(__file__).parent)
        self.root = Path(self.temp.name).resolve()

    def tearDown(self):
        self.temp.cleanup()

    def image(self, extra=None):
        source = self.root / "source"
        source.mkdir()
        entries = {
            "system/knulli.conf": b"# ordinary fixture settings\n",
            "roms/gb/日本語/Cloud Game.gb": b"original test-only game bytes",
            "saves/gb/Cloud Game.srm": b"test-only save",
            "system/readme.txt": b"sample configuration",
        }
        entries.update(extra or {})
        for relative, value in entries.items():
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        (source / "roms/empty").mkdir()
        (source / "saves/game-link").symlink_to("gb/Cloud Game.srm")
        os.mkfifo(source / "system/ordinary-fifo")
        (source / "system/readme.txt").chmod(0o640)
        image = self.root / "ext4 storage.img"
        with image.open("xb") as stream:
            stream.truncate(32 << 20)
        subprocess.run(["mkfs.ext4", "-q", "-F", "-L", "SHARE",
                        "-d", str(source), str(image)], check=True, capture_output=True)
        return image, entries

    def test_projection_files_metadata_and_unchanged_source(self):
        image, entries = self.image()
        before = digest(image)
        output = self.root / "projected"
        result = project_ext4(image, output)
        self.assertEqual(result["fsck"], "clean")
        self.assertEqual(result["image_sha256"], before)
        self.assertEqual(digest(image), before)
        self.assertTrue(result["source_unchanged"])
        records = {r["path"]: r for r in result["records"]}
        self.assertEqual({r["path"] for r in records.values() if r["kind"] == "file"},
                         set(entries))
        for path, data in entries.items():
            self.assertEqual((output / path).read_bytes(), data)
            self.assertEqual(records[path]["sha256"], hashlib.sha256(data).hexdigest())
            self.assertTrue(records[path]["projected"])
        self.assertEqual(records["system/readme.txt"]["mode"], "0640")
        self.assertTrue((output / "roms/empty").is_dir())
        self.assertEqual(records["saves/game-link"]["kind"], "symlink")
        self.assertEqual(records["saves/game-link"]["link_target"], "gb/Cloud Game.srm")
        self.assertFalse((output / "saves/game-link").is_symlink())
        self.assertEqual(records["system/ordinary-fifo"]["kind"], "fifo")
        self.assertFalse((output / "system/ordinary-fifo").exists())
        self.assertFalse(records["system/ordinary-fifo"]["projected"])
        self.assertFalse(list(self.root.glob(".bird-ext4-*")))
        with self.assertRaises(Ext4ProjectionError):
            project_ext4(image, output)
        self.assertEqual(digest(image), before)

    def test_coverplayer_audio_and_state_from_regular_share_image(self):
        from adapters import classifier
        from core import backup, inventory, restore, verify_backup
        from metadata_preview import preview_metadata
        audio = "audiobooks/My Book/first.mp3"
        state = "system/configs/coverplayer/CoverPlayer/CoverPlayer/progress-v1.txt"
        content = b"original test-only audio bytes"
        progress = b'COVERPLAYER_PROGRESS 3\nLAST "/userdata/audiobooks/My Book/first.mp3"\nROOT "/userdata/audiobooks"\n"/userdata/audiobooks/My Book/first.mp3" 7.25 0\n'
        image, _ = self.image({audio: content, state: progress})
        original = digest(image)
        source = self.root / "projected"
        project_ext4(image, source)
        manifest = inventory(source, classifier("knulli"), firmware="knulli")
        archive = self.root / "backup"
        backup(source, archive, manifest)
        shutil.rmtree(source)
        report = preview_metadata(archive)
        row = report["coverplayer"][0]["files"][0]["entries"][0]
        self.assertEqual(row["position_seconds"], "7.25")
        self.assertEqual(row["source_sha256"], hashlib.sha256(content).hexdigest())
        target = self.root / "fresh-target"
        target.mkdir()
        restore(archive, target)
        self.assertEqual((target / "MEDIA/LISTEN" / audio).read_bytes(), content)
        self.assertFalse((target / state).exists())
        self.assertEqual((archive / "objects" / hashlib.sha256(progress).hexdigest()).read_bytes(), progress)
        self.assertEqual(verify_backup(archive), manifest)
        self.assertEqual(digest(image), original)

    def test_read_only_fsck_nonclean_result_refuses_projection(self):
        image, _ = self.image()
        before = digest(image)
        output = self.root / "not-published"
        # Simulate the exit status of a read-only checker without corrupting
        # an image or constructing an unusual filesystem.
        from ext4_projection import _run
        def nonclean(args, cwd):
            if Path(args[0]).name == "e2fsck":
                return subprocess.CompletedProcess(args, 4, b"", b"unclean")
            return _run(args, cwd)
        with patch("ext4_projection._run", side_effect=nonclean):
            with self.assertRaisesRegex(Ext4ProjectionError, "clean filesystem"):
                project_ext4(image, output)
        self.assertFalse(output.exists())
        self.assertEqual(digest(image), before)
        self.assertFalse(list(self.root.glob(".bird-ext4-*")))

    def test_symlink_and_size_limit(self):
        image, _ = self.image()
        link = self.root / "image-link"
        link.symlink_to(image)
        output = self.root / "not-published"
        with self.assertRaises(Ext4ProjectionError):
            project_ext4(link, output)
        large = self.root / "too-large.img"
        with large.open("xb") as stream:
            stream.truncate((512 << 20) + 1)
        with self.assertRaisesRegex(Ext4ProjectionError, "512 MiB"):
            project_ext4(large, output)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
