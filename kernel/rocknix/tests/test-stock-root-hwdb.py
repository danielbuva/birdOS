#!/usr/bin/env python3
"""Exercise the boot service with private /run, rule, and cache trees."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

STOCK = Path(__file__).resolve().parents[1] / "stock-root"
SYSTEM = ("input\tROCKNIX-SYSTEM\t644\t388919296\t" + "a" * 64 +
          "\tbird-source-trim1:pruned-SYSTEM+source-modules\n")


class HardwareDatabase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.run = self.root / "run"
        self.rules = self.root / "etc/udev/hwdb.d"
        self.cache = self.root / "storage/bird-data/Bird/state/hwdb.bin.zst"
        self.record = self.root / "storage/.cache/bird-hwdb.sha256"
        self.manifest = self.root / "manifest"
        self.db = self.run / "hwdb.bin"
        self.pending = self.run / "bird/hwdb.pending"
        for path in (self.run / "bird", self.rules, self.cache.parent, self.record.parent):
            path.mkdir(parents=True)
        self.manifest.write_text("release\tv6.old\n" + SYSTEM)
        self.rule = self.rules / "99-test.hwdb"
        self.rule.write_text("test")
        (self.run / "bird/application-contract-ready").write_text("ready")
        self.script = self.root / "bird-hwdb.sh"
        source = (STOCK / self.script.name).read_text()
        for path in ("/run", "/etc/udev", "/usr/local", "/usr/lib/udev", "/storage"):
            source = source.replace("=" + path, '="$PWD"' + path)
        self.script.write_text(source)
        self.env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}")
        self.stub("systemd-hwdb", """
