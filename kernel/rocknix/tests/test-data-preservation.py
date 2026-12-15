#!/usr/bin/env python3
"""Follow owner data through signed offline transitions on a disposable layout A."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
fixtures = runpy.run_path(str(HERE/"test-offline.py"))
u, put = fixtures["u"], fixtures["put"]


# Synthetic bytes only. These are preservation sentinels, not working games,
# account credentials, provider defaults or claims of on-device compatibility.
DATA = {
    "ROMS/GB/同名.gb": b"one",
    "ROMS/GB/Folder/同名.gb": b"two",
    "ROMS/bios/owner.bin": b"bios",
    "ROMS/Ports/Unlisted/user.dat": b"installed",
    "ROMS/savestates/gb/Old.state.auto": b"legacy",
    "ROMS/screenshots/owner.png": b"image",
    "Saves/GB/同名.gb/同名.srm": b"sram",
    "States/gambatte/GB/同名.gb/同名.state1": b"slot",
    "Bird/state/save-profile": b"bird-saves-v1\n",
    "Bird/state/favorites.txt": b"/storage/roms/GB/Unavailable.gb\n",
    "Bird/state/recent.txt": b"/storage/roms/GB/Old.gb\n",
    "Bird/state/battery-policy": b"preference",
    "Bird/library/moves.tsv": b"move",
    "Bird/Themes/Owner/art.png": b"personal",
    "Bird/Config/user-language.txt": b"custom translation",
    "Bird/Config/my-selection.json": b'["music"]',
    "MEDIA/READ/Book.epub": b"book",
    "MEDIA/READ/Book.sdr/metadata.epub.lua": b"page 16",
    "MEDIA/LISTEN/Track.flac": b"audio",
    "MEDIA/WATCH/Clip.mkv": b"video",
    "Unknown/.bird-write": b"not updater scratch",
}

STORAGE = {
    ".config/system/configs/system.cfg": b"unknown.option=keep\n",
    ".config/system/configs/system.cfg.backup": b"older settings",
    ".config/retroarch/retroarch.cfg": b"accessibility_enable = true\n",
    ".config/retroarch/config/Gambatte/Gambatte.opt": b"option",
    "remappings/Gambatte/Gambatte.rmp": b"pad",
    ".config/PortMaster/release/PortMaster.zip": b"modified provider file",
    ".config/koreader/settings.reader.lua": b"reader settings",
    ".config/ppsspp/assets/lang/owner.ini": b"custom dictionary",
    "playlists/owner-history.lpl": b"history",
    ".local/state/mpv/watch_later/bookmark": b"start=42\n",
    ".cache/iwd/fixture": b"synthetic network",
    ".cache/bluetooth/fixture": b"synthetic pairing",
    ".cache/bird-usb/fixture": b"synthetic identity",
    ".unknown/profile": b"unmanaged",
}


class Preservation(fixtures["UpdateFixture"]):
    @contextmanager
    def user_storage(self):
        # Replace only the fixture's sparse sentinel while the test is running.
        # No vendor defaults, device mount or previously booted STORAGE needed.
        if not all(shutil.which(name) for name in ("e2fsck", "mke2fs", "debugfs")):
            print("skip - ext4 migration needs e2fsprogs; using sparse STORAGE sentinel")
            yield
            return
        root = self.data.parent
        tree, source, output = root/"profile", root/"source.ext4", root/"new.ext4"
        for name, value in STORAGE.items():
            put(tree, name, value)
        subprocess.run(["mke2fs", "-q", "-t", "ext4", "-b", "4096", "-d", tree, source, "65536"],
                       check=True)
        before = u.record(source)
        report = subprocess.check_output([sys.executable, "-B", HERE.parent/"storage_migrate.py",
                                          source, output])
        self.assertIn(b"Reclaimed files 0\n", report)
        self.assertEqual(u.record(source), before)
        self.assertEqual(u.record(output), before)  # No eligible deletion anywhere.
        installed, spare = self.data/u.STORAGE, root/"sparse"
        installed.rename(spare)
        try:
            output.rename(installed)
            yield
            # A whole-image digest catches changes outside this list. Read
            # back each original value to test the migration itself too.
            for name, value in STORAGE.items():
                data = subprocess.check_output(["debugfs", "-R", "cat /"+name, installed],
                                               stderr=subprocess.DEVNULL)
                self.assertEqual(data, value, name)
        finally:
            spare.replace(installed)

    def test_user_data_through_removal_and_restoration(self):
        expected = dict(DATA)
        for name, value in expected.items():
            put(self.data, name, value)
        with self.user_storage():
            storage = self.data/u.STORAGE
            original = u.record(storage)

            def preserved(release, options):
                active = u.current(self.flash, self.data)
                self.assertEqual(active["release"], release)
                self.assertEqual(active["options"], u.resolve(options)[0])
                self.assertEqual(u.record(storage), original)
                for name, value in expected.items():
                    self.assertEqual((self.data/name).read_bytes(), value, name)

            storage.rename(self.data.parent/"absent")
            with self.assertRaises(ValueError):
                u.install(*self.args)
            (self.data.parent/"absent").rename(storage)
            preserved("v1", ["music"])

            def stop(point):
                if point == boundary:
                    name = "MEDIA/READ/Book.sdr/metadata.epub.lua"
                    expected[name] += b" "+point.encode()
                    put(self.data, name, expected[name])
                    raise InterruptedError

            for boundary in ("file", "runtime", "verified"):
                with self.assertRaises(InterruptedError):
                    u.install(*self.args, checkpoint=stop)
                preserved("v1", ["music"])
            u.install(*self.args)
            games = ["portmaster", "sys-gb"]
            preserved("v2", games)
            u.revert(*self.args)
            preserved("v1", ["music"])
            u.install(*self.args)
            u.install(*self.args, accept=True)
            runtime = u.paths(self.flash, self.data, "v2")[1]
            (runtime/u.SYSTEM).write_bytes(b"damaged")
            u.restore(*self.args, "v2")
            preserved("v2", games)

            # New signed sets remove all providers, then restore the games
            # and music together. Only disposable triples are admitted here.
            for version, options in (("v200", []), ("v201", games+["music"])):
                bundle = self.data.parent/version
                boot, runtime = bundle/"boot", bundle/"runtime"
                fixtures["fixture"](boot, runtime, version, options)
                u.PAIRINGS.add(tuple(u.record(file)[1] for file in
                                     (boot/"KERNEL", boot/"dtb.img", runtime/u.SYSTEM)))
                u.sign(self.flash, self.data, bundle, self.key)
                args = self.flash, self.data, bundle, self.pub
                u.install(*args)
                u.install(*args, accept=True)
                u.install(*args, accept=True)
                preserved(version, options)


if __name__ == "__main__":
    unittest.main()
