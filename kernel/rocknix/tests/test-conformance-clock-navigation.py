#!/usr/bin/env python3
"""BB3: external ordinary navigation of Calendar, idle Timer and Stopwatch."""
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/card-clock"
spec = importlib.util.spec_from_file_location("clock_adapter", DATA / "adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def calendar(exe, home):
    # All inputs use UTC. Relative pictures stay meaningful across years;
    # no clock setting, RTC access or date injection is necessary.
    path = home / "clock.tsv"
    starting = path.read_bytes()
    ui = adapter.ClockUI(exe, home, "calendar")
    try:
        today = ui.frame()

        # D-pad and shoulder keys name the same neighboring months.
        previous = ui.changed("left")
        assert ui.changed("right") == today
        assert ui.changed("l1") == previous
        assert ui.changed("r1") == today
        following = ui.changed("right")
        assert ui.changed("l1") == today
        assert ui.changed("r1") == following
        assert ui.changed("left") == today
        assert len({today, previous, following}) == 3

        # Independently walk twelve visible monthly pages, then compare the
        # year action. Reverse each step by the other control. Distinct
        # pictures catch an ignored or inadvertently repeated month.
        future = [today]
        for index in range(12):
            future.append(ui.changed("right" if index % 2 == 0 else "r1"))
        assert len(set(future)) == 13
        assert future[1] == following
        for index in range(11, -1, -1):
            assert ui.changed("l1" if index % 2 == 0 else "left") == future[index]
        assert ui.changed("up") == future[12]
        assert ui.changed("down") == today

        past = [today]
        for index in range(12):
            past.append(ui.changed("left" if index % 2 == 0 else "l1"))
        assert len(set(past)) == 13
        assert past[1] == previous
        assert ui.changed("a") == today
        assert ui.changed("down") == past[12]
        assert len({today, past[12], future[12]}) == 3
        assert ui.changed("up") == today

        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)
    assert path.read_bytes() == starting
    print("PASS calendar neighbor equivalence, distinct 12-month routes, year equivalence and reversal; no preference write")


def timer_and_stopwatch(exe, home):
    path = home / "clock.tsv"
    starting = path.read_bytes()
    ui = adapter.ClockUI(exe, home, "timer")
    try:
        original = ui.frame()
        assert ui.changed("up") != original  # select next minute, not Start
        assert ui.changed("down") == original
        assert ui.changed("left") != original
        assert ui.changed("right") == original
        assert ui.changed("right") != original
        assert ui.changed("left") == original

        # An unstarted edit is only a draft. Leave without starting or
        # scheduling anything. Reopen from the persisted default length.
        assert ui.changed("up") != original
        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)
    assert path.read_bytes() == starting
    ui = adapter.ClockUI(exe, home, "timer")
    try:
        assert ui.frame() == original
        stopped = ui.changed("r1")
        assert stopped != original
        assert ui.changed("l1") == original
        assert ui.changed("r1") == stopped
        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)
    assert path.read_bytes() == starting
    ui = adapter.ClockUI(exe, home, "stopwatch")
    try:
        assert ui.frame() == stopped
        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)
    assert path.read_bytes() == starting
    print("PASS idle timer draft field edits/inverses, Back discards unstarted draft; stopped Stopwatch reachable and reopen-equivalent")


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Clock needs Linux and a native compiler")
        return 77
    now = datetime.now(timezone.utc)
    if now.hour == 23 and now.minute >= 58:
        print("SKIP: UTC day is changing; relative calendar observations need one day")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-clock-navigation-") as tmp:
        work = Path(tmp)
        exe = adapter.build(ROOT, work)
        for name, sample in (("calendar", "older-calendar.tsv"), ("timer", "older-calendar.tsv")):
            home = work / name
            home.mkdir()
            shutil.copyfile(DATA / sample, home / "clock.tsv")
            if name == "calendar":
                calendar(exe, home)
            else:
                timer_and_stopwatch(exe, home)
        assert datetime.now(timezone.utc).date() == now.date(), "UTC day changed during calendar run"
    print("PASS external ordinary Clock navigation; no running timers, alarms, clock setting, hardware or exact date-text OCR claim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
