#!/usr/bin/env python3
"""The feeder trial.py leaves on the handheld: a lease nobody renews ends in an orderly restart."""
import gzip
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace

TRIAL = runpy.run_path(str(Path(__file__).resolve().parents[2] / "uboot-fast/jump/trial.py"), run_name="trial")


def feeder(tmp, uptime, lease=None):
    """FEEDER with /proc, /run and the two programs in tmp, and time ten times as fast."""
    text = TRIAL["FEEDER"]
    for where in ("/proc/", "/run/", "/dev/kmsg", "/sys/class/watchdog"):
        assert where in text, where
        text = text.replace(where, f"{tmp}{where}")
    (tmp / "proc/uptime").write_text(f"{uptime}.00 0.00\n")
    env = {**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}
    return subprocess.run(["sh", "-c", text], env=env, capture_output=True, text=True, timeout=10)


def program(tmp, name, text):
    (tmp / name).write_text("#!/bin/sh\n" + text)
    (tmp / name).chmod(0o755)


def until(what, limit=10):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


def early_script(files):
    """The last /bird-early.sh, the one Linux keeps."""
    at = files.rindex(b"bird-early.sh\0")
    return files[at + 14:files.rindex(b"070701")].strip(b"\0")


# The late code of a kernel in two parts ends the archive's file, and only its own kernel starts with it.
with tempfile.TemporaryDirectory() as folder:
    boot = Path(folder)
    (boot / "extlinux").mkdir()
    (boot / "extlinux/extlinux.conf").write_text("LABEL BIRD\n  APPEND bird_release=v1\n")
    for name, data in (("KERNEL", b"whole"), ("dtb.img", b"tree"), ("bird-initramfs.cpio.gz", b"\x1f\x8barchive"), ("split", b"front")):
        (boot / name).write_bytes(data)
    late = b"BIRDLATE" + (4096).to_bytes(8, "little") + hashlib.sha256(b"front").digest() + hashlib.sha256(b"late" * 1024).digest()[:16] + b"late" * 1024
    disk = TRIAL["image"](boot, boot / "split", fed=True, late=late)[1]
    at = disk.index(b"\x1f\x8barchive")
    assert disk[at:at + 8192] == b"\x1f\x8barchive".ljust(4032, b"\0") + late
    assert b"BIRDLATE" not in TRIAL["image"](boot, fed=True)[1]
    try:
        TRIAL["image"](boot, fed=True, late=late)
    except SystemExit as error:
        assert "another kernel" in str(error)
    else:
        raise AssertionError("a kernel started with the late code of another")
    (boot / "split").write_bytes(bytes.fromhex("5b2a4d1838000000") + b"arm64-2\0" + bytes(32) + (4096).to_bytes(8, "little") + bytes(8))
    try:
        TRIAL["image"](boot, boot / "split", fed=True)
    except SystemExit as error:
        assert "needs its late code" in str(error)
    else:
        raise AssertionError("a kernel started without its late code")

    # A build with both kernels: the late code is FAST's, and START finds both files. A kernel of the caller's own is the only one.
    (boot / "FAST").write_bytes(b"front")
    disk = TRIAL["image"](boot, fed=True, late=late)[1]
    assert disk.count(b"KERNEL     ") == disk.count(b"FAST       ") == 1 and b"whole" in disk and b"front" in disk
    assert b"FAST       " not in TRIAL["image"](boot, boot / "FAST", fed=True, late=late)[1]
    (boot / "FAST").unlink()     # and both of another build beside an installed one that has only one
    given = TRIAL["image"](boot, boot / "KERNEL", fed=True, late=late, fast=b"front")[1]
    assert given == disk
    (boot / "FAST").write_bytes(b"other")
    try:
        TRIAL["image"](boot, fed=True, late=late)
    except SystemExit as error:
        assert "another kernel" in str(error)
    else:
        raise AssertionError("FAST was taken with the late code of another")

# --whole: the clock chip's word names this build's whole kernel only as long as the trial runs, also one that fails.
clock, writes = {"word": 0x12345600}, []


