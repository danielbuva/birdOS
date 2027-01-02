#!/usr/bin/env python3
"""Clock v1 ordinary records, checked through the native UI and card files."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
SAMPLES = Path(__file__).with_name("conformance") / "card-clock"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SAMPLES))
from adapter import ClockUI, build

OLD = "c78ca27eb7e3f79cb8dd0194d360ef82574b8ffb"


# Expectations in this test are semantics from the reference, not the
# internal Clock struct or implementation. A reader may emit a different
# field order; keep ordered alarms distinct from singleton preferences.
def record(text):
    rows = text.splitlines()
    assert rows and rows.pop(0) == "bird-clock 1"
    settings, alarms = {}, []
    for row in rows:
        key, *fields = row.split("\t")
        if key == "alarm":
            alarms.append(tuple(map(int, fields)))
        else:
            assert len(fields) == 1 and key not in settings, row
            settings[key] = fields[0]
    return settings, alarms


DEFAULTS = {"zone": "UTC", "hours": "24", "sound": "0", "length": "300"}
EIGHT = {"zone": "Asia/Tokyo", "hours": "12", "sound": "2",
         "length": "7423", "week": "1", "paused": "123456"}
ALARMS = [(0, 7, 30, 62, 0), (0, 22, 5, 65, 0), (0, 12, 0, 0, 0),
          (0, 0, 0, 127, 0), (0, 23, 59, 1, 0), (0, 4, 17, 32, 0),
          (0, 16, 45, 8, 0), (0, 11, 59, 64, 0)]


def materialize(root, name, sample):
    home = root / name
    home.mkdir()
    if sample:
        shutil.copyfile(SAMPLES / sample, home / "clock.tsv")
    return home


def calendar(exe, home, predicate):
    ui = ClockUI(exe, home, "calendar")
    try:
        before = ui.frame()
        changed = ui.changed("y")
        assert before != changed
        ui.saved(predicate)
        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)


def older_exe(at):
    tree = at / "earlier-source"
    tree.mkdir()
    # This is our own trusted pinned revision, not an imported test archive.
    with subprocess.Popen(["git", "-C", ROOT, "archive", OLD, "apps/kit",
                           "apps/clock", "launcher"],
                          stdout=subprocess.PIPE) as source:
        subprocess.run(["tar", "-xf", "-", "-C", tree], stdin=source.stdout,
                       check=True, timeout=40)
        source.stdout.close()
        assert source.wait() == 0
    work = at / "earlier-bin"
    work.mkdir()
    return build(tree, work)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check-old", action="store_true",
                   help="also rebuild prior revision and reproduce the checked-in historical file")
    args = p.parse_args()
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: Clock requires native Linux compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-clock-conformance-") as tmp:
        at = Path(tmp)
        exe = build(ROOT, at)
        home = materialize(at, "empty", "empty.tsv")
        calendar(exe, home, lambda text: record(text) == ({**DEFAULTS, "week": "1"}, []))
        home = materialize(at, "max", "disabled-eight.tsv")
        path = home / "clock.tsv"
        assert record(path.read_text()) == (EIGHT, ALARMS)
        # Inspect the ordinary Alarm list and its last row with buttons;
        # do not toggle or edit a disabled alarm.
        ui = ClockUI(exe, home, "alarm")
        try:
            first = ui.frame()
            for _ in range(7):
                ui.changed("down")
            assert ui.frame() != first
            ui.close()
        finally:
            if ui.app.process.poll() is None:
                ui.app.end(0)
        assert path.read_bytes() == (SAMPLES / "disabled-eight.tsv").read_bytes()
        # Add a minute while paused. This is a write through the actual UI,
        # with no ticking countdown, and reopening renders the saved value.
        ui = ClockUI(exe, home, "timer")
        try:
            before = ui.frame()
            ui.press("x")
            want = ({**EIGHT, "paused": "183456"}, ALARMS)
            after = ui.saved(lambda text: record(text) == want)
            assert before != after
            ui.close()
        finally:
            if ui.app.process.poll() is None:
                ui.app.end(0)
        reopened = ClockUI(exe, home, "timer")
        try:
            assert reopened.frame() == after
            reopened.close()
        finally:
            if reopened.app.process.poll() is None:
                reopened.app.end(0)
        want[0].pop("week")
        calendar(exe, home, lambda text: record(text) == want)
        assert record(path.read_text()) == want
        older = materialize(at, "older-on-current", "older-calendar.tsv")
        calendar(exe, older, lambda text: record(text) == (DEFAULTS, []))
        if args.check_old:
            old = older_exe(at)
            source = materialize(at, "old-generated", None)
            calendar(old, source, lambda text: record(text) == ({**DEFAULTS, "week": "1"}, []))
            assert (source / "clock.tsv").read_bytes() == (SAMPLES / "older-calendar.tsv").read_bytes()
            print("PASS prior revision wrote exact historical calendar fixture")
        print("PASS empty defaults, 8 disabled alarm rows, paused timer add, reopen, calendar preferences, older file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
