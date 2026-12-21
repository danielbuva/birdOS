"""Check exact foreground ownership with real, disposable systemd scopes."""
from contextlib import contextmanager
import os
import select
import signal
from pathlib import Path
import subprocess
import sys
import tempfile
import time

# Under bird-init (PID 1) bird-scope uses its native backend, not systemd's bus.
NATIVE = Path("/run/bird/init.sock").exists()


def check(client, helper, folder):
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    name = f"bird-content-{boot[:8]}-{os.getpid()}-{time.monotonic_ns()//10_000_000}.scope"
    token = f"{boot[:8]}-{os.getpid()}-1"
    session = folder / "session"
    log = folder / "log"
    env = dict(os.environ, BIRD_SESSION_PID=str(session), BIRD_SESSION_LOCK=str(folder / "lock"),
               BIRD_EXIT_LOG=str(log), BIRD_EXPECTED_SESSION_TOKEN=token, BIRD_REQUIRE_SESSION_RECORD="1",
               BIRD_CPU_GOVERNOR_PATH=str(folder / "no-governor"))

    def query(cmd, arg, code, unit=name):
        p = subprocess.run([client, cmd, unit, arg], capture_output=True, text=True, timeout=10)
        if p.returncode != code:
            raise ValueError((cmd, p))
        return p.stdout

    def exit_helper(expected, **overrides):
        p = subprocess.run(["/bin/sh", helper], env=dict(env, **overrides), timeout=30)
        if p.returncode != expected:
            raise ValueError((p, log.read_text()))

    @contextmanager
    def launch(args, gate=b"G", commit=b"A", fail=False):
        with tempfile.TemporaryDirectory(dir=folder) as d:
            response, release = Path(d) / "response", Path(d) / "release"
            for path in (response, release):
                os.mkfifo(path, 0o600)

            def line(fd):
                assert select.select([fd], [], [], 4)[0], "missing scope reply"
                data = os.read(fd, 256)
                assert data.endswith(b"\n") and data.count(b"\n") == 1
                return data.decode().strip()

            events = os.open(response, os.O_RDWR)
            control = os.open(release, os.O_RDWR)
            try:
                # Redirect only the startup channels. stdin/stdout belong
                # to the provider, including any inherited pipes.
                script = 'exec 3>"$1" 4<"$2"; shift 2; exec "$@"'
                with subprocess.Popen(["/bin/sh", "-c", script, "scope", response, release,
                                       client, "launch", name, *args], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE) as job:
                    assert line(events) == "ready"
                    assert job.poll() is None
                    os.write(control, gate)
                    if gate != b"G" or fail:
                        if fail:
                            assert line(events) == "failed"
                        assert job.wait(timeout=3) == 125
                        yield job, None
                        return
                    fields = line(events).split()
                    assert len(fields) == 2 and job.poll() is None, fields
                    os.write(control, commit)
                    if commit != b"A":
                        assert job.wait(timeout=3) == 125
                    yield job, fields
            finally:
                os.close(events)
                os.close(control)

    sentinel = folder / "unauthorized"
    with launch(["touch", sentinel], gate=b"X"):
        assert not sentinel.exists()
    with launch(["touch", sentinel], commit=b"X") as (_, fields):
        assert not sentinel.exists()
        query("wait", fields[0], 1)
    with launch(["/bin/sh", "-c", 'printf "%s" "$1"; exit 41', "test", "$HOME a b"]) as (job, fields):
        assert job.communicate(timeout=3)[0] == b"$HOME a b" and job.returncode == 41
        query("wait", fields[0], 1)
    print("PASS cancellation and literal arguments", flush=True)

    stale = None
    for kind in ("ordinary", "descendant", "pending", "resistant", "saving", "stuck-save"):
        # Keep one known child until registration completes. The second
        # provider exits while a descendant still occupies the scope.
        ready = folder / kind
        script = ('test ! -e /proc/self/fd/3 && test ! -e /proc/self/fd/4 || exit 1; '
                  'printf "%s" "$INVOCATION_ID" >"$1"; read -r release; ')
        if kind == "descendant":
            script += "sleep 18 &"
        else:
            script += "exec sleep 18"
        if kind == "resistant":
            script = "trap '' TERM; " + script
        # A live save outlasts the ordinary four seconds. One that never ends
        # is still killed, and the marker goes with it.
        marker = 'marker=/run/bird/saving-$INVOCATION_ID; trap "" TERM; : >"$marker"; '
        if kind == "saving":
            script = marker + script.replace("exec sleep 18", "sleep 6; rm \"$marker\"")
        elif kind == "stuck-save":
            script = marker + script.replace("sleep 18", "sleep 40")
        with launch(["/bin/sh", "-c", script, "probe", ready]) as (job, fields):
            deadline = time.monotonic() + 5
            while not ready.exists() or ready.stat().st_size < 32:
                if job.poll() is not None or time.monotonic() >= deadline:
                    raise ValueError("provider did not enter its scope")
                time.sleep(.01)
            invocation, group = fields
            assert ready.read_text() == invocation
            with launch(["touch", sentinel], fail=True):
                assert not sentinel.exists() and job.poll() is None
            assert group == "/system.slice/" + name
            assert len(invocation) == 32 and int(invocation, 16)
            assert group in Path(f"/proc/{job.pid}/cgroup").read_text()
            query("active", invocation, 0)
            query("stop", "0"*32, 2)
            query("stop", invocation, 2, "another.scope")
            query("stop", invocation, 2, name.replace(".scope", "1.scope"))
            if stale:
                assert stale != invocation
                query("stop", stale, 1)
                query("active", stale, 1)
            payload = ("version=2\nboundary=systemd-scope\nstate=active\n"
                       f"session_token={token}\nboot_id={boot}\nunit={name}\n"
                       f"invocation_id={invocation}\ncontrol_group={group}\n")
            bad_group = payload.replace("control_group=" + group, "control_group=/wrong")
            session.write_text(bad_group)
            exit_helper(2)
            assert session.read_text() == bad_group and job.poll() is None
            if kind == "pending":
                payload = payload.replace("state=active", "state=starting").replace(
                    "invocation_id=" + invocation, "invocation_id=pending").replace(
                    "control_group=" + group, "control_group=")
            session.write_text(payload)
            exit_helper(2, BIRD_EXPECTED_SESSION_TOKEN="different")
            assert session.read_text() == payload
            assert job.poll() is None
            job.stdin.write(b"go\n")
            job.stdin.close()
            if kind == "descendant":
                assert job.wait(timeout=5) == 0
                query("wait", invocation, 0)
            elif kind != "pending" and not NATIVE:
                # Require an unknown manager to retain the live lease.
                exit_helper(2, DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={folder}/absent")
                assert session.read_text() == payload and job.poll() is None
            start = time.monotonic()
            exit_helper(0)
            elapsed = time.monotonic() - start
            assert not session.exists()
            text = log.read_text()
            assert "action=term" in text and "state=empty" in text
            if kind == "resistant":
                assert "action=kill" in text and elapsed >= 4.0
                assert job.wait(timeout=4) in (-9, 137)
            elif kind == "saving":
                assert "action=kill" not in text and elapsed >= 4.5
                assert job.wait(timeout=4) == 0
            elif kind == "stuck-save":
                assert "action=kill" in text and 19 <= elapsed < 26
                assert job.wait(timeout=4) in (-9, 137)
                assert not Path("/run/bird/saving-" + invocation).exists()
            elif kind in ("ordinary", "pending"):
                assert "action=kill" not in text and job.wait(timeout=4) in (-15, 143)
            query("wait", invocation, 1)
            stale = invocation
            print("PASS", kind, round(elapsed, 3), flush=True)

    # On this disposable root use the actual publication and lock names.
    # A paused child must remain scoped even after setsid. A process
    # independently stopped outside the scope stays stopped across wake.
    runtime = Path("/run/bird")
    active = runtime / "content-session.pid"
    lease = runtime / "standby.scope"
    lock = runtime / "content-session.lock"
    assert not active.exists() and not lease.exists()
    lock.touch(mode=0o600, exist_ok=True)

    def standby(action, expected=0, **extra):
        p = subprocess.run([client, action], timeout=5, env=dict(os.environ, **extra))
        assert p.returncode == expected, (p, expected)

    def until(condition):
        deadline = time.monotonic() + 3
        while not condition():
            assert time.monotonic() < deadline, "scope transition timed out"
            time.sleep(.01)

    saved = folder / "saved"
    worker = """
import os, signal, sys, time
def save(*args):
    with open(sys.argv[1], "w") as f:
        f.write("finished")
    os._exit(0)
if os.fork():
    signal.signal(signal.SIGTERM, save)
    while True:
        signal.pause()
os.setsid()
while True:
    print("tick", flush=True)
    time.sleep(.03)
"""
    with subprocess.Popen(["sleep", "25"]) as other:
        try:
            other.send_signal(signal.SIGSTOP)
            stopped = lambda: Path(f"/proc/{other.pid}/stat").read_text().split(") ")[1][0] == "T"
            until(stopped)
            with launch([sys.executable, "-I", "-B", "-c", worker, saved]) as (job, fields):
                invocation, group = fields
                assert select.select([job.stdout], [], [], 5)[0]
                assert os.read(job.stdout.fileno(), 5) == b"tick\n"
                root = next(Path(d + group) for d in ("/sys/fs/cgroup", "/sys/fs/cgroup/unified")
                            if Path(d + group + "/cgroup.freeze").exists())
                frozen = root / "cgroup.freeze"
                events = root / "cgroup.events"
                def check_frozen(value):
                    until(lambda: f"frozen {value}" in events.read_text().splitlines())
                record = ("version=2\nboundary=systemd-scope\nstate=active\n"
                          f"session_token={token}\nboot_id={boot}\nunit={name}\n"
                          f"invocation_id={invocation}\ncontrol_group={group}\n")
                try:
                    for bad in (record + "extra\n", record.replace(group, "/wrong"),
                                record.replace(token, "deadbeef-1-1"),
                                record.replace(invocation, stale)):
                        active.write_text(bad)
                        assert subprocess.run([client, "pause"], timeout=5).returncode in (1, 2)
                        assert frozen.read_text().strip() == "0" and not lease.exists()
                    active.write_text(record)
                    # An existing freeze must never become our lease.
                    frozen.write_text("1")
                    check_frozen(1)
                    standby("pause")
                    standby("resume")
                    assert not lease.exists() and frozen.read_text().strip() == "1"
                    frozen.write_text("0")
                    check_frozen(0)
                    if not NATIVE:  # bird-init's scopes need no bus
                        standby("pause", 2, DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={folder}/absent")
                        assert frozen.read_text().strip() == "0" and not lease.exists()
                    standby("pause")
                    standby("pause")
                    check_frozen(1)
                    assert lease.is_file() and len((root / "cgroup.procs").read_text().split()) == 2
                    while select.select([job.stdout], [], [], 0)[0]:
                        assert os.read(job.stdout.fileno(), 4096)
                    assert not select.select([job.stdout], [], [], .15)[0]
                    query("stop", stale, 1)
                    assert frozen.read_text().strip() == "1" and lease.is_file()
                    standby("resume", DBUS_SYSTEM_BUS_ADDRESS=f"unix:path={folder}/absent")
                    check_frozen(0)
                    assert not lease.exists() and stopped()
                    assert select.select([job.stdout], [], [], 2)[0]
                    assert os.read(job.stdout.fileno(), 5) == b"tick\n"
                    standby("pause")
                    check_frozen(1)
                    assert "action=kill" not in query("stop", invocation, 1)
                    assert job.wait(timeout=2) == 0 and saved.read_text() == "finished"
                    assert stopped() and not lease.exists()
                finally:
                    if frozen.exists():
                        frozen.write_text("0")
                        query("stop", invocation, 1)
                    active.unlink(missing_ok=True)
        finally:
            other.kill()
    print("PASS standby, independent stop, existing freeze, manager loss and save on exit", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__ or os.geteuid() or Path("/run/bird/content-session.pid").exists():
        raise SystemExit("use a disposable root with no active content and checks enabled")
    with tempfile.TemporaryDirectory(prefix="bird-scope.") as tmp:
        check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(tmp))