def clock_chip(command, **_):
    for part in command.split(";"):
        words = part.split()
        if len(words) == 4:
            clock["word"] = int(words[3], 16)
            writes.append(clock["word"])
    return f"0x{clock['word']:08X}"


starts_whole = TRIAL["starts_whole"]
starts_whole.__wrapped__.__globals__.update(ssh=clock_chip, wait=lambda *_: "back")
for fails in (False, True):
    writes.clear()
    try:
        with starts_whole("v1"):
            assert clock["word"] == TRIAL["release_word"]("v1", 0x10) and clock["word"] & 255 == 0x10
            if fails:
                raise SystemExit("the trial restarted")
    except SystemExit:
        assert fails
    assert writes == [TRIAL["release_word"]("v1", 0x10), 0x12345600], writes

# A start whose storage never comes waits for the timer. Switched off, nobody could be there to switch it on.
root = Path(__file__).resolve().parents[3]
record = runpy.run_path(str(root / "kernel/rocknix/trim/test-lean-initramfs.py"))["record"]
script = (root / "kernel/rocknix/stock-root/bird-early.sh").read_bytes()
early = b"".join(gzip.compress(files + record("TRAILER!!!") + bytes(512)) + bytes(5) for files in (
    record("./usr/bin/busybox", b"program"), record("./bird-early.sh", script, 0o100755)))
trial = TRIAL["stays_on"](early)
assert trial.startswith(early) and trial[(len(early) + 3) & ~3:][:2] == b"\x1f\x8b"
kept = early_script(gzip.decompress(trial))
assert b"poweroff" in script and b"poweroff" not in kept
assert len(set(script.splitlines()) ^ set(kept.splitlines())) == 2, "more than one line changed"
try:
    TRIAL["stays_on"](gzip.compress(record("bird-early.sh", b"poweroff -f\n") + record("TRAILER!!!")))
except SystemExit:
    pass
else:
    raise AssertionError("an archive that switches off another way was taken")

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    for folder in ("proc/sys/kernel", "run/bird-data/Bird/lab", "dev", "sys/class"):
        (tmp / folder).mkdir(parents=True)
    log, sysrq = tmp / "log", tmp / "proc/sysrq-trigger"
    log.write_text("")
    program(tmp, "devmem", f'[ $# = 2 ] && {{ cat {tmp}/timer; exit; }}\n'
            f'case $1 in *b0) echo feed ;; *) echo "timer $3" ;; esac >>{log}\n')
    program(tmp, "systemctl", f'echo "$*" >>{log}\n')
    if not shutil.which("setsid"):
        # macOS has the system call but no setsid command. Start a new session
        # in the background child just as the handheld does.
        program(tmp, "setsid", """exec python3 -c 'import os, sys
os.setsid()
os.execvp(sys.argv[1], sys.argv[1:])' "$@"
""")
    program(tmp, "sleep", "exec /bin/sleep 0.0$1\n")
    (tmp / "timer").write_text("0x0\n")
    assert feeder(tmp, 100).returncode == 4, "a timer that doesn't run would never restart"
    (tmp / "timer").write_text("0xB1\n")
    (tmp / "sys/class/watchdog/watchdog0").mkdir(parents=True)
    assert feeder(tmp, 100).returncode == 3, "Linux's driver has the timer"
    (tmp / "sys/class/watchdog/watchdog0").rmdir()

    done = feeder(tmp, 100)
    assert done.returncode == 0, done.stderr
    lease = tmp / "run/bird-trial"
    assert int(lease.read_text()) == 100 + TRIAL["FEED"]
    assert until(lambda: log.read_text().count("feed") > 5)
    assert "reboot" not in log.read_text()
    assert feeder(tmp, 130).returncode == 0 and int(lease.read_text()) == 130 + TRIAL["FEED"]
    time.sleep(0.2)
    lease.write_text("")        # a lease nobody can read is not one that is over
    (tmp / "proc/uptime").write_text("150.00 0.00\n")
    time.sleep(0.2)
    lease.unlink()
    time.sleep(0.2)
    assert "reboot" not in log.read_text(), "a renewed lease ended early"

    assert feeder(tmp, 130).returncode == 0
    (tmp / "proc/uptime").write_text("176.00 0.00\n")
    assert until(sysrq.exists) and until(lambda: sysrq.read_text() == "u\n")
    lines = log.read_text().splitlines()
    at = lines.index("--no-block start reboot.target")
    assert lines[at - 1] == "timer 0", "the firmware's reset can hang beside a running timer"
    assert lines[at + 1:] == ["feed", "timer 0xB1"], "the shutdown needs time, then the timer has to end it"
    assert "uptime 176, lease 175" in (tmp / "run/bird-data/Bird/lab/trial-ended").read_text()
    assert (tmp / "proc/sys/kernel/sysrq").read_text() == "1\n"
