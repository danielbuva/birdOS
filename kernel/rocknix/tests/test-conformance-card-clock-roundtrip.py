#!/usr/bin/env python3
"""BA3: ordinary bidirectional Clock UI state exchange across two revisions."""
from pathlib import Path
import importlib.util
import shutil
import sys
import tempfile

# Reuse the existing external build/input/panel adapter and fixture meanings.
# Import only our conformance test utility; never a Clock implementation.
sys.dont_write_bytecode = True
case_path = Path(__file__).with_name("test-conformance-card-clock.py")
spec = importlib.util.spec_from_file_location("clock_card_cases", case_path)
case = importlib.util.module_from_spec(spec)
spec.loader.exec_module(case)


def paused(exe, home, remaining):
    """Press X on a paused timer, then reopen the same build."""
    settings = {**case.EIGHT, "paused": str(remaining)}
    ui = case.ClockUI(exe, home, "timer")
    try:
        before = ui.frame()
        ui.press("x")
        after = ui.saved(lambda text: case.record(text) == (settings, case.ALARMS))
        assert before != after
        ui.close()
    finally:
        if ui.app.process.poll() is None:
            ui.app.end(0)
    reopened = case.ClockUI(exe, home, "timer")
    try:
        assert reopened.frame() == after
        reopened.close()
    finally:
        if reopened.app.process.poll() is None:
            reopened.app.end(0)
    assert case.record((home / "clock.tsv").read_text()) == (settings, case.ALARMS)


def main():
    if sys.platform != "linux" or not (shutil.which("gcc") or shutil.which("clang")):
        print("SKIP: native Linux compiler required")
        return 77
    if subprocess_has_old() is False:
        print(f"SKIP: historical trusted source {case.OLD} is not in this checkout")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-clock-roundtrip-") as tmp:
        at = Path(tmp)
        earlier = case.older_exe(at)
        current = case.build(case.ROOT, at)

        # Current creates the state from the empty fixture. Older reads it
        # and switches back to Sunday; current reads the older write and
        # changes back to Monday. The older UI reads it again and reopens
        # the result. A file is observed only after the normal UI action.
        home = case.materialize(at, "calendar", "empty.tsv")
        for exe, monday in ((current, True), (earlier, False),
                            (current, True), (earlier, False)):
            expected = {**case.DEFAULTS, **({"week": "1"} if monday else {})}
            case.calendar(exe, home, lambda text: case.record(text) == (expected, []))
            assert case.record((home / "clock.tsv").read_text()) == (expected, [])

        # Begin with the fictional full ordinary settings; earlier writes
        # a new paused remainder, current reads/writes it, and earlier
        # reads/writes it again. All eight disabled alarms, timezone,
        # weekday, display preference and last duration survive.
        home = case.materialize(at, "paused", "disabled-eight.tsv")
        for exe, remaining in ((earlier, 183456), (current, 243456),
                               (earlier, 303456), (current, 363456)):
            paused(exe, home, remaining)

        print("PASS four alternating calendar writes, four alternating paused writes and four same-build reopen pictures")
    print("No running timer, active alarm, device, interruption or power-loss claim")
    return 0


def subprocess_has_old():
    import subprocess
    return subprocess.run(["git", "-C", case.ROOT, "cat-file", "-e",
                           case.OLD + "^{commit}"], capture_output=True).returncode == 0


if __name__ == "__main__":
    sys.exit(main())
