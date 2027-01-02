#!/usr/bin/env python3
"""bird-init outside PID 1: ordering, requirements, conditions, restarts,
on-demand starts, the control socket and an ordered stop with a deadline.
Then the real table (tools/system/bird-init.h) with a stand-in for each program:
nothing may start before what it uses is there, however late that is.

Linux only (signalfd, epoll, subreaper). On other hosts it runs inside the
local bird-source Docker image when present, otherwise skips."""
import errno
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
from host_wait import process_wait
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SOURCE = REPO / "tools/system/bird-init.c"
TABLE = Path(__file__).resolve().parent / "bird-init/table.h"
IMAGE = "bird-source:2025.02.21"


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


# Who uses what another service leaves behind (docs/APPS_READY_PATH.md,
# "Deadlines"). "rocknix-autostart" stands for a game: once it is done, one may start.
# RetroArch's views are not in its row: a launch waits for bird-mounts (wait_views()
# in bird-run.h), and the script's launch for PipeWire, which comes after it.
USES = {
    "bird-dev-watch": "bird-dev",
    "pipewire": "bird-dev bird-mounts",
    "rocknix-automount": "userconfig",
    "powerstate": "rocknix-automount",
    "essway": "rocknix-automount",
    "bird-first-game": "rocknix-automount seatd",
    "rocknix-autostart": "userconfig rocknix-automount bird-dev seatd",
    "bluetooth": "dbus",
    "iwd": "dbus",
    "NetworkManager": "dbus iwd",
}
# Nobody waits for these, and they read the card. A game comes first.
AFTER_A_GAME_CAN_START = "bird-usb-hosts bird-hwdb bird-coldplug bird-readahead bird-parts bird-last-game bird-picture bird-crashlog bird-second-card bird-bluetooth".split()
# Not ordered today, only early enough in practice. An entry goes when its order is in the table.
KNOWN_GAPS = {"rocknix-autostart before seatd", "bird-first-game before seatd"}


def closing(text, start):
    """The index after the bracket that closes the one at start. Strings may hold brackets."""
    depth = 0
    for token in re.compile(r'"(?:\\.|[^"\\])*"|[(){}]').finditer(text, start):
        depth += {"(": 1, "{": 1, ")": -1, "}": -1}.get(token[0], 0)
        if not depth:
            return token.end()
    raise AssertionError("the table's brackets don't match")


def stand_ins(text, *, keep_conditions=False):
    """The real table with each program replaced by the stand-in, and the services' ready files."""
    text = re.sub(r'("(?:\\.|[^"\\])*")|/\*.*?\*/', lambda m: m[1] or "", text, flags=re.S)
    begin = text.index("static const struct service services[] = {")
    head, body, names, ready, at = text[:begin], "", [], {}, begin
    for entry in re.finditer(r'\{ \.name = "([^"]+)"', text[begin:]):
        start = begin + entry.start()
        end, name = closing(text, start), entry[1]
        if name == "bird-check":
            continue
        fields = text[start:end]
        for field in ("argv", "binds", "post"):
            while (found := re.search(rf"\.{field} = ARGV(?=\()", fields)):
                fields = fields[:found.start()] + fields[closing(fields, found.end()):].lstrip(",")
        if not keep_conditions and name != "bird-first-game":
            fields = re.sub(r'\.if_exists = "[^"]*",?', "", fields)
        if (path := re.search(r'\.ready_path = "([^"]*)"', fields)):
            ready[name] = path[1]
        names.append(name)
        body += f'{fields[:-1].rstrip().rstrip(",")}, .argv = ARGV("/bin/sh", TROOT "/stand-in", "{name}") }},\n'
    # Mounts, owners and kernel settings are PID 1's.
    head = re.sub(r"(\} (?:mounts|sysctls)\[\] = )\{.*?\n\};", r"\1{ { 0 } };", head, flags=re.S)
    head = re.sub(r'(\{ "[^"]*", 0\d+), \d+, \d+ \}', r"\1 }", head)
    return head + "static const struct service services[] = {\n" + body + "};\n", names, ready


