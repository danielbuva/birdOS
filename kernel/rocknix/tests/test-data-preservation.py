#!/usr/bin/env python3
"""Follow owner data through signed offline transitions on a disposable layout A."""
from contextlib import closing, contextmanager
import copy
import json
import os
from pathlib import Path
import runpy
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
fixtures = runpy.run_path(str(HERE/"test-offline.py"))
u, put = fixtures["u"], fixtures["put"]
import trial_data
from trial_fixture import save_script, seed_data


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
    ".config/mpv/input.conf": b"SPACE seek 66\n",
    ".config/mpv/mpv.conf": b"[owner]\nvolume=73",
    ".config/mpv/watch_later/" + "A" * 32: b"start=33\naid=no\nfuture=keep\n",
    ".local/state/mpv/watch_later/bookmark": b"start=42\n",
    ".local/state/mpv/bird-positions/" + "A" * 32: b"bird-mpv-1 17.500000 0\n",
    ".local/state/mpv/bird-positions/" + "B" * 32: b"bird-mpv-1 0.000000 0\n",
    ".cache/iwd/fixture": b"synthetic network",
    ".cache/bluetooth/fixture": b"synthetic pairing",
    ".cache/bird-usb/fixture": b"synthetic identity",
    ".unknown/profile": b"unmanaged",
}


