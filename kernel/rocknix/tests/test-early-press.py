#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The presses of a trial start (tools/bench/early-press.c): whole events, in order, not before
their time, and no build contains the program."""
from pathlib import Path
import shutil
import struct
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("cc")
if not CC or not hasattr(time, "CLOCK_BOOTTIME"):
    print("SKIP: no C compiler or not Linux")
    sys.exit(77)

EVENT = struct.Struct("=qqHHi")
with tempfile.TemporaryDirectory() as directory:
    tmp = Path(directory)
    subprocess.run([CC, "-DBIRD_HOST", "-O1", "-Wall", "-Wextra", "-Werror", ROOT / "tools/bench/early-press.c",
                    "-o", tmp / "press"], check=True)

    def press(*args):
        (tmp / "device").write_bytes(b"")
        (tmp / "notes").write_bytes(b"")
        status = subprocess.run([tmp / "press", *map(str, args)], cwd=tmp).returncode
        return status, [EVENT.unpack(x)[2:] for x in map(bytes, zip(*[iter((tmp / "device").read_bytes())] * EVENT.size))]

    begin = int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000)
    status, events = press("device", 1, 316, begin + 300, 305)      # the first time is long gone
    assert status == 0
    assert events == [(1, 316, 1), (0, 0, 0), (1, 316, 0), (0, 0, 0), (1, 305, 1), (0, 0, 0), (1, 305, 0), (0, 0, 0)]
    lines = [dict(x.split("=") for x in line.split()[1:]) for line in (tmp / "notes").read_text().splitlines()]
    # A plain file has a position, so the notes of both presses stand one after the other.
    assert [int(x["code"]) for x in lines] == [316, 305]
    assert begin * 1000 <= int(lines[0]["at_us"]) and int(lines[1]["at_us"]) >= (begin + 300) * 1000
    # A chord goes down in one report and comes up in one.
    assert press("device", 1, "314+315") == (0, [(1, 314, 1), (1, 315, 1), (0, 0, 0), (1, 314, 0), (1, 315, 0), (0, 0, 0)])
    assert "early-press code=314+315 at_us=" in (tmp / "notes").read_text()
    start = time.monotonic()
    assert press("device", "1:80", 304) == (0, [(1, 304, 1), (0, 0, 0), (1, 304, 0), (0, 0, 0)])
    assert time.monotonic() - start >= 0.08
    for at in ("1:", "1:0", "1:10001", "1:2:3", "1:30x"):
        assert press("device", 1, 305, at, 304) == (1, [])
    # It waits for the device until the first press is due.
    (tmp / "device").unlink()
    soon = int(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000) + 400
    late = subprocess.Popen([tmp / "press", "device", str(soon), "305"], cwd=tmp)
    time.sleep(0.1)
    (tmp / "device").write_bytes(b"")
    assert process_wait(late, "late input device press exit") == 0 and (tmp / "device").stat().st_size == 4 * EVENT.size
    for wrong in ((), ("device",), ("device", 5), ("device", 5, 0), ("device", 5, 768), ("device", 5, 305, 6),
                  ("device", "x", 305), ("device", "", 305), ("device", 5, "305+"), ("device", 5, "+305"), ("device", 5, "305,304"), ("nothing", 5, 305)):
        assert press(*wrong) == (1, []), wrong
    if Path("/dev/full").exists():
        assert press("/dev/full", 1, 305)[0] == 2

for script in ("early.sh", "console.sh", "compose.sh"):
    assert "early-press" not in (ROOT / "tools/system" / script).read_text()
print("ok - presses of a trial start are whole, in order and in time")
