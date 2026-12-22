"""Optional full serial/stderr capture for disposable rescue/update guests."""
import contextlib
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time


def guest_jobs():
    """Keep the default, with a bounded explicit limit for shared cloud VMs."""
    value = os.environ.get("QEMU_GUEST_JOBS")
    if value is None:
        return max(1, min(6, (os.cpu_count() or 2)-1))
    if not value.isascii() or not value.isdecimal() or not 1 <= int(value) <= 6:
        raise ValueError("QEMU_GUEST_JOBS must be 1 through 6")
    return int(value)


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def awake(command, every=5):
    """Yield the command with a monitor socket that is touched every few seconds.

    QEMU 8.2.2's main loop can miss a wakeup: one guest stood still for minutes
    with a card transfer and an expired timer waiting (docs/ONE_BUILD_UPDATE.md).
    Any event makes the loop look again, so a miss costs seconds, not the run.
    """
    with tempfile.TemporaryDirectory(prefix="qemu-") as d:
        path, done = f"{d}/monitor", threading.Event()

        def touch():
            while not done.wait(every):
                with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX) as s:
                    s.connect(path)

        thread = threading.Thread(target=touch, daemon=True)
        thread.start()
        try:
            yield [*command, "-monitor", f"unix:{path},server=on,wait=off"]
        finally:
            done.set()
            thread.join()


def capture(command, *, stage, at, release, card, initrd, label=None):
    """Return (completed process, log directory or None).

    Default behavior is the existing 600-second command and in-memory
    capture. An opt-in timeout/log directory also enables a 5-second kill
    grace; when logging, the files are visible during execution and survive
    cleanup of the disposable card. The optional path is a local host path,
    never a guest/card mount.
    """
    directory = os.environ.get("QEMU_GUEST_LOG_DIR")
    limit = os.environ.get("QEMU_GUEST_TIMEOUT")
    if limit is not None and (not limit.isascii() or not limit.isdecimal() or int(limit) <= 0):
        raise ValueError("QEMU_GUEST_TIMEOUT must be positive whole seconds")
    seconds = int(limit) if limit is not None else 600
    timeout = ["timeout"] + (["-k", "5"] if directory or limit is not None else []) + [str(seconds)]
    with awake(command) as command:
        return _capture(timeout + [str(a) for a in command], directory, seconds, stage=stage, at=at,
                        release=release, card=card, initrd=initrd, label=label)


def _capture(args, directory, seconds, *, stage, at, release, card, initrd, label):
    if not directory:
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True), None

    parent = Path(directory).resolve()
    parent.mkdir(parents=True, exist_ok=True)
    log = Path(tempfile.mkdtemp(prefix="guest-", dir=parent))
    meta = dict(label=label, stage=stage, at=at, release_hint=release,
                card=Path(card).name, initrd=Path(initrd).name, timeout_seconds=seconds,
                kill_grace_seconds=5, started_utc=now(), state="running")
    record = log / "run.json"

    def save():
        # Readers can distinguish a running capture from a completed one.
        temporary = record.with_suffix(".tmp")
        temporary.write_text(json.dumps(meta, indent=2) + "\n")
        temporary.replace(record)

    start = time.monotonic()
    save()
    print(f"guest start {label or stage}: {log}", flush=True)
    try:
        with (log / "serial.stdout").open("xb") as out, (log / "qemu.stderr").open("xb") as err:
            p = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
        meta["returncode"] = p.returncode
        meta["state"] = {0: "returned", 124: "timeout", 137: "killed-137", -9: "killed-signal"}.get(
            p.returncode, "nonzero")
        # 137 can be timeout's kill escalation or another SIGKILL; record the
        # observed status without implying a timeout cause not measured here.
        serial = (log / "serial.stdout").read_text(errors="replace")
        errors = (log / "qemu.stderr").read_text(errors="replace")
        meta["observed_running"] = [row.removeprefix("RUNNING ") for row in serial.splitlines()
                                    if row.startswith("RUNNING ")]
        return subprocess.CompletedProcess(args, p.returncode, serial, errors), log
    except BaseException as error:
        meta.update(state="capture-error", error_type=type(error).__name__)
        raise
    finally:
        meta.update(elapsed_seconds=round(time.monotonic() - start, 6), ended_utc=now())
        save()
        print(f"guest end {label or stage}: {meta['state']} {meta['elapsed_seconds']:.2f}s {log}", flush=True)
