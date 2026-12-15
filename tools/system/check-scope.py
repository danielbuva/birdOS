"""Check exact foreground ownership with real, disposable systemd scopes."""
from contextlib import contextmanager
import os
import select
from pathlib import Path
import subprocess
import sys
import tempfile
import time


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
        p = subprocess.run(["/bin/sh", helper], env=dict(env, **overrides), timeout=12)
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
    for kind in ("ordinary", "descendant", "pending", "resistant"):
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
            elif kind != "pending":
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
            elif kind in ("ordinary", "pending"):
                assert "action=kill" not in text and job.wait(timeout=4) in (-15, 143)
            query("wait", invocation, 1)
            stale = invocation
            print("PASS", kind, round(elapsed, 3), flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or not __debug__ or os.geteuid() or Path("/run/bird/content-session.pid").exists():
        raise SystemExit("use a disposable root with no active content and checks enabled")
    with tempfile.TemporaryDirectory(prefix="bird-scope.") as tmp:
        check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(tmp))
