#!/usr/bin/env python3
"""Translations and hacks, the screen (apps/patches): a game is known by its content,
from a plain file, a zip or a disc, and nothing is changed. Needs Linux and a compiler.
SHOTS=FOLDER keeps a picture of each screen."""
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "apps/kit"))
from try_app import App  # noqa: E402

CC = shutil.which("clang") or shutil.which("gcc")
SHOTS = os.environ.get("SHOTS")


class Screen(unittest.TestCase):
    def setUp(self):
        self.work = pathlib.Path(tempfile.mkdtemp(prefix="bird-patches-"))
        self.addCleanup(shutil.rmtree, self.work)
        self.roms = self.work / "roms"
        (self.roms / "GBA").mkdir(parents=True)
        # A full read, then a complete word and seven trailing bytes.
        game = random.Random(1).randbytes((1 << 18) + 15)
        self.game = self.roms / "GBA/Cave Quest (Japan).gba"
        self.game.write_bytes(game)
        line = [f"{zlib.crc32(game):08x}", str(len(game)), "GBA", "ENGLISH TRANSLATION",
                "by Somebody version (1.0)", "romhacking.net/translations/1234/", "00000001", "70000"]
        self.index = self.work / "patch-index.tsv"
        self.index.write_text("\t".join(line) + "\n")
        self.records = self.work / "patches.tsv"
        self.records.write_text("ROMS/GBA\tOld.bps\trefused\t\tThis patch is for another version of the game.\n")
        self.env = {"BIRD_PATCH_INDEX": str(self.index), "BIRD_PATCH_RECORDS": str(self.records),
                    "BIRD_ROMS": str(self.roms)}

    def run_screen(self, *buttons, game=None, shots=()):
        app = App([str(PROGRAM), *([str(game)] if game else [])], env=self.env)
        app.settle(0.4)
        seen = [app.pixels()]
        for number, button in enumerate(buttons):
            app.press(button, settle=0.3)
            seen.append(app.pixels())
        for number, name in shots:
            if SHOTS:
                current = app.panel.read_bytes()
                app.panel.write_bytes(seen[number])
                app.shot(f"{SHOTS}/{name}.png")
                app.panel.write_bytes(current)
        return app.end(1), seen

    def empty(self):
        self.index.write_text("")
        self.records.write_text("")
        return self.run_screen("b", game=self.game)[1][0]

    def test_one_game(self):
        before = self.game.read_bytes()
        status, seen = self.run_screen("down", "a", "b", "b", game=self.game,
                                       shots=((0, "one-game"), (2, "details")))
        self.assertEqual(status, 0)
        self.assertNotEqual(seen[0], seen[2])           # the details opened
        self.assertEqual(seen[3], seen[1])              # and closed
        self.assertNotEqual(seen[0], self.empty())
        self.assertEqual(self.game.read_bytes(), before)

    def test_every_game_and_what_counts_as_the_game(self):
        found = self.run_screen("b", shots=((0, "all-games"),))[1][0]
        content = self.game.read_bytes()
        self.game.unlink()
        with zipfile.ZipFile(self.roms / "GBA/Cave Quest (Japan).zip", "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("Cave Quest (Japan).gba", content)
        self.assertEqual(self.run_screen("b")[1][0], found)
        (self.roms / "GBA/Cave Quest (Japan).zip").unlink()
        self.game.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
        self.assertNotEqual(self.run_screen("b")[1][0], found)

    def test_last_byte_of_a_nested_path(self):
        def results():
            status, screens = self.run_screen("b")
            self.assertEqual(status, 0)
            return screens[0]

        found = results()
        # Leave exactly one byte for the terminator in the path buffer.
        room = 511 - len(os.fsencode(self.game)) - 2
        first = "T" * (room // 2)
        folder = self.game.parent / first / ("U" * (room - len(first)))
        folder.mkdir(parents=True)
        self.game.rename(folder / self.game.name)
        self.assertEqual(results(), found)
        folder.rename(folder.with_name(folder.name + "V"))
        self.assertNotEqual(results(), found)

    def test_systems_in_file_order(self):
        first = self.index.read_text()
        second = first.replace("ENGLISH TRANSLATION", "HACK")
        other = first.replace("\tGBA\t", "\tGB\t")
        self.index.write_text(first + second)
        expected = self.run_screen("down", "down", "a", "b", "b")
        self.index.write_text(other + first + other + second + other)
        self.assertEqual(self.run_screen("down", "down", "a", "b", "b"), expected)
        track = self.game.with_suffix(".bin")
        self.game.rename(track)
        self.game.with_suffix(".cue").write_text(f'FILE "{track.name}" BINARY\n')
        self.assertEqual(self.run_screen("down", "down", "a", "b", "b"), expected)

    def test_all_columns_full_on_the_last_row(self):
        fields = self.index.read_text().split("\t")
        fields[3:6] = ["K" * 40, "A" * 120, "P" * 120]
        match = "\t".join(fields)
        other = match.replace("\tGBA\t", "\tGB\t")
        self.index.write_text(match)
        expected = self.run_screen("down", "a", "b", "b")
        self.index.write_text(other * 1023 + match * 2)
        self.assertEqual(self.run_screen("down", "a", "b", "b"), expected)

    def test_only_publish_changes(self):
        expected = self.run_screen("b")
        app = self.work / "package"
        app.mkdir()
        self.env["BIRD_APP"] = str(app)
        source = app / self.index.name
        line = self.index.read_text()
        source.write_text(line.replace("\tGBA\t", "\tGB\t") * 900 + line)
        self.index.unlink()
        status, first = self.run_screen("b")
        self.assertEqual(status, 0)
        self.assertEqual((status, first), expected)
        self.assertEqual(self.index.read_bytes(), source.read_bytes())
        # Keep a link to rule out another copy with the same bytes.
        old = self.work / "old"
        os.link(self.index, old)
        self.assertEqual(self.run_screen("b"), (status, first))
        self.assertTrue(old.samefile(self.index))
        # Change one byte near the end without changing the length.
        self.index.write_bytes(source.read_bytes()[:-2] + b"1\n")
        self.assertEqual(self.run_screen("b"), (status, first))
        self.assertFalse(old.samefile(self.index))
        self.assertEqual(self.index.read_bytes(), source.read_bytes())
        # A long line straddles two blocks. fgets reads it in pieces of 511
        # bytes, then reads the final valid row without a trailing newline.
        source.write_bytes(b"\0\n" * 8189 + b"x" * 511 + line.rstrip("\n").encode())
        self.assertEqual(self.run_screen("b"), expected)
        self.assertEqual(self.index.read_bytes(), source.read_bytes())
        kept = self.index.read_bytes()
        source.unlink()
        os.mkfifo(source)
        status, error = self.run_screen("b")
        self.assertEqual(status, 0)
        self.assertNotEqual(error[0], first[0])
        self.assertEqual(self.index.read_bytes(), kept)

    def test_a_card_that_takes_no_new_list(self):
        expected = self.run_screen("b")
        app = self.work / "package"
        app.mkdir()
        (app / self.index.name).write_bytes(self.index.read_bytes())
        self.index.write_text("")
        os.mkfifo(self.index.parent / (self.index.name + ".new"))
        self.env["BIRD_APP"] = str(app)
        self.assertEqual(self.run_screen("b"), expected)
        self.assertEqual(self.index.read_text(), "")

    def test_a_game_made_only_when_asked(self):
        folder = self.roms / "PSP"
        folder.mkdir()
        (folder / "Trip.iso").write_bytes(bytes(30 << 20))
        (folder / "Trip.ppf").write_bytes(b"PPF30")
        self.records.write_text("ROMS/PSP\tTrip.ppf\tasks\tTrip.iso\tOpen Translations to make it.\n")
        queue = self.work / "home/queue"
        self.env["BIRD_PATCH_QUEUE"] = str(queue)
        game = folder / "Trip.iso"
        self.run_screen("a", "b", "b", game=game, shots=((0, "not-made"), (1, "make-it")))
        self.assertFalse(queue.exists())                # looking asks for nothing
        self.run_screen("a", "a", "b", game=game, shots=((2, "waiting"),))
        self.assertEqual(queue.read_text(), f"{folder / 'Trip.ppf'}\t{game}\n")
        left = folder / ".patching/Trip/in"
        left.mkdir(parents=True)
        (left / "Trip.iso").write_bytes(b"half")
        self.run_screen("a", "a", "b", game=game, shots=((1, "stop-it"),))
        self.assertFalse(queue.exists())
        self.assertFalse((folder / ".patching").exists())
        self.assertTrue((folder / "Trip.ppf").exists())

    def test_nothing_known(self):
        self.records.write_text("")
        self.game.write_bytes(b"another" * 10000)
        status, seen = self.run_screen("a", "b", game=self.game, shots=((0, "none"),))
        self.assertEqual((status, seen[0]), (0, seen[1]))

    def test_broken_files(self):
        self.index.write_bytes(b"\0\t\t\n" + b"x" * 5000 + b"\n1\t2\n")
        self.records.write_bytes(b"\t" * 40 + b"\n" + b"y" * 9000)
        (self.roms / "GBA/bad.zip").write_bytes(b"PK\5\6" + b"\xff" * 18)
        self.assertEqual(self.run_screen("b")[0], 0)

    def test_unreadable_list(self):
        self.index.write_text("")
        self.records.write_text("")
        for path in (self.index, self.records):
            path.unlink()
            os.mkfifo(path)
            status, seen = self.run_screen("b", "b")
            self.assertEqual(status, 0)
            self.assertNotEqual(seen[0], seen[1])
            path.unlink()
            path.write_text("")

    def test_unreadable_queue_or_progress(self):
        self.index.write_text("")
        patch = self.game.with_suffix(".bps")
        patch.touch()
        self.records.write_text(f"ROMS/GBA\t{patch.name}\tasks\t{self.game.name}\t\n")
        queue = self.work / "queue"
        self.env["BIRD_PATCH_QUEUE"] = str(queue)
        normal = self.run_screen("b")[1][0]
        os.mkfifo(queue)
        status, seen = self.run_screen("b", "a", "b", "b")
        self.assertEqual(status, 0)
        self.assertTrue(queue.is_fifo())
        self.assertNotEqual(seen[0], normal)
        self.assertNotEqual(seen[1], normal)
        self.assertEqual(seen[0], seen[2])        # A reports the same read error
        self.assertEqual(seen[1], seen[3])
        queue.unlink()
        waiting = f"{patch}\t{self.game}\n"
        queue.write_text(waiting)
        self.assertNotEqual(self.run_screen("b")[1][0], seen[0])
        os.mkfifo(self.work / "progress")
        status, progress = self.run_screen("b", "b")
        self.assertEqual(status, 0)
        self.assertEqual(progress[:2], seen[:2])
        self.assertEqual(queue.read_text(), waiting)

    def test_cannot_write_the_queue(self):
        self.index.write_text("")
        patch = self.game.with_suffix(".bps")
        patch.touch()
        self.records.write_text(f"ROMS/GBA\t{patch.name}\tasks\t{self.game.name}\t\n")
        queue = self.work / "queue"
        self.env["BIRD_PATCH_QUEUE"] = str(queue)
        os.mkfifo(self.work / "queue.new")
        for old in ("other\n", f"{patch}\t{self.game}\nother\n"):
            queue.write_text(old)
            status, seen = self.run_screen("a", "a", "b", "b")
            self.assertEqual(status, 0)
            self.assertNotEqual(seen[2], seen[0])
            self.assertEqual(seen[3], seen[0])
            self.assertEqual(queue.read_text(), old)

    def test_a_cue_whose_track_is_gone_says_nothing(self):
        cue = self.game.with_suffix(".cue")
        cue.write_text('FILE "Part.bin" BINARY\n')
        (cue.parent / "Part.bin").write_bytes(b"x")     # a size no patch is for
        expected = self.run_screen("b", game=cue)
        (cue.parent / "Part.bin").unlink()
        self.assertEqual(self.run_screen("b", game=cue), expected)

    def test_a_pipe_in_place_of_a_cue_or_its_track(self):
        cue = self.game.with_suffix(".cue")
        os.mkfifo(cue)
        status, seen = self.run_screen("b", "b", game=cue)
        self.assertEqual(status, 0)
        self.assertNotEqual(seen[0], seen[1])
        cue.unlink()
        cue.write_text('FILE "Part.bin" BINARY\n')
        os.mkfifo(cue.parent / "Part.bin")
        self.assertEqual(self.run_screen("b", "b", game=cue), (status, seen))


if __name__ == "__main__":
    if sys.platform != "linux" or not CC:
        print("SKIP: the screen needs Linux and a compiler")
        sys.exit(77)
    with tempfile.TemporaryDirectory(prefix="bird-patches-build.") as temporary:
        PROGRAM = pathlib.Path(temporary) / "patches"
        subprocess.run([CC, "-std=gnu11", "-O1", "-g", "-Wall", "-Wextra", "-Werror", f"-I{ROOT / 'apps/kit'}",
                        "-o", PROGRAM, *(ROOT / p for p in ("apps/patches/patches-main.c", "apps/patches/patches.c",
                                                             "apps/kit/bird-kit.c", "apps/kit/qrcodegen.c")),
                        "-lm"], check=True)
        unittest.main()
