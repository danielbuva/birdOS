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

    def test_supervisor_hook(self):
        supervisor = (ROCKNIX / "stock-root/supervisor.sh").read_text()
        hook = supervisor[supervisor.index("library_index_content_running()"):
                          supervisor.index("# A restarted supervisor")]
        # SYSTEM ships no ionice. The hook once waited for it and never ran.
        self.assertNotIn("ionice", supervisor)
        nice = self.root / "nice"
        # printf: dash's echo eats a leading -n.
        nice.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n'
                        'if [ -n "${LATE_CONTENT_MARKER:-}" ] && [ "$4" = "$LIBRARY_INDEX" ]; then\n'
                        '    : >"$LATE_CONTENT_MARKER"\n'
                        'fi\n'
                        '[ "$4" != -B ] || exit "$FAULT"\n')
        nice.chmod(0o755)
        log = self.root / "calls"

        def calls(*, late=False, missing=False, fault=0):
            log.unlink(missing_ok=True)
            subprocess.run(["bash", "-uc", hook + "\nstart_library_index\nwait"],
                           check=True, env=dict(
                               PATH=f"{self.root}:/usr/bin:/bin", CONTENT_STATE_DIR=str(self.run),
                               LIBRARY_INDEX_LOG=str(log), LIBRARY_INDEX_DELAY="0", CARD_MAP="/map.py",
                               LOG_DIR=str(self.root), FAULT=str(fault),
                               LIBRARY_INDEX_DISABLE=str(self.root / "disabled"),
                               LIBRARY_INDEX=str((self.root / "missing.py") if missing
                                                 else (ROOT / "bird-library-index.py")),
                               LATE_CONTENT_MARKER=str(self.runner) if late else ""))
            return log.read_text().splitlines() if log.exists() else []

        index, prune = calls()
        self.assertIn("bird-library-index.py --pause-while", index)
        self.assertEqual(prune, "-n 19 python3 /flash/bird/bird-log-prune.py")
        self.assertEqual((self.root / "card-check.log").read_text(),
                         "-n 19 python3 -B /map.py /dev/mmcblk0p2 heal /storage/bird-data\n")
        # Two files on one block, or a card that could not be read: keep every log.
        self.assertEqual(calls(fault=1), [index])
        self.assertEqual(calls(fault=2), [index])
        self.ready.unlink()
        self.assertEqual(calls(), [index])
        self.ready.touch()
        # A game starts normally while the index is returning. Do not prune.
        self.assertEqual(calls(late=True), [index])
        self.assertTrue(self.runner.is_file())
        self.runner.unlink()
        (self.root / "disabled").touch()
        self.assertEqual(calls(), [])
        (self.root / "disabled").unlink()
        self.assertEqual(calls(missing=True), [])


if __name__ == "__main__":
    unittest.main()
