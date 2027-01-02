#!/usr/bin/env python3
"""BA3: ordinary cross-version reader/writer agreement for Shortcut settings."""
import importlib.util
import io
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


def assignments(path):
    """Independent semantic comparison of the published ordinary word pairs."""
    pairs = [line.split(" ") for line in path.read_text("ascii").splitlines()]
    assert all(len(pair) == 2 for pair in pairs)
    result = dict(pairs)
    assert len(result) == len(pairs) and len(set(result.values())) == len(result)
    return result


def read_without_edit(binary, state):
    path = state / "shortcuts"
    before = path.read_bytes()
    adapter.open_with_buttons(ROOT, binary, state, [])
    assert path.read_bytes() == before, "open/leave rewrote ordinary settings"


def historical_source(dest):
    """Only source needed by the earlier standalone UI, no other checkout."""
    archive = subprocess.check_output(
        ["git", "-C", str(ROOT), "archive", OLD, "apps/kit", "apps/shortcuts", "launcher"],
        timeout=30,
    )
    dest.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive)) as stream:
        stream.extractall(dest, filter="data")


def main():
    if sys.platform != "linux" or not shutil.which(os.environ.get("CC", "cc")):
        print("SKIP: Linux/native C compiler required")
        return 77
    available = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", OLD + "^{commit}"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if available.returncode:
        print("SKIP: pinned earlier source revision not available in this checkout")
        return 77

    # Original, public settings words: two choices through the UI. The
    # maximal case swaps occupied buttons; no emulator, user save or game.
    maximum = {
        "hold": "select", "save": "a", "load": "x", "menu": "y",
        "fps": "b", "fast": "r1", "fast-held": "l1", "rewind": "r2",
        "picture": "l2", "next-slot": "up", "last-slot": "down",
    }
    cases = [
        ("minimum", {"hold": "select"},
         ["down", "a", "left"], {"hold": "select", "save": "left"},
         ["down", "down", "a", "a"], {"hold": "select", "save": "left", "load": "a"}),
        ("maximum", maximum,
         ["down", "a", "x"], {**maximum, "save": "x", "load": "a"},
         ["down", "down", "a", "y"], {**maximum, "save": "x", "load": "y", "menu": "a"}),
    ]
    with tempfile.TemporaryDirectory(prefix="bird-conformance-settings-roundtrip-") as tmp:
        work = Path(tmp)
        source = work / "source-old"
        historical_source(source)
        writers = {"earlier": work / "app-earlier", "current": work / "app-current"}
        adapter.build(source, writers["earlier"])
        adapter.build(ROOT, writers["current"])
        for origin, peer in (("earlier", "current"), ("current", "earlier")):
            for fixture, initial, buttons, after_first, next_buttons, after_second in cases:
                state = work / f"{origin}-{fixture}" / "Bird/state"
                state.mkdir(parents=True)
                path = state / "shortcuts"
                shutil.copyfile(DATA / f"shortcuts-{fixture}.txt", path)
                assert assignments(path) == initial
                read_without_edit(writers[origin], state)
                adapter.open_with_buttons(ROOT, writers[origin], state, buttons)
                assert assignments(path) == after_first, (origin, fixture, "first writer")
                read_without_edit(writers[peer], state)
                adapter.open_with_buttons(ROOT, writers[peer], state, next_buttons)
                assert assignments(path) == after_second, (origin, fixture, "second writer")
                read_without_edit(writers[origin], state)
                assert assignments(path) == after_second
                print("PASS", origin, "->", peer, "->", origin, fixture)
    print("PASS four completed ordinary settings roundtrips; no interruption or game-state claim")
    return 0


if __name__ == "__main__":
    sys.exit(main())
