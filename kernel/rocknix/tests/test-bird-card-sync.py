#!/usr/bin/env python3
"""Host tests for bird-card-sync.py: pull, plan, push and the device applier.

The "device" is a pair of plain directories and the SSH transport is a local
shell, so these run anywhere. Duplicate-name detection runs on FAT images made
with mtools when it is installed.
"""

import errno
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[3]
TOOL = ROOT / "bird-card-sync.py"

SELECTOR_TEMPLATE = (
    "LABEL BIRD\n  LINUX /bird-releases/{0}/KERNEL\n"
    "  APPEND boot=LABEL=BIRD bird_release={0} quiet\n"
)


def write(path: pathlib.Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)


class DevMirror(unittest.TestCase):
    def test_first_dev_copy_restores_manifest_modes_on_the_mac(self):
        spec = importlib.util.spec_from_file_location("bird_dev_mirror", ROOT / "kernel/rocknix/dev-release-tool.py")
        dev = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {spec.name: dev}), patch.dict(os.environ, BIRD_CARD_MIRROR="1"), \
                tempfile.TemporaryDirectory() as tmp:
            spec.loader.exec_module(dev)
            base, dest = pathlib.Path(tmp) / "base", pathlib.Path(tmp) / "dev-current"
            entries = []
            for relative, mode in (("KERNEL", "755"), ("bird/config", "644"), ("bird/runner", "755")):
                data = relative.encode()
                write(base / relative, data)
                (base / relative).chmod(0o755)
                entries.append((relative, mode, len(data), hashlib.sha256(data).hexdigest()))
            manifest = dev.Manifest("base", "0" * 40, "clean", [], [("bird", "755")], entries, {})
            mask = os.umask(0o077)
            try:
                dev.copy_manifest_release(base, dest, manifest, host_test=False)
            finally:
                os.umask(mask)
            for relative, mode, *_ in [*manifest.dirs, *entries]:
                self.assertTrue(dev.effective_mode_ok(dest / relative, mode, synthetic=False))
                self.assertTrue(dev.effective_mode_ok(dest / relative, mode, synthetic=True))
            (dest / "KERNEL").chmod(0o644)
            self.assertFalse(dev.effective_mode_ok(dest / "KERNEL", "755", synthetic=True))


class ProtectFlash(unittest.TestCase):
    """Replacing a running release must not look like a failed card write."""

    def protect(self, number):
        spec = importlib.util.spec_from_file_location("bird_card_sync", TOOL)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        def remount(writable):
            self.assertFalse(writable)
            if number:
                raise module.CallFailure(number, "mount failed")

        module.remount_flash = remount
        return module, module.protect_flash

    def test_only_busy_waits_for_reboot(self) -> None:
        self.assertTrue(self.protect(0)[1]())
        self.assertFalse(self.protect(errno.EBUSY)[1]())
        module, protect = self.protect(errno.EIO)
        with self.assertRaises(module.CallFailure):
            protect()


class CardFixture(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="bird-card-sync-")
        base = pathlib.Path(self.temporary.name)
        self.flash = base / "device-flash"
        self.data = base / "device-data"
        self.run_dir = base / "device-run"
        self.mirror = base / "mirror"
        for release in ("v6.23", "dev-current"):
            root = self.flash / "bird-releases" / release
            write(root / "KERNEL", "kernel " + release)
            write(root / "bird/supervisor.sh", "RELEASE_ID=%s\n" % release)
            write(root / "extlinux/extlinux.conf", SELECTOR_TEMPLATE.format(release))
            write(root / ".complete", "")
        write(self.flash / "extlinux/extlinux.conf", SELECTOR_TEMPLATE.format("dev-current"))
        write(self.flash / "bird-dev/base-selector.conf", SELECTOR_TEMPLATE.format("v6.23"))
        write(self.flash / "bird-dev/state.tsv", "activation\tcomplete\n")
        write(self.data / "ROMS/GB/Game One.gb", b"\0" * 4096)
        write(self.data / "ROMS/Ports/Game.sh", "#!/bin/sh\n")
        write(self.data / "ROMS/Ports/Game/huge.bin", b"\1" * 8192)
        write(self.data / "MEDIA/MUSIC/Song.mp3", b"\2" * 1024)
        write(self.data / "Bird/boot-state/releases/dev-current/attempt", "1\n")
        write(self.data / "Bird/dev/authorized_keys", "secret\n")
        self.environment = dict(
            os.environ,
            BIRD_CARD_HOST_TEST="1",
            BIRD_CARD_FLASH=str(self.flash),
            BIRD_CARD_DATA=str(self.data),
            BIRD_CARD_RUN=str(self.run_dir),
            BIRD_CARD_SSH="sh -c",
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def tool(self, *args, check=True) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [sys.executable, str(TOOL), *args],
            env=self.environment,
            capture_output=True,
            text=True,
        )
        if check and result.returncode != 0:
            self.fail("%s failed:\n%s%s" % (args, result.stdout, result.stderr))
        return result

    def pull(self) -> None:
        self.tool("pull", "--mirror", str(self.mirror), "--data")

    def plan(self) -> dict:
        out = pathlib.Path(self.temporary.name) / "plan.json"
        self.tool("plan", "--mirror", str(self.mirror), "--out", str(out))
        return json.loads(out.read_text())

    def push(self, *extra, check=True):
        return self.tool("push", "--mirror", str(self.mirror), "--skip-name-check", *extra, check=check)



