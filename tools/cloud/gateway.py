#!/usr/bin/env python3
"""The only command Dot's cloud VM can run on the Mac.

Installed as a forced command for one SSH key (see tools/cloud/README.md).
The VM's requested command arrives in SSH_ORIGINAL_COMMAND and must be one of
the verbs below. There is no shell, no file path from the VM, no loader,
partition or card write, and never unit A.

Everything is off until dani turns it on:

    tools/cloud/gateway.py enable files     builds in, test inputs out
    tools/cloud/gateway.py enable C         Dot may use C (only when no Mac worker does)
    tools/cloud/gateway.py disable C        (or: disable all)
    tools/cloud/gateway.py status

Verbs from the VM:
    status
    inputs                                  tar of the pinned ROCKNIX test inputs
    put-build NAME                          tar with SHA256SUMS on stdin -> kernel/work/cloud-inbox/NAME
    snapshot U | logs U                     logs comes back as a tar
    bench U boot-sample|boot-clock|mem [--clock]
    bench U boot N                          N <= 10 restarts, watched
    trial U send BUILD                      RAM-only trial: no card write, no restart
    trial U run source|installed SECONDS [--idle] [COMMAND]
"""
import fcntl
import io
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

REPO = Path(os.environ.get("BIRDGW_REPO") or Path(__file__).resolve().parents[2])
HOME = Path(os.environ.get("BIRDGW_HOME") or Path.home() / ".config/birdos-gateway")
INBOX = REPO / "kernel/work/cloud-inbox"
INPUT_TREES = ("rocknix-system-exact-20260701", "rocknix-official-initramfs-20260701")
UNITS = {"B", "C"}                     # A is never reachable, whatever the config says
DEFAULT_WRAPPERS = {u: f"kernel/work/integration-08fe2b7/{u}.py" for u in UNITS}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
MAX_BUILD = 4 << 30
KEEP_BUILDS = 2                        # current plus last known good
MIN_BATTERY = 20
RECHECK = float(os.environ.get("BIRDGW_RECHECK_SECONDS", 30))   # tests shorten the hang check
SAFE = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}


class Refused(Exception):
    pass


def log(event):
    HOME.mkdir(parents=True, exist_ok=True)
    event = dict(time=time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event)
    with open(HOME / "gateway.log", "a") as handle:
        handle.write(json.dumps(event) + "\n")


def enabled():
    try:
        return set((HOME / "enabled").read_text().split())
    except FileNotFoundError:
        return set()


def config():
    try:
        return json.loads((HOME / "config.json").read_text())
    except FileNotFoundError:
        return {}


def wrapper(unit):
    path = REPO / config().get("wrappers", {}).get(unit, DEFAULT_WRAPPERS[unit])
    if not path.is_file():
        raise Refused(f"no identity-checking wrapper for {unit} at {path}")
    return [sys.executable, "-B", str(path)]


def notify(text):
    if sys.platform == "darwin":
        subprocess.run(["osascript", "-e", f"display notification {json.dumps(text)} with title \"birdOS gateway\""],
                       capture_output=True)


def mac_worker_busy(unit, wrapper_path):
    """A Mac session already driving this unit through its wrapper."""
    out = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
    mine = {os.getpid(), os.getppid()}
    for line in out.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and int(pid) not in mine and wrapper_path in command and "gateway.py" not in command:
            return True
    return False


class Unit:
    """Hold the unit for one request: enabled, not hung, not in use on the Mac."""

    def __init__(self, unit):
        if unit not in UNITS:
            raise Refused("only B or C")
        if unit not in enabled():
            raise Refused(f"{unit} is not enabled for Dot")
        if (HOME / f"hung-{unit}").exists():
            raise Refused(f"{unit} was marked hung; dani must check it and remove {HOME}/hung-{unit}")
        self.unit, self.run = unit, wrapper(unit)
        if mac_worker_busy(unit, self.run[-1]):
            raise Refused(f"a Mac worker is using {unit}")
        self.lock = open(HOME / f"{unit}.lock", "w")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refused(f"{unit} is busy with another gateway request")

    def call(self, args, timeout, **kw):
        return subprocess.run(self.run + args, timeout=timeout, **kw)

    def power_gate(self):
        probe = ("cat /sys/class/power_supply/battery/capacity /sys/class/power_supply/battery/status "
                 "/sys/class/power_supply/axp20x-usb/online")
        out = self.call(["run", probe], 60, capture_output=True, text=True)
        rows = out.stdout.split()
        if out.returncode or len(rows) < 3 or not rows[-3].isdigit():
            raise Refused(f"{self.unit} power state unreadable")
        capacity, status, online = int(rows[-3]), rows[-2], rows[-1]
        if online != "1":
            raise Refused(f"{self.unit} is not on external power")
        if capacity < MIN_BATTERY:
            raise Refused(f"{self.unit} battery {capacity}% is under {MIN_BATTERY}%")
        return f"{capacity}% {status}"

    def watched(self, args, timeout, **kw):
        """Run once. On a timeout or failure check the unit still answers; if
        not, mark it hung and take it away from Dot. Never retry."""
        try:
            result = self.call(args, timeout, **kw)
            if result.returncode == 0:
                return result
            failure = f"exit {result.returncode}"
        except subprocess.TimeoutExpired:
            failure = f"timeout after {timeout}s"
        for _ in range(6):
            try:
                if self.call(["snapshot"], 60, capture_output=True).returncode == 0:
                    raise Refused(f"{' '.join(args[:2])} failed ({failure}); {self.unit} still answers")
            except subprocess.TimeoutExpired:
                pass
            time.sleep(RECHECK)
        (HOME / f"hung-{self.unit}").write_text(f"{failure}: {args}\n")
        set_enabled(enabled() - {self.unit})
        notify(f"{self.unit} stopped answering after a Dot request; it is disabled for Dot")
        raise Refused(f"{self.unit} stopped answering ({failure}); marked hung and disabled")


