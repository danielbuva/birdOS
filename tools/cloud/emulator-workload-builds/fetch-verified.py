#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared NN downloader for pinned build inputs, never a game or firmware source."""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def check(path, expected):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == expected


def fetch(url, destination, expected):
    if not url.startswith("https://") or not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("unlocked input")
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        if not check(destination, expected):
            raise ValueError("existing input differs: " + str(destination))
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".source-fetch-", dir=destination.parent) as tmp:
        incoming = Path(tmp) / "input"
        subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                        "--proto", "=https", "--proto-redir", "=https", "--max-time", "180",
                        "--max-filesize", str(512 << 20), "--output", str(incoming), url],
                       check=True, timeout=185)
        if not check(incoming, expected):
            raise ValueError("download hash differs: " + str(destination))
        destination.hardlink_to(incoming)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("usage: fetch-verified.py HTTPS_URL OUTPUT SHA256")
    fetch(*sys.argv[1:])