print("ok - a lease that ends restarts in order, a hanging shutdown leaves the card read-only")

# --keep: the next trial with the same bytes reads the file that lies there and writes nothing. Any other bytes are written anew.
card, calls = {}, []


def handheld(command, data=None, **_):
    if "python3 -" in command:
        calls.append("read")
        size = re.search(r"= (\d+) \]", command)
        there = card.get("file", b"")
        return "" if size and len(there) != int(size[1]) else f"4096 {hashlib.sha256(there).hexdigest()}"
    calls.append("write")
    card["file"] = data[:-1] + b"?" if card.pop("bad", False) else data
    return ""


on_card = TRIAL["on_card"]
on_card.__globals__["ssh"] = handheld
for disk, keep, damage, want in ((b"one", True, None, ["read", "write", "read"]), (b"one", True, None, ["read"]), (b"two", True, None, ["read", "write", "read"]),
                                 (b"two", True, b"tw0", ["read", "write", "read"]), (b"two", False, None, ["write", "read"]),
                                 (b"longer", True, None, ["read", "write", "read"])):
    card["file"] = damage or card.get("file", b"")
    calls.clear()
    assert on_card(disk, keep) == 4096 and card["file"] == disk
    assert calls == want, (disk, calls)
card["bad"] = True
try:
    on_card(b"three", True)
except SystemExit as error:
    assert "other bytes" in str(error)
else:
    raise AssertionError("a damaged file was taken")

# One whole trial with a unit that answers as it should: the trial, the ordinary restart, and the card's own build again.
run_trial = TRIAL["run_trial"]
unit = {}


def answers(command, data=None, **_):
    unit["said"].append(command)
    build, line = ("v1", "bird.trial=1") if unit["runs"] == "trial" else ("v0", "")
    if "bird,boot-form" in command and "tr -d" in command:
        return unit["took"]
    if "reboot.target" in command:
        unit["runs"] = "own"
    return (build if "bird_release" in command else line if command == "cat /proc/cmdline" else
            "/run/bird/application-contract-ready\n71" if "pgrep" in command else "")


def waits(previous, limit):
    unit["runs"] = "trial" if previous == "own" else unit["runs"]
    return unit["runs"]


run_trial.__globals__.update(ssh=answers, wait=waits, boot_id=lambda: unit["runs"], jump=lambda *_: ("own", 1))
with tempfile.TemporaryDirectory() as folder:
    args = SimpleNamespace(append="", out=Path(folder), hang=False, linux_dog=True, minutes=0, sample=False, check=None, keep=False, initrd=None)
    for kind, took, good in ((None, "", True), ("fast", "fast", True), ("whole", "whole", True), ("whole", "fast", False)):
        unit.update(runs="own", took=took, said=[])
        assert run_trial(args, b"", b"", "v1", "v0", kind) == (not good), (kind, took)
        assert unit["runs"] == "own" and "trial.img" in unit["said"][-1], "a trial that fails has to end in order too"
        assert (Path(folder) / "trial.txt").is_file()
print("ok - a trial of one kernel or of either of two ends in the card's own build")