def set_enabled(items):
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "enabled").write_text("".join(f"{i}\n" for i in sorted(items)))


def need_files():
    if "files" not in enabled():
        raise Refused("file exchange is not enabled")


def put_build(name, stream):
    need_files()
    if not NAME.match(name):
        raise Refused("bad build name")
    INBOX.mkdir(parents=True, exist_ok=True)
    target, partial = INBOX / name, INBOX / f".{name}.partial"
    if target.exists():
        raise Refused(f"{name} already exists")
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir()
    try:
        counted = _Counted(stream)
        with tarfile.open(fileobj=counted, mode="r|*") as archive:
            for member in archive:
                parts = Path(member.name).parts
                if member.name.startswith("/") or ".." in parts or not (member.isfile() or member.isdir()
                                                                      or member.islnk()):
                    raise Refused(f"unsafe member {member.name}")
                if member.islnk() and (member.linkname.startswith("/") or ".." in Path(member.linkname).parts):
                    raise Refused(f"unsafe link {member.name}")
                archive.extract(member, partial, **SAFE)
        sums = partial / "SHA256SUMS"
        if not sums.is_file():
            raise Refused("no SHA256SUMS")
        listed = set()
        for line in sums.read_text().splitlines():
            digest, _, rel = line.partition("  ")
            path = partial / rel
            if ".." in Path(rel).parts or not path.is_file() or _sha256(path) != digest:
                raise Refused(f"checksum mismatch: {rel}")
            listed.add(rel)
        present = {str(p.relative_to(partial)) for p in partial.rglob("*") if p.is_file()} - {"SHA256SUMS"}
        if present != listed:
            raise Refused(f"files outside SHA256SUMS: {sorted(present - listed)[:5]}")
        partial.rename(target)
    finally:
        shutil.rmtree(partial, ignore_errors=True)
    builds = sorted((p for p in INBOX.iterdir() if p.is_dir() and not p.name.startswith(".")),
                    key=lambda p: p.stat().st_mtime)
    for old in builds[:-KEEP_BUILDS]:
        shutil.rmtree(old)
    return f"{name}: {len(listed)} files verified, {counted.total} bytes"


class _Counted(io.RawIOBase):
    def __init__(self, stream):
        self.stream, self.total = stream, 0

    def readable(self):
        return True

    def readinto(self, buffer):
        data = self.stream.read(len(buffer))
        self.total += len(data)
        if self.total > MAX_BUILD:
            raise Refused("build larger than 4 GiB")
        buffer[:len(data)] = data
        return len(data)


def _sha256(path):
    total = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            total.update(block)
    return total.hexdigest()


def inputs(out):
    need_files()
    work = REPO / "kernel/work"
    if not all((work / t).is_dir() for t in INPUT_TREES):
        raise Refused("test inputs are not on this Mac")
    with tarfile.open(fileobj=out, mode="w|") as archive:
        for tree in INPUT_TREES:
            archive.add(work / tree, arcname=tree)


def logs(unit, out):
    import tempfile
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "logs"
        unit.watched(["logs", str(dest)], 180, stdout=subprocess.DEVNULL)
        with tarfile.open(fileobj=out, mode="w|gz") as archive:
            archive.add(dest, arcname=f"{unit.unit}-logs")


