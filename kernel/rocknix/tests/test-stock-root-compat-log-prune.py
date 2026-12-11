#!/usr/bin/env python3
"""Exercise the compat builder's Python staging block and idle log retention."""

import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROCKNIX = Path(__file__).resolve().parents[1]
ROOT = ROCKNIX.parents[1]
PRUNE = runpy.run_path(str(ROOT / "bird-log-prune.py"))["prune"]
CURRENT = "aaaaaaaa"
FAMILIES = ("stock-root-supervisor", "early-initramfs", "shutdown", "stock-root-boot-state")


class LogPrune(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.log = self.root / "storage/bird-data/Bird/log"
        self.log.mkdir(parents=True)
        self.run = self.root / "run/bird"
        self.run.mkdir(parents=True)
        self.ready = self.run / "application-contract-ready"
        self.ready.touch()
        self.runner = self.run / "content-runner-example.state"

    def prune(self):
        PRUNE(CURRENT, self.run, self.root)

    def add(self, name, timestamp=10):
        path = self.log / name
        path.touch()
        os.utime(path, (timestamp, timestamp))
        return path

    def test_retention(self):
        keep = set()
        for family in FAMILIES:
            keep.add(self.add(f"{family}-latest.log"))
            keep.add(self.add(f"{family}-{CURRENT}.log", 1))
            # The newest mtime wins even with the smallest name.
            keep.add(self.add(f"{family}-00000000.log", 20))
            for i in range(1, 33):
                path = self.add(f"{family}-{i:08x}.log")
                if i >= 4:
                    keep.add(path)
        for i in range(105):
            kind = "portmaster" if i % 2 else "kind1"
            path = self.add(f"stock-root-content-bbbbbbbb-{i:04d}-{kind}.log")
            if i >= 5:
                keep.add(path)
        for name in ("stock-root-content-aaaaaaaa-123-kind7.log",
                     "stock-root-content-latest.log", "library-index.log",
                     "card-update.log", "stage5-window.log", "stats.tsv",
                     "stock-root-supervisor.log", "shutdown-12345678-extra.log",
                     "stock-root-content-11111111-1-kind8.log", "shutdown-zzzzzzzz.log"):
            keep.add(self.add(name, 1))
        target = self.root / "outside"
        target.write_text("safe")
        link = self.log / "shutdown-ffffffff.log"
        link.symlink_to(target)
        folder = self.log / "shutdown-eeeeeeee.log"
        folder.mkdir()
        self.prune()
        self.assertEqual(set(self.log.iterdir()), keep | {link, folder})
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(), "safe")

    def test_gates_and_limit(self):
        for i in range(532):
            self.add(f"shutdown-{i:08x}.log")
        self.ready.unlink()
        self.prune()
        self.ready.touch()
        self.runner.touch()
        self.prune()
        self.runner.unlink()
        PRUNE("unknown", self.run, self.root)
        self.assertEqual(len(list(self.log.iterdir())), 532)
        (self.run / "content-session.lock").touch()  # persists after unlock
        unlink = os.unlink

        def launch(*args, **kwargs):
            unlink(*args, **kwargs)
            self.runner.touch()

        with patch("os.unlink", launch):
            self.prune()
        self.assertEqual(len(list(self.log.iterdir())), 531)
        self.runner.unlink()
        self.prune()
        self.assertEqual(len(list(self.log.iterdir())), 31)
        self.prune()
        self.assertEqual(len(list(self.log.iterdir())), 30)

    def test_symlinked_parent(self):
        for i in range(31):
            self.add(f"shutdown-{i:08x}.log")
        outside = self.root / "outside"
        self.log.parent.rename(outside)
        self.log.parent.symlink_to(outside)
        with self.assertRaises(OSError):
            self.prune()
        self.assertEqual(len(list((outside / "log").iterdir())), 31)

    def test_compat_staging(self):
        builder = (ROCKNIX / "build-stock-root-compat.sh").read_text()
        start = builder.index('cp -fp "$ROOT/bird-log-prune.py"')
        end = builder.index('cp -fp "$ROOT/kernel/rocknix/stock-root/extlinux.conf"', start)
        bird = self.root / "card/bird"
        bird.mkdir(parents=True)
        subprocess.run(["bash", "-ec", builder[start:end]], check=True,
                       env=dict(os.environ, ROOT=str(ROOT), OUTPUT=str(self.root)))
        staged = bird / "bird-log-prune.py"
        self.assertEqual(staged.read_bytes(), (ROOT / staged.name).read_bytes())
        self.assertEqual(staged.stat().st_mode & 0o777, 0o755)
        self.assertFalse((bird / "__pycache__").exists())
        classify = runpy.run_path(str(ROCKNIX / "dev-release-tool.py"))["classify_path"]
        self.assertEqual(classify(staged.name), ("full-release-only", set()))

    def test_supervisor_hook(self):
        supervisor = (ROCKNIX / "stock-root/supervisor.sh").read_text()
        hook = supervisor[supervisor.index("library_index_content_running()"):
                          supervisor.index("# A restarted supervisor")]
        ionice = self.root / "ionice"
        ionice.write_text('#!/bin/sh\necho "$@"\n')
        ionice.chmod(0o755)
        log = self.root / "calls"

        def calls():
            subprocess.run(["bash", "-uc", hook + "\nstart_library_index\nwait"],
                           check=True, env=dict(
                               PATH=f"{self.root}:/usr/bin:/bin", CONTENT_STATE_DIR=str(self.run),
                               LIBRARY_INDEX_LOG=str(log), LIBRARY_INDEX_DELAY="0",
                               LIBRARY_INDEX_DISABLE=str(self.root / "disabled"),
                               LIBRARY_INDEX=str(ROOT / "bird-library-index.py")))
            return log.read_text().splitlines()

        index, prune = calls()
        self.assertIn("bird-library-index.py --pause-while", index)
        self.assertEqual(prune, "-c 3 nice -n 19 python3 /flash/bird/bird-log-prune.py")
        self.ready.unlink()
        self.assertEqual(calls(), [index])


if __name__ == "__main__":
    unittest.main()
