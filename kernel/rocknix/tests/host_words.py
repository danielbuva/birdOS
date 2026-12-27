# SPDX-License-Identifier: GPL-2.0-or-later
"""Run an app's local foreground-message checks from its ordinary host test."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]


def run_words(path):
    return subprocess.run([sys.executable, "-B", ROOT / path], timeout=600).returncode


def words_before(path):
    """The ordinary test continues after a missing screen facility, not a failure."""
    status = run_words(path)
    if sys.argv[1:] == ["--network-words-only"] or status not in (0, 77):
        raise SystemExit(status)
    if status == 77:
        print(f"skip - {path}: no screen test facility", flush=True)
