#!/usr/bin/env python3
"""The clock app: when things ring, on the screen, over a game and with the lid closed."""
import errno
import fcntl
import os
import pathlib
import runpy
import shutil
import signal
import socket
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
sys.dont_write_bytecode = True
import try_app  # noqa: E402


class App(try_app.App):
    """Waits for the picture, as a person does: a busy computer draws later than an idle one."""
    def __init__(self, *command, **more):
        super().__init__(*command, **more)
        self.wait(lambda: any(self.pixels()), 5)

    def wait(self, what, seconds):
        end = time.time() + seconds
        while self.process.poll() is None and not what() and time.time() < end:
            time.sleep(0.02)

    def press(self, name, held=0.0, settle=0.05):
        before = self.pixels()
        super().press(name, held, 0)
        self.wait(lambda: self.pixels() != before, 0.5)     # some presses change nothing
        time.sleep(settle)

CLOCK = ROOT / "apps/clock"
BOOT = pathlib.Path("/proc/sys/kernel/random/boot_id")
if not BOOT.exists() or not hasattr(time, "CLOCK_BOOTTIME"):
    print("SKIP: the clock needs Linux timers")
    sys.exit(77)
CC = os.environ.get("CC", "cc")
SAN = ["-fsanitize=address,undefined"] if subprocess.run(
    [CC, "-fsanitize=address,undefined", "-x", "c", "-", "-o", "/dev/null"],
    input=b"int main(void){return 0;}", capture_output=True).returncode == 0 else []
WARN = ["-std=gnu11", "-g", "-O1", "-Wall", "-Wextra", "-Werror"]

# Times are checked in a program of their own, so "now" can be anything.
TIMES = r"""
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include "clock-data.h"
int main(int argc, char **argv)
{
    (void)argc;
    clock_zone(argv[1]);
    struct alarm a = { true, atoi(argv[3]), atoi(argv[4]), atoi(argv[5]), 0 };
    printf("%" PRId64 "\n", clock_alarm_next(&a, atoll(argv[2])));
}
"""


