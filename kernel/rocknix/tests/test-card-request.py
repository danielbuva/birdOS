#!/usr/bin/env python3
"""tools/bench/card-request.c on a file, without the controller: every line is there and nothing is written."""
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.platform != "linux":
    print("SKIP: needs O_DIRECT")
    raise SystemExit(77)
ROOT = Path(__file__).resolve().parents[3]
with tempfile.TemporaryDirectory(dir=ROOT / "kernel") as name:
    tool, card = Path(name) / "card-request", Path(name) / "card"
    subprocess.run([os.environ.get("CC", "cc"), "-O1", "-Wall", "-Wextra", "-Werror", "-pthread",
                    ROOT / "tools/bench/card-request.c", "-o", tool], check=True)
    with card.open("wb") as file:
        file.truncate(1 << 30)
    try:
        os.close(os.open(card, os.O_RDONLY | os.O_DIRECT))
    except OSError:
        print("SKIP: no O_DIRECT here")
        raise SystemExit(77)
    before = card.stat()
    lines = subprocess.run([tool, card, "1", "20"], check=True, stdout=subprocess.PIPE, text=True).stdout.splitlines()
    assert len(lines) == 16
    assert all(re.match(r"[12] readers? +(4|16|64|128) KB (in a row|scattered) +: each \d+, .* MB/s, watched 0 of 20; read \d", line)
               for line in lines), lines
    assert (card.stat().st_blocks, card.stat().st_mtime_ns) == (before.st_blocks, before.st_mtime_ns)
    # Too many requests for its size, no such card, wrong use.
    for wrong in ([card, "1", "90000"], [card.with_name("none"), "1", "1"], [card]):
        assert subprocess.run([tool, *wrong], stderr=subprocess.DEVNULL).returncode == 2
print("PASS: card-request")
