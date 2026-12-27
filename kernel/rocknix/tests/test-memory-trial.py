#!/usr/bin/env python3
"""The full-memory trial script: sizes, counting, and its guard's restore."""
import contextlib
import io
import json
import os
import runpy
import signal
import subprocess
from host_wait import process_read, process_wait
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
       "peak_used_kib": 204800, "lowest_available_kib": 102400, "ended_early": True, "pgmajfault": 4, "oom_kill": 1, "first_picture_ms": 900,
       "start": {"late": 2}, "play": {"late": 3, "per_second": 59.7}}
assert "g | 1GB | zram | 2 | 200 | 100 | 4 | 2/3 | 59.7 | 900 | 2 | 2" in trial["report"]([json.dumps(row)] * 2)

assert trial["actions"]("wait:5,state,press:start,wait:2,press:east") == [
    (5.0, "state"), (5.3, "press:start"), (7.6, "press:east")]
for bad in ("press:x", "jump", "state:1"):
    try:
        trial["actions"](bad)
    except SystemExit:
        continue
    raise AssertionError(bad)

def child_observation_available():
    """Probe /proc's children list with a known, independent parent and child."""
    command = (
        "import subprocess, sys\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
        "try:\n"
        "    print(child.pid, flush=True)\n"
        "    sys.stdin.read()\n"
        "finally:\n"
        "    child.terminate()\n"
        "    child.wait()\n"
    )
    with subprocess.Popen([sys.executable, "-c", command], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as probe:
        line = process_read(probe, probe.stdout.readline, "child observation PID")
        try:
            known = int(line)
            children = Path(f"/proc/{probe.pid}/task/{probe.pid}/children")
            try:
                observed = children.read_text().split()
            except (FileNotFoundError, PermissionError):
                # Only this independent facility may be absent: both processes
                # are still alive and visible while the parent waits for EOF.
                assert probe.poll() is None
                for pid in (probe.pid, known):
                    assert Path(f"/proc/{pid}/status").read_text().startswith("Name:")
                return False
            assert str(known) in observed, observed
            return True
        finally:
            probe.stdin.close()
            assert process_wait(probe, "child observation exit", 5) == 0


observe_guard = child_observation_available()

# The guard frees the reservation and puts the settings and the menu back when
# its owner ends it, when the owner is killed outright, and when its time limit
# passes. With the privilege to lock memory the reservation is the real 1 GB
# handheld's size on a host that has it to spare.
with tempfile.TemporaryDirectory() as tmp:
    vm = Path(tmp) / "proc/sys/vm"
    vm.mkdir(parents=True)
    (Path(tmp) / "proc/meminfo").write_text("MemAvailable: 900000 kB\n")
    log = Path(tmp) / "systemctl.log"
    systemctl = Path(tmp) / "systemctl"
    systemctl.write_text(f'#!/bin/sh\necho "$@" >>{log}\n')
    systemctl.chmod(0o755)
    host = trial["table"](Path("/proc/meminfo").read_text())["MemAvailable"]
    size = 1_038_536 if os.geteuid() == 0 and host > 3_000_000 else 4096
    owner = ("import runpy, sys, time\n"
             f"t = runpy.run_path({str(SCRIPT)!r})\n"
             "end = t['guard'](int(sys.argv[3]), float(sys.argv[1]), "
             "{'swappiness': '60', 'page-cluster': '3'}, False, True)\n"
             "for n in ('swappiness', 'page-cluster'): t['write']('/proc/sys/vm/' + n, 0)\n"
             "print('held', flush=True)\n"
             "time.sleep(float(sys.argv[2]))\n"
             "assert end() is False\n")

    def restored():
        return ((vm / "swappiness").read_text() == "60" and
                (vm / "page-cluster").read_text() == "3" and
                log.exists() and log.read_text().endswith("start essway\n"))

    def start(limit, sleep):
        log.unlink(missing_ok=True)
        child = subprocess.Popen([sys.executable, "-c", owner, str(limit), str(sleep), str(size)],
                                 env=dict(os.environ, MEMTRIAL_ROOT=tmp,
                                          MEMTRIAL_SYSTEMCTL=str(systemctl)),
                                 stdout=subprocess.PIPE, text=True)
        assert process_read(child, child.stdout.readline, "memory trial guard held") == "held\n", "guard did not start"
        return child

    def until(what):
        end = time.monotonic() + 10
        while not what():
            assert time.monotonic() < end, "guard did not restore"
            time.sleep(.01)

    def gone(pid):
        try:
            return "State:\tZ" in Path(f"/proc/{pid}/status").read_text()
        except (FileNotFoundError, ProcessLookupError):
            return True

    assert start(30, 0).wait(10) == 0 and restored()

    child = start(30, 30)
    assert not restored()
    if observe_guard:
        guard = int(Path(f"/proc/{child.pid}/task/{child.pid}/children").read_text().split()[0])
        if os.geteuid() == 0:
            locked = trial["table"](Path(f"/proc/{guard}/status").read_text())["VmLck"]
            assert not locked or locked >= size, locked  # 0: no privilege to lock
    child.send_signal(signal.SIGKILL)
    child.wait(5)
    if observe_guard:
        until(lambda: gone(guard))
        assert restored()
    else:
        # Even without the PID, settings and menu restoration must still happen.
        until(restored)

    child = start(.2, 3)
    until(restored)  # the limit, with the owner still running
    assert child.poll() is None
    child.wait(10)
if not observe_guard:
    print("PASS memory trial: graceful, SIGKILL and time-limit restoration")
    print("SKIP: /proc task children list unavailable on this host (guard PID, VmLck and exit observation)")
    raise SystemExit(77)
print(f"PASS memory trial, {size} KiB reservation freed after SIGKILL")
