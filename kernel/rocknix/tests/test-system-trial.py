#!/usr/bin/env python3
"""Exercise the isolated trial observer without a board or systemd."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

SYSTEM = Path(__file__).resolve().parents[3] / 'tools/system'
sys.path.insert(0, str(SYSTEM))
sys.dont_write_bytecode = True
import trial


class Observer(unittest.TestCase):
    def test_literal_probe(self):
        with TemporaryDirectory() as tmp:
            # The runner receives one shell string. Consume the staging calls
            # and let bash decode that string, stopping at the systemd boundary.
            runner = Path(tmp) / 'runner'
            runner.write_text('''#!/bin/bash
set -eu
systemd-run() {
    for x; do printf '%s\\n' "$x"; done
}
case $1 in
    systemd-run*) eval "$1";;
    *) cat >/dev/null;;
esac
''')
            runner.chmod(0o700)
            probe = 'echo "${unit}TimestampMonotonic" "$HOME"\nprintf \'%s\' "$x"'
            args = [str(SYSTEM/'trial.sh'), 'run', 'source', '12', '--idle', probe]
            output = subprocess.check_output(args, env=dict(os.environ, BIRD_TRIAL_RUN=str(runner)), text=True)
            self.assertIn('--expand-environment=no', output.splitlines())
            self.assertTrue(output.endswith('source\n12\n--idle\n' + probe + '\n'))

    def test_disposable_layout(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("layout", "SYSTEM", "Replay.gb"):
                (root / name).write_bytes(b"test")
            (root / "source").mkdir()
            setup = (SYSTEM / "trial-setup.sh").read_text().split("# Write only the used blocks")[0]
            setup = setup.replace("/tmp/bird-pid1", ".").replace("/flash/SYSTEM", "SYSTEM")
            setup = setup.replace("/storage/bird-data/Bird/layout", "layout").replace("/proc/cmdline", "/dev/null")
            subprocess.run(["sh", "-ec", setup], cwd=root, check=True)
            for arm in ("source", "installed"):
                roms = root / arm / "data/ROMS"
                self.assertTrue((roms / "Ports").samefile(roms / "ports"))
            self.assertEqual((root / "source/data/Bird/state/save-profile").read_bytes(), b"bird-saves-v1\n")
            self.assertFalse((root / "installed/data/Bird/state/save-profile").exists())

    @unittest.skipUnless(shutil.which("zstd"), "zstd required for the RAM seed check")
    def test_separate_seeds(self):
        setup = (SYSTEM / "trial-setup.sh").read_text().split("# Write only the used blocks")[1]
        setup = setup[setup.index("python3 -") : setup.index("# Split releases")]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source/data/MUOS/runtime/ROCKNIX-STORAGE"
            installed = root / "installed/data/Bird/runtime/storage.ext4"
            for path, archive in ((source, "STORAGE.zst"), (installed, "installed.zst")):
                path.parent.mkdir(parents=True)
                raw = root / "raw"
                with raw.open("wb") as f:
                    f.write(archive.encode())
                    f.seek(131073)
                    f.write(b"x")
                    f.truncate(256 * 1024 * 1024)
                subprocess.run(["zstd", "-q", raw, "-o", root / archive], check=True)
            subprocess.run(["sh", "-ec", setup], cwd=root, check=True)
            for path, archive in ((source, b"STORAGE.zst"), (installed, b"installed.zst")):
                self.assertEqual(path.stat().st_size, 256 * 1024 * 1024)
                with path.open("rb") as f:
                    self.assertEqual(f.read(len(archive)), archive)
                    f.seek(131072)
                    self.assertEqual(f.read(3), b"\0x\0")
                path.unlink()
            subprocess.run(["zstd", "-qf", "-o", root / "STORAGE.zst"], input=b"short", check=True)
            result = subprocess.run(["sh", "-ec", setup], cwd=root, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"invalid trial seed", result.stderr)
            self.assertFalse(installed.exists())

    def test_devices_are_private(self):
        # No mounts or device modifications on the test host.
        with TemporaryDirectory() as tmp, patch.object(trial, 'mount') as mount, \
                patch.object(trial, 'P') as paths, patch('os.mknod') as create, \
                patch('os.chown'), patch('os.chmod'):
            root = Path(tmp)
            dev = root/'dev'
            dev.mkdir()
            paths.return_value.stat.return_value.st_dev = dev.stat().st_dev
            with self.assertRaises(RuntimeError):
                trial.trial_devices(root)
            create.assert_not_called()
            paths.return_value.stat.return_value.st_dev += 1
            paths.return_value.glob.return_value = []
            paths.return_value.exists.side_effect = [True, True] + [False] * 14
            trial.trial_devices(root)
            mount.assert_called_with('tmpfs', dev, 'tmpfs', 2, 'mode=755,size=4m')
            nodes = {path.name: (mode, number) for (path, mode, number), _ in create.call_args_list}
            for name in ('mmcblk0', 'mmcblk0p1', 'mmcblk0p2', 'watchdog0', 'mem', 'console'):
                self.assertEqual(nodes[name], (stat.S_IFCHR | 0o600, os.makedev(1, 3)))
            self.assertTrue({'loop0', 'loop1'}.isdisjoint(nodes))
            self.assertEqual(nodes['loop2'], (stat.S_IFBLK | 0o600, os.makedev(7, 2)))
            self.assertNotIn('mount -t devtmpfs', (SYSTEM/'trial-early.sh').read_text())

    def test_foreground_membership(self):
        with TemporaryDirectory() as tmp, patch.object(trial, 'ME', Path(tmp)):
            root = Path(tmp)
            for pid, comm in [(4, 'retroarch'), (5, 'bash'), (1337, 'mpv')]:
                proc = root/'proc'/str(pid)
                proc.mkdir(parents=True)
                (proc/'comm').write_text(comm + '\n')
            group = root/'system.slice/bird-content-fixture.scope'
            group.mkdir(parents=True)
            procs = group/'cgroup.procs'
            for pids, expected in [('5\n', None), ('4\n', 'retroarch'),
                                   ('7\n5\n1337\n', 'mpv'), ('', None)]:
                procs.write_text(pids)
                self.assertEqual(trial.foreground(root/'proc'), expected)

    def test_namespace_memory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            trial.ME = root
            (root/'cpu.stat').write_text('user_usec 250\nusage_usec 310\nsystem_usec 60\n')
            for pid, name, pss in [(1, 'systemd', 2050), (32, 'pipewire', 3350)]:
                proc = root/'proc'/str(pid)
                proc.mkdir(parents=True)
                (proc/'comm').write_text(name + '\n')
                (proc/'smaps_rollup').write_text(f'mapping\nRss: 5100 kB\nPss: {pss} kB\nPss_File: 400 kB\n')
            row = trial.idle_sample(root)
            self.assertEqual((row['pss_kib'], row['cpu_us']), (5400, 310))
            self.assertEqual(row['processes'][1], (32, 'pipewire', 3350))
            (root/'proc/1').rename(root/'proc/2')
            with self.assertRaises(RuntimeError):
                trial.idle_sample(root)


if __name__ == '__main__':
    unittest.main()
