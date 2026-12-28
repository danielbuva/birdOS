#!/usr/bin/env python3
"""Exercise a confirmed move with duplicate basenames and unavailable content."""
import errno
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROVISION = Path(__file__).resolve().parents[1]/"provision"
sys.path.insert(0, str(PROVISION))
from relocate import relocate, digest
from import_save import import_save


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class Relocation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = "GB/One/Before.gb"
        self.new = "GB/Two/鳥 & #2's.gb"
        self.args = self.root, self.old, self.new
        self.state = self.root/"Bird/state"
        put(self.state/"save-profile", b"bird-saves-v1\n")
        put(self.root/"ROMS"/self.new, b"new location")
        self.missing = b"/storage/roms/GB/Card2/Before.gb\n"
        self.before = b"/storage/roms/"+self.old.encode()
        self.after = b"/storage/roms/"+self.new.encode()
        put(self.state/"favorites.txt", self.before+b"\r\n"+self.missing)
        put(self.state/"recent.txt", self.before+b"\n")
        self.save = self.root/"Saves"/self.old/"Before.srm"
        self.dest = self.root/"Saves"/self.new/"鳥 & #2's.srm"
        put(self.save, b"save")
        put(self.root/"States/gambatte"/self.old/"Before.state.auto", b"state")

    def test_resume(self):
        plan = relocate(*self.args)
        self.assertEqual(len(plan), 4)
        self.assertFalse(self.dest.exists())
        def interrupt(step):
            if step == stop:
                raise InterruptedError
        for stop in ("copy", "copy", "reference", "reference"):
            self.assertRaises(InterruptedError, relocate, *self.args, apply=True, checkpoint=interrupt)
            self.assertEqual(self.save.read_bytes(), b"save")
        relocate(*self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"save")
        self.assertEqual((self.root/"States/gambatte"/self.new/"鳥 & #2's.state.auto").read_bytes(), b"state")
        self.assertEqual((self.state/"favorites.txt").read_bytes(), self.after+b"\r\n"+self.missing)
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.after+b"\n")
        self.assertEqual(relocate(*self.args, apply=True), [])

    def test_what_a_game_keeps_to_go_back_to(self):
        for folder, leaf in (("Saves/gambatte_p2", ".srm.before-1"), ("Saves/gambatte_p2", ".srm.was-4"),
                             ("States/gambatte", ".state.unload"), ("States/gambatte", ".state.left")):
            put(self.root/folder/self.old/("Before" + leaf), leaf.encode())
        relocate(self.root, self.old, self.new, apply=True)
        self.assertEqual((self.root/"Saves/gambatte_p2"/self.new/"鳥 & #2's.srm.before-1").read_bytes(), b".srm.before-1")
        self.assertEqual((self.root/"States/gambatte"/self.new/"鳥 & #2's.state.left").read_bytes(), b".state.left")

    def test_other_players(self):
        theirs = self.root/"Bird/players/2"
        put(theirs/"Saves"/self.old/"Before.srm", b"theirs")
        put(theirs/"States/gambatte"/self.old/"Before.state", b"their state")
        put(theirs/"recent.txt", b"\n/storage/roms/"+self.old.encode()+b"\n")
        relocate(*self.args, apply=True)
        self.assertEqual((theirs/"Saves"/self.new/"鳥 & #2's.srm").read_bytes(), b"theirs")
        self.assertEqual((theirs/"States/gambatte"/self.new/"鳥 & #2's.state").read_bytes(), b"their state")
        self.assertEqual((theirs/"recent.txt").read_text(), "\n/storage/roms/"+self.new+"\n")
        self.assertNotEqual(self.dest.read_bytes(), b"theirs")

    def test_conflict(self):
        put(self.dest, b"another game")
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"another game")
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")

    def test_missing_and_links(self):
        for name in ("GB/Card2/Missing.gb", "GB/../Before.gb", "GB/A\nB.gb", "NES/Before.gb"):
            self.assertRaises(ValueError, relocate, self.root, self.old, name, apply=True)
        (self.root/"Saves/GB/Two").symlink_to(self.state)
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertFalse((self.state/"鳥 & #2's.gb").exists())

    def test_ambiguous(self):
        put(self.root/"ROMS"/self.old, b"both present")
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertFalse(self.dest.exists())

    def test_managed_pair(self):
        core = self.root/"gambatte_libretro.so"
        info = core.with_suffix(".info")
        put(core, b"provider")
        put(info, b"metadata")
        pins = dict(core_file=core, core_sha=digest(core).hex(), info_sha=digest(info).hex())
        owner, older = "gambatte_p2", "gambatte_p1_" + pins["core_sha"] + "_" + pins["info_sha"]
        source = self.root/"legacy/鳥 & #2's.srm"
        put(source, b"battery")
        rom = self.root/"ROMS"/self.new
        args = self.root, self.new, source, digest(rom).hex(), digest(source).hex()
        target = import_save(*args, **pins)
        self.assertEqual(target, self.root/"Saves"/owner/self.new/source.name)
        self.assertRaises(ValueError, import_save, *args, **pins, apply=True,
                          checkpoint=lambda: put(info, b"other"))
        self.assertFalse(target.exists())
        put(info, b"metadata")
        self.assertEqual(import_save(*args, **pins, apply=True).read_bytes(), b"battery")
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        for suffix in (".flash", ".dsv"):
            private = source.with_suffix(suffix)
            put(private, b"cartridge")
            self.assertRaisesRegex(ValueError, "core for this save", import_save, self.root, self.new, private,
                                   digest(rom).hex(), digest(private).hex(), **pins, apply=True)
        put(self.root/"Saves"/owner/self.old/"Before.srm", b"battery")
        put(self.root/"Saves"/older/self.old/"Before.srm", b"earlier")
        put(self.root/"States"/(owner + "_s1")/self.old/"Before.state1", b"manual")
        relocate(*self.args, apply=True)
        self.assertEqual((self.root/"States"/(owner + "_s1")/self.new/"鳥 & #2's.state1").read_bytes(), b"manual")
        self.assertEqual((self.root/"Saves"/older/self.new/"鳥 & #2's.srm").read_bytes(), b"earlier")
        self.assertEqual(self.dest.read_bytes(), b"save")
        self.assertEqual(target.read_bytes(), b"battery")

    def test_desmume_backup(self):
        title = "NDS/Shelf/Move.nds"
        rom = self.root/"ROMS"/title
        source = self.root/"legacy/Move.dsv"
        core = self.root/"desmume_libretro.so"
        info = core.with_suffix(".info")
        for path, contents in ((rom, b"game"), (source, b"backup"), (core, b"provider"), (info, b"info")):
            put(path, contents)
        args = self.root, title, source, digest(rom).hex(), digest(source).hex()
        pins = dict(core_file=core, core_sha=digest(core).hex(), info_sha=digest(info).hex())
        target = import_save(*args, **pins, apply=True)
        owner = "desmume_p2"
        self.assertEqual(target, self.root/"Saves"/owner/title/source.name)
        self.assertEqual(target.read_bytes(), b"backup")
        put(target, b"later")
        self.assertRaisesRegex(ValueError, "conflict", import_save, *args, **pins, apply=True)
        self.assertEqual((source.read_bytes(), target.read_bytes()), (b"backup", b"later"))

    def test_import_snapshot(self):
        old = self.root/"legacy/鳥 & #2's.state.auto"
        core = self.root/"gambatte_libretro.so"
        put(old, b"snapshot")
        put(core, b"provider")
        rom = self.root/"ROMS"/self.new
        args = self.root, self.new, old, digest(rom).hex(), digest(old).hex()
        extra = dict(core_file=core, core_sha=digest(core).hex())
        target = import_save(*args, **extra)
        self.assertFalse(target.exists())
        self.assertRaises(ValueError, import_save, *args, apply=True)
        put(core, b"different")
        self.assertRaises(ValueError, import_save, *args, **extra, apply=True)
        put(core, b"provider")
        def interrupt():
            raise InterruptedError
        self.assertRaises(InterruptedError, import_save, *args, **extra, apply=True, checkpoint=interrupt)
        self.assertFalse(target.exists())
        for _ in range(2):
            self.assertEqual(import_save(*args, **extra, apply=True),
                             self.root/"States/gambatte"/self.new/old.name)
        self.assertEqual(target.read_bytes(), old.read_bytes())
        put(target, b"newer")
        self.assertRaises(ValueError, import_save, *args, **extra, apply=True)
        self.assertEqual(target.read_bytes(), b"newer")
        self.assertEqual(old.read_bytes(), b"snapshot")

    def test_import_sidecar(self):
        old = self.root/"legacy/鳥 & #2's.srm"
        put(old, b"sram")
        rom = self.root/"ROMS"/self.new
        args = self.root, self.new, old, digest(rom).hex(), digest(old).hex()
        put(rom, b"unrelated game")
        self.assertRaises(ValueError, import_save, *args, apply=True)
        put(rom, b"new location")
        put(old, b"truncated")
        self.assertRaises(ValueError, import_save, *args, apply=True)
        put(old, b"sram")
        self.assertEqual(import_save(*args, apply=True), self.dest)
        self.assertEqual(self.dest.read_bytes(), b"sram")

    def test_unknown_or_misplaced_save_is_never_reclassified(self):
        for leaf in ("Before.cloud", "Before.state", "Before.srm.bak", "Other.srm"):
            with self.subTest(leaf=leaf):
                unknown = self.save.parent/leaf
                put(unknown, b"keep")
                self.assertRaises(ValueError, relocate, *self.args, apply=True)
                self.assertEqual(unknown.read_bytes(), b"keep")
                self.assertFalse(self.dest.exists())
                unknown.unlink()

    def test_unrelated_destination_and_missing_storage(self):
        orphan = self.root/"States/other"/self.new/"鳥 & #2's.state"
        put(orphan, b"independent progress")
        self.assertRaisesRegex(ValueError, "conflict", relocate, *self.args, apply=True)
        self.assertEqual(orphan.read_bytes(), b"independent progress")
        for name in ("States", "Saves", "ROMS"):
            path = self.root/name
            unavailable = self.root/"offline"
            path.rename(unavailable)
            self.assertRaises(ValueError, relocate, *self.args, apply=True)
            self.assertFalse(path.exists())
            unavailable.rename(path)
        self.assertFalse(self.dest.exists())
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")

    def test_user_changed_favorites_during_copy(self):
        favorite = self.state/"favorites.txt"
        edited = self.before+b"\n"+self.missing+b"newest\n"
        def edit(stage):
            if stage == "copy":
                put(favorite, edited)
        self.assertRaises(ValueError, relocate, *self.args, apply=True, checkpoint=edit)
        self.assertEqual(favorite.read_bytes(), edited)
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")
        relocate(*self.args, apply=True)
        self.assertEqual(favorite.read_bytes(), self.after+b"\n"+self.missing+b"newest\n")

    def test_user_changed_recent_between_publications(self):
        recent = self.state/"recent.txt"
        def edit(stage):
            if stage == "reference":
                put(recent, self.missing)
        self.assertRaises(ValueError, relocate, *self.args, apply=True, checkpoint=edit)
        self.assertEqual(recent.read_bytes(), self.missing)
        self.assertEqual(relocate(*self.args, apply=True), [])

    def test_source_changed_after_copy(self):
        def play(stage):
            if stage == "copy":
                put(self.save, b"newer save")
        self.assertRaisesRegex(ValueError, "conflict", relocate, *self.args, apply=True, checkpoint=play)
        self.assertRaises(ValueError, relocate, *self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"save")
        self.assertEqual(self.save.read_bytes(), b"newer save")
        self.assertEqual((self.state/"favorites.txt").read_bytes(), self.before+b"\r\n"+self.missing)

    def test_game_replaced_between_copies(self):
        def replace(stage):
            if stage == "copy":
                put(self.root/"ROMS"/self.new, b"unrelated game")
        self.assertRaisesRegex(ValueError, "game changed", relocate, *self.args,
                               apply=True, checkpoint=replace)
        self.assertFalse((self.root/"States/gambatte"/self.new).exists())
        self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")

    def test_repeated_write_failures(self):
        for operation, error in (("shutil.copyfileobj", errno.ENOSPC), ("os.replace", errno.EROFS)):
            with patch("relocate."+operation, side_effect=OSError(error, "write failure")):
                for _ in range(2):
                    with self.assertRaises(OSError) as caught:
                        relocate(*self.args, apply=True)
                    self.assertEqual(caught.exception.errno, error)
                    self.assertEqual(self.save.read_bytes(), b"save")
                    self.assertEqual((self.state/"recent.txt").read_bytes(), self.before+b"\n")
                    self.assertEqual(list(self.root.rglob(".bird-*")), [])
        relocate(*self.args, apply=True)
        self.assertEqual(self.dest.read_bytes(), b"save")

    def test_failed_copy_and_list_flush_must_retry(self):
        def fail(directory):
            if directory == pending:
                raise OSError(errno.EIO, "flush")
        for pending in (self.dest.parent.parent, self.state):
            with patch("relocate.sync", side_effect=fail):
                # First publication can already be visible after a failed
                # sync; the next attempt must not mistake this for durability.
                for _ in range(3):
                    self.assertRaisesRegex(OSError, "flush", relocate, *self.args, apply=True)
                    relocate(*self.args)  # preview needs no write or flush
                    self.assertEqual(self.dest.read_bytes(), b"save")
        self.assertEqual(relocate(*self.args, apply=True), [])

    def test_import_flush_must_retry(self):
        backup = self.root/"legacy/鳥 & #2's.rtc"
        put(backup, b"clock")
        args = self.root, self.new, backup, digest(self.root/"ROMS"/self.new).hex(), digest(backup).hex()
        with patch("relocate.sync", side_effect=OSError(errno.EIO, "flush")):
            for _ in range(2):
                self.assertRaisesRegex(OSError, "flush", import_save, *args, apply=True)
                self.assertEqual(import_save(*args).read_bytes(), b"clock")
        self.assertEqual(import_save(*args, apply=True).read_bytes(), b"clock")

    def test_inputs_change_during_import(self):
        backup = self.root/"legacy/鳥 & #2's.state3"
        core = self.root/"gambatte_libretro.so"
        rom = self.root/"ROMS"/self.new
        put(backup, b"state")
        put(core, b"provider")
        args = self.root, self.new, backup, digest(rom).hex(), digest(backup).hex()
        extra = dict(core_file=core, core_sha=digest(core).hex())
        target = import_save(*args, **extra)
        for path in (backup, core, rom, self.state/"save-profile"):
            with self.subTest(path=path):
                original = path.read_bytes()
                self.assertRaises(ValueError, import_save, *args, **extra, apply=True,
                                  checkpoint=lambda: put(path, b"changed"))
                self.assertFalse(target.exists())
                self.assertEqual(path.read_bytes(), b"changed")
                put(path, original)
        def damage_copy():
            staged, = self.root.rglob(".bird-import-*")
            staged.write_bytes(b"damaged")
        self.assertRaisesRegex(ValueError, "copy failed", import_save, *args, **extra,
                               apply=True, checkpoint=damage_copy)
        self.assertFalse(target.exists())
        self.assertRaises(ValueError, import_save, *args, **extra, apply=True,
                          checkpoint=lambda: put(target, b"other progress"))
        self.assertEqual(target.read_bytes(), b"other progress")

    def test_exit_at_rename_does_not_leave_a_second_scratch_entry(self):
        # Stop the worker between rename and the first directory fsync,
        # before a Python cleanup handler could remove a staging wrapper.
        def stop_after_publish(command, *args):
            script = ("import os,sys,runpy,pathlib; rename=pathlib.Path.rename; "
                      "pathlib.Path.rename=lambda *a: (rename(*a),os._exit(92)); "
                      "sys.argv=sys.argv[1:]; runpy.run_path(sys.argv[0],run_name='__main__')")
            result = subprocess.run([sys.executable, "-B", "-c", script, command, *args, "--apply"],
                                    cwd=PROVISION)
            self.assertEqual(result.returncode, 92)
            self.assertEqual(list(self.root.rglob(".bird-*")), [])
            subprocess.check_output([sys.executable, "-B", PROVISION/command, *args, "--apply"])

        stop_after_publish("relocate.py", *self.args)
        self.assertEqual(self.dest.read_bytes(), self.save.read_bytes())
        backup = self.root/"legacy/鳥 & #2's.rtc"
        put(backup, b"clock")
        stop_after_publish("import_save.py", self.root, self.new, backup,
                           digest(self.root/"ROMS"/self.new).hex(), digest(backup).hex())
        self.assertEqual((self.dest.parent/backup.name).read_bytes(), b"clock")

    def test_legacy_import_and_rename_cli(self):
        current, previous = (self.root/"ROMS"/title for title in (self.new, self.old))
        previous.parent.mkdir(parents=True)
        current.rename(previous)
        core = self.root/"gambatte_libretro.so"
        put(core, b"provider")
        for suffix in (".rtc", ".state", ".state03"):
            backup = self.root/"legacy"/("Before"+suffix)
            put(backup, suffix.encode())
            cmd = [sys.executable, "-B", PROVISION/"import_save.py", self.root, self.old,
                   backup, digest(previous).hex(), digest(backup).hex()]
            group = "Saves"
            if suffix.startswith(".state"):
                group = "States/gambatte"
                cmd += ["--core-file", core, "--core-sha", digest(core).hex()]
            target = self.root/group/self.old/backup.name
            self.assertEqual(subprocess.check_output(cmd).decode().strip(), str(target))
            self.assertFalse(target.exists())
            if suffix == ".rtc":
                # Real process exit after a complete copy but before publication.
                script = ("from import_save import import_save; import os,sys; from pathlib import Path; "
                          "import_save(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),*sys.argv[4:],"
                          "apply=True,checkpoint=lambda:os._exit(91))")
                result = subprocess.run([sys.executable, "-B", "-c", script, *cmd[3:]], cwd=PROVISION)
                self.assertEqual(result.returncode, 91)
                self.assertFalse(target.exists())
            for _ in range(2):
                subprocess.check_output(cmd+["--apply"])
                self.assertEqual(target.read_bytes(), backup.read_bytes())
        previous.rename(current)
        cmd = [sys.executable, "-B", PROVISION/"relocate.py", *self.args]
        preview = subprocess.check_output(cmd)
        self.assertFalse(self.dest.exists())
        self.assertEqual(subprocess.check_output(cmd+["--apply"]), preview)
        self.assertEqual(subprocess.check_output(cmd+["--apply"]), b"")
        for suffix in (".rtc", ".state", ".state03"):
            group = "Saves" if suffix == ".rtc" else "States/gambatte"
            before = self.root/group/self.old/("Before"+suffix)
            after = self.root/group/self.new/("鳥 & #2's"+suffix)
            self.assertEqual(before.read_bytes(), suffix.encode())
            self.assertEqual(after.read_bytes(), before.read_bytes())


if __name__ == "__main__":
    unittest.main()
