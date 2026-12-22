#!/usr/bin/env python3
"""Compare a host-only wait/dispatch prototype with the unmodified shell.

No device commands run. Extract exact function bodies and dispatch table,
substitute names for their effects, and measure only the blocked fixture
parent. This is not a full supervisor replacement or physical timing test.
"""
import argparse
import concurrent.futures
import errno
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess as sp
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "kernel/rocknix/stock-root/supervisor.sh"
PROTOTYPE = ROOT / "tools/cloud/menu-supervisor-prototype.c"
NAMES = ("content", "poweroff", "portmaster", "reload", "reboot", "tester",
         "battery", "update", "bluetooth", "import", "problem", "wifi")

STUBS = r'''
run_content() { if [ "$1" = --portmaster ]; then echo portmaster; else echo content; fi; }
request_poweroff() { echo poweroff; }
request_reboot() { echo reboot; }
run_input_tester() { echo tester; }
run_battery_settings() { echo battery; }
run_update() { echo update; }
run_bluetooth() { echo bluetooth; }
run_import_saves() { echo import; }
run_problem_report() { echo problem; }
run_wifi() { echo wifi; }
uptime_now() { echo 0.00; }
usleep() { sleep 0.02; }
REQUEST=fixture-request
'''

FIXTURE = r'''
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if (argc != 4) return 1;
    if (!strcmp(argv[3], "early")) return 10;
    if (!strcmp(argv[3], "timeout-term") || !strcmp(argv[3], "timeout-kill")) {
        if (!strcmp(argv[3], "timeout-kill") && signal(SIGTERM, SIG_IGN) == SIG_ERR) return 2;
        for (;;) pause();
    }
    int fd = open(argv[1], O_WRONLY|O_CREAT|O_EXCL, 0600);
    if (fd < 0 || dprintf(fd, "%ld\n", (long)getpid()) < 0 || close(fd)) return 1;
    fd = open(argv[2], O_RDONLY);
    unsigned char value = 0;
    if (fd < 0 || read(fd, &value, 1) != 1 || close(fd)) return 1;
    return value;
}
'''


def extract_shell():
    source = SOURCE.read_text()
    funcs = re.findall(r"^\w+\(\) \{\n.*?^\}", source, re.M | re.S)
    # Include all function definitions, so the shell resident parses more than
    # just the hot functions, but never source its top-level hardware actions.
    normal = re.search(r'^\tcase "\$RESULT" in\n.*?^\tesac$', source, re.M | re.S)
    assert normal and len(funcs) >= 40
    required = ("mark_healthy", "reap_launcher", "stop_and_reap_launcher",
                "launcher_exited", "read_completed_handoff_action", "dispatch_handoff_action")
    assert all(any(f.startswith(name + "() {") for f in funcs) for name in required)
    normal_text = normal.group().replace('printf \'bird launcher user-requested reload\\n\'', 'echo reload')
    return "set -u\n" + "\n".join(funcs) + STUBS + r'''
normal_dispatch() {
    RESULT=$1
''' + normal_text + r'''
}
case "$1" in
    --exit-fixture) normal_dispatch "$2" ;;
    --handoff-fixture) HANDOFF_ACTION=$2; dispatch_handoff_action ;;
    --wait-fixture|--loop-fixture)
        FIRST_FRAME=$3
        while :; do
            [ ! -e "$FIRST_FRAME" ] || rm -f "$FIRST_FRAME"
            "$2" "$3" "$4" "$5" &
            pid=$!
            if ! mark_healthy "$pid"; then
                if launcher_exited "$pid"; then reap_launcher "$pid"; else stop_and_reap_launcher "$pid"; fi
                echo "startup-result $LAUNCHER_RESULT"
                echo startup-failure
                exit 1
            fi
            echo ready
            reap_launcher "$pid"
            normal_dispatch "$LAUNCHER_RESULT"
            [ "$1" = --loop-fixture ] || break
        done
        ;;
    *) exit 2 ;;
esac
'''


def emitted(output):
    return tuple(line for line in output.splitlines()
                 if line in NAMES or line in ("stop", "startup-failure", "ready"))