class Preservation(fixtures["UpdateFixture"]):
    @contextmanager
    def user_storage(self, expected=None):
        # Replace only the fixture's sparse sentinel while the test is running.
        # No vendor defaults, device mount or previously booted STORAGE needed.
        if not all(shutil.which(name) for name in ("e2fsck", "mke2fs", "debugfs")):
            print("skip - ext4 migration needs e2fsprogs; using sparse STORAGE sentinel")
            yield
            return
        expected = STORAGE if expected is None else expected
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
            yield tree
            # A whole-image digest catches changes outside this list. Read
            # back each original value to test the migration itself too.
            for name, value in expected.items():
                data = subprocess.check_output(["debugfs", "-R", "cat /"+name, installed],
                                               stderr=subprocess.DEVNULL)
                self.assertEqual(data, value, name)
        finally:
            spare.replace(installed)

    def test_review_pin_and_common_writable_profile(self):
        seed_data(self.data)
        meta = u.verify(self.bundle, self.pub)
        approved = trial_data.approval(meta)
        self.assertEqual(trial_data.check(self.data, meta), approved)
        # The same release name and epoch cannot transfer approval to new bytes.
        for side in ("base", "target"):
            for part, path in (("boot", "bird/run-content.sh"), ("runtime", u.SYSTEM)):
                altered = copy.deepcopy(meta)
                altered[side][part][path][1] = "a"*64
                self.assertNotEqual(trial_data.approval(altered), approved)
        for field, value in (("state", 2), ("state", True), ("packs", 1.0),
                             ("layout", "bird-layout-v1-control")):
            with patch.dict(meta["contract"], {field: value}), self.assertRaises(ValueError):
                trial_data.check(self.data, meta)
        for name in ("ROMS", "MEDIA", "Saves", "States", "Bird/state", u.STORAGE):
            path, absent = self.data/name, self.data.parent/"absent"
            path.rename(absent)
            with self.assertRaises((OSError, ValueError)):
                trial_data.check(self.data, meta)
            self.assertFalse(path.exists())
            absent.rename(path)
        for name in ("Bird/layout", "Bird/state/save-profile", "Bird/namespace-v1.tsv"):
            path = self.data/name
            original = path.read_bytes()
            path.write_bytes(original + b"future")
            with self.assertRaisesRegex(ValueError, "marker"):
                trial_data.check(self.data, meta)
            self.assertEqual(path.read_bytes(), original + b"future")
            path.write_bytes(original)
        with patch.object(os, "access", return_value=False), self.assertRaises(ValueError):
            trial_data.check(self.data, meta)

    def test_profile_requires_the_actual_mounted_image(self):
        with tempfile.TemporaryDirectory() as root:
            storage = Path(root).resolve()
            settings = ".config/system/configs/system.cfg"
            for name in (settings, ".config/retroarch/retroarch.cfg",
                         ".config/retroarch/retroarch-core-options.cfg"):
                put(storage, name, b"setting")
            put(storage, ".configured", b"")
            put(storage, ".bird-storage", b"bird-storage-v1\n")
            trial_data._profile_health(storage)
            # A directory with all the files is not the mounted exFAT +
            # loop-backed ext4 pair. Check real mounts separately in QEMU.
            with self.assertRaises((OSError, ValueError)):
                trial_data.check_mounted(storage, data=self.data)
            dev = storage.stat().st_dev
            number = f"{os.major(dev)}:{os.minor(dev)}"
            row = ["5", "2", number, "/", str(storage), "rw", "-", "ext4", "/dev/loop1", "rw"]
            self.assertEqual(trial_data._mount(storage, "ext4", [row]), number)
            with self.assertRaises(ValueError):
                trial_data._mount(storage, "ext4", [row, row])
            for index, invalid in ((2, "wrong"), (3, "/dir"), (5, "ro"), (7, "tmpfs"), (9, "ro")):
                changed = row.copy()
                changed[index] = invalid
                with self.assertRaises(ValueError):
                    trial_data._mount(storage, "ext4", [changed])
            for blocks, inodes in ((0, 1), (1, 0)):
                space = SimpleNamespace(f_bavail=blocks, f_favail=inodes)
                with patch.object(os, "statvfs", return_value=space), self.assertRaisesRegex(
                        ValueError, "exhausted"):
                    trial_data._profile_health(storage)
            put(storage, ".bird-storage", b"bird-storage-v2\n")
            with self.assertRaisesRegex(ValueError, "schema"):
                trial_data._profile_health(storage)
            put(storage, ".bird-storage", b"bird-storage-v1\n")
            put(storage, settings, b"")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                trial_data._profile_health(storage)

    def test_edits_survive_failed_activation_and_retry(self):
        # A second signed edge changes routes, retaining the very same
        # Gambatte pack. This is not an assertion about a different core.
        seed_data(self.data)
        u.install(*self.args)
        u.install(*self.args, accept=True)
        old = u.paths(self.flash, self.data, "v2")
        bundle = self.data.parent/"v3"
        boot, runtime = bundle/"boot", bundle/"runtime"
        fixtures["fixture"](boot, runtime, "v3", ["sys-gb", "sys-gbc"])
        core = "packs/core-gambatte.birdpack"
        shutil.copyfile(old[1]/core, runtime/core)
        u.PAIRINGS.add(tuple(u.record(f)[1] for f in (boot/"KERNEL", boot/"dtb.img", runtime/u.SYSTEM)))
        u.sign(self.flash, self.data, bundle, self.key)
        args = self.flash, self.data, bundle, self.pub
        meta = u.verify(bundle, self.pub)
        self.assertEqual(meta["base"]["runtime"][core], meta["target"]["runtime"][core])
        approved = trial_data.approval(meta)
        self.assertEqual(trial_data.check(self.data, meta), approved)
        profile = dict(STORAGE)
        # The visible export belongs to the user, not to the signed release
        # inventory. An OTA must not regenerate or roll it back.
        card_config = self.flash/"bird-config.json"
        plan = {"schema": 1, "release": "v2", "preset": "ultra-minimal",
                "options": ["sys-gb"], "packs": ["core-gambatte"],
                "background": "bird-theme", "backgroundColor": "#123456", "menu": "list"}

        def save_card_plan():
            raw = (json.dumps(plan, indent=2) + "\n").encode()
            card_config.write_bytes(raw)
            return raw

        config_bytes = save_card_plan()

        def connect():
            return closing(sqlite3.connect(self.data/"book.db"))

        with self.user_storage(profile) as tree:
            # Exercise a real transaction with a shared schema. The database
            # is a disposable compatibility case, not an application ABI.
            with connect() as db, db:
                db.execute("CREATE TABLE book(page INTEGER, owner TEXT)")
                db.execute("INSERT INTO book VALUES (1,'preserve')")
                db.execute("PRAGMA user_version=1")
            u.install(*args)
            self.assertEqual(u.current(self.flash, self.data), meta["target"])
            self.assertEqual(card_config.read_bytes(), config_bytes)
            plan.update(options=["sys-gb", "sys-gbc"], backgroundColor="#654321")
            config_bytes = save_card_plan()
            if tree:
                self.edit_settings(tree, profile)
            storage = u.record(self.data/u.STORAGE)
            subprocess.run(["bash", "-ec", save_script(), "fixture", self.data, "trial", "snapshot"],
                           check=True)
            expected = {
                "Saves/GB/Trial.gb/Trial.srm": b"trial",
                "States/gambatte/GB/Trial.gb/Trial.state.auto": b"snapshot",
                "Bird/state/favorites.txt": b"/storage/roms/GB/Trial.gb\n",
                "Unknown/.bird-write": b"owner file created during trial",
            }
            for name in ("Bird/state/favorites.txt", "Unknown/.bird-write"):
                put(self.data, name, expected[name])
            with connect() as db, db:
                db.execute("UPDATE book SET page=16")

            def preserved(side, page):
                self.assertEqual(trial_data.check(self.data, meta), approved)
                self.assertEqual(u.current(self.flash, self.data), meta[side])
                self.assertEqual(card_config.read_bytes(), config_bytes)
                self.assertEqual(u.record(self.data/u.STORAGE), storage)
                for name, value in expected.items():
                    self.assertEqual((self.data/name).read_bytes(), value)
                with connect() as db:
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (1,))
                    self.assertEqual(db.execute("SELECT * FROM book").fetchall(), [(page, "preserve")])

            u.revert(*args)
            preserved("base", 16)
            # More owner edits while back on the old OS. A snapshot restore
            # in either direction would be wrong.
            name = "Saves/GB/Trial.gb/Trial.srm"
            expected[name] = b"further progress"
            put(self.data, name, expected[name])
            with connect() as db, db:
                db.execute("UPDATE book SET page=42")
            with self.assertRaisesRegex(ValueError, "capacity"):
                u.install(*args, capacity=lambda root: 0)
            preserved("base", 42)
            u.install(*args)
            preserved("target", 42)

            def cut(step):
                if step == "cleanup":
                    raise InterruptedError

            with self.assertRaises(InterruptedError):
                u.install(*args, accept=True, checkpoint=cut)
            preserved("target", 42)
            u.install(*args, accept=True)
            self.assertFalse(any(p.exists() for p in old))
            preserved("target", 42)

    def edit_settings(self, tree, expected):
        # Run the actual shutdown checkpoint against private directory
        # substitutions, then put both edited records in the ext4 profile.
        config = ".config/system/configs/system.cfg"
        put(tree, config, b"unknown.option=keep\naudio.volume=61\n")
        script = (HERE.parent/"stock-root/bird-save-config.sh").read_text()
        script = script.replace("=/storage/", "="+shlex.quote(str(tree))+"/")
        # Match the shutdown fixture on hosts without a Linux /proc.
        clock = tree.parent / "uptime"
        clock.write_text("12.34 5.67\n")
        script = script.replace("/proc/uptime", shlex.quote(str(clock)))
        subprocess.run(["sh", "-c", script], check=True)
        self.assertEqual((tree/config).read_bytes(), (tree/(config+".backup")).read_bytes())
        commands = []
        for name in (config, config+".backup"):
            expected[name] = (tree/name).read_bytes()
            commands.extend([f"rm /{name}", f"write {name} /{name}"])
        image = self.data/u.STORAGE
        result = subprocess.run(["debugfs", "-w", "-f", "-", image], check=True,
                                cwd=tree, text=True, input="\n".join(commands)+"\n", capture_output=True)
        self.assertFalse(result.stderr.splitlines()[1:], result.stderr)
        subprocess.run(["e2fsck", "-fn", image], check=True, stdout=subprocess.DEVNULL)

    def test_user_data_through_removal_and_restoration(self):
        expected = dict(DATA)
        # Source frontend provider IDs are two 64-digit digests. Retain
        # separate save namespaces even when the core/title name is reused.
        old = "a" * 64 + "_" + "b" * 64
        new = "c" * 64 + "_" + "d" * 64
        nested = f"Saves/mame2003_plus_p1_{new}/MAME/Galaga.zip/mame2003-plus/hi/Galaga.hi"
        state = f"States/mame2003_plus_p1_{old}/MAME/Galaga.zip/Galaga.state"
        cards = "ROMS/bios/dc/vmu_save_B1.bin"
        expected.update({
            f"Saves/mame2003_plus_p1_{old}/MAME/Galaga.zip/mame2003-plus/hi/Galaga.hi": b"old provider",
            nested: b"second provider",
            state + ".auto": b"opaque state with generation evidence",
            state + "1": b"displaced automatic state",
            cards: b"shared Dreamcast progress",
        })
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
            for name in (nested, cards):
                expected[name] += b" after provisional activation"
                put(self.data, name, expected[name])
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
