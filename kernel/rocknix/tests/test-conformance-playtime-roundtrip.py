#!/usr/bin/env python3
"""BA3: ordinary cross-version playtime writes and reads on fictional cards."""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE = HERE / "conformance/playtime-roundtrip"
FIRST = HERE / "conformance/library-state"
sys.path.insert(0, str(FIXTURE))
from adapter import build, report


def main():
    if not sys.platform.startswith("linux") or not shutil.which("cc") or not shutil.which("git"):
        print("SKIP: cross-version CLI needs Linux, C compiler and Git")
        return 77
    initial = json.loads((FIRST / "meaning.json").read_text(encoding="utf-8"))
    next_ = json.loads((FIXTURE / "meaning.json").read_text(encoding="utf-8"))
    prior_revision = next_["prior_revision"]
    if subprocess.run(["git", "cat-file", "-e", f"{prior_revision}^{{commit}}"],
                      cwd=ROOT, capture_output=True).returncode:
        print(f"SKIP: earlier revision {prior_revision} not available locally")
        return 77

    with tempfile.TemporaryDirectory(prefix="bird-playtime-cross-version-") as tmp:
        work = Path(tmp)
        old, new = build(ROOT, work, prior_revision), build(ROOT, work)
        after_first = (FIRST / "playtime-folded/playtime-totals").read_bytes()
        final = []
        for label, writer, reader in (("old-to-new", old, new), ("new-to-old", new, old)):
            card = work / label
            state, home = card / "state", card / "home"
            state.mkdir(parents=True)
            home.mkdir()
            log = state / "play-log"
            shutil.copyfile(FIRST / "playtime-ordinary/play-log", log)
            totals = home / "playtime-totals"

            # One build writes the first complete boot's folded history.
            first_reports = initial["playtime"]["playtime-ordinary"]
            for player, expected in first_reports.items():
                assert report(writer, state, home, player, initial["clock"]) == expected
            assert totals.read_bytes() == after_first, (label, "first canonical totals")

            # The other build reads the pair (history + remaining journal)
            # normally and must see the same meaning without double-counting.
            for player, expected in first_reports.items():
                assert report(reader, state, home, player, initial["clock"]) == expected
            assert totals.read_bytes() == after_first, (label, "first other-version totals")

            # Add another completed fictional boot. The other build now
            # folds its own data into the history written by the first.
            with log.open("ab") as handle:
                handle.write((FIXTURE / "next-play-log").read_bytes())
            for player, expected in next_["next_reports"].items():
                assert report(reader, state, home, player, next_["next_clock"]) == expected
            updated = totals.read_bytes()
            lines = updated.decode("utf-8").splitlines()
            assert lines[0] == "bird-playtime 1", (label, lines)
            assert Counter(lines[1:]) == Counter(next_["final_totals_records"]), (label, lines)

            # Read the updated history back through the original writer;
            # neither build may count the completed boots a second time.
            for player, expected in next_["next_reports"].items():
                assert report(writer, state, home, player, next_["next_clock"]) == expected
            assert totals.read_bytes() == updated, (label, "round-trip totals")
            final.append(updated)
            print(f"PASS {label}: both readers, two completed boots, independent profile reports")
        assert final[0] == final[1], "Both directions wrote different final history bytes"
    print("PASS identical final totals bytes in both directions; 16 external profile reports")
    return 0


if __name__ == "__main__":
    sys.exit(main())
