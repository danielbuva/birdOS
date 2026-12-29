#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""One damaged patch, or a damaged game beside one, must not stop the other
patches of its folder, change a game or leave half a file.
tools/damaged/patches.py makes the damage."""
import errno
import io
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/"tools/damaged"))
import patches  # noqa: E402


class DamagedPatches(unittest.TestCase):
    COUNT = 12

    def clean(self, *names):
        for name in names:
            tried = 0
            for case, wrong in patches.work(random.Random(7), self.COUNT, name):
                tried += 1
                with self.subTest(case):
                    self.assertIsNone(wrong, wrong)
            self.assertTrue(tried, name)

    def test_patches(self):
        self.clean(".ips:", ".bps:", ".ups:", "ppf:", ".xdelta")

    def test_games_in_a_zip(self):
        self.clean(" zip")

    def test_discs(self):
        self.clean("a cue", "half made")

    def test_files_the_card_can_not_read(self):
        self.clean("can't be read")

    def test_a_bad_place_in_a_disc_is_an_error(self):
        """Not a page fault, which ends Python."""
        with tempfile.TemporaryDirectory() as top:
            disc = Path(top, "Disc.bin")
            with open(disc, "wb") as file:
                file.truncate(40 << 20)
            size, patch = disc.stat().st_size, patches.PATCH

            class Bad(io.FileIO):
                def read(self, count=-1):
                    if self.tell() >= size // 2 or count < 0 or self.tell() + count > size // 2:
                        raise OSError(errno.EIO, "a bad place")
                    return super().read(count)
            with mock.patch.object(patch, "open", lambda path, *_rest, **_more: Bad(path), create=True), \
                    self.assertRaises(OSError):
                patch.mapped(disc)
            with open(disc, "r+b") as file:
                file.truncate(20 << 20)
            size = 20 << 20
            with mock.patch.object(patch, "open", lambda path, *_rest, **_more: Bad(path), create=True), \
                    self.assertRaises(OSError):
                patch.mapped(disc)

    def job(self, top, damaged=None, unread=None):
        """apps/patches' own program: a zipped game for which a patch was asked."""
        folder, home = Path(top, "ROMS/PS"), Path(top, "home")
        for path in (folder, home):
            path.mkdir(parents=True, exist_ok=True)
        records = Path(top, "patches.tsv")
        (folder/"Quest.iso").write_bytes(patches.GAME)
        (folder/"Quest.ppf").write_bytes(damaged or patches.ppf(3))
        if not (home/"queue").exists():
            (home/"queue").write_text(f"{folder/'Quest.ppf'}\t{folder/'Quest.iso'}\n")
        env = dict(os.environ, BIRD_HOME=str(home), BIRD_APP=top, BIRD_PATCHER=str(ROOT/"bird-patch.py"),
                   BIRD_PATCH_RECORDS=str(records), BIRD_GAME_GROUPS=f"{top}/none/*", BIRD_PATCH_LOCK=f"{top}/lock",
                   BIRD_STAY_ON=f"{top}/stay")
        program = "import os, runpy, sys; sys.path.insert(0, sys.argv[1]); import damage\nwith damage.broken(" \
            "*sys.argv[3:]):\n runpy.run_path(sys.argv[2], run_name='__main__')"
        done = subprocess.run([sys.executable, "-B", "-c", program, str(ROOT/"tools/damaged"), str(ROOT/"apps/patches/patches-job"),
                               *([unread] if unread else [])], env=env, capture_output=True, text=True, timeout=30)
        return done, records, home/"queue", folder

    def test_the_table_of_patches(self):
        old = b"ROMS/GB\tOld.ips\tmade\tOld.gb\tReady as a game of its own.\nROMS/G\0\0\0\n"
        with tempfile.TemporaryDirectory() as top:
            Path(top, "patches.tsv").write_bytes(old)
            done, records, queue, folder = self.job(top, unread=f"{top}/patches.tsv")
            self.assertEqual((done.returncode, records.read_bytes(), queue.exists()), (0, old, False), done.stderr)
            self.assertTrue((folder/"Quest (Patched).iso").exists())
        with tempfile.TemporaryDirectory() as top:
            Path(top, "patches.tsv").write_bytes(old)
            done, records, _, _ = self.job(top)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertLessEqual(set(old.split(b"\n")), set(records.read_bytes().split(b"\n")))
            self.assertIn(b"Quest.ppf", records.read_bytes())

    def test_a_damaged_queue_is_not_asked_again(self):
        with tempfile.TemporaryDirectory() as top:
            Path(top, "home").mkdir()
            for text in (bytes(200), b"/a\0b/Quest.ips\t/a\0b/Quest.sfc\n", b"/" + b"x"*5000 + b".ips\t/x.sfc\n", b""):
                with self.subTest(text[:20]):
                    Path(top, "home/queue").write_bytes(text)
                    done, _, queue, _ = self.job(top)
                    self.assertEqual((done.returncode, queue.exists()), (0, False), done.stderr)
                    copy = Path(top, "home/queue.damaged")
                    self.assertEqual(copy.read_bytes() if copy.exists() else b"", text if b"\0" in text else b"")
                    copy.unlink(missing_ok=True)
            good = f"{top}/ROMS/PS/Quest.ppf\t{top}/ROMS/PS/Quest.iso\n".encode()
            Path(top, "home/queue").write_bytes(b"/a\0b/Quest.ips\t/a.sfc\n" + good)
            done, _, queue, folder = self.job(top)
            self.assertEqual((done.returncode, queue.exists()), (0, False), done.stderr)
            self.assertTrue((folder/"Quest (Patched).iso").exists(), "the whole line still counts")
            self.assertTrue(Path(top, "home/queue.damaged").exists())
            Path(top, "home/queue").write_bytes(b"kept")
            done, _, queue, _ = self.job(top, unread=f"{top}/home/queue")
            self.assertNotEqual(done.returncode, 0)
            self.assertEqual(queue.read_bytes(), b"kept")

    def test_an_incomplete_request_has_no_work_folder(self):
        with tempfile.TemporaryDirectory() as top:
            folder = Path(top, "ROMS/PS")
            other = folder/".patching/Other/in"
            other.parent.mkdir(parents=True)
            other.write_bytes(b"another job")
            home = Path(top, "home")
            home.mkdir()
            bad = "".join(f"{patch}\t{folder}/Quest.iso\n" for patch in
                          ("", ".", "..", f"{folder}/", f"{folder}/..", f"{folder}/Other.xyz"))
            bad += "".join(f"{folder}/Other.ppf\t{game}\n" for game in ("", "..", f"{folder}/"))
            (home/"queue").write_text(bad)
            done, _, queue, _ = self.job(top)
            self.assertEqual((done.returncode, queue.exists()), (0, False), done.stderr)
            self.assertEqual((home/"queue.damaged").read_text(), bad)
            self.assertEqual((folder/"Quest.iso").read_bytes(), patches.GAME)
            self.assertEqual(other.read_bytes(), b"another job")

    def test_a_name_of_only_dots(self):
        """The job's own folder is named after the patch and removed at the end."""
        for name in "...ppf", "..ppf", "....ppf":
            with self.subTest(name), tempfile.TemporaryDirectory() as top:
                folder = Path(top, "ROMS/PS")
                folder.mkdir(parents=True)
                (folder/"Another.iso").write_bytes(b"another game")
                (folder/".patching/Other").mkdir(parents=True)
                (folder/name).write_bytes(patches.ppf(3))
                Path(top, "home").mkdir()
                Path(top, "home/queue").write_text(f"{folder/name}\t{folder/'Quest.iso'}\n")
                done, _, queue, _ = self.job(top)
                self.assertEqual((done.returncode, queue.exists()), (0, False), done.stderr)
                self.assertEqual((folder/"Another.iso").read_bytes(), b"another game")
                self.assertEqual((folder/"Quest.iso").read_bytes(), patches.GAME)
                self.assertTrue((folder/".patching/Other").is_dir())


if __name__ == "__main__":
    unittest.main()
