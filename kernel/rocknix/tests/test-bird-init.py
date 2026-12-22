#!/usr/bin/env python3
"""bird-init outside PID 1: ordering, requirements, conditions, restarts,
on-demand starts, the control socket and an ordered stop with a deadline.

Linux only (signalfd, epoll, subreaper). On other hosts it runs inside the
local bird-source Docker image when present, otherwise skips."""
import errno
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "tools/system/bird-init.c"
TABLE = Path(__file__).resolve().parent / "bird-init/table.h"
IMAGE = "bird-source:2025.02.20"


def skip(reason):
    print(f"SKIP: {reason}")
    sys.exit(77)


def outside_linux():
    if not shutil.which("docker"):
        skip("needs Linux, or Docker with the bird-source image")
    # "image inspect" misses images in some containerd stores; a run does not.
    if subprocess.run(["docker", "run", "--rm", "--network", "none", "--pull", "never", IMAGE, "true"],
                      capture_output=True).returncode:
        skip(f"needs Linux, or the local {IMAGE} image")
    here = Path(__file__).resolve()
    sys.exit(subprocess.run(["docker", "run", "--rm", "--network", "none", "--pull", "never",
                             "-v", f"{REPO}:/src:ro", "-e", "BIRD_INIT_IN_DOCKER=1", IMAGE,
                             "python3", "-B", f"/src/{here.relative_to(REPO)}"]).returncode)