def check_whole_build(cc):
    """Only a build split into parts runs, or waits for, the programs that mount them."""
    for flags, has in (([], False), (["-DBIRD_PARTS"], True)):
        table = subprocess.run([cc, "-E", "-P", *flags, "-x", "c", "-"], capture_output=True, text=True, check=True,
                               input=re.sub(r"^#include .*$", "", (SOURCE.parent / "bird-init.h").read_text(),
                                            flags=re.M)).stdout
        for name in ("bird-parts",):
            assert (f'"{name}"' in table or f" {name}\"" in table) == has, (name, flags)


def check_order(cc, tmp):
    """Start the real table once per provider, with that provider late."""
    text, names, ready = stand_ins((SOURCE.parent / "bird-init.h").read_text())
    uses = {user: what.split() for user, what in USES.items()}
    for name in AFTER_A_GAME_CAN_START:
        uses[name] = ["rocknix-autostart"]
    named = {n for user, what in uses.items() for n in (user, *what)}
    assert named <= set(names), f"no longer in bird-init's table: {sorted(named - set(names))}"
    table = tmp / "table.h"
    table.write_text(text)
    # PID 1 makes them before any program starts. One whose parent isn't there yet would only be missing.
    folders = re.findall(r'^    \{ "(/[^"]+)", 0', text.split(" directories[] = {")[1].split("\n};")[0], re.M)
    assert "/run/pipewire" in folders
    starts = []
    for late in sorted({n for what in uses.values() for n in what}) + ["nothing"]:
        root = tmp / f"late-{late}"
        for folder in ("made", "run", "tmp", "var", "storage", "sys/fs/cgroup"):
            (root / folder).mkdir(parents=True)
        # A tool also leaves an action. It has no game for bird-scope to own.
        bird = root / "run/bird"
        bird.mkdir()
        (bird / "bird-launch-action").write_text("15\n" if late == "nothing" else "10\n")
        if late != "nothing":
            (bird / "bird-launch-request").write_text("1\nx\nG\n/storage/roms/GB/a.gb\n")
        binary = tmp / f"init-{late}"
        script = ['made() { [ -e "$T/made/$1" ] || echo "$name before $1" >>"$T/early"; }',
                  f"T='{root}' name=$1",
                  f'[ $name != bird-mounts ] || for d in {" ".join(folders)}; do [ -d "$T$d" ] || echo "$name before $d" >>"$T/early"; done',
                  "case $name in"]
        script += [f"{user}) " + "; ".join(f"made {n}" for n in what) + " ;;" for user, what in uses.items()]
        script += ["esac", f"[ $name != {late} ] || sleep 0.5", ": >$T/made/$name", "case $name in"]
        script += [f"{n}) mkdir -p $T{Path(path).parent}; : >$T{path} ;;" for n, path in ready.items()] + ["esac"]
        staying = re.findall(r'\.name = "([^"]+)", \.kind = SIMPLE', text)
        script += [f"case $name in {'|'.join(staying)}) exec sleep 100 ;; esac"]
        if late == "nothing":  # The storage check fails instead.
            script += ["[ $name != rocknix-automount ]"]
        (root / "stand-in").write_text("\n".join(script) + "\n")
        bus = root / "dbus-send"
        bus.write_text("#!/bin/sh\n"
                       f"for a; do n=${{a#string:}}; done; cd '{root}/made'\n"
                       "case $n in org.bluez) [ -e bluetooth ];; net.connman.iwd) [ -e iwd ];;\n"
                       "org.freedesktop.NetworkManager) [ -e NetworkManager ];; *) true;; esac\n")
        bus.chmod(0o755)
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wno-missing-field-initializers", f'-DBIRD_INIT_TABLE="{table}"',
                        f'-DTROOT="{root}"', f'-DBIRD_DBUS_SEND="{bus}"', "-DBIRD_PARTS",
                        "-o", binary, SOURCE], check=True)
        env = {"BIRD_INIT_ROOT": str(root), "PATH": "/usr/bin:/bin"}
        starts.append((late, root, binary, env, subprocess.Popen([binary], env=env)))
    early = set()
    try:
        for late, root, binary, env, _ in starts:
            made = root / "made"
            for name in ("bird-readahead", "bird-picture", "bird-crashlog", "bird-second-card", "bird-bluetooth", "powerstate", "pipewire"):
                wait_for(lambda: (made / name).exists(), f"{name} with {late} late")
            if late == "nothing":
                assert not (made / "bird-first-game").exists(), "tool started the game helper"
                assert "bird-first-game skipped" in (root / "run/bird/log/init").read_text()
            else:
                wait_for(lambda: (made / "bird-first-game").exists(), "game request with " + late + " late")
            client = root / "systemctl"
            client.symlink_to(binary)
            for name in ("bluetooth", "iwd", "NetworkManager"):  # as bird-network.sh asks
                asked = subprocess.run([client, "start", name], env=env, capture_output=True, text=True)
                assert asked.returncode == 0, (late, name, asked.stderr)
            early |= set((root / "early").read_text().splitlines()) if (root / "early").exists() else set()
            if late == "nothing":
                log = root / "run/bird/log/init"
                pids = lambda: re.findall(r"essway start pid (\d+)", log.read_text())
                assert "rocknix-automount exit code 1" in log.read_text()
                wait_for(pids, "the menu's supervisor without the storage check")
                os.kill(int(pids()[0]), 9)
                wait_for(lambda: len(pids()) == 2, "the menu's supervisor again after a crash")
    finally:
        for *_, init in starts:
            init.terminate()
        for *_, init in starts:
            try:
                init.wait(10)
            except subprocess.TimeoutExpired:
                init.kill()
                process_wait(init, "killed supervisor fixture exit")
    assert not early - KNOWN_GAPS, f"used before it is ready: {sorted(early - KNOWN_GAPS)}"
    assert not KNOWN_GAPS - early, f"ordered now, take it out of KNOWN_GAPS: {sorted(KNOWN_GAPS - early)}"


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
        wait = tmp / "shutdown-wait"
        subprocess.run([cc, "-std=gnu11", "-O1", "-Wno-missing-field-initializers",
                        TABLE.with_name("shutdown-wait.c"), "-o", wait], check=True)
        subprocess.run([wait], check=True, timeout=10)
        binary = tmp / "bird-init"
        subprocess.run([cc, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-missing-field-initializers",
                        f'-DBIRD_INIT_TABLE="{TABLE}"', f'-DTROOT="{root}"', "-DSHUTDOWN_LIMIT_MS=4000", "-DCARD_STUCK_MS=1500",
                        "-DRESTART_SETTLED_MS=1000", "-DRESTART_PAUSE_MAX_MS=500",
                        "-o", binary, SOURCE], check=True)
        env = {"BIRD_INIT_ROOT": str(root), "PATH": "/usr/bin:/bin"}
        boot = "0123abcd-0000-4000-8000-000000000001"
        (root / "proc/sys/kernel/random").mkdir(parents=True)
        (root / "proc/sys/kernel/random/boot_id").write_text(boot + "\n")
        session = root / "storage/bird-data/Bird/log/session.txt"
        session.parent.mkdir(parents=True)
        note = f"running {boot} v0.1.0-alpha.1-iabd7fa4".ljust(127) + "\n"
        session.write_text(note)
        # The loader's count, in the clock chip. No bird-crashlog runs here, so only the ordered stop can clear it.
        words = root / "sys/devices/platform/soc/7000000.rtc/nvmem0/nvmem"
        words.parent.mkdir(parents=True)
        words.write_bytes(b"BGM1" + b"-" * 20 + b"\1FSBkeep")
        # A pipe stands in for the kernel's file: that its writer has gone wakes the reader too.
        (root / "counted").write_text("2\n")
        os.mkfifo(root / "counter")
        counter = os.open(root / "counter", os.O_RDWR)
        os.write(counter, b"0")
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
            wait_for(lambda: len(lines(root / "crashy")) == 2, "a restart after the clean-up")
            assert not (root / "too-early").exists(), "restarted before its clean-up was done"
            time.sleep(0.2)
            assert len(lines(root / "flaky")) == 3, "flaky restarted after it stayed up"
            assert not (root / "ran-needs").exists(), "ran despite a failed requirement"
            assert not (root / "ran-skip").exists(), "ran despite its condition"
            assert not (root / "ran-masked").exists(), "ran despite its mask"
            assert not (root / "demand").exists(), "on-demand service started at boot"
            wait_for(lambda: (root / "after-bus").exists(), "a service ordered after an unrequested one")
            assert not (root / "bus").exists(), "an on-demand service started for ordering alone"
            assert (root / "var-run").is_symlink()
            wait_for(lambda: (root / "counted-ran").exists(), "a counter that was up already")
            wait_for(lambda: (root / "slow").exists(), "what the counter's service comes after")
            time.sleep(0.2)
            assert not (root / "counter-ran").exists(), "started though nothing was counted"
            os.write(counter, b"1")
            os.close(counter)
            wait_for(lambda: (root / "counter-ran").exists(), "a counter that goes up")
            time.sleep(0.2)
            assert lines(root / "counter-ran") == lines(root / "counted-ran") == ["x"], "said twice"
            assert not (root / "no-counter-ran").exists(), "started without a counter"

            ctl = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            me = tmp / "client.sock"
            ctl.bind(str(me))
            ctl.settimeout(10)
            target = str(root / "run/bird/init.sock")

            def ask(text):
                ctl.sendto(text.encode(), target)
                return ctl.recv(160).decode()

            assert ask("start after-slow") == "ok"
            assert ask("restart after-slow") == "ok"    # still waits for its order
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

            # A oneshot that never ends holds what comes after it only so long.
            wait_for(lambda: (root / "after-hangs").exists(), "what comes after a hung oneshot")
            assert ask("state hangs").startswith("running"), ask("state hangs")
            log = (root / "run/bird/log/init").read_text()
            assert log.index("hangs still runs after 400 ms") < log.index("after-hangs start"), log
            assert "in-time still runs" not in log and len(lines(root / "after-in-time")) == 1, log

            wait_for(lambda: ask("state late").startswith("done"), "the end of a oneshot after its limit")
            assert len(lines(root / "after-late")) == 1

            # A bus name for readiness, asked of a fake dbus-send.
            fake = root / "dbus-send"
            fake.write_text('#!/bin/sh\nfor a; do n=${a#string:}; done\n[ -e "$T/name-$n" ]\n')
            fake.chmod(0o755)
            assert ask("start needs-named") == "ok"
            wait_for(lambda: (root / "needs-named").exists(), "a requirement up once on the bus")
            wait_for(lambda: ask("state needs-named").startswith("done"), "its end")

            # The systemctl-shaped client in the same binary.
            ctl_bin = tmp / "systemctl"
            ctl_bin.symlink_to(binary)

            def systemctl(*args):
                return subprocess.run([ctl_bin, *args], env=env, capture_output=True, text=True)

            assert systemctl("is-active", "b.service").stdout.strip() == "active"
            assert systemctl("is-active", "--quiet", "broken").returncode == 3
            assert systemctl("start", "c.service").returncode == 0
            assert systemctl("start", "broken").returncode == 1
            # A running service ends first and then starts again, once.
            old = ask("state b").split()[2]
            assert systemctl("restart", "b").returncode == 0
            assert ask("state b").startswith("running") and ask("state b").split()[2] != old, ask("state b")
            assert systemctl("start", "nothing").returncode == 1
            assert systemctl("list-jobs").returncode == 1

            # The pause doubles from 0.1 s to its limit of 0.5 s, and starts over after a while up.
            wait_for(lambda: len(lines(root / "backs-off")) == 7, "every restart that backs off")
            at = [int(x) / 1e9 for x in lines(root / "backs-off")]
            pauses = [b - a for a, b in zip(at, at[1:6])]
            assert all(want <= got for want, got in zip((0.1, 0.2, 0.4, 0.5, 0.5), pauses)), pauses
            again_after = at[6] - int((root / "settled").read_text()) / 1e9
            assert 0.1 <= again_after < 0.4, again_after

            # A stray TERM brings it back, a stop does not.
            wait_for(lambda: len(lines(root / "stays")) == 1, "stays")
            time.sleep(0.1)
            os.kill(int(lines(root / "stays")[0]), signal.SIGTERM)
            wait_for(lambda: len(lines(root / "stays")) == 2, "the start after a stray TERM")
            assert systemctl("stop", "stays").returncode == 0
            wait_for(lambda: ask("state stays").startswith("stopped"), "a stop that lasts")
            time.sleep(0.3)
            assert len(lines(root / "stays")) == 2 and ask("state stays").startswith("stopped")

            # A restart ends the old one, and its clean-up, before the new one starts.
            wait_for(lambda: len(lines(root / "single")) == 1, "single")
            assert systemctl("restart", "single").returncode == 0
            assert ask("state single").startswith("running"), ask("state single")
            wait_for(lambda: len(lines(root / "single")) == 2, "the restarted one's first line")
            assert systemctl("--no-block", "restart", "single").returncode == 0
            wait_for(lambda: len(lines(root / "single")) == 3, "a restart nobody waits for")
            assert not (root / "two").exists(), "two of one service at once"
            assert systemctl("stop", "single").returncode == 0
            assert systemctl("restart", "single").returncode == 0
            wait_for(lambda: len(lines(root / "single")) == 4, "a restart of a stopped service")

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
            assert words.read_bytes() == b"BGM1" + b"-" * 20 + b"\0\0\0\0keep", words.read_bytes()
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
            # What cleans up after a service hangs. The end comes all the same,
            # and such a service does not start again beside it.
            (root / "hang-post").touch()
            (root / "crashy").unlink()
            last = subprocess.Popen([binary], env=env)
            wait_for(lambda: len(lines(root / "crashy")) == 1, "the service that dies once")
            time.sleep(0.5)
            assert len(lines(root / "crashy")) == 1, "restarted beside its own clean-up"
            started = time.monotonic()
            last.terminate()
            assert last.wait(30) == 0
            assert 3 <= time.monotonic() - started < 12, "the limit for a stuck service"
            assert "services left behind" in (root / "run/bird/log/init").read_text()
            # The same with a card that has a request waiting: given up on when it finishes
            # nothing, waited for (here to the limit for services) while it finishes some.
            stat = root / "sys/block/mmcblk0/stat"
            stat.parent.mkdir(parents=True)
            second = root / "sys/block/mmcblk1/stat"
            second.parent.mkdir(parents=True)
            # The last time the first card works on and the second one is stuck: a game may
            # still be saving to the first, so that ends no wait before the cards are put away.
            for finishing, stuck in (False, 0), (True, 0), (True, 1):
                (root / "crashy").unlink()
                second.write_text(f"9 0 0 0 0 0 0 0 {stuck} 0 0\n")
                done = 5
                stat.write_text(f"{done} 0 0 0 7 0 0 0 1 0 0\n")
                last = subprocess.Popen([binary], env=env)
                wait_for(lambda: len(lines(root / "crashy")) == 1, "the service that dies once")
                time.sleep(0.3)
                stays = len(lines(root / "stays"))
                started = time.monotonic()
                last.terminate()
                while last.poll() is None and time.monotonic() - started < 30:
                    time.sleep(0.2)
                    done += finishing
                    new = stat.with_name("new")
                    new.write_text(f"{done} 0 0 0 7 0 0 0 1 0 0\n")
                    new.rename(stat)
                assert last.returncode == 0, last.returncode
                # What always comes back ends with 0 here too, and stays away.
                assert len(lines(root / "stays")) == stays, "started again during a power off"
                took, log = time.monotonic() - started, (root / "run/bird/log/init").read_text()
                # The log keeps the runs before this one.
                end = log.rpartition(" shutdown ")[2]
                gave_up = "gave up on the card: requests wait and the card finishes none" in end
                assert "second card" not in end, end
                assert gave_up == (not finishing), (finishing, log)
                assert took >= 3.5 if not gave_up else 1.4 <= took < 3.5, (finishing, took)
        finally:
            if init.poll() is None:
                init.terminate()  # an ordered stop of every service
                try:
                    init.wait(3)
                except subprocess.TimeoutExpired:
                    init.kill()
                    process_wait(init, "killed supervisor fixture exit")
        print("ok - bird-init ordering, restarts, control socket and ordered stop")
        check_whole_build(cc)
        check_order(cc, tmp)
    print("ok - nothing in the real table starts before what it uses, and the menu's supervisor comes back")


if __name__ == "__main__":
    main()
