#!/usr/bin/env python3
"""tools/system/sum-check.c: built for AArch64 and run under qemu-user against made-up sysfs files."""
# SPDX-License-Identifier: GPL-2.0-or-later
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[3] / "tools/system/sum-check.c"
POLICY = "sys/devices/system/cpu/cpufreq/policy0"

clang = shutil.which("clang")
qemu = shutil.which("qemu-aarch64-static") or shutil.which("qemu-aarch64")


def skip(why):
    print(f"SKIP: {why}")
    sys.exit(77)


if not clang or not shutil.which("ld.lld"):
    skip("no clang with lld")

with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    program = root / "sum-check"
    subprocess.run([clang, "--target=aarch64-linux-gnu", "-mcpu=cortex-a53", "-O2", "-static", "-nostdlib",
                    "-ffreestanding", "-fno-builtin", "-fuse-ld=lld", "-Wall", "-Wextra", "-Werror",
                    "-o", program, SOURCE], check=True)
    if not qemu:
        skip("built, but no qemu-aarch64 to run it")

    files = {f"{POLICY}/scaling_governor": "ondemand", f"{POLICY}/scaling_max_freq": "1416000",
             f"{POLICY}/scaling_cur_freq": "1416000",
             f"{POLICY}/scaling_available_frequencies": "480000 1008000 1416000",
             "sys/class/regulator/regulator.3/name": "vdd-cpu",
             "sys/class/regulator/regulator.3/microvolts": "1100000",
             "sys/class/thermal/thermal_zone0/temp": "45000",
             "sys/class/power_supply/battery/capacity": "80"}
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text + "\n")
    (root / "run/bird").mkdir(parents=True)

    def run(*arguments, seconds=None):
        (root / "log").unlink(missing_ok=True)
        child = subprocess.Popen([qemu, program, "--root", root, "--log", "/log", "--no-watchdog", *arguments],
                                 stdout=subprocess.DEVNULL)
        if seconds:
            time.sleep(seconds)
            child.send_signal(signal.SIGHUP)  # a closed session must not end it
            time.sleep(1)
            assert child.poll() is None, "ended on SIGHUP"
            child.send_signal(signal.SIGTERM)
        code = child.wait(timeout=60)
        return code, (root / "log").read_text()

    code, log = run("--step", seconds=3)
    assert code == 0 and "end: signal" in log and " wrong=0 " in log and "uv=1100000" in log, log
    assert (root / f"{POLICY}/scaling_governor").read_text().strip() == "ondemand"
    assert (root / f"{POLICY}/scaling_max_freq").read_text().strip() == "1416000"

    code, log = run("--inject", seconds=3)
    assert code == 1 and "WRONG sum core=" in log and "bits=0000000100000000" in log, log
    assert log.count("WRONG") <= 50, "a broken core must not fill the card"

    state = subprocess.run([qemu, program, "--root", root, "--regs"], capture_output=True, text=True, check=True).stdout
    assert state.startswith("state khz=1416000 uv=1100000 mC=45000") and "r81=" not in state, state
    assert (root / f"{POLICY}/scaling_governor").read_text().strip() == "ondemand"

    (root / "run/bird/content-runner-1.state").write_text("")
    code, log = run()
    assert code == 0 and "end: a game is running" in log, log

print("sum-check: ok")
