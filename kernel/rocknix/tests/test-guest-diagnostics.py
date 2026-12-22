#!/usr/bin/env python3
"""Guest monitor facility and mock-only boot diagnostics/filesystem checks."""
import contextlib
import errno
import io
import json
import runpy
import socket
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/cloud"))
import guest_diagnostics
from guest_diagnostics import awake, capture

def monitor_unavailable():
    """Probe a plain independent local socket, not the production helper."""
    with tempfile.TemporaryDirectory(prefix="qemu-probe-") as d:
        path = str(Path(d) / "monitor")
        try:
            with socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_UNIX) as client:
                listener.settimeout(2)
                client.settimeout(2)
                listener.bind(path)
                listener.listen()
                client.connect(path)
                listener.accept()[0].close()
        except OSError as error:
            # Only explicit host facility denials qualify. Timeouts,
            # unexpected path errors, and the real monitor test never skip.
            if error.errno not in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT,
                                   errno.EPROTONOSUPPORT, errno.ENOSYS):
                raise
            return errno.errorcode[error.errno]
    return None


# The keep-awake socket: added to the command, and really touched.
unavailable = monitor_unavailable()
if unavailable is None:
    with awake(["qemu"], every=0.01) as (name, option, where), socket.socket(socket.AF_UNIX) as monitor:
        assert (name, option) == ("qemu", "-monitor") and where.endswith(",server=on,wait=off")
        monitor.settimeout(10)
        monitor.bind(where.removeprefix("unix:").split(",")[0])
        monitor.listen()
        monitor.accept()[0].close()
        monitor.accept()[0].close()
guest_diagnostics.awake = contextlib.nullcontext

command = ["qemu-system-aarch64", "-L", "/fixture/qemu-data"]
kwargs = dict(stage="tool keys=AA", at="", release="v1", card=Path("/fixture/card"),
              initrd="initrd", label="keep-v3")
with patch.dict(os.environ, {}, clear=True):
    done = subprocess.CompletedProcess(command, 0, "stdout", "stderr")
    with patch("subprocess.run", return_value=done) as mock:
        assert capture(command, **kwargs) == (done, None)
        mock.assert_called_once_with(["timeout", "600", *command], stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True)
    with patch.dict(os.environ, {"QEMU_GUEST_TIMEOUT": "17"}), patch("subprocess.run", return_value=done) as mock:
        capture(command, **kwargs)
        mock.assert_called_once_with(["timeout", "-k", "5", "17", *command], stdin=subprocess.DEVNULL,
                                     capture_output=True, text=True)
    for bad in ("", "-2", "0", "1e3", "4.5", "1;echo"):
        with patch.dict(os.environ, {"QEMU_GUEST_TIMEOUT": bad}), patch("subprocess.run") as mock:
            try:
                capture(command, **kwargs)
            except ValueError:
                pass
            else:
                raise AssertionError(f"accepted invalid timeout: {bad!r}")
            mock.assert_not_called()
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {
            "QEMU_GUEST_LOG_DIR": d, "QEMU_GUEST_TIMEOUT": "42"}):
        parent = Path(d).resolve()
        logs = set()
        for status, state in [(0, "returned"), (124, "timeout"), (137, "killed-137"), (-9, "killed-signal")]:
            def process(args, *, stdin, stdout, stderr):
                assert args == ["timeout", "-k", "5", "42", *command] and stdin == subprocess.DEVNULL
                run = Path(stdout.name).parent
                before = json.loads((run / "run.json").read_text())
                assert before["state"] == "running" and before["label"] == "keep-v3"
                stdout.write(b"RUNNING v3\r\n" + b"A"*4000)
                stdout.flush()
                assert (run / "serial.stdout").stat().st_size > 3000
                stderr.write(b"qemu error detail\n")
                return subprocess.CompletedProcess(args, status)

            with patch("subprocess.run", side_effect=process) as mock:
                done, log = capture(command, **kwargs)
            mock.assert_called_once()
            assert done.returncode == status and len(done.stdout) > 4000
            assert done.stderr == "qemu error detail\n"
            assert log not in logs and log.parent == parent
            logs.add(log)
            assert (log / "serial.stdout").read_bytes() == b"RUNNING v3\r\n" + b"A"*4000
            assert (log / "qemu.stderr").read_text() == done.stderr
            meta = json.loads((log / "run.json").read_text())
            assert meta["state"] == state and meta["returncode"] == status
            assert meta["observed_running"] == ["v3"]
            assert meta["label"] == kwargs["label"] and meta["stage"] == kwargs["stage"]
            assert meta["timeout_seconds"] == 42 and meta["kill_grace_seconds"] == 5
            assert meta["elapsed_seconds"] >= 0 and meta["started_utc"] <= meta["ended_utc"]
        with patch("subprocess.run", side_effect=FileNotFoundError("mock executable")):
            try:
                capture(command, **kwargs)
            except FileNotFoundError:
                pass
            else:
                raise AssertionError("failed launch was hidden")
        failed, = set(parent.iterdir()) - logs
        meta = json.loads((failed / "run.json").read_text())
        assert meta["state"] == "capture-error" and "ended_utc" in meta
print("Mock-only guest diagnostics: defaults, exact logs, 124/137 status, failed launch, no QEMU")


# Synthetic read-only checker: keep strict status and expose both diagnostics.
# No real disk, mount, filesystem writes, or QEMU in this host test.
rescue_guest = runpy.run_path(str(ROOT / "tools/cloud/check-rescue-guest.py"))
guest = rescue_guest["Guest"].__new__(rescue_guest["Guest"])
def extract(*args, **kwargs):
    Path(next(arg[3:] for arg in args if arg.startswith("of="))).touch()

with tempfile.TemporaryDirectory() as directory:
    card = Path(directory) / "control.img"
    for statuses in ([0, 0], [1]):
        outcomes = iter(statuses)
        def check(args, **kwargs):
            assert args[1] == "-n"
            return subprocess.CompletedProcess(args, next(outcomes), "stdout\n", "stderr\n")

        out, err = io.StringIO(), io.StringIO()
        with (patch.dict(guest.check_volumes.__func__.__globals__, {"run": extract}),
              patch("subprocess.run", side_effect=check),
              contextlib.redirect_stdout(out), contextlib.redirect_stderr(err)):
            try:
                guest.check_volumes(card)
                assert statuses == [0, 0]
            except subprocess.CalledProcessError as error:
                assert statuses == [1] and error.returncode == 1
        assert not card.with_suffix(".part").exists()
        if statuses == [1]:
            assert out.getvalue() == "stdout\n" and err.getvalue() == "stderr\n"
        else:
            assert not out.getvalue() and not err.getvalue()
print("Mock-only filesystem check: diagnostics retained on failure, status unchanged, extracted copy removed")
if unavailable is not None:
    print(f"SKIP: independent AF_UNIX monitor probe denied ({unavailable}); other checks passed")
    raise SystemExit(77)
