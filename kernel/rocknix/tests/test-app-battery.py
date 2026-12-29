#!/usr/bin/env python3
"""The battery history app: what it counts from the journals, and its pages."""
import os
import pathlib
import struct
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
from try_app import App  # noqa: E402

if sys.platform != "linux":
    print("SKIP: the app kit needs Linux")
    sys.exit(77)
CC = os.environ.get("CC", "cc")
SHOTS = os.environ.get("SHOTS")
T = 1760000000
BOOT = "0a1b2c3d"


def mark(kind, up, percent, state="d"):
    return f"\n{kind} {BOOT} {up} {T + up} {percent} {state}\n"


class Battery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(prefix="bird-battery-")
        cls.app = pathlib.Path(cls.folder.name) / "battery"
        subprocess.run([CC, "-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror", "-o", cls.app,
                        ROOT / "apps/battery/battery.c", ROOT / "apps/kit/bird-kit.c",
                        ROOT / "apps/kit/qrcodegen.c"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def setUp(self):
        top = tempfile.TemporaryDirectory(prefix="bird-state-")
        self.addCleanup(top.cleanup)
        self.top = pathlib.Path(top.name)
        (self.top / "capacity").write_text("60\n")
        (self.top / "status").write_text("Discharging\n")
        self.env = {"BIRD_BATTERY_STATE": str(self.top), "BIRD_BATTERY_SYS": str(self.top),
                    "BIRD_BATTERY_EPOCH": str(T + 40000), "HOME": str(self.top)}

    def journals(self):
        log, play = "", ""
        # A charger until 1000 s, then ten minutes a percent in the menu.
        log += mark("a", 500, 90, "c") + mark("a", 1000, 90)
        for i in range(1, 11):
            log += mark("a", 1000 + 600 * i, 90 - i)
        # A game: five minutes a percent for twelve percent.
        play += f"\ng {BOOT} 7000 {T + 7000} /storage/roms/PS/Long Game (USA).chd\n"
        for i in range(1, 13):
            log += mark("a", 7000 + 300 * i, 80 - i)
        play += f"\ne {BOOT} 10700 {T + 10700} 0\n"
        # Eight hours asleep for two percent, then a step too long to be real.
        log += mark("s", 10800, 68) + mark("w", 39600, 66) + mark("a", 39900, 65)
        log += f"\na {BOOT} 45000 {T + 45000} 60 d\n" + "a torn li"
        (self.top / "battery-log").write_text(log)
        (self.top / "play-log").write_text(play)

    def report(self):
        out = subprocess.run([self.app, "report"], env={**os.environ, **self.env}, check=True,
                             capture_output=True, text=True, timeout=5).stdout
        return [line.split("\t") for line in out.splitlines()]

    def test_counts(self):
        self.journals()
        rows = {r[0]: r[1:] for r in self.report()}
        self.assertEqual(rows["percent"], ["60", "battery"])
        # The game's twelve steps, and the 200 s up to its end without one.
        self.assertEqual(rows["games"], ["3800", "12"])
        # Ten steps of ten minutes, and five minutes after the sleep.
        self.assertEqual(rows["menu"], ["6300", "11"])
        self.assertEqual(rows["asleep"], ["28800", "2"])
        self.assertEqual(rows["title"], ["3800", "12", "/storage/roms/PS/Long Game (USA).chd"])

    def test_no_journal(self):
        os.mkfifo(self.top / "play-log")  # no battery interval can need the play log
        rows = {r[0]: r[1:] for r in self.report()}
        self.assertEqual(rows["games"], ["0", "0"])

    def test_a_pipe_in_place_of_a_journal_stops_the_app(self):
        for name in ("battery-log", "play-log"):
            self.journals()
            path = self.top / name
            path.unlink()
            os.mkfifo(path)
            app = App([str(self.app)], env=self.env)
            self.assertEqual(app.end(), 1)  # the launcher shows the app error
            path.unlink()

    def test_a_pipe_in_place_of_the_gauge_shows_the_read_error(self):
        def picture():
            app = App([str(self.app)], env=self.env)
            app.settle(0.3)
            pixels = app.pixels()
            app.press("b")
            self.assertEqual(app.end(), 0)
            return pixels

        normal = picture()
        gauge = self.top / "capacity"
        gauge.unlink()
        error = picture()
        self.assertNotEqual(error, normal)
        os.mkfifo(gauge)
        self.assertEqual(picture(), error)

    def test_one_name_per_game_after_the_sessions_are_gone(self):
        log = "".join(mark("a", 300 * i, 80 - i) for i in range(7))
        play = "".join(f"g {BOOT} {300 * i} {T} /storage/roms/GB/{name}.gb\n"
                       f"e {BOOT} {300 * (i + 1)} {T} 0\n"
                       for i, name in enumerate(["Sample-A", "Sample-B", "Sample-B", "Sample-A", "Sample-A", "Sample-A"]))
        (self.top / "battery-log").write_text(log)
        (self.top / "play-log").write_text(play)
        self.assertEqual([row[1:] for row in self.report() if row[0] == "title"],
                         [["1200", "4", "/storage/roms/GB/Sample-A.gb"],
                          ["600", "2", "/storage/roms/GB/Sample-B.gb"]])

    def test_graph_keeps_an_interval_that_started_before_the_last_day(self):
        self.env["BIRD_BATTERY_EPOCH"] = str(T + 1000 + 86400)

        def graph(log):
            (self.top / "battery-log").write_text(log)
            app = App([str(self.app)], env=self.env)
            app.settle(0.3)
            app.press("r1", settle=0.2)
            pixels = app.pixels()
            app.press("b")
            self.assertEqual(app.end(), 0)
            return pixels

        recent = mark("a", 1600, 78) + mark("a", 1900, 77)
        crossing = mark("a", 600, 79) + recent
        self.assertEqual(graph(mark("a", 100, 80) + crossing), graph(crossing))
        self.assertNotEqual(graph(crossing), graph(recent))

    def test_overlapping_sessions_out_of_order_and_another_boot(self):
        other = "fedcba98"
        # A repeated start time forces a fresh lookup. The interval centered
        # at 650 falls outside the short session, but the one at 400 is in it.
        log = "".join(mark("a", up, 90 - n) for n, up in enumerate([0, 200, 600, 700, 1000, 0, 300]))
        log += (mark("a", 0, 80) + mark("a", 400, 79)).replace(BOOT, other)
        sessions = [(BOOT, 0, 1000), (other, 0, 1000), (BOOT, 400, 600), (BOOT, 700, 1100)]
        play = "".join(f"g {boot} {start} {T} /storage/roms/GB/Sample-{i}.gb\n"
                       f"e {boot} {end} {T} 0\n" for i, (boot, start, end) in enumerate(sessions))
        (self.top / "battery-log").write_text(log)
        (self.top / "play-log").write_text(play)
        self.assertEqual([row[1:] for row in self.report() if row[0] == "title"],
                         [["400", "1", "/storage/roms/GB/Sample-1.gb"],
                          ["600", "3", "/storage/roms/GB/Sample-0.gb"],
                          ["300", "1", "/storage/roms/GB/Sample-3.gb"],
                          ["400", "1", "/storage/roms/GB/Sample-2.gb"]])

    def test_a_pipe_cannot_receive_a_trimmed_journal(self):
        log = self.top / "battery-log"
        log.write_text("".join(mark("a", i, 50) for i in range(1, 12000)))
        original = log.read_bytes()
        temp = self.top / "battery-log.new"
        os.mkfifo(temp)
        for connected in (False, True):
            reader = os.open(temp, os.O_RDONLY | os.O_NONBLOCK) if connected else None
            try:
                # no trim, but the screen opens and B leaves it
                app = App([str(self.app)], env=self.env)
                app.press("b")
                self.assertEqual(app.end(), 0)
                self.assertEqual(log.read_bytes(), original)
                self.assertTrue(temp.is_fifo())
                if connected:
                    self.assertEqual(os.read(reader, 1), b"")
            finally:
                if connected:
                    os.close(reader)

    def test_a_long_journal_loses_its_older_half(self):
        log = self.top / "battery-log"
        log.write_text("".join(mark("a", i, 50) for i in range(1, 12000)))
        before = log.stat().st_size
        self.assertGreater(before, 256 * 1024)
        self.report()
        self.assertLess(log.stat().st_size, 132 * 1024)
        self.assertIn(f" {11999} ", log.read_text()[-60:])
        self.assertTrue(log.read_text().startswith("\n"))

    def test_cable_status_uses_the_chosen_language(self):
        words = b" PLUGGED IN\t AM KABEL\n\0"
        (self.top / "de.birdlang").write_bytes(struct.pack("<8sIII", b"BIRDLANG", 0, len(words), 1) + words + b"\0")

        def gauge(code):
            app = App([str(self.app)], env={**self.env, "KIT_WORDS": str(self.top), "KIT_LANGUAGE": code})
            app.settle(0.3)
            pixels = app.pixels()
            app.press("b")
            self.assertEqual(app.end(), 0)
            return pixels

        self.assertEqual(gauge(""), gauge("de"))
        (self.top / "status").write_text("Charging\n")
        self.assertTrue(gauge("") != gauge("de"), "the cable status stayed in English")

    def test_pages(self):
        self.journals()
        app = App([str(self.app)], env=self.env)
        app.settle(0.4)
        pictures = []
        for name in ("now", "day", "games"):
            pictures.append(app.pixels())
            if SHOTS:
                app.shot(f"{SHOTS}/battery-{name}.png")
            app.press("r1", settle=0.2)
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertEqual(len(set(pictures)), 3)


if __name__ == "__main__":
    unittest.main()