def compare_short(shell, c, folder):
    n = 0
    for status in range(256):
        expected = NAMES[status - 10] if 10 <= status <= 21 else "stop"
        for command in (shell, c):
            result = sp.run([*command, "--exit-fixture", str(status)], text=True, capture_output=True, timeout=3)
            assert result.returncode == (expected == "stop"), (command, status, result)
            trace = emitted(result.stdout)
            if command == shell and expected == "stop":
                assert f"bird launcher unexpected post-frame exit={status}; stopping" in result.stdout
                trace = ("stop",)
            assert trace == (expected,), (command, status, result)
        n += 1
    records = [(str(i).encode() + b"\n", () if i == 13 else (NAMES[i-10],)) for i in range(10, 22)]
    records.extend((raw, ()) for raw in (None, b"", b"10", b"10\n11\n", b"100\n", b"13\n\n", b"other\n", b"09\n", b"22\n"))
    for raw, expected in records:
        for command in (shell, c):
            path = folder / "handoff"
            if raw is not None:
                path.write_bytes(raw)
            result = sp.run([*command, "--handoff-fixture", str(path)], text=True, capture_output=True, timeout=3)
            assert result.returncode == 0 and emitted(result.stdout) == expected and not path.exists(), (command, raw, result)
            # A consumed action cannot dispatch on another call.
            again = sp.run([*command, "--handoff-fixture", str(path)], text=True, capture_output=True, timeout=3)
            assert again.returncode == 0 and emitted(again.stdout) == (), (command, again)
    print(f"host compared {n} exit codes and {len(records)} one-shot handoff cases")


def read_mem(pid):
    result = {}
    for name, fields in (("status", ("VmRSS", "Threads", "PPid")), ("smaps_rollup", ("Pss", "Private_Clean", "Private_Dirty")),
                         (f"task/{pid}/children", ())):
        try:
            data = Path(f"/proc/{pid}/{name}").read_text()
        except OSError:
            continue
        if not fields:
            result["children"] = len(data.split())
        for line in data.splitlines():
            left, _, right = line.partition(":")
            if left in fields:
                result[left] = int(right.strip().split()[0])
    return result


def run_wait(command, child, folder, mode, status):
    marker = folder / "ready"
    fifo = folder / "gate"
    marker.write_text("stale\n")  # cannot be accepted for an early failure
    os.mkfifo(fifo)
    start = time.monotonic()
    proc = sp.Popen([*command, "--wait-fixture", str(child), str(marker), str(fifo), mode],
                    stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, start_new_session=True)
    chunks = bytearray()
    mem = {}
    try:
        if mode == "ready":
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ)
                while b"\nready\n" not in b"\n" + chunks and time.monotonic() - start < 5:
                    if sel.select(0.2):
                        block = os.read(proc.stdout.fileno(), 65536)
                        if not block:
                            break
                        chunks.extend(block)
                assert b"\nready\n" in b"\n" + chunks, chunks
            # The common child is blocked on the FIFO. Parent is blocked in its
            # real kernel wait; sample each parent's own memory once after settle.
            time.sleep(0.05)
            mem = read_mem(proc.pid)
            # The known child writes its own PID into the fixture marker. Read
            # only those two processes, never scan unrelated processes.
            fixture_pid = int(marker.read_text().strip())
            child_mem = read_mem(fixture_pid)
            if "PPid" in child_mem:
                assert child_mem["PPid"] == proc.pid, child_mem
                mem["observed_fixture_processes"] = 2
            if "Threads" in child_mem:
                mem["child_threads"] = child_mem["Threads"]
            for i in range(100):
                try:
                    fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                    break
                except OSError as exc:
                    if exc.errno != errno.ENXIO:
                        raise
                    time.sleep(0.01)
            else:
                raise RuntimeError("fixture reader did not wait on gate")
            with os.fdopen(fd, "wb") as stream:
                stream.write(bytes([status]))
        remainder, _ = proc.communicate(timeout=30 if mode.startswith("timeout-") else 5)
        chunks.extend(remainder)
        text = chunks.decode(errors="replace")
        if mode != "ready":
            assert proc.returncode == 1 and emitted(text) == ("startup-failure",), text
            result = {"early": 10, "timeout-term": 143, "timeout-kill": 137}[mode]
            assert f"startup-result {result}\n" in text, text
            if mode.startswith("timeout-") and command[0].endswith("bash"):
                assert "bird stock-root first-frame timeout" in text, text
        else:
            name = NAMES[status - 10] if 10 <= status <= 21 else "stop"
            assert proc.returncode == (name == "stop"), text
            trace = emitted(text)
            if name == "stop" and command[0].endswith("bash"):
                assert f"bird launcher unexpected post-frame exit={status}; stopping" in text
                trace += ("stop",)
            assert trace == ("ready", name), text
        return mem
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        marker.unlink(missing_ok=True)
        fifo.unlink(missing_ok=True)


