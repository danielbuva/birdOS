#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The card's line of a trial start (tools/bench/card-line.c): the right numbers of the kernel's line,
each millisecond until the end, and no build contains the program."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC or not hasattr(time, "CLOCK_BOOTTIME"):
    print("SKIP: no C compiler or not Linux")
    sys.exit(77)

with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", ROOT / "tools/bench/card-line.c",
                    "-o", tmp / "line"], check=True)
    (tmp / "stat").write_text("    9438      150  1017882     2437     1171     2064    25816     2107        3     3216     4600\n")
    (tmp / "broken").write_text("12 13\n")

    def look(*args):
        return subprocess.run([tmp / "line", *map(str, args)], cwd=tmp).returncode

    def now():
        return int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000)

    end = now() + 60
    assert look("out", end, "stat") == 0
    lines = [list(map(int, x.split())) for x in (tmp / "out").read_text().splitlines()]
    assert len(lines) > 5 and all(x[1:] == [9438, 1017882, 2437, 3] for x in lines)
    assert lines == sorted(lines) and lines[-1][0] < end * 1000
    assert look("out", now() + 30, "nothing") == 2
    assert look("no/out", now() + 30, "stat") == 3
    assert look("out", now() + 30, "broken") == 0 and not (tmp / "out").read_text()
    for wrong in ((), ("out",), ("out", "x"), ("out", ""), ("out", 0), ("out", 5, "stat", 6)):
        assert look(*wrong) == 1, wrong

for script in ("early.sh", "console.sh", "compose.sh"):
    assert "card-line" not in (ROOT / "tools/system" / script).read_text()
print("ok - the card's line has the right numbers and ends in time")