def status():
    held = enabled()
    return json.dumps(dict(
        enabled=sorted(held), units={u: dict(enabled=u in held, hung=(HOME / f"hung-{u}").exists())
                                     for u in sorted(UNITS)},
        builds=sorted(p.name for p in INBOX.iterdir() if p.is_dir() and not p.name.startswith("."))
        if INBOX.is_dir() else []))


def serve(words, stdin, stdout):
    verb, args = (words[0], words[1:]) if words else ("", [])
    if verb == "status" and not args:
        return status()
    if verb == "inputs" and not args:
        inputs(stdout)
        return None
    if verb == "put-build" and len(args) == 1:
        return put_build(args[0], stdin)
    if verb in ("snapshot", "logs", "bench", "trial") and args:
        unit = Unit(args[0])
        rest = args[1:]
        if verb == "snapshot" and not rest:
            unit.watched(["snapshot"], 120, stdout=stdout)
            return None
        if verb == "logs" and not rest:
            logs(unit, stdout)
            return None
        if verb == "bench" and rest and rest[0] in ("boot-sample", "boot-clock", "mem") \
                and set(rest[1:]) <= {"--clock"}:
            unit.power_gate()
            unit.watched(["bench", *rest], 300, stdout=stdout)
            return None
        if verb == "bench" and len(rest) == 2 and rest[0] == "boot" and rest[1].isdigit() \
                and 1 <= int(rest[1]) <= 10:
            unit.power_gate()
            unit.watched(["bench", "boot", "-n", rest[1], "--clock"], 300 * int(rest[1]), stdout=stdout)
            return None
        if verb == "trial" and len(rest) == 2 and rest[0] == "send" and NAME.match(rest[1]):
            build = INBOX / rest[1]
            rom = config().get("trial_rom")
            if not build.is_dir() or not rom or not Path(rom).is_file():
                raise Refused("unknown build, or no trial_rom in config.json")
            unit.power_gate()
            env = dict(os.environ, BIRD_TRIAL_RUN=" ".join(unit.run + ["run"]))
            result = subprocess.run([str(REPO / "tools/system/trial.sh"), "send", str(build), rom],
                                    env=env, timeout=900, stdout=stdout)
            if result.returncode:
                raise Refused(f"trial send failed with exit {result.returncode}")
            return None
        if verb == "trial" and len(rest) >= 3 and rest[0] == "run" and rest[1] in ("source", "installed") \
                and rest[2].isdigit() and 1 <= int(rest[2]) <= 600:
            # trial.py gates power, the 70% limiter, heat and the CPU mask itself,
            # keeps every write in RAM and ends within ten minutes.
            extra = rest[3:]
            if extra[:1] == ["--idle"]:
                extra = extra[1:]
            if len(extra) > 1 or any(len(a) > 512 or not a.isprintable() for a in extra):
                raise Refused("one printable probe command of at most 512 characters")
            env = dict(os.environ, BIRD_TRIAL_RUN=" ".join(unit.run + ["run"]))
            result = subprocess.run([str(REPO / "tools/system/trial.sh"), "run", *rest[1:]],
                                    env=env, timeout=int(rest[2]) + 300, stdout=stdout)
            if result.returncode:
                unit.watched(["snapshot"], 120, stdout=subprocess.DEVNULL)
                raise Refused(f"trial exited {result.returncode}; {unit.unit} still answers")
            return None
    raise Refused("unsupported request")


def admin(argv):
    if argv[:1] == ["status"]:
        print(status())
    elif len(argv) == 2 and argv[0] in ("enable", "disable"):
        item, held = argv[1], enabled()
        if item == "all" and argv[0] == "disable":
            held = set()
        elif item in UNITS | {"files"}:
            held = held | {item} if argv[0] == "enable" else held - {item}
        else:
            raise SystemExit("enable/disable takes files, B or C (disable also takes all)")
        set_enabled(held)
        log(dict(admin=argv))
        print(status())
    else:
        raise SystemExit(__doc__)


def main():
    original = os.environ.get("SSH_ORIGINAL_COMMAND")
    if original is None and "SSH_CONNECTION" not in os.environ:
        return admin(sys.argv[1:])            # dani at the Mac's own terminal
    original = original or ""
    try:
        words = shlex.split(original)
    except ValueError:
        words = []
    stdout = sys.stdout.buffer
    try:
        message = serve(words, sys.stdin.buffer, stdout)
        stdout.flush()
        log(dict(request=words[:4], result="ok"))
        if message:
            print(message, file=sys.stderr if words[:1] == ["inputs"] else sys.stdout, flush=True)
        return 0
    except (Refused, subprocess.TimeoutExpired) as error:
        log(dict(request=words[:4], result=f"refused: {error}"))
        print(f"refused: {error}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
