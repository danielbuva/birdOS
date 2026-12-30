#!/usr/bin/env python3
"""Run the reviewed 720/640 native display regressions, without a handheld.

Use the existing host runner; the full host suite already discovers each test.
This focused gate neither runs unrelated app actions nor silently passes on a
partial schedule. A new screen can join this gate after its display-only test
is reviewed. No screenshot files are kept.
"""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "kernel/rocknix/tests"
NAMES = (
    "test-app-kit-sizes.py",
    "test-battery-screen-size.py",
    "test-browser-controls-size.py",
    "test-calculator-screen-size.py",
    "test-clock-screen-size.py",
    "test-collection-intro-size.py",
    "test-default-menu-fit.py",
    "test-emulator-profiles-size.py",
    "test-external-game-menu-size.py",
    "test-files-screen-size.py",
    "test-free-games-screen-size.py",
    "test-game-menu-audit.py",
    "test-guide-phone-size.py",
    "test-moonlight-screen-size.py",
    "test-notes-screen-size.py",
    "test-patches-screen-size.py",
    "test-performance-display-audit.py",
    "test-photos-screen-size.py",
    "test-picture-compound-size.py",
    "test-pip-hint-size.py",
    "test-quick-panel-audit.py",
    "test-radio-screen-size.py",
    "test-scraper-status-size.py",
    "test-screen-size.py",
    "test-screen-text-audit.py",
    "test-shortcuts-screen-size.py",
    "test-terminal-screen-size.py",
    "test-tv-screen-size.py",
    "test-welcome-screen-size.py",
    "test-wifi-screen-size.py",
)
def main():
    if sys.platform != "linux":
        print("SKIP: native screen fit requires Linux")
        return 77
    missing = [name for name in NAMES if not (TESTS / name).is_file()]
    if missing:
        print("Missing reviewed display checks:", ", ".join(missing), file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="bird-screen-fit-") as temp:
        times = Path(temp) / "times.tsv"
        env = {**os.environ, "BIRD_TEST_PART": "1/1",
               "BIRD_TEST_TIMES": str(times)}
        env.setdefault("BIRD_TEST_JOBS", "4")
        status = subprocess.run(["sh", str(ROOT / "run-host-tests.sh"), *NAMES],
                                cwd=ROOT, env=env).returncode
        if status not in (0, 77):
            return status
        if not times.is_file():
            print("Screen fit: missing test results", file=sys.stderr)
            return 1
        with times.open() as rows:
            results = list(csv.DictReader(rows, delimiter="\t"))
        seen = [Path(row["test"]).name for row in results]
        if sorted(seen) != sorted(NAMES):
            print("Screen fit: incomplete test inventory", file=sys.stderr)
            return 1
        failed = [Path(row["test"]).name for row in results if row["exit"] not in ("0", "77")]
        if failed:
            print("Screen fit: failed", ", ".join(failed), file=sys.stderr)
            return 1
        skipped = [Path(row["test"]).name for row in results if row["exit"] == "77"]
        if skipped:
            print("SKIP: screen fit incomplete:", ", ".join(skipped))
            return 77
        print(f"PASS: all {len(NAMES)} reviewed native screen-fit suites ran")
        return 0

if __name__ == "__main__":
    sys.exit(main())