class CardSync(CardFixture):
    def test_opt_in_shelf_only(self) -> None:
        pack = "Bird/themes/cart.birdtheme"
        labels = "Bird/themes/cart.birdlabels"
        self.pull()
        write(self.mirror / "data" / pack, "not requested")
        self.assertNotEqual(self.push(check=False).returncode, 0)
        self.tool("pull", "--mirror", str(self.mirror), "--data", "--cart-theme")
        write(self.mirror / "data" / pack, "first pack")
        self.assertEqual(self.plan()["writes"][0]["volume"], "data")
        self.push()
        self.assertEqual((self.data / pack).read_text(), "first pack")
        self.assertFalse((self.flash / pack).exists())
        write(self.data / labels, "user labels")
        self.tool("pull", "--mirror", str(self.mirror), "--data", "--cart-theme")
        self.assertFalse((self.mirror / "data" / labels).exists())
        write(self.mirror / "data" / labels, "forbidden")
        self.assertNotEqual(self.push(check=False).returncode, 0)
        (self.mirror / "data" / labels).unlink()
        write(self.mirror / "data" / pack, "second pack")
        write(self.data / pack, "newer pack")
        self.assertIn("card changed since it was pulled", self.push(check=False).stderr)
        self.assertEqual((self.data / pack).read_text(), "newer pack")
        self.tool("pull", "--mirror", str(self.mirror), "--data", "--cart-theme")
        write(self.mirror / "data" / pack, "second pack")
        self.push()
        self.assertEqual((self.data / pack).read_text(), "second pack")
        self.assertEqual((self.data / labels).read_text(), "user labels")
        self.pull()
        self.assertFalse((self.mirror / "data/Bird/themes").exists())

    def test_pull_mirrors_card_and_catalog_names_only(self) -> None:
        self.pull()
        bird = self.mirror / "bird"
        self.assertEqual((bird / "bird-releases/v6.23/KERNEL").read_text(), "kernel v6.23")
        self.assertEqual((self.mirror / "data/ROMS/GB/Game One.gb").stat().st_size, 0)
        self.assertTrue((self.mirror / "data/ROMS/Ports/Game.sh").exists())
        self.assertFalse((self.mirror / "data/ROMS/Ports/Game/huge.bin").exists())
        self.assertFalse((self.mirror / "data/Bird/dev").exists())
        self.assertEqual(
            (self.mirror / "data/Bird/boot-state/releases/dev-current/attempt").read_text(), "1\n"
        )
        # A second pull transfers nothing.
        result = self.tool("pull", "--mirror", str(self.mirror), "--data")
        self.assertIn("0 files changed", result.stdout)
        # A device-side change is picked up and a local stray is removed.
        write(self.flash / "bird-releases/v6.23/KERNEL", "kernel v6.23 again")
        write(bird / "stray", "x")
        result = self.tool("pull", "--mirror", str(self.mirror), "--data")
        self.assertIn("1 files changed", result.stdout)
        self.assertFalse((bird / "stray").exists())

    def test_push_applies_changes_and_boots_base_meanwhile(self) -> None:
        self.pull()
        bird = self.mirror / "bird"
        write(bird / "bird-releases/dev-current/bird/supervisor.sh", "RELEASE_ID=dev-current\n# new\n")
        write(bird / "bird-releases/dev-current/bird/new-helper", "helper")
        (bird / "bird-releases/dev-current/KERNEL").unlink()
        write(bird / "bird-dev/state.tsv", "activation\tcomplete\nsecond\n")
        shutil.rmtree(self.mirror / "data/Bird/boot-state/releases/dev-current")
        plan = self.plan()
        self.assertIn("bird-releases/v6.23/", plan["interim_selector"])
        order = [item["path"] for item in plan["writes"]]
        self.assertIn("bird-dev/state.tsv", order)

        result = self.push()
        self.assertIn("Device wrote 4 files and removed 3", result.stdout)
        self.assertIn("# new", (self.flash / "bird-releases/dev-current/bird/supervisor.sh").read_text())
        self.assertEqual((self.flash / "bird-releases/dev-current/bird/new-helper").read_text(), "helper")
        self.assertFalse((self.flash / "bird-releases/dev-current/KERNEL").exists())
        self.assertFalse((self.data / "Bird/boot-state/releases/dev-current").exists())
        self.assertTrue((self.data / "Bird/dev/authorized_keys").exists())
        self.assertFalse((self.flash / ".bird-card-incoming").exists())
        # The selector is the build's own, not the interim one.
        self.assertIn("dev-current", (self.flash / "extlinux/extlinux.conf").read_text())
        # Pull is required again before the next push.
        self.assertNotEqual(self.push(check=False).returncode, 0)
        self.pull()
        self.assertIn("nothing was sent", self.push().stdout)

    def test_selector_switch_without_touching_running_release(self) -> None:
        self.pull()
        bird = self.mirror / "bird"
        write(bird / "extlinux/extlinux.conf", SELECTOR_TEMPLATE.format("v6.23"))
        plan = self.plan()
        self.assertIsNone(plan["interim_selector"])
        self.push()
        self.assertIn("v6.23", (self.flash / "extlinux/extlinux.conf").read_text())

    def test_new_release_then_old_removed(self) -> None:
        self.pull()
        bird = self.mirror / "bird"
        shutil.copytree(bird / "bird-releases/v6.23", bird / "bird-releases/v6.24")
        write(bird / "bird-releases/v6.24/KERNEL", "kernel v6.24")
        write(bird / "extlinux/extlinux.conf", SELECTOR_TEMPLATE.format("v6.24"))
        shutil.rmtree(bird / "bird-releases/dev-current")
        self.push()
        self.assertEqual((self.flash / "bird-releases/v6.24/KERNEL").read_text(), "kernel v6.24")
        self.assertFalse((self.flash / "bird-releases/dev-current").exists())

    def test_card_changed_since_pull_is_refused_without_writing(self) -> None:
        self.pull()
        write(self.mirror / "bird/bird-dev/state.tsv", "mine\n")
        write(self.flash / "bird-dev/state.tsv", "someone else\n")
        result = self.push(check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("card changed since it was pulled", result.stderr)
        self.assertEqual((self.flash / "bird-dev/state.tsv").read_text(), "someone else\n")

    def test_unrelated_card_change_is_allowed(self) -> None:
        self.pull()
        write(self.flash / "bird-watchdog-failure.txt", "x")
        write(self.mirror / "bird/bird-dev/state.tsv", "mine\n")
        self.push()
        self.assertEqual((self.flash / "bird-dev/state.tsv").read_text(), "mine\n")
        self.assertTrue((self.flash / "bird-watchdog-failure.txt").exists())

    def test_data_changes_outside_boot_state_are_refused(self) -> None:
        self.pull()
        write(self.mirror / "data/ROMS/GB/New.gb", "")
        result = self.push(check=False)
        self.assertIn("outside Bird/boot-state", result.stderr)
        self.assertFalse((self.data / "ROMS/GB/New.gb").exists())

    def test_appledouble_files_are_refused(self) -> None:
        self.pull()
        write(self.mirror / "bird/bird-releases/dev-current/._KERNEL", "finder")
        result = self.push(check=False)
        self.assertIn("AppleDouble", result.stderr)

    def test_touching_running_release_without_safe_base_is_refused(self) -> None:
        self.pull()
        (self.mirror / "bird/bird-dev/base-selector.conf").unlink()
        write(self.mirror / "bird/bird-releases/dev-current/KERNEL", "changed")
        # base-selector existed when pulled, so the interim is still known...
        self.push()
        # ...but with none on the card at all, the update is refused.
        (self.flash / "bird-dev/base-selector.conf").unlink(missing_ok=True)
        self.pull()
        write(self.mirror / "bird/bird-releases/dev-current/KERNEL", "changed again")
        result = self.push(check=False)
        self.assertIn("no untouched release", result.stderr)

    def test_stale_staging_directory_is_replaced(self) -> None:
        write(self.flash / ".bird-card-incoming/000000", "half-written")
        self.pull()
        self.assertFalse((self.mirror / "bird/.bird-card-incoming").exists())
        write(self.mirror / "bird/bird-dev/state.tsv", "mine\n")
        self.push()
        self.assertFalse((self.flash / ".bird-card-incoming").exists())


BUSYBOX = shutil.which("busybox")
APPLY = ROOT / "kernel/rocknix/stock-root/bird-card-apply.sh"


@unittest.skipUnless(BUSYBOX, "needs busybox")
class CardModeApply(CardFixture):
    """Mac stages the update on BIRD-DATA; card mode applies it with BusyBox."""

    def stage(self) -> pathlib.Path:
        bundle = self.data / "Bird/card-update"
        self.tool("stage", "--mirror", str(self.mirror), "--out", str(bundle))
        return bundle

    def apply(self, bundle: pathlib.Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [BUSYBOX, "sh", str(APPLY), str(bundle), str(self.flash)],
            env=dict(
                os.environ,
                BIRD_CARD_APPLY_BUSYBOX=BUSYBOX,
                BIRD_CARD_APPLY_DROP_CACHES=str(self.run_dir / "drop_caches"),
            ),
            capture_output=True,
            text=True,
        )

    def test_release_rotation_applies_in_card_mode(self) -> None:
        self.tool("pull", "--mirror", str(self.mirror))
        bird = self.mirror / "bird"
        shutil.copytree(bird / "bird-releases/v6.23", bird / "bird-releases/v6.24")
        write(bird / "bird-releases/v6.24/KERNEL", "kernel v6.24")
        write(bird / "bird-releases/v6.24/bird/supervisor.sh", "RELEASE_ID=v6.24\n")
        write(bird / "extlinux/extlinux.conf", SELECTOR_TEMPLATE.format("v6.24"))
        shutil.rmtree(bird / "bird-releases/dev-current")
        shutil.rmtree(bird / "bird-dev")
        bundle = self.stage()
        result = self.apply(bundle)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.flash / "bird-releases/v6.24/KERNEL").read_text(), "kernel v6.24")
        self.assertIn("v6.24", (self.flash / "extlinux/extlinux.conf").read_text())
        self.assertFalse((self.flash / "bird-releases/dev-current").exists())
        self.assertFalse((self.flash / "bird-dev").exists())
        self.assertFalse((self.flash / ".bird-card-incoming").exists())
        # A second eject with the same bundle refuses: the card moved on.
        result = self.apply(bundle)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("card changed since the build", result.stdout)

    def test_running_release_update_boots_base_meanwhile(self) -> None:
        self.tool("pull", "--mirror", str(self.mirror))
        write(self.mirror / "bird/bird-releases/dev-current/KERNEL", "new dev kernel")
        bundle = self.stage()
        plan = (bundle / "plan.tsv").read_text()
        self.assertIn("interim\tinterim\n", plan)
        self.assertTrue(plan.rstrip("\n").splitlines()[-2].startswith("write\textlinux/extlinux.conf"))
        result = self.apply(bundle)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.flash / "bird-releases/dev-current/KERNEL").read_text(), "new dev kernel")
        self.assertIn("dev-current", (self.flash / "extlinux/extlinux.conf").read_text())

    def test_damaged_or_incomplete_bundle_changes_nothing(self) -> None:
        self.tool("pull", "--mirror", str(self.mirror))
        write(self.mirror / "bird/bird-releases/v6.23/KERNEL", "changed")
        bundle = self.stage()
        before = (self.flash / "bird-releases/v6.23/KERNEL").read_text()
        payload = next((bundle / "files").iterdir())
        payload.write_text("corrupt")
        result = self.apply(bundle)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("payload damaged", result.stdout)
        bundle = self.stage()
        plan = bundle / "plan.tsv"
        plan.write_text("\n".join(plan.read_text().splitlines()[:-1]) + "\n")
        result = self.apply(bundle)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("incomplete plan", result.stdout)
        self.assertEqual((self.flash / "bird-releases/v6.23/KERNEL").read_text(), before)
        self.assertFalse((self.flash / ".bird-card-incoming").exists())

    def card_update(self, mounts: str = "") -> subprocess.CompletedProcess:
        """Run the card-mode hook with mount(8) faked by symlinks."""
        shim = self.run_dir / "busybox"
        self.run_dir.mkdir(parents=True, exist_ok=True)
        shim.write_text(
            "#!/bin/sh\n"
            "APPLET=$1; shift\n"
            "case $APPLET in\n"
            " mount) eval DIR=\\${$#}; eval DEV=\\${$(($# - 1))};\n"
            "  echo \"mount $*\" >>\"$EVENTS\";\n"
            "  case $DEV in *p1) SRC=$FLASH ;; *p6) SRC=$DATA ;; esac;\n"
            "  rmdir \"$DIR\" && ln -s \"$SRC\" \"$DIR\" ;;\n"
            " umount) echo \"umount $1\" >>\"$EVENTS\"; rm \"$1\" && mkdir \"$1\" ;;\n"
            " *) exec %s \"$APPLET\" \"$@\" ;;\n"
            "esac\n" % BUSYBOX
        )
        shim.chmod(0o755)
        (self.run_dir / "mounts").write_text(mounts)
        events = self.run_dir / "events"
        events.write_text("")
        return subprocess.run(
            [BUSYBOX, "sh", str(ROOT / "kernel/rocknix/stock-root/bird-card-update.sh")],
            env=dict(
                os.environ,
                EVENTS=str(events),
                FLASH=str(self.flash),
                DATA=str(self.data),
                BIRD_CARD_BUSYBOX=str(shim),
                BIRD_CARD_RUN=str(self.run_dir),
                BIRD_CARD_APPLY=str(APPLY),
                BIRD_CARD_APPLY_BUSYBOX=BUSYBOX,
                BIRD_CARD_APPLY_DROP_CACHES=str(self.run_dir / "drop_caches"),
                BIRD_CARD_DROP_CACHES=str(self.run_dir / "drop_caches"),
                BIRD_CARD_MOUNTS=str(self.run_dir / "mounts"),
                BIRD_CARD_KMSG=str(self.run_dir / "kmsg"),
            ),
            capture_output=True,
            text=True,
        )

    def test_card_mode_hook_applies_once_and_records_the_result(self) -> None:
        self.assertEqual(self.card_update().returncode, 0)
        self.assertIn("no update pending", (self.run_dir / "kmsg").read_text())
        self.tool("pull", "--mirror", str(self.mirror))
        write(self.mirror / "bird/bird-releases/v6.23/KERNEL", "hooked")
        self.stage()
        # A partition still mounted from before card mode would be stale.
        result = self.card_update("/dev/mmcblk0p1 /flash vfat ro 0 0\n")
        self.assertEqual(result.returncode, 1)
        self.assertNotEqual((self.flash / "bird-releases/v6.23/KERNEL").read_text(), "hooked")
        result = self.card_update()
        self.assertEqual(result.returncode, 0, (self.run_dir / "kmsg").read_text())
        self.assertEqual((self.flash / "bird-releases/v6.23/KERNEL").read_text(), "hooked")
        self.assertFalse((self.data / "Bird/card-update").exists())
        self.assertTrue((self.data / "Bird/card-update.done/plan.tsv").exists())
        self.assertIn("applied\nexit 0", (self.data / "Bird/log/card-update.log").read_text())
        events = (self.run_dir / "events").read_text()
        self.assertIn("mount -t vfat -o rw,noatime /dev/mmcblk0p1", events)
        self.assertIn("mount -t exfat -o rw,noatime /dev/mmcblk0p6", events)
        self.assertTrue((self.run_dir / "card-bird").is_dir())

    def test_free_space_estimate_and_peak_check(self) -> None:
        self.tool("pull", "--mirror", str(self.mirror))
        base = json.loads((self.mirror / "base.json").read_text())
        base["bird_free"] = 3 << 20
        base["bird_cluster"] = 4096
        (self.mirror / "base.json").write_text(json.dumps(base))
        free = int(self.tool("free", "--mirror", str(self.mirror)).stdout)
        self.assertEqual(free, (3 << 20) - (1 << 20))
        # Replacing a 2.5 MB file ends with the same free space but needs room
        # for both copies while staging.
        write(self.mirror / "bird/bird-releases/v6.23/KERNEL", b"k" * (5 << 19))
        base["bird"] = [row if row[0] != "bird-releases/v6.23/KERNEL" else [row[0], "f", 5 << 19, row[3]] for row in base["bird"]]
        (self.mirror / "base.json").write_text(json.dumps(base))
        result = self.tool("stage", "--mirror", str(self.mirror), "--out", str(self.data / "Bird/card-update"), check=False)
        self.assertIn("too small to stage", result.stderr)
        self.assertFalse((self.data / "Bird/card-update").exists())
        self.assertEqual(int(self.tool("free", "--mirror", str(self.mirror)).stdout), (3 << 20) - (1 << 20))

    def test_card_mode_ready_reads_the_booted_initramfs(self) -> None:
        import gzip

        selector = SELECTOR_TEMPLATE.format("dev-current").replace(
            "  APPEND", "  INITRD /bird-releases/dev-current/bird-initramfs.cpio.gz\n  APPEND"
        )
        write(self.flash / "extlinux/extlinux.conf", selector)
        initramfs = self.flash / "bird-releases/dev-current/bird-initramfs.cpio.gz"
        initramfs.write_bytes(gzip.compress(b"070701 ./bird-card-mode.sh"))
        self.tool("pull", "--mirror", str(self.mirror))
        result = self.tool("card-mode-ready", "--mirror", str(self.mirror), check=False)
        self.assertIn("no card-mode updater", result.stderr)
        initramfs.write_bytes(gzip.compress(b"070701 ./bird-card-update.sh"))
        self.tool("pull", "--mirror", str(self.mirror))
        self.tool("card-mode-ready", "--mirror", str(self.mirror))

    def test_stage_refuses_data_changes(self) -> None:
        self.pull()
        write(self.mirror / "data/Bird/boot-state/new", "x")
        result = self.tool("stage", "--mirror", str(self.mirror), "--out", str(self.data / "Bird/card-update"), check=False)
        self.assertIn("BIRD changes only", result.stderr)