# Generous: the full suite runs many tests at once on small CI machines.
def wait_for(predicate, what, seconds=30.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {what}")


def lines(path):
    return path.read_text().split() if path.exists() else []


def main():
    if platform.system() != "Linux":
        outside_linux()
    # Probe the actual socket type before building the test. A VM that
    # refuses it cannot exercise the control protocol, but an unexpected
    # resource error or a later bind/protocol failure must still fail.
    try:
        socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).close()
    except OSError as exc:
        if exc.errno in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT):
            skip(f"host cannot create AF_UNIX datagram sockets: {exc.strerror}")
        raise
    cc = shutil.which(os.environ.get("CC", "cc")) or shutil.which("gcc") or shutil.which("clang")
    if not cc:
        skip("no C compiler")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        root = tmp / "root"
        root.mkdir()
        binary = tmp / "bird-init"
        subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers",
                        f'-DBIRD_INIT_TABLE="{TABLE}"', f'-DTROOT="{root}"', "-o", binary, SOURCE],
                       check=True)
        env = {"BIRD_INIT_ROOT": str(root), "PATH": "/usr/bin:/bin"}
        boot = "0123abcd-0000-4000-8000-000000000001"
        (root / "proc/sys/kernel/random").mkdir(parents=True)
        (root / "proc/sys/kernel/random/boot_id").write_text(boot + "\n")
        session = root / "storage/bird-data/Bird/log/session.txt"
        session.parent.mkdir(parents=True)
        note = f"running {boot} v0.1.0-alpha.1-iabd7fa4".ljust(127) + "\n"
        session.write_text(note)
        init = subprocess.Popen([binary], env=env)
        try:
            order = root / "order"
            # a must finish before b starts. c only waits for b to start,
            # so b's own write may land after c's: check starts in the log.
            wait_for(lambda: sorted(lines(order)) == ["a", "b", "c"], "a, b and c")
            assert lines(order)[0] == "a", lines(order)
            log = (root / "run/bird/log/init").read_text()
            assert log.index("b start") < log.index("c start"), log
            wait_for(lambda: len(lines(root / "flaky")) == 3, "two restarts of flaky")
            time.sleep(0.2)
            assert len(lines(root / "flaky")) == 3, "flaky restarted after it stayed up"
            assert not (root / "ran-needs").exists(), "ran despite a failed requirement"
            assert not (root / "ran-skip").exists(), "ran despite its condition"
            assert not (root / "ran-masked").exists(), "ran despite its mask"
            assert not (root / "demand").exists(), "on-demand service started at boot"
            wait_for(lambda: (root / "after-bus").exists(), "a service ordered after an unrequested one")
            assert not (root / "bus").exists(), "an on-demand service started for ordering alone"
            assert (root / "var-run").is_symlink()

            ctl = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            me = tmp / "client.sock"
            ctl.bind(str(me))
            ctl.settimeout(10)
            target = str(root / "run/bird/init.sock")

            def ask(text):
                ctl.sendto(text.encode(), target)
                return ctl.recv(160).decode()

            assert ask("start after-slow") == "ok"
            assert ask("state broken").startswith("failed"), ask("state broken")
            wait_for(lambda: (root / "after-slow").exists() or ask("state after-slow").startswith("done"),
                     "requested service after its order")
            assert ask("state needs-broken").startswith("skipped")
            assert ask("state skip").startswith("skipped")
            assert ask("state b").startswith("running")
            assert ask("state c").startswith("done")
            assert ask("start nothing") == "unknown"
            (root / "stale-ready").touch()
            ctl.sendto(b"start stale", target)  # Answered once ready, which needs a new file.
            wait_for(lambda: (root / "stale-ran").exists(), "a service with a leftover ready file")
            assert not (root / "saw-stale").exists(), "a crashed service's socket counted as ready"
            (root / "stale-ready").touch()
            assert ctl.recv(160).decode() == "ok"
            assert ask("start demand") == "ok"
            wait_for(lambda: (root / "demand").exists(), "on-demand start")
            assert ask("state demand").startswith("running")
            assert ask("stop demand") == "ok"
            wait_for(lambda: ask("state demand").startswith("stopped"), "on-demand stop")
            assert ask("start needs-bus") == "ok"
            wait_for(lambda: ask("state needs-bus").startswith("running"), "a requirement pulled in")
            assert ask("state bus").startswith("running")
            log = (root / "run/bird/log/init").read_text()
            assert log.index("bus start") < log.index("needs-bus start"), log
            assert ask("stop needs-bus") == "ok" and ask("stop bus") == "ok"
            (root / "bus-ready").unlink()
            wait_for(lambda: ask("state bus").startswith("stopped"), "bus stop")
            wait_for(lambda: ask("state needs-bus").startswith("stopped"), "needs-bus stop")
            assert ask("start needs-bus") == "ok"
            wait_for(lambda: ask("state needs-bus").startswith("running"), "a stopped requirement pulled in")
            wait_for(lambda: lines(root / "bus") == ["bus", "bus"], "the bus started again")

            # A bus name for readiness, asked of a fake dbus-send.
            fake = root / "dbus-send"
            fake.write_text('#!/bin/sh\nfor a; do n=${a#string:}; done\n[ -e "$T/name-$n" ]\n')
            fake.chmod(0o755)
            assert ask("start needs-named") == "ok"
            wait_for(lambda: (root / "needs-named").exists(), "a requirement up once on the bus")
            assert ask("state needs-named").startswith("done")

            # The systemctl-shaped client in the same binary.
            ctl_bin = tmp / "systemctl"
            ctl_bin.symlink_to(binary)

            def systemctl(*args):
                return subprocess.run([ctl_bin, *args], env=env, capture_output=True, text=True)

            assert systemctl("is-active", "b.service").stdout.strip() == "active"
            assert systemctl("is-active", "--quiet", "broken").returncode == 3
            assert systemctl("start", "c.service").returncode == 0
            assert systemctl("start", "broken").returncode == 1
            assert systemctl("start", "nothing").returncode == 1
            assert systemctl("list-jobs").returncode == 1

            # show, kill and list-units, as the game and compositor cleanup use them.
            def show(*args):
                r = systemctl("show", *args)
                assert r.returncode == 0, r.stderr
                return r.stdout.splitlines()
            assert show("--property=LoadState", "--value", "b.service") == ["loaded"]
            assert show("-p", "ActiveState", "-p", "SubState", "b") == ["ActiveState=active", "SubState=running"]
            assert show("--property=LoadState", "--value", "nothing.service") == ["not-found"]
            assert show("--property=ActiveState", "--value", "broken") == ["failed"]
            assert systemctl("list-units", "--all", "--full", "--plain", "--no-legend", "b.service").stdout.split()[:3] == ["b.service", "loaded", "active"]
            assert systemctl("list-units", "--all", "--plain", "--no-legend", "nothing.service").stdout == ""
            failed = systemctl("list-units", "--failed", "--plain", "--no-legend", "--no-pager")
            assert failed.returncode == 0 and [l.split()[0] for l in failed.stdout.splitlines()] == ["broken.service"], failed.stdout
            # bird-bench.py gates on this, as on systemd.
            state = systemctl("is-system-running")
            assert (state.stdout.strip(), state.returncode) == ("degraded", 1), state
            scope = root / "sys/fs/cgroup/system.slice/game-1.scope"
            scope.mkdir(parents=True)
            sleeper = subprocess.Popen(["sleep", "100"])
            (scope / "cgroup.procs").write_text(f"{sleeper.pid}\n")
            assert show("--property=LoadState", "--property=ActiveState", "--value", "game-1.scope") == ["loaded", "active"]
            inode = scope.stat().st_ino
            assert show("--property=InvocationID", "--value", "game-1.scope") == [f"{inode:016x}" * 2]
            assert systemctl("kill", "--kill-whom=all", "--signal=KILL", "game-1.scope").returncode == 0
            assert sleeper.wait(timeout=5) == -9
            (scope / "cgroup.procs").write_text("")
            assert show("--property=ActiveState", "--value", "game-1.scope") == ["inactive"]
            assert systemctl("list-units", "--all", "--plain", "--no-legend", "game-1.scope").stdout == ""
            assert systemctl("kill", "--signal=KILL", "gone.scope").returncode == 1
            assert systemctl("show", "--property=MainPID", "b").returncode == 1
            # start returns once the service is ready, like systemd's Type=dbus.
            assert systemctl("stop", "named").returncode == 0
            wait_for(lambda: ask("state named").startswith("stopped"), "named stopped")
            (root / "name-test.named").unlink()
            assert systemctl("start", "named").returncode == 0
            assert (root / "name-test.named").exists(), "start returned before the bus name"
            assert systemctl("is-active", "named").stdout.strip() == "active"

            # Transient services from the systemd-run shim in the same binary.
            run_bin = tmp / "systemd-run"
            run_bin.symlink_to(binary)

            def systemd_run(*args):
                return subprocess.run([run_bin, *args], env=env, capture_output=True, text=True)

            flaky = "echo $X >>$T/t1; [ $(wc -l <$T/t1) -ge 2 ] && exec sleep 100; exit 1"
            r = systemd_run("--quiet", "--collect", "--no-block", "--expand-environment=no",
                            "--unit=t1.service", "--description=test", "--setenv=X=one",
                            "--property=StartLimitIntervalSec=0", "--property=Restart=on-failure",
                            "--property=RestartSec=50ms", "--", "sh", "-c", flaky)
            assert r.returncode == 0, r.stderr
            wait_for(lambda: lines(root / "t1") == ["one", "one"], "a transient restart on failure")
            wait_for(lambda: systemctl("is-active", "t1.service").stdout.strip() == "active", "t1 active")
            assert systemd_run("--unit=t1", "sh", "-c", "true").returncode == 1, "reused a live name"
            assert systemd_run("--unit=b", "sh", "-c", "true").returncode == 1, "took a table name"
            assert systemctl("stop", "t1.service").returncode == 0
            wait_for(lambda: ask("state t1").startswith("stopped"), "t1 stopped")
            r = systemd_run("--quiet", "--unit=t1", "--", "sh", "-c", "touch $T/t1-again")
            assert r.returncode == 0, r.stderr
            wait_for(lambda: (root / "t1-again").exists(), "a stopped transient name reused")
            assert systemd_run("--wait", "true").returncode == 1
            assert systemd_run("--property=MemoryMax=1M", "true").returncode == 1
            assert systemd_run("no-such-command-here").returncode == 1
            assert systemctl("start", "demand").returncode == 0
            assert ask("state demand").startswith("running")
            assert systemctl("--no-block", "stop", "demand.service").returncode == 0
            wait_for(lambda: ask("state demand").startswith("stopped"), "client stop")

            started = time.monotonic()
            (tmp / "poweroff").symlink_to(binary)  # as /usr/sbin/poweroff
            assert subprocess.run([tmp / "poweroff"], env=env).returncode == 0
            assert init.wait(30) == 0
            took = time.monotonic() - started
            assert (root / "post").exists(), "post command did not run"
            assert session.read_text() == note.replace("running", "clean  "), session.read_text()
            # A note another boot left is not this boot's to change.
            other = note.replace(boot, boot[::-1])
            session.write_text(other)
            started = len(lines(order))
            again = subprocess.Popen([binary], env=env)
            wait_for(lambda: len(lines(order)) > started, "a second start")
            again.terminate()  # an ordered stop
            again.wait(30)
            assert session.read_text() == other, session.read_text()
            assert 0.3 <= took < 15, f"stop took {took:.2f} s, expected the 0.3 s deadline"
            log = (root / "run/bird/log/init").read_text()
            assert "stubborn did not stop, killing" in log, log
            assert "all services stopped" in log, log
        finally:
            if init.poll() is None:
                init.terminate()  # an ordered stop of every service
                try:
                    init.wait(3)
                except subprocess.TimeoutExpired:
                    init.kill()
                    init.wait()
    print("ok - bird-init ordering, restarts, control socket and ordered stop")


if __name__ == "__main__":
    main()
