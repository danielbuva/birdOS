#!/usr/bin/env python3
"""BA2 positive shortcut file conformance, using an external app with a fake panel."""
import argparse
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "conformance/settings"
OLD = "927bb4fd454e49d5fad4b26cc6b837e856fd1b50"
spec = importlib.util.spec_from_file_location("settings_adapter", DATA / "adapter.py")
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def assignments(data):
    """Fixture-side semantic representation; not the reader under test."""
    pairs = [line.split(" ") for line in data.decode("ascii").splitlines()]
    assert all(len(pair) == 2 for pair in pairs)
    result = dict(pairs)
    assert len(result) == len(pairs)
    return result


def read_state(path):
    return path.read_bytes() if path.exists() else None


def replay_historical(folder):
    source = folder / "historical"
    source.mkdir()
    archive = subprocess.check_output(
        ["git", "-C", str(ROOT), "archive", OLD, "apps/kit", "apps/shortcuts", "launcher"],
        timeout=30,
    )
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        stream.extractall(source, filter="data")
    state = folder / "old-card" / "Bird" / "state"
    state.mkdir(parents=True)
    app = folder / "shortcut-old"
    adapter.build(source, app)
    adapter.open_with_buttons(ROOT, app, state, ["down", "a", "a"])
    generated = (state / "shortcuts").read_bytes()
    assert generated == (DATA / "shortcuts-history-927bb4fd.txt").read_bytes()
    print("PASS prior source binary reproduces saved historical fixture")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--historical", action="store_true",
                        help="also replay the pinned earlier standalone app's normal UI write")
    options = parser.parse_args()
    if sys.platform != "linux" or not shutil.which(os.environ.get("CC", "cc")):
        print("SKIP: Linux/native C compiler required for standalone settings app")
        return 77
    with tempfile.TemporaryDirectory(prefix="bird-conformance-settings-") as tmp:
        work = Path(tmp)
        app = work / "shortcuts"
        adapter.build(ROOT, app)
        no_edit_frames = {}
        cases = json.loads((DATA / "shortcut-cases.json").read_text(encoding="utf-8"))
        for case in cases:
            state = work / case["name"] / "Bird/state"
            state.mkdir(parents=True)
            path = state / "shortcuts"
            original = None if case["file"] is None else (DATA / case["file"]).read_bytes()
            if original is not None:
                assert assignments(original) == case["before"]
                path.write_bytes(original)
            # Reading and leaving without editing does not save a default or
            # needlessly rewrite an existing choice. Distinct input maps are
            # independently exercised by actual visible screens and edits.
            first = adapter.open_with_buttons(ROOT, app, state, [])
            no_edit_frames[case["name"]] = first
            assert read_state(path) == original, case["name"]
            adapter.open_with_buttons(ROOT, app, state, case["buttons"])
            written = read_state(path)
            assert written is not None, case["name"]
            assert assignments(written) == case["after"], case["name"]
            adapter.open_with_buttons(ROOT, app, state, [])
            assert read_state(path) == written, case["name"]
            print("PASS", case["name"], "read/no-edit, normal UI edit, reopen")
        assert no_edit_frames["default-absent"] != no_edit_frames["hold-only"]
        assert no_edit_frames["hold-only"] != no_edit_frames["all-actions"]
        if options.historical:
            replay_historical(work)
    print("PASS four external program settings cases; other word/scoped examples are reference fixtures only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