@unittest.skipUnless(shutil.which("mkfs.vfat") and shutil.which("mcopy"), "needs dosfstools and mtools")
class DuplicateNames(unittest.TestCase):
    def image(self, directory: pathlib.Path, names) -> pathlib.Path:
        path = directory / "bird.img"
        subprocess.run(["truncate", "-s", "48M", str(path)], check=True)
        subprocess.run(["mkfs.vfat", "-F", "32", "-n", "BIRD", str(path)], check=True, capture_output=True)
        subprocess.run(["mmd", "-i", str(path), "::/bird-releases"], check=True)
        for name in names:
            source = directory / "source"
            source.write_text(name)
            subprocess.run(["mcopy", "-i", str(path), str(source), "::/bird-releases/" + name], check=True)
        return path

    def check(self, image: pathlib.Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(TOOL), "device-check-names", str(image)],
            env=dict(os.environ, BIRD_CARD_HOST_TEST="1"),
            capture_output=True,
            text=True,
        )

    def test_clean_and_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            directory = pathlib.Path(temporary)
            image = self.image(directory, ["bird-media-helper.sh", "bird-media-player.sh"])
            result = self.check(image)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("duplicate short names: 0", result.stdout)
            # Give the second file the first one's short name, as macOS did.
            data = bytearray(image.read_bytes())
            first = data.find(b"BIRD-M~1SH ")
            second = data.find(b"BIRD-M~2SH ")
            self.assertGreater(first, 0)
            self.assertGreater(second, 0)
            data[second:second + 11] = b"BIRD-M~1SH "
            image.write_bytes(bytes(data))
            result = self.check(image)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("DUP", result.stdout)


if __name__ == "__main__":
    unittest.main()
