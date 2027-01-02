#!/usr/bin/env python3
"""BB1: external request witness and durable per-step menu scenarios."""
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURE = HERE / "conformance/menu"
sys.path.insert(0, str(FIXTURE))
from adapter import make_card, missing_guest_inputs, run_terminal_requests


def main():
    plan = json.loads((FIXTURE / "scenarios.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="bird-menu-conformance-") as tmp:
        work = Path(tmp)
        for name, spec in plan["cards"].items():
            expected = [f"ROMS/{spec['system']}/{title}.gba" for title in spec["games"]]
            observed = make_card(ROOT, work / name, spec)
            assert observed == expected, (name, observed, expected)
        print("Prepared four ordinary fictional catalogues via real indexer; menu execution is separate.")
        missing = missing_guest_inputs()
        if missing:
            print("SKIP: actual full frontend guest prerequisites absent: " + ", ".join(missing))
            print(f"NOT EXECUTED: all {len(plan['cases'])} press-by-press menu scenarios")
            return 77
        count = run_terminal_requests(ROOT, work, plan["cases"])
        print(f"PASS {count} actual terminal request paths, including return requests; content was not run.")
        print("NOT EXECUTED: per-step text/pixel assertions, scripted favorites, large pages, and queued selection.")
        return 0


if __name__ == "__main__":
    sys.exit(main())