[ "$1" = update ] || exit 2
echo update >>calls
[ ! -e fail ] || exit 42
printf 'compiled' >run/hwdb.bin
""")
        self.stub("stat", 'wc -c <"$3"')
        if not shutil.which("sha256sum"):
            self.stub("sha256sum", 'exec shasum -a 256 "$@"')
        if not shutil.which("zstd"):
            self.stub("zstd", 'for file do :; done; cat "$file"')

    def stub(self, name, source):
        path = self.root / name
        path.write_text("#!/bin/sh\n" + source + "\n")
        path.chmod(0o755)

    def invoke(self, action="update", expected=0):
        result = subprocess.run(["bash", self.script, action, self.manifest],
                                env=self.env, cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr)

    def populate(self):
        self.invoke()
        self.assertTrue(self.pending.samefile(self.db))
        self.assertFalse(self.cache.exists())
        self.db.unlink()
        self.invoke("store")
        self.assertTrue(self.record.is_file())
        self.assertFalse(self.pending.exists())

    def test_hit_and_input_changes(self):
        self.populate()
        self.invoke()
        self.assertEqual(self.db.read_bytes(), b"compiled")
        self.assertEqual(self.db.stat().st_mode & 0o777, 0o444)
        self.assertFalse(self.pending.exists())
        self.assertEqual((self.root / "calls").read_text(), "update\n")
        for change in (lambda: self.manifest.write_text(SYSTEM.replace("a" * 64, "b" * 64)),
                       lambda: self.rule.write_text("edit"),
                       lambda: self.rule.rename(self.rules / "88-renamed.hwdb"),
                       lambda: (self.rules / "88-renamed.hwdb").unlink()):
            self.db.unlink()
            change()
            self.invoke()
            self.assertTrue(self.pending.exists())
            self.invoke("store")

    def test_prebuilt_database_needs_no_work_without_overrides(self):
        vendor = self.root / "usr/lib/udev/hwdb.bin"
        vendor.parent.mkdir(parents=True)
        vendor.write_bytes(b"vendor")
        calls = self.root / "calls"
        self.rule.unlink()
        self.invoke()
        self.assertFalse(calls.exists() or self.db.exists() or self.pending.exists())
        # Clean STORAGE leaves the stock link dangling. Do not create its target.
        self.rules.rmdir()
        target = self.root / "storage/.config/hwdb.d"
        target.parent.mkdir()
        self.rules.symlink_to(target.resolve())
        self.invoke()
        self.assertFalse(calls.exists() or self.db.exists() or target.exists())
        # Every possible extra source, or an empty database, compiles as before.
        target.mkdir()
        extras = (target / "90-user.hwdb", target / ".hidden.hwdb",
                  self.run / "udev/hwdb.d", self.root / "usr/local/lib/udev/hwdb.d")
        for count, extra in enumerate(extras, 1):
            with self.subTest(extra=extra):
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.write_text("user")
                self.invoke()
                self.assertEqual(calls.read_text(), "update\n" * count)
                self.assertEqual(self.db.read_bytes(), b"compiled")
                extra.unlink()
                for left in (self.db, self.pending):
                    left.unlink(missing_ok=True)
        (target / "gone.hwdb").symlink_to("/nowhere")
        self.invoke()
        (target / "gone.hwdb").unlink()
        self.db.unlink()
        vendor.write_bytes(b"")
        self.invoke()
        self.assertEqual(calls.read_text(), "update\n" * 6)

    def test_identical_system_across_releases(self):
        self.populate()
        self.manifest = self.root / "v6.new/deploy-manifest.tsv"
        self.manifest.parent.mkdir()
        self.manifest.write_text("release\tv6.new\n" + SYSTEM +
                                 "file\tSYSTEM\t644\t0\t" + "c" * 64 + "\n" +
                                 "input\tusr/bin/autostart\t755\t2168\t" + "d" * 64 +
                                 "\tROCKNIX-SYSTEM:/usr/bin/autostart\n")
        self.invoke()
        self.assertEqual(self.db.read_bytes(), b"compiled")
        self.assertFalse(self.pending.exists())
        self.assertEqual((self.root / "calls").read_text(), "update\n")

    def test_clean_storage_recovers_the_stock_override_directory(self):
        self.rule.unlink()
        self.rules.rmdir()
        target = self.root / "storage/.config/hwdb.d"
        target.parent.mkdir()
        self.rules.symlink_to(target.resolve())
        self.populate()
        self.assertEqual(list(target.iterdir()), [])
        self.invoke()
        self.assertEqual((self.root / "calls").read_text(), "update\n")
        self.db.unlink()
        self.rule.write_text("new override")
        self.invoke()
        self.assertTrue(self.pending.exists())

    def test_unexpected_override_target_uses_stock_compiler(self):
        self.rule.unlink()
        self.rules.rmdir()
        target = self.root / "storage/other"
        self.rules.symlink_to(target.resolve())
        self.invoke()
        self.assertFalse(target.exists())
        self.assertFalse(self.pending.exists())
        self.assertEqual((self.root / "calls").read_text(), "update\n")

    def test_empty_rules_still_require_same_system(self):
        self.rule.unlink()
        self.populate()
        self.invoke()
        self.assertFalse(self.pending.exists())
        self.assertEqual((self.root / "calls").read_text(), "update\n")
        self.db.unlink()
        self.manifest.write_text(SYSTEM.replace("a" * 64, "b" * 64))
        self.invoke()
        self.assertTrue(self.pending.exists())

    def test_missing_ambiguous_or_invalid_system_uses_stock_compiler(self):
        self.populate()
        for i, invalid in enumerate((
                "", SYSTEM * 2, SYSTEM + SYSTEM.replace("a" * 64, "b" * 64),
                SYSTEM.replace("input", "file"), SYSTEM.replace("SYSTEM\t", "SYSTEM-2\t"),
                SYSTEM.replace("644", "888"), SYSTEM.replace("388919296", "0"),
                SYSTEM.replace("388919296", "12B"), SYSTEM.replace("a" * 64, "a" * 63),
                SYSTEM.replace("a" * 64, "a" * 65), SYSTEM.replace("a" * 64, "A" * 64),
                SYSTEM.replace("a" * 64, "x" * 64), SYSTEM.rsplit("\t", 1)[0] + "\n",
                SYSTEM.rsplit("\t", 1)[0] + "\t\n", SYSTEM.rstrip() + "\textra\n")):
            with self.subTest(manifest=invalid):
                self.manifest.write_text(invalid)
                self.invoke()
                self.assertEqual((self.root / "calls").read_text(), "update\n" * (i + 2))
                self.assertFalse(self.pending.exists())
                self.db.unlink()

    def test_accelerated_restore_and_fallback(self):
        self.populate()
        worker = "run/bird/hwdb-sha256"
        self.stub(worker, """
