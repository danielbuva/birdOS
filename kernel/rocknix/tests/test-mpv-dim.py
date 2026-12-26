#!/usr/bin/env python3
"""The panel dims for music and a paused film, never for a film (bird-mpv-controls.c).
The real loop talks to a real mpv. A minute lasts 1.5 seconds here."""
import fcntl
import json
import os
import pathlib
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
if sys.platform != "linux" or not all(map(shutil.which, ("clang", "mpv", "ffmpeg"))):
    print("SKIP: needs Linux with clang, mpv and ffmpeg")
    sys.exit(77)
MINUTE = 1.5


def media(folder):
    make = ["ffmpeg", "-v", "error", "-y"]
    tone = ["-f", "lavfi", "-i", "sine=duration=60"]
    picture = ["-f", "lavfi", "-i", "color=red:s=64x64:r=5:d=60"]
    for name, args in {
        "song.flac": tone,
        "cover.png": [*picture, "-frames:v", "1"],
        "cover.mp3": [*tone, "-i", str(folder / "cover.png"), "-map", "0", "-map", "1", "-c:v", "copy",
                      "-disposition:v", "attached_pic"],
        "film.mkv": [*tone, *picture, "-map", "0", "-map", "1", "-c:v", "mpeg4"],
    }.items():
        subprocess.run([*make, *args, str(folder / name)], check=True)


class Dim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.base = pathlib.Path(temp.name)
        cls.program = cls.base / "controls"
        subprocess.run(["clang", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                        "-I", ROOT / "launcher", ROOT / "kernel/rocknix/tests/mpv-dim-host.c",
                        "-o", cls.program], check=True)
        media(cls.base)

    def play(self, *files, choice=None, lid=None):
        self.at = pathlib.Path(tempfile.mkdtemp(dir=self.base))
        for name in ("run", "input"):
            (self.at / name).mkdir()
        os.mkfifo(self.at / "pad")
        self.pad = os.open(self.at / "pad", os.O_RDWR)
        self.addCleanup(os.close, self.pad)
        (self.at / "light").write_text("900\n")
        if choice:
            (self.at / "choice").write_text(choice)
        if lid:
            (self.at / "lid-sound").write_text(lid)
        self.wakes = open(self.at / "wakes", "w+")
        self.addCleanup(self.wakes.close)
        for command, log in (
                (["mpv", "--no-config", "--vo=null", "--ao=null", "--msg-level=all=no", "--force-window=no",
                  f"--input-ipc-server={self.at}/mpv", *(str(self.base / f) for f in files)], None),
                ([str(self.program), str(self.at)], self.wakes)):
            process = subprocess.Popen(command, stderr=log)
            self.addCleanup(process.wait)
            self.addCleanup(process.kill)
            self.controls = process
        self.wait(lambda: (self.at / "mpv").exists())

    def wait(self, done, seconds=8):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if done():
                return
            time.sleep(0.02)
        self.fail(f"light {self.light()}, record {self.dimmed()}")

    def light(self):
        return (self.at / "light").read_text().strip()

    def dimmed(self):
        return (self.at / "run/menu-dim").exists()

    def press(self, code):
        for value in (1, 0):
            os.write(self.pad, struct.pack("<qqHHi", 0, 0, 1, code, value) + struct.pack("<qqHHi", 0, 0, 0, 0, 0))

    def ask(self, *command):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(self.at / "mpv"))
            s.sendall(json.dumps({"command": command, "request_id": 7}).encode() + b"\n")
            for line in s.makefile():
                reply = json.loads(line)
                if reply.get("request_id") == 7:
                    return reply.get("data")

    def assert_stays_lit(self, minutes=2):
        end = time.monotonic() + minutes * MINUTE
        while time.monotonic() < end:
            self.assertEqual((self.light(), self.dimmed()), ("900", False))
            time.sleep(0.02)

    def test_music(self):
        for name in "song.flac", "cover.mp3":
            with self.subTest(name):
                self.play(name)
                self.wait(lambda: self.light() == "25" and self.dimmed())
                self.assertEqual((self.at / "run/menu-dim").read_text(), "900\n")
                time.sleep(0.2)
                before = os.path.getsize(self.at / "wakes")
                time.sleep(1)       # 40 seconds of music: nothing wakes it
                self.assertEqual(os.path.getsize(self.at / "wakes"), before)
                self.press(305)     # A lights it and still pauses
                self.wait(lambda: self.light() == "900" and not self.dimmed())
                self.wait(lambda: self.ask("get_property", "pause"))
                self.wait(lambda: self.light() == "25")

    def test_film(self):
        self.play("film.mkv")
        self.assert_stays_lit()
        self.press(305)
        self.wait(lambda: self.ask("get_property", "pause"))
        self.wait(lambda: self.light() == "25" and self.dimmed())
        self.press(305)
        self.wait(lambda: self.light() == "900" and not self.dimmed())
        self.assert_stays_lit()

    def test_film_after_music(self):
        self.play("song.flac", "film.mkv")
        self.wait(lambda: self.light() == "25")
        self.ask("playlist-next")
        self.wait(lambda: self.light() == "900" and not self.dimmed())
        self.assert_stays_lit()

    def held(self):
        """The lock that lets a closed lid keep the sound (bird-standby)."""
        try:
            with open(self.at / "run/stay-awake") as lock:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
        except FileNotFoundError:
            return False
        except BlockingIOError:
            return True

    def test_a_shut_lid_keeps_the_sound_of_music_only(self):
        self.play("song.flac")
        self.wait(self.held)
        self.ask("set_property", "pause", True)
        self.wait(lambda: not self.held())
        self.ask("set_property", "pause", False)
        self.wait(self.held)

    def test_a_film_or_the_setting_off_holds_nothing(self):
        for files, setting in (("film.mkv", None), ("song.flac", "off\n")):
            self.play(files, lid=setting)
            time.sleep(1)
            self.assertFalse(self.held(), files)

    def test_volume_key_starts_a_new_minute(self):
        self.play("song.flac")
        self.wait(lambda: self.light() == "25" and self.dimmed())
        time.sleep(0.1)
        (self.at / "run/menu-dim").unlink()
        (self.at / "light").write_text("500\n")
        time.sleep(0.3)
        self.assertEqual(self.light(), "500")
        self.wait(lambda: self.light() == "25" and self.dimmed())
        self.assertEqual((self.at / "run/menu-dim").read_text(), "500\n")

    def test_the_persons_choice(self):
        self.play("song.flac", choice="D10")
        self.assert_stays_lit()

    def test_standby_does_not_count(self):
        self.play("song.flac")
        time.sleep(0.4)
        self.controls.send_signal(19)       # standby freezes the player
        time.sleep(2 * MINUTE)
        self.controls.send_signal(18)
        time.sleep(0.4)
        self.assertEqual((self.light(), self.dimmed()), ("900", False))
        self.wait(lambda: self.light() == "25")


if __name__ == "__main__":
    unittest.main()
