#!/usr/bin/env python3
"""Regression test for silent changes to an existing state. No real card or save."""
# SPDX-License-Identifier: GPL-2.0-or-later
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/"tools/apps/sync"), str(ROOT/"kernel/rocknix/provision")]
from sync_spare import back_up_states  # noqa: E402


def check(delta):
    with TemporaryDirectory() as directory:
        data = Path(directory)/"here"
        card = Path(directory)/"there"
        path = Path("core/ABC/Sample/file.state")
        source = data/"States"/path
        copy = card/"birdOS/states"/path
        for dest, contents, stamp in [(source, b"new", 1700000000 + delta), (copy, b"old", 1700000000)]:
            dest.parent.mkdir(parents=True)
            dest.write_bytes(contents)
            os.utime(dest, (stamp, stamp))
        result = back_up_states(data, card, lambda *args: None)
        print(f"difference {delta}s, copied and left out {result}, backup {copy.read_bytes()!r}")
        return copy.read_bytes() == source.read_bytes()


if __name__ == "__main__":
    if not all([check(delta) for delta in (0, 1, 2)]):
        sys.exit("changed state missing from backup")
