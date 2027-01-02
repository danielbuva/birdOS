#!/usr/bin/env python3
"""BA2: ordinary external readers for fixed library and playtime examples."""
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FIXTURES = HERE / "conformance/library-state"
sys.path.insert(0, str(FIXTURES))
from adapter import run_library_index, run_playtime


def main():
    expected = json.loads((FIXTURES / "meaning.json").read_text(encoding="utf-8"))
    if not sys.platform.startswith("linux") or not shutil.which("cc"):
        print("SKIP: native external playtime CLI requires a Linux C compiler")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-library-conformance-") as tmp:
        work = Path(tmp)
        for name, reports in expected["playtime"].items():
            here = work / name
            here.mkdir()
            observed = run_playtime(ROOT, here, FIXTURES / name, expected["clock"], reports)
            assert observed == reports, (name, observed, reports)
        print("PASS 6 external playtime reports: empty, original two-player UTF-8, historical-folded, numeric boundary")
        index = work / "index"
        index.mkdir()
        marks, wanted, before, after = run_library_index(ROOT, index, FIXTURES / "index", expected["library"])
        assert marks == wanted, "Indexer's persisted address marks differ from original fixture identities"
        assert len(marks) == expected["library"]["expected_marks"]
        assert expected["library"]["missing"] not in marks
        assert before == after, "Ordinary indexing changed a fixture owner file"
        print(f"PASS external library index: {len(marks)} original addresses marked, original list/profile bytes retained")
        print("NOT TESTED: menu-rendered ordering, collection/profile UI limits and names, list imports; see meaning.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
