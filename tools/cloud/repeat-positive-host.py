#!/usr/bin/env python3
"""Repeat the reviewed, original-data host checks with four runner workers.

The full host test suite is separate. This slice contains only ordinary menu,
text, calendar and catalogue comparisons; no device, game, audio, updates or
external service. A skipped or missing case is not a verified repeat.
"""
import csv
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
NAMES = (
    "test-app-literal-hint-fit.py",
    "test-calculator-hint-fit.py",
    "test-clock-weekly-schedule.py",
    "test-app-license-scroll.py",
    "test-updater-wording.py",
    "test-standard-carry-words.py",
    "test-standard-eq-words.py",
    "test-standard-track-words.py",
    "test-tv-vulkan-heading-translations.py",
    "test-tv-vulkan-hint-translations.py",
    "test-vulkan-description-translations.py",
    "test-large-library-menu.py",
)
def main():
    if sys.platform != "linux":
        print("SKIP: native ordinary host checks require Linux")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-positive-repeat-") as temp:
        for round_number in range(1, 4):
            times = Path(temp) / f"round-{round_number}.tsv"
            print(f"Ordinary host repeat {round_number}/3", flush=True)
            env = {**os.environ, "BIRD_TEST_PART": "1/1", "BIRD_TEST_JOBS": "4",
                   "BIRD_TEST_TIMES": str(times)}
            result = subprocess.run(["sh", str(ROOT / "run-host-tests.sh"), *NAMES],
                                    cwd=ROOT, env=env)
            if result.returncode not in (0, 77):
                return result.returncode
            if not times.is_file():
                print("No repeat results", file=sys.stderr)
                return 1
            with times.open() as file:
                rows = list(csv.DictReader(file, delimiter="\t"))
            if sorted(Path(row["test"]).name for row in rows) != sorted(NAMES):
                print("Incomplete repeat inventory", file=sys.stderr)
                return 1
            if any(row["exit"] not in ("0", "77") for row in rows):
                return 1
            if any(row["exit"] == "77" for row in rows):
                print("SKIP: ordinary host repeat incomplete")
                return 77
        print(f"PASS {len(NAMES)} reviewed tests x 3 repeats, four workers")
        return 0

if __name__ == "__main__":
    sys.exit(main())
