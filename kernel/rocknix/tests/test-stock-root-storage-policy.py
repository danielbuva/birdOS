#!/usr/bin/env python3
"""bird-storage-policy.sh puts back the fixed settings and nothing else."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

STOCK = Path(__file__).resolve().parents[1] / "stock-root"
KEYS = {"system.suspendmode": "off", "system.suspend.enable": "1",
        "system.suspend.enable_timed_shutdown": "1", "system.suspend.park_cores": "0"}
OTHER = ["audio.volume=30", "system.hostname=H700", "system.suspend.enabled_note=mine", "zzz.last=1"]
GOOD = "".join(line + "\n" for line in sorted(OTHER + [f"{k}={v}" for k, v in KEYS.items()]))
FILES = ("retroarch.cfg", "retroarch-core-options.cfg")


class StoragePolicy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / "system.cfg"
        self.retroarch, self.source = self.root / "retroarch", self.root / "source"
        self.retroarch.mkdir()
        self.source.mkdir()
        for name in FILES:
            (self.source / name).write_text("stock " + name)
            (self.retroarch / name).write_text("owner " + name)
        self.busybox = self.root / "busybox"
        self.busybox.write_text('#!/bin/sh\nexec "$@"\n')
        self.busybox.chmod(0o755)
        self.config.write_text(GOOD)

    def run_script(self, status=0):
        done = subprocess.run(["sh", STOCK / "bird-storage-policy.sh"], capture_output=True, text=True, env={
            **os.environ, "BIRD_SUSPEND_POLICY": str(STOCK / "bird-suspend-policy.generated.sh"),
            "BIRD_SUSPEND_CONFIG": str(self.config), "BIRD_RETROARCH_CONFIG_DIR": str(self.retroarch),
            "BIRD_RETROARCH_SOURCE_DIR": str(self.source), "BIRD_SUSPEND_BUSYBOX": str(self.busybox)})
        self.assertEqual(done.returncode, status, done.stderr)
        self.assertEqual([p.name for p in self.root.rglob("*.bird-new")], [])

    def test_normal_card_is_not_written(self):
        files = [self.config, *(self.retroarch / name for name in FILES)]
        before = [(p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in files]
        self.run_script()
        self.assertEqual(before, [(p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in files])

    def test_each_wrong_missing_or_repeated_setting(self):
        for key, value in KEYS.items():
            line = f"{key}={value}\n"
            for bad in ("", f"{key}=x\n", line + line, f"{key}=x\n" + line, line + f"{key}=x\n"):
                with self.subTest(key=key, bad=bad):
                    self.config.write_text(GOOD.replace(line, bad))
                    self.run_script()
                    self.assertEqual(self.config.read_text(), GOOD)
                    self.assertEqual(self.config.stat().st_mode & 0o777, 0o644)

    def test_missing_or_empty_retroarch_file_is_seeded_alone(self):
        for name in FILES:
            other = FILES[1 - FILES.index(name)]
            for empty in (False, True):
                with self.subTest(name=name, empty=empty):
                    (self.retroarch / name).write_text("") if empty else (self.retroarch / name).unlink()
                    self.run_script()
                    self.assertEqual((self.retroarch / name).read_text(), "stock " + name)
                    self.assertEqual((self.retroarch / other).read_text(), "owner " + other)
                    (self.retroarch / name).write_text("owner " + name)

    def test_missing_settings_are_left_to_the_setup(self):
        self.config.unlink()
        self.run_script()
        self.assertFalse(self.config.exists())

    def test_missing_source_fails(self):
        (self.source / FILES[0]).unlink()
        (self.retroarch / FILES[0]).unlink()
        self.run_script(1)


if __name__ == "__main__":
    unittest.main()