def run_loop(command, child, folder, statuses):
    marker = folder / "ready"
    fifo = folder / "gate"
    marker.write_text("stale\n")
    os.mkfifo(fifo)
    proc = sp.Popen([*command, "--loop-fixture", str(child), str(marker), str(fifo), "ready"],
                    stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.STDOUT, start_new_session=True)
    chunks = bytearray()
    pids = []
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(proc.stdout, selectors.EVENT_READ)
            for turn, status in enumerate(statuses, 1):
                deadline = time.monotonic() + 5
                while emitted(chunks.decode(errors="replace")).count("ready") < turn:
                    assert time.monotonic() < deadline, chunks
                    if sel.select(0.2):
                        block = os.read(proc.stdout.fileno(), 65536)
                        assert block, chunks
                        chunks.extend(block)
                # Each ready marker belongs to this turn's actual fixture
                # child; a stale previous marker cannot release the gate.
                for _ in range(100):
                    try:
                        pid = int(marker.read_text().strip())
                        break
                    except (FileNotFoundError, ValueError):
                        time.sleep(0.01)
                else:
                    raise AssertionError("fixture did not publish a PID")
                assert pid not in pids, (pid, pids)
                own = read_mem(pid)
                if "PPid" in own:
                    assert own["PPid"] == proc.pid, own
                pids.append(pid)
                for _ in range(100):
                    try:
                        fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                        break
                    except OSError as exc:
                        if exc.errno != errno.ENXIO:
                            raise
                        time.sleep(0.01)
                else:
                    raise AssertionError("fixture did not wait on gate")
                with os.fdopen(fd, "wb") as stream:
                    stream.write(bytes([status]))
        out, _ = proc.communicate(timeout=5)
        chunks.extend(out)
        trace = emitted(chunks.decode(errors="replace"))
        # Shell's terminal diagnostic is not an action name; require its
        # exact unexpected status before assigning the shared stop outcome.
        if command[0].endswith("bash"):
            assert f"bird launcher unexpected post-frame exit={statuses[-1]}; stopping" in chunks.decode(), chunks
            trace += ("stop",)
        expected = tuple(x for status in statuses for x in
                         ("ready", NAMES[status-10] if 10 <= status <= 21 else "stop"))
        assert proc.returncode == 1 and trace == expected, (trace, expected, chunks)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
        marker.unlink(missing_ok=True)
        fifo.unlink(missing_ok=True)


def compare_extended(shell, compiled, child, work):
    # Four actual production-loop deadline/grace pairs in independent scratch
    # dirs. They are I/O waits, not performance tests; do not shorten the
    # constants in either arm to make the test faster.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        jobs = []
        for label, cmd in (("shell", shell), ("c", compiled)):
            for mode in ("timeout-term", "timeout-kill"):
                folder = work / f"{label}-{mode}"
                folder.mkdir()
                jobs.append(pool.submit(run_wait, cmd, child, folder, mode, 0))
        for job in jobs:
            job.result()
    print("host matched 4 actual timeout/reap cases: TERM=143 and KILL escalation=137 per arm")
    for label, cmd in (("shell", shell), ("c", compiled)):
        for number, statuses in enumerate(((10, 13, 21, 0), (19, 15, 17, 137))):
            folder = work / f"{label}-loop-{number}"
            folder.mkdir()
            run_loop(cmd, child, folder, statuses)
    print("host matched 4 repeated-menu fixtures: 16 launches total, 12 normal dispatches, 4 fail-stops")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"))
    parser.add_argument("--ubsan", action="store_true",
                        help="repeat the existing fixtures with undefined-behavior checks, not memory measurements")
    parser.add_argument("--extended", action="store_true", help="also run actual 20-second deadline and repeated-menu fixtures")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="bird-menu-prototype-") as temp:
        work = Path(temp)
        c = work / "prototype"
        child = work / "fixture"
        shell = work / "fixture-shell.sh"
        shell.write_text(extract_shell())
        compiler = [args.cc, "-std=c11", "-Wall", "-Wextra", "-Werror", "-Os"]
        if args.ubsan:
            compiler += ["-g", "-fsanitize=undefined", "-fno-sanitize-recover=all"]
            # A sanitizer report is itself a failure, even if its exit status
            # happens to match an expected fixture failure.
            os.environ["UBSAN_OPTIONS"] = f"halt_on_error=1:log_path={work / 'ubsan'}"
        else:
            compiler += ["-static", "-s"]
        sp.run([*compiler, PROTOTYPE, "-o", c], check=True)
        sp.run([*compiler, "-x", "c", "-", "-o", child], input=FIXTURE, text=True, check=True)
        bash = [shutil.which("bash"), str(shell)]
        compiled = [str(c)]
        compare_short(bash, compiled, work)
        if not args.ubsan:
            print(f"host stripped static prototype: {c.stat().st_size} bytes")
        for label, command in (("shell", bash), ("static-host", compiled)):
            run_wait(command, child, work, "early", 10)
            samples = [run_wait(command, child, work, "ready", n) for n in (10, 13, 0, 21, 137)]
            if not args.ubsan:
                print(f"{label} parent blocked fixture snapshots: {samples}")
        if args.extended:
            compare_extended(bash, compiled, child, work)
        if args.ubsan:
            reports = list(work.glob("ubsan.*"))
            assert not reports, "\n".join(p.read_text() for p in reports)
            print("host UBSan: no reports for this fixture execution")
        print("host matched wait/ready/early-death/dispatch (5 ready + 1 early case per arm); no hardware results")


if __name__ == "__main__":
    main()