[ "$#" -eq 1 ] || exit 2
echo checked >>checks
sha256sum "$1" | cut -c1-64
""")
        self.invoke()
        self.assertEqual((self.root / "checks").read_text(), "checked\n")
        self.assertFalse(self.pending.exists())
        self.db.unlink()
        self.stub(worker, "exit 77")
        self.invoke()
        self.assertFalse(self.pending.exists())
        self.db.unlink()
        for failure in ("exit 1", "printf '%064d' 0"):
            self.stub(worker, failure)
            self.invoke()
            self.assertTrue(self.pending.exists())
            self.invoke("store")
            self.db.unlink()

    def test_corrupt_or_incomplete_transaction_rebuilds(self):
        self.populate()
        for file in (self.cache, self.record):
            file.write_bytes(b"broken")
            self.invoke()
            self.assertEqual(self.db.read_bytes(), b"compiled")
            self.assertTrue(self.pending.exists())
            self.invoke("store")
            self.db.unlink()
        self.stub("zstd", "printf partial; exit 1")
        self.invoke()
        self.assertEqual(self.db.read_bytes(), b"compiled")
        self.assertFalse((self.run / "bird/hwdb.tmp").exists())

    def test_unsupported_input_and_compiler_failure(self):
        self.populate()
        self.rule.unlink()
        self.rule.symlink_to("/dev/null")
        self.invoke()
        self.assertFalse(self.pending.exists())
        self.assertEqual(self.db.read_bytes(), b"compiled")
        self.db.unlink()
        self.rule.unlink()
        (self.root / "fail").touch()
        self.invoke(expected=42)
        self.assertFalse(self.pending.exists())

    def test_launch_cancels_fill(self):
        self.invoke()
        (self.run / "bird/bird-launch-request").touch()
        self.invoke("store")
        self.assertFalse(self.pending.exists())
        self.assertFalse(self.record.exists())
        self.assertFalse(self.cache.exists())
        self.assertEqual(self.db.read_bytes(), b"compiled")

    def run_release_hook(self):
        text = (STOCK / "mount-storage.sh").read_text()
        hook = text[text.index("HWDB_UNIT="):].replace("/flash/", "./flash/")
        hook = hook.replace(">/dev/kmsg", ">./kmsg")
        hook = hook.replace("[ -c /dev/snd/pcmC0D0p ]", "[ -c ./playback-node ]")
        hook = hook.replace("/sysroot/", "./sysroot/")
        hook = hook.replace("/opt/bird/", "./opt/bird/").replace("/usr/bin/busybox cp", "cp")
        hook = hook.replace("/storage/", "./storage/").replace("/run/", "./run/")
        subprocess.run(["sh", "-ec", "BIRD_RELEASE=v6.test\n" + hook],
                       check=True, cwd=self.root)

    def test_fixed_mounts_mask_only_vendor_mmc_restart(self):
        rule = self.run / "udev/rules.d/99-automount.rules"
        config = self.root / "storage/.config"
        for override in ("system.d/rocknix-automount.service",
                         "system.d/rocknix-automount.service.d",
                         "udev.rules.d/99-automount.rules"):
            path = config / override
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("custom")
            self.run_release_hook()
            self.assertFalse(rule.exists())
            self.assertEqual(path.read_text(), "custom")
            path.unlink()
        self.run_release_hook()
        self.assertEqual(list(rule.parent.iterdir()), [rule])
        self.assertEqual(rule.read_text(), "# birdOS uses fixed-storage.sh\n")
        rule.write_text("earlier rule")
        self.run_release_hook()
        self.assertEqual(rule.read_text(), "earlier rule")

    def test_inline_panel_observation_preserves_custom_pre_start(self):
        dropin = self.run / "systemd/system/essway.service.d/10-bird.conf"
        scripts = self.root / "flash/bird"
        scripts.mkdir(parents=True)
        (scripts / "first-frame-prep.sh").touch()
        self.run_release_hook()
        self.assertFalse(dropin.exists())
        dropin.parent.rmdir()
        (scripts / "supervisor.sh").touch(mode=0o755)
        user = self.root / "storage/.config/system.d"
        for path in (user / "essway.service", user / "essway.service.d",
                     user / "service.d", self.root / "storage/bird-data/Bird/dev/serial-panel"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            self.run_release_hook()
            self.assertFalse(dropin.exists())
            path.unlink()
            dropin.parent.rmdir()
        dropin.parent.mkdir()
        custom = dropin.parent / "01-custom.conf"
        custom.write_text("[Service]\nExecStartPre=/custom\n")
        self.run_release_hook()
        self.assertEqual(list(dropin.parent.iterdir()), [custom])
        custom.unlink()
        dropin.parent.rmdir()
        self.run_release_hook()
        self.assertEqual(dropin.read_text(),
                         "[Service]\nEnvironment=BIRD_INLINE_PANEL=1\nExecStartPre=\n")
        self.assertEqual(list(dropin.parent.iterdir()), [dropin])

    def test_codec_open_is_optional_ordered_and_once_per_boot(self):
        manager = self.run / "systemd/system"
        unit = manager / "bird-codec.service"
        dropin = manager / "wireplumber.service.d/10-bird-codec.conf"
        user = self.root / "storage/.config/system.d"
        aplay = self.root / "sysroot/usr/bin/aplay"
        aplay.parent.mkdir(parents=True)
        self.run_release_hook()
        self.assertFalse(unit.exists() or dropin.exists())
        (self.root / "storage/.configured").touch()
        self.run_release_hook()
        self.assertFalse(unit.exists() or dropin.exists())
        aplay.touch(mode=0o755)
        for path in (self.root / "storage/bird-data/Bird/dev/serial-audio",
                     user / "wireplumber.service", user / "wireplumber.service.d",
                     user / unit.name, user / (unit.name + ".d")):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            self.run_release_hook()
            self.assertFalse(unit.exists() or dropin.exists())
            path.unlink()
        self.run_release_hook()
        self.assertEqual(dropin.read_text(), "[Unit]\nWants=bird-codec.service\n")
        body = unit.read_text().splitlines()
        for directive in ("After=local-fs.target", "Before=wireplumber.service shutdown.target",
                          "Type=oneshot", "RemainAfterExit=yes", "TimeoutStartSec=2s",
                          "ConditionPathExists=/dev/snd/pcmC0D0p"):
            self.assertIn(directive, body)
        self.assertEqual([s for s in body if s.startswith("Exec")], [
            "ExecStart=-/usr/bin/aplay -N -q -D hw:Codec,0 -t raw -c 2 -f S16_LE "
            "-r 48000 -B 20000 -F 5000 /dev/null"])
        (self.root / "playback-node").symlink_to("/dev/null")
        self.run_release_hook()
        self.assertEqual([line for line in unit.read_text().splitlines() if line],
                         [line for line in body if line != "After=local-fs.target"])
        self.assertEqual(dropin.read_text(), "[Unit]\nWants=bird-codec.service\n")


    def test_split_autostart_only_on_unmodified_configured_cards(self):
        script = self.root / "flash/bird/bird-autostart"
        script.parent.mkdir(parents=True)
        script.touch(mode=0o755)
        manager = self.run / "systemd/system"
        unit = manager / "bird-prepare-profiles.service"
        dropin = manager / "rocknix-autostart.service.d/10-bird.conf"
        self.run_release_hook()
        self.assertFalse(unit.exists() or dropin.exists())
        (self.root / "storage/.configured").touch()
        user = self.root / "storage/.config/system.d"
        for override in (self.root / "storage/bird-data/Bird/dev/serial-autostart",
                         user / "rocknix-autostart.service", user / unit.name,
                         user / "rocknix-autostart.service.d", user / (unit.name + ".d")):
            override.parent.mkdir(parents=True, exist_ok=True)
            override.touch()
            self.run_release_hook()
            self.assertFalse(unit.exists() or dropin.exists())
            override.unlink()
        self.run_release_hook()
        self.assertEqual(dropin.read_text(), "[Unit]\nWants=" + unit.name + "\n")
        body = unit.read_text()
        self.assertIn("Before=rocknix-autostart.service\n", body)
        self.assertIn("After=userconfig.service powerstate.service\n", body)
        self.assertIn("ExecStart=./flash/bird/bird-autostart --prepare\n", body)
        self.assertNotIn("graphical.target", body)

    def test_stage_only_the_overlay_worker_for_a_possible_hit(self):
        worker = self.root / "opt/bird/bird-sha256"
        worker.parent.mkdir(parents=True)
        worker.write_bytes(b"worker")
        worker.chmod(0o755)
        script = self.root / "flash/bird/bird-hwdb.sh"
        script.parent.mkdir(parents=True)
        script.touch(mode=0o755)
        target = self.run / "bird/hwdb-sha256"
        self.run_release_hook()
        self.assertFalse(target.exists())
        self.record.touch()
        self.run_release_hook()
        self.assertEqual(target.read_bytes(), b"worker")
        self.assertTrue(os.access(target, os.X_OK))

    def test_release_hook_preserves_user_units(self):
        script = self.root / "flash/bird/bird-hwdb.sh"
        script.parent.mkdir(parents=True)
        script.touch(mode=0o755)
        unit = "systemd-hwdb-update.service"
        user = self.root / "storage/.config/system.d" / (unit + ".d")
        user.mkdir(parents=True)
        iwd_user = user.parent / "iwd.service"
        iwd_user.touch()
        iwd = self.run / "systemd/system/iwd.service.d/10-bird.conf"
        dropin = self.run / "systemd/system" / (unit + ".d") / "10-bird.conf"
        for override in (True, False):
            if not override:
                user.rmdir()
                iwd_user.unlink()
            self.run_release_hook()
            self.assertEqual(dropin.exists(), not override)
            self.assertEqual(iwd.exists(), not override)
        self.assertEqual(iwd.read_text(), "[Service]\nTimeoutStopSec=2s\n")
        self.assertEqual(dropin.read_text(), "[Service]\nExecStart=\n"
                         "ExecStart=./flash/bird/bird-hwdb.sh update "
                         "./flash/bird-releases/v6.test/deploy-manifest.tsv\n")


if __name__ == "__main__":
    unittest.main()