class Clock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = pathlib.Path(tempfile.mkdtemp(prefix="bird-clock-"))
        (cls.build / "bin").mkdir()
        (cls.build / "times.c").write_text(TIMES)
        run = lambda *words: subprocess.run([CC, *WARN, *map(str, words)], check=True)
        run(*SAN, "-o", cls.build / "bin/clock", *(CLOCK / f for f in (
            "clock.c", "clock-data.c", "ring.c", "../kit/bird-kit.c", "../kit/qrcodegen.c")), "-lm")
        run("-o", cls.build / "bin/clock-wait", CLOCK / "clock-wait.c")
        run(*SAN, "-I", CLOCK, "-o", cls.build / "times", cls.build / "times.c", CLOCK / "clock-data.c")
        pactl = cls.build / "pactl"
        pactl.write_text('#!/bin/sh\necho "$*" >> "$HOME/pactl"\n')
        pactl.chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.build)

    def setUp(self):
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="bird-clock-home-"))
        self.run_folder = self.home / "run"
        self.run_folder.mkdir()
        self.pcm = self.home / "pcm"
        self.chip = self.home / "wakealarm"
        self.chip.write_text("")
        os.mkfifo(self.home / "keys")
        self.keys = os.open(self.home / "keys", os.O_RDWR)
        self.env = {"HOME": str(self.home), "BIRD_APP": str(self.build), "CLOCK_SOUND_FILE": str(self.pcm),
                    "CLOCK_PACTL": str(self.build / "pactl"), "CLOCK_KEYS": str(self.home / "keys"),
                    "CLOCK_MOTOR": "/nonexistent", "CLOCK_WAKEALARM": str(self.chip)}
        self.waiter = None

    def tearDown(self):
        if self.waiter and self.waiter.poll() is None:
            self.waiter.kill()
            process_wait(self.waiter, "killed clock waiter exit")
        os.close(self.keys)
        shutil.rmtree(self.home)

    def next(self, zone, now, hour, minute, days=0):
        return int(subprocess.check_output([self.build / "times", zone, *map(str, (now, hour, minute, days))]))

    def data(self, *lines):
        (self.home / "clock.tsv").write_text("bird-clock 1\n" + "".join(l + "\n" for l in lines))

    def saved(self):
        return (self.home / "clock.tsv").read_text().splitlines()

    def start(self, *command, **env):
        self.waiter = subprocess.Popen(command, cwd=self.home, env={
            **os.environ, **self.env, "KIT_RUN": str(self.run_folder), **env})
        return self.waiter

    def until(self, what, seconds=6):
        end = time.time() + seconds
        while time.time() < end:
            try:
                if what():
                    return
            except FileNotFoundError:       # the app hasn't saved anything yet
                pass
            time.sleep(0.02)
        self.fail("didn't happen in time")

    def key(self, code):
        for value in (1, 0):
            os.write(self.keys, struct.pack("<qqHHi", 0, 0, 1, code, value))

    def soon(self, seconds=1):
        """An alarm by the clock that is due in a moment, the way the app leaves it."""
        when = int(time.time()) + seconds
        self.data("zone\tUTC", f"alarm\t1\t7\t30\t127\t{when}")
        (self.home / "waiting").write_text(f"bird-wait 1\nreal {when}\n")
        return when

    def test_the_last_tab_fits_in_each_language(self):
        menu = runpy.run_path(str(ROOT / "generate-launcher-menu.py"))
        labels = ("CLOCK", "ALARM", "TIMER", "STOPWATCH")
        for name in sorted(menu["SCREENS"].glob("*.tsv")):
            with self.subTest(language=name.stem):
                words = menu["screen_words"](name.stem)
                tabs = {key: words.get(key, key) for key in labels}
                (self.home / "tabs.birdlang").write_bytes(menu["language_file"]([], [], tabs))
                app = App([str(self.build / "bin/clock"), "timer"],
                          env={**self.env, "KIT_WORDS": str(self.home), "KIT_LANGUAGE": "tabs"})
                try:
                    app.settle(0.2)
                    before = app.pixels()
                    app.press("r1", settle=0.2)
                    after = app.pixels()
                    self.assertNotEqual(before[:64 * 720 * 4], after[:64 * 720 * 4])
                    for frame in (before, after):
                        for y in range(18, 64):
                            end = (y + 1) * 720 * 4
                            self.assertTrue(frame[end - 50 * 4:end] == frame[:4] * 50, "tab outside header")
                finally:
                    app.press("b")
                    self.assertEqual(app.end(2), 0)

    def test_next_alarm(self):
        # Berlin, Saturday 2026-03-28 12:00. The clocks go forward that night.
        now = 1774695600
        self.assertEqual(self.next("Europe/Berlin", now, 13, 0), now + 3600)
        self.assertEqual(self.next("Europe/Berlin", now, 12, 0), now + 23 * 3600, "never now, but tomorrow")
        self.assertEqual(self.next("Europe/Berlin", now, 7, 0), now + 18 * 3600, "an hour shorter that night")
        self.assertEqual(self.next("Europe/Berlin", now, 7, 0, 0x3e), now + 42 * 3600, "weekdays: Monday")
        self.assertEqual(self.next("Europe/Berlin", now, 11, 0, 1 << 6), now + 7 * 86400 - 2 * 3600)
        self.assertGreater(self.next("Europe/Berlin", now, 2, 30), now, "02:30 doesn't exist that night")
        self.assertEqual(self.next("Asia/Kolkata", now, 17, 0), now + 1800)

    def test_calendar_keeps_where_weeks_start(self):
        app = App([str(self.build / "bin/clock"), "calendar"], env=self.env)
        app.settle(0.4)
        first = app.pixels()
        app.press("right")
        self.assertNotEqual(app.pixels(), first, "the next month")
        app.press("a")
        self.assertEqual(app.pixels(), first, "today again")
        app.press("y")
        self.until(lambda: "week\t1" in self.saved(), 2)
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_only_the_time(self):
        self.soon(3)
        app = App([str(self.build / "bin/clock")], env=self.env)
        app.settle(0.4)
        # Rows of the panel that have anything but the background on them.
        def rows():
            pixels, back = app.pixels(), app.pixels()[:4]
            return [y for y in range(480) if pixels[y * 2880:(y + 1) * 2880] != back * 720]
        full = len(rows())
        app.press("x", settle=0.3)
        self.assertTrue(rows())
        self.assertLessEqual(rows()[-1] - rows()[0], 13 * 9, "only the digits")
        app.press("b", settle=0.3)              # brings the page back, doesn't leave
        self.assertIsNone(app.process.poll())
        self.assertEqual(len(rows()), full)
        app.press("x")
        self.until(self.pcm.exists, 5)          # the alarm rings over the bare clock
        time.sleep(0.2)
        self.assertGreater(rows()[-1] - rows()[0], 13 * 9)
        app.press("a", settle=0.3)
        self.assertEqual(len(rows()), full, "the whole page after ringing")
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_missed_alarm_gives_way_to_the_next_one(self):
        now = int(time.time())
        self.data("zone\tUTC", f"alarm\t1\t7\t30\t127\t{now + 3600}", f"missed\t1\t{now - 7200}")
        app = App([str(self.build / "bin/clock")], env=self.env)
        app.settle(0.4)
        status = lambda: app.pixels()[400 * 720 * 4:426 * 720 * 4]
        missed = status()
        app.press("y")
        upcoming = status()
        self.assertNotEqual(upcoming, missed)
        time.sleep(1.1)
        self.assertEqual(status(), upcoming)
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertFalse(any(line.startswith("missed") for line in self.saved()))

    def test_alarm_changed_while_the_page_was_waiting(self):
        self.soon(3)
        app = App([str(self.build / "bin/clock"), "alarm"], env=self.env)
        try:
            app.settle(0.4)
            before = app.pixels()
            # As when clock-wait has already handled the alarm in standby.
            self.data("zone\tUTC")
            self.until(lambda: app.pixels() != before, 5)
            self.assertFalse(self.pcm.exists())
        finally:
            app.press("b")
            self.assertEqual(app.end(), 0)

    def test_alarm_rings_during_an_edit(self):
        for action in ("save", "delete", "edit another"):
            with self.subTest(action=action):
                self.pcm.unlink(missing_ok=True)
                due = int(time.time()) + 3
                hour = (time.gmtime().tm_hour + 1) % 24
                alarms = [f"alarm\t1\t{hour}\t30\t127\t{due}"]
                if action == "edit another":
                    alarms.insert(0, f"alarm\t1\t{hour}\t0\t127\t{due + 3600}")
                self.data("zone\tUTC", *alarms)
                app = App([str(self.build / "bin/clock"), "alarm"], env=self.env)
                try:
                    self.until(lambda: any(app.pixels()))
                    app.press("x")
                    app.press("y" if action == "delete" else "up")
                    self.until(lambda: self.pcm.stat().st_size > 0, 5)
                    app.press("a")  # save the new hour or confirm deletion
                    if action == "delete":
                        self.until(lambda: not any(row.startswith("alarm\t") for row in self.saved()))
                    else:
                        changed = f"alarm\t1\t{(hour + 1) % 24}\t"
                        self.until(lambda: any(row.startswith(changed) for row in self.saved()))
                    size = self.pcm.stat().st_size
                    if action == "edit another":
                        self.until(lambda: self.pcm.stat().st_size > size, 3)
                        app.press("a")  # the other alarm still needs an answer
                        size = self.pcm.stat().st_size
                    time.sleep(1.2)
                    self.assertEqual(self.pcm.stat().st_size, size)
                finally:
                    app.press("b")
                    status = app.end(2)
                self.assertEqual(status, 0)

    def test_timer_rings_on_screen(self):
        self.data("length\t1")
        app = App([str(self.build / "bin/clock"), "timer"], env=self.env)
        app.settle(0.4)
        app.press("a")
        self.until(lambda: (self.home / "waiting").exists(), 1)
        self.assertRegex((self.home / "waiting").read_text(), r"^bird-wait 1\nboot \S+ \d+ \d+\n$")
        self.until(self.pcm.exists, 3)
        app.press("a", settle=0.3)
        self.assertFalse((self.home / "waiting").exists())
        size = self.pcm.stat().st_size
        time.sleep(1.2)
        self.assertEqual(self.pcm.stat().st_size, size, "it is silent after A")
        app.press("b")
        self.assertEqual(app.end(), 0)
        self.assertFalse([l for l in self.saved() if l.startswith(("timer", "missed"))])

    def test_rings_inside_a_question(self):
        self.data("length\t1")
        app = App([str(self.build / "bin/clock"), "timer"], env=self.env)
        app.settle(0.4)
        app.press("a", settle=0.1)
        for button in ("l1", "l1", "a"):        # the clock's settings
            app.press(button)
        self.until(self.pcm.exists, 3)
        app.press("b", settle=0.2)              # closes the question, the timer is behind it
        app.press("a", settle=0.2)
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_waits_alone_and_rings_over_a_game(self):
        when = self.soon()
        (self.run_folder / "osd-target").write_text("kiosk\n")
        try:
            osd = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            try:
                osd.bind(b"\0bird-kiosk-osd")
            except BaseException:
                osd.close()
                raise
        except OSError as e:
            if e.errno in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
                why = f"host cannot open the AF_UNIX datagram OSD socket: {e.strerror}"
                print(f"skip - {why}")
                self.skipTest(why)
            raise
        with osd:
            osd.settimeout(5)
            waiter = self.start(self.build / "bin/clock-wait")
            time.sleep(0.3)
            self.assertNotEqual(subprocess.run(["flock", "-n", self.run_folder / "stay-on", "true"]).returncode, 0,
                                "standby must not switch off")
            # The alarm shows its due time even if the next minute has begun.
            self.assertEqual(osd.recv(200), b"ALARM %s. VOL DOWN: STOP, VOL UP: SNOOZE\n" %
                             time.strftime("%H:%M", time.gmtime(when)).encode())
        self.until(self.pcm.exists)
        self.key(114)
        # It rings every day, so it waits again: the same process, a day away.
        command = pathlib.Path(f"/proc/{waiter.pid}/cmdline")
        self.until(lambda: "clock-wait" in command.read_text())
        time.sleep(0.3)
        self.assertIsNone(waiter.poll())
        self.assertFalse([l for l in self.saved() if l.startswith(("snooze", "missed"))])

    def test_nine_more_minutes(self):
        self.soon()
        self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        self.key(115)
        self.until(lambda: any(l.startswith("snooze") for l in self.saved()))
        when = int([l for l in self.saved() if l.startswith("snooze")][0].split("\t")[1])
        self.assertAlmostEqual(when - time.time(), 540, delta=3)
        # The waiter writes this a moment after it saved the alarm.
        self.until(lambda: f"real {when}\n" in (self.home / "waiting").read_text())

    def test_nobody_answers(self):
        self.data("zone\tUTC", f"alarm\t1\t7\t30\t0\t{int(time.time())}", f"snooze\t{int(time.time()) - 1}\t3")
        self.start(self.build / "bin/clock", "ring", CLOCK_RING_MS="600")
        self.until(lambda: any(l.startswith("snooze") for l in self.saved()))
        self.until(lambda: "alarm\t0\t7\t30\t0\t0" in self.saved())

    def test_with_the_lid_closed(self):
        self.soon()
        (self.run_folder / "standby.state").write_text("asleep")
        self.start(self.build / "bin/clock-wait", CLOCK_RING_MS="700")
        self.until(self.pcm.exists)
        said = self.home / "pactl"
        self.until(lambda: said.exists() and len(said.read_text().splitlines()) == 2)
        self.assertEqual([l[-1] for l in said.read_text().splitlines()], ["0", "1"], "heard, then silent again")

    def test_opening_the_lid_stops_it(self):
        self.soon()
        (self.run_folder / "standby.state").write_text("asleep")
        self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        (self.run_folder / "standby.state").unlink()
        command = pathlib.Path(f"/proc/{self.waiter.pid}/cmdline")
        self.until(lambda: "clock-wait" in command.read_text())
        self.assertEqual((self.home / "pactl").read_text().count("\n"), 1, "standby's own unmute is left alone")
        self.assertFalse([l for l in self.saved() if l.startswith(("snooze", "missed"))])

    def test_switched_off_at_the_time(self):
        old = int(time.time()) - 7200
        self.data("zone\tUTC", f"alarm\t1\t7\t30\t0\t{old}", f"timer\tanother-start\t5\t{old}")
        (self.home / "waiting").write_text(f"bird-wait 1\nreal {old}\nboot another-start 5 {old}\n")
        self.assertEqual(self.start(self.build / "bin/clock-wait").wait(5), 0)
        self.assertFalse(self.pcm.exists(), "hours late, ringing helps nobody")
        self.assertFalse((self.home / "waiting").exists())
        self.assertEqual(sorted(l for l in self.saved() if l.startswith("missed")),
                         [f"missed\t1\t{old}", f"missed\t2\t{old}"])

    def test_after_ringing_allows_standby_until_the_day_before_the_next_alarm(self):
        when = self.soon(0)
        self.data(f"alarm\t1\t7\t30\t0\t{when}", f"alarm\t1\t7\t30\t0\t{when + 259200}")
        waiter = self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        with (self.run_folder / "stay-on").open("r+") as lock:
            def released():
                try:
                    fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return False
                return True

            self.assertFalse(released())
            self.key(114)
            command = pathlib.Path(f"/proc/{waiter.pid}/cmdline")
            self.until(lambda: "clock-wait" in command.read_text())
            self.until(released)
            self.assertIsNone(waiter.poll())

    def test_a_restart_keeps_a_timer(self):
        when = int(time.time()) + 1
        self.data(f"timer\tanother-start\t5\t{when}")
        (self.home / "waiting").write_text(f"bird-wait 1\nboot another-start 5 {when}\n")
        self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        self.key(114)
        self.assertEqual(self.waiter.wait(5), 0)

    def chip_set_for(self, seconds):
        said = self.chip.read_text()
        self.assertTrue(said.startswith("+"), said)
        self.assertAlmostEqual(int(said), seconds - 15, delta=3)     # 15 s to start in

    def test_the_chip_is_set_to_switch_it_on(self):
        # Every start clears the chip's alarm, so the waiter sets it again.
        self.soon(3600)
        self.start(self.build / "bin/clock-wait")
        self.until(lambda: self.chip.read_text().startswith("+"))
        self.chip_set_for(3600)

    def test_the_chip_takes_the_timer_if_it_is_first(self):
        when = int(time.time())
        self.data(f"alarm\t1\t7\t30\t127\t{when + 3600}", f"timer\tanother-start\t5\t{when + 600}")
        (self.home / "waiting").write_text(f"bird-wait 1\nreal {when + 3600}\nboot another-start 5 {when + 600}\n")
        self.start(self.build / "bin/clock-wait")
        self.until(lambda: self.chip.read_text().startswith("+"))
        self.chip_set_for(600)

    def test_after_ringing_the_chip_has_the_next_time(self):
        self.soon()
        self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        self.key(115)       # nine more minutes, sooner than tomorrow's alarm
        # Not "starts with +5": the seconds to tomorrow's alarm do too, from 14:50 to 17:30 UTC.
        self.until(lambda: self.chip.read_text().startswith("+5") and int(self.chip.read_text()) < 600)
        self.chip_set_for(540)

    def test_nothing_left_clears_the_chip(self):
        old = int(time.time()) - 7200
        self.chip.write_text("+100\n")
        self.data("zone\tUTC", f"alarm\t1\t7\t30\t0\t{old}")
        (self.home / "waiting").write_text(f"bird-wait 1\nreal {old}\n")
        self.assertEqual(self.start(self.build / "bin/clock-wait").wait(5), 0)
        self.assertEqual(self.chip.read_text(), "0\n")

    def test_the_page_says_when_it_cannot_switch_on(self):
        self.data("zone\tUTC")
        lines = []
        for chip in (self.chip, self.home / "no-chip"):
            app = App([str(self.build / "bin/clock"), "alarm"], env={**self.env, "CLOCK_WAKEALARM": str(chip)})
            time.sleep(0.4)
            lines.append(app.pixels()[400 * 720 * 4:426 * 720 * 4])
            app.press("b")
            self.assertEqual(app.end(), 0)
        self.assertNotEqual(*lines)

    def test_a_damaged_or_stale_note_keeps_the_saved_time(self):
        when = int(time.time())
        later = when + 3600
        for note in (b"", b"bird-wait 1\nreal ", f"bird-wait 1\nreal {later}\n".encode(), None):
            with self.subTest(note=note):
                self.data(f"alarm\t1\t7\t30\t0\t{when}")
                marker = self.home / "waiting"
                marker.unlink(missing_ok=True)
                if note is None:
                    os.mkfifo(marker)
                else:
                    marker.write_bytes(note)
                self.start(self.build / "bin/clock-wait")
                try:
                    self.until(self.pcm.exists, 3)
                    self.key(114)
                    self.assertEqual(self.waiter.wait(3), 0)
                    self.assertFalse(marker.exists())
                    self.pcm.unlink()
                finally:
                    if self.waiter.poll() is None:
                        self.waiter.kill()
                        self.waiter.wait(3)

    def test_a_failed_pause_keeps_the_timer_armed(self):
        end = int(time.time()) + 3600
        self.data(f"timer\tanother-start\t5\t{end}")
        note = self.home / "waiting"
        note.write_text(f"bird-wait 1\nboot another-start 5 {end}\n")
        (self.home / "clock.tsv.new").mkdir()
        self.chip.write_text("+123\n")
        app = App([str(self.build / "bin/clock"), "timer"], env=self.env)
        try:
            self.until(lambda: any(app.pixels()))
            app.settle(0.3)
            app.press("a", settle=0.3)
            app.press("a")  # dismiss NOT SAVED
        finally:
            app.press("b")
            self.assertEqual(app.end(2), 0)
        self.assertIn(f"timer\tanother-start\t5\t{end}", self.saved())
        self.assertTrue(note.exists())
        self.assertEqual(self.chip.read_text(), "+123\n", "the old times still count")

    def test_the_chip_follows_a_save_whose_note_failed(self):
        now = int(time.time())
        self.data(f"alarm\t1\t7\t30\t127\t{now + 3600}", f"timer\tanother-start\t5\t{now + 600}")
        (self.home / "waiting").write_text(f"bird-wait 1\nreal {now + 3600}\n")
        (self.home / "waiting.new").mkdir()
        self.chip.write_text("+123\n")
        app = App([str(self.build / "bin/clock"), "timer"], env=self.env)
        try:
            self.until(lambda: any(app.pixels()))
            app.settle(0.3)
            app.press("a", settle=0.3)      # pause: clock.tsv is saved, the note is not
            app.press("a")                  # dismiss NOT SAVED
        finally:
            app.press("b")
            self.assertEqual(app.end(2), 0)
        self.assertTrue(any(line.startswith("paused\t") for line in self.saved()))
        self.chip_set_for(3600)

    def test_the_app_ends_the_waiting(self):
        self.soon(3600)
        waiter = self.start(self.build / "bin/clock-wait")
        time.sleep(0.2)
        waiter.send_signal(signal.SIGTERM)
        self.assertEqual(waiter.wait(2), -signal.SIGTERM)
        self.assertTrue((self.home / "waiting").exists())

    def test_a_failed_write_does_not_ring_the_same_alarm_again(self):
        when = self.soon(0)
        (self.home / "clock.tsv.new").mkdir()
        waiter = self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        self.key(114)
        self.assertEqual(waiter.wait(3), 1)
        self.assertIn(f"alarm\t1\t7\t30\t127\t{when}", self.saved())

    def test_a_failed_note_refresh_still_waits_for_the_next_alarm(self):
        when = self.soon(0)
        (self.home / "waiting.new").mkdir()
        waiter = self.start(self.build / "bin/clock-wait")
        self.until(self.pcm.exists)
        self.key(114)
        command = pathlib.Path(f"/proc/{waiter.pid}/cmdline")
        self.until(lambda: "clock-wait" in command.read_text())
        self.assertIsNone(waiter.poll())
        self.assertNotIn(f"alarm\t1\t7\t30\t127\t{when}", self.saved())

    def test_a_broken_file(self):
        (self.home / "clock.tsv").write_bytes(b"bird-clock 1\nzone\t../../etc/passwd\nalarm\t1\t99\t99\t0\t1\n"
                                              b"timer\t\nlength\t-5\n\xff\xfe" + b"x" * 5000)
        app = App([str(self.build / "bin/clock")], env=self.env)
        app.settle(0.4)
        app.press("b")
        self.assertEqual(app.end(), 0)

    def test_a_pipe_in_place_of_a_temporary_file_shows_the_write_error(self):
        def start_timer():
            self.soon(3600)
            app = App([str(self.build / "bin/clock"), "timer"], env=self.env)
            try:
                self.until(lambda: any(app.pixels()))
                app.settle(0.3)
                before = app.pixels()
                app.press("a", settle=0.2)
                self.until(lambda: app.pixels() != before)  # a busy computer takes longer
                time.sleep(0.2)
                error = app.pixels()
                app.press("a")  # dismiss NOT SAVED
            finally:
                app.press("b")
                status = app.end(2)
            self.assertEqual(status, 0)
            return error

        temp = self.home / "clock.tsv.new"
        temp.mkdir()
        error = start_timer()
        temp.rmdir()
        os.mkfifo(temp)
        self.assertEqual(start_timer(), error)
        self.assertTrue(temp.is_fifo())
        temp.unlink()

        temp = self.home / "waiting.new"
        os.mkfifo(temp)
        reader = os.open(temp, os.O_RDONLY | os.O_NONBLOCK)
        try:
            self.assertEqual(start_timer(), error)
            self.assertTrue(temp.is_fifo())
            self.assertEqual(os.read(reader, 1), b"")
        finally:
            os.close(reader)

    def test_clock_settings_must_be_a_file(self):
        os.mkfifo(self.home / "clock.tsv")
        app = App([str(self.build / "bin/clock")], env=self.env)
        self.assertEqual(app.end(), 1)  # the launcher shows the app error

    def test_a_bad_stopwatch_file_matters_only_on_its_page(self):
        os.mkfifo(self.run_folder / "clock-stopwatch")
        app = App([str(self.build / "bin/clock")], env={**self.env, "KIT_RUN": str(self.run_folder)})
        app.settle(0.4)
        self.assertTrue(any(app.pixels()))
        app.press("l1")
        self.assertEqual(app.end(), 1)

    def test_stopwatch_write_error(self):
        app = App([str(self.build / "bin/clock"), "stopwatch"],
                  env={**self.env, "KIT_RUN": str(self.run_folder)})
        try:
            self.until(lambda: any(app.pixels()))
            os.mkfifo(self.run_folder / "clock-stopwatch")
            app.press("a")
            self.until(lambda: struct.pack("<I", 0x272727) * 100 in app.pixels())
            app.press("b")
        finally:
            app.press("b")
            status = app.end(2)
        self.assertEqual(status, 0)

    def test_stopwatch_runs_on(self):
        shared = {}
        for turn in range(2):
            app = App([str(self.build / "bin/clock"), "stopwatch"],
                      env={**self.env, **shared, "KIT_RUN": str(self.run_folder)})
            app.settle(0.4)
            if not turn:
                app.press("a")
            app.press("b")
            self.assertEqual(app.end(), 0)
        start, before = struct.unpack("<qq", (self.run_folder / "clock-stopwatch").read_bytes()[:16])
        self.assertGreater(start, 0)
        self.assertEqual(before, 0)


if __name__ == "__main__":
    unittest.main()
