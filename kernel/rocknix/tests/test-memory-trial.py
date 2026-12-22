#!/usr/bin/env python3
"""The full-memory trial script: sizes, counting, and its guard's restore."""
import contextlib
import io
import json
import os
import runpy
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "tools/system/memory-trial.py"
if not sys.platform.startswith("linux"):
    print("SKIP: needs Linux")
    raise SystemExit(77)

trial = runpy.run_path(str(SCRIPT))

# A 1 GB handheld reserves nothing by itself; a 2 GB one is left with its memory.
assert trial["reserve_kib"](1006000) == 0
assert 2038536 - trial["reserve_kib"](2038536) == 1000000

assert trial["table"]("MemTotal:  100 kB\npgmajfault 7\nName:\tx\n") == {"MemTotal": 100, "pgmajfault": 7}
stats = trial["frame_stats"]([0, 16000, 32000, 92000, 108000])
assert stats == {"pictures": 5, "per_second": 37.0, "late": 1, "longest_ms": 60.0}
assert trial["frame_stats"]([])["late"] == 0

row = {"game": "g", "total_kib": 2038536, "reserved_kib": 1038536, "arm": "zram",
       "peak_used_kib": 204800, "pgmajfault": 4, "oom_kill": 1, "first_picture_ms": 900,
       "start": {"late": 2}, "play": {"late": 3, "per_second": 59.7}}
assert "g | 1GB | zram | 2 | 200 | 4 | 2/3 | 59.7 | 900 | 2" in trial["report"]([json.dumps(row)] * 2)

# The guard puts the settings back when its owner ends it, when the owner is
# killed outright, and when its time limit passes.
with tempfile.TemporaryDirectory() as tmp:
    vm = Path(tmp) / "proc/sys/vm"
    vm.mkdir(parents=True)
    owner = ("import runpy, sys, time\n"
             f"t = runpy.run_path({str(SCRIPT)!r})\n"
             "end = t['guard'](64, float(sys.argv[1]), {'swappiness': '60', 'page-cluster': '3'}, False)\n"
             "for n in ('swappiness', 'page-cluster'): t['write']('/proc/sys/vm/' + n, 0)\n"
             "print('held', flush=True)\n"
             "time.sleep(float(sys.argv[2]))\n"
             "end()\n")

    def restored():
        return ((vm / "swappiness").read_text() == "60" and
                (vm / "page-cluster").read_text() == "3")

    def start(limit, sleep):
        child = subprocess.Popen([sys.executable, "-c", owner, str(limit), str(sleep)],
                                 env=dict(os.environ, MEMTRIAL_ROOT=tmp),
                                 stdout=subprocess.PIPE, text=True)
        assert child.stdout.readline() == "held\n", "guard did not start"
        return child

    def until(what):
        end = time.monotonic() + 5
        while not what():
            assert time.monotonic() < end, "guard did not restore"
            time.sleep(.01)

    assert start(30, 0).wait(5) == 0 and restored()

    child = start(30, 30)
    assert not restored()
    child.send_signal(signal.SIGKILL)
    child.wait(5)
    until(restored)

    child = start(.2, 3)
    until(restored)  # the limit, with the owner still running
    assert child.poll() is None
    child.wait(5)
print("PASS memory trial")
