#!/usr/bin/env python3
"""Follow recorded starts with the start model (pid1.blood).

usage: replay.py [--runs N] [--seed S] [--at COMMIT] [LOG ...]

Without LOG it records: the real bird-init.c with the real table, every program
a stand-in that takes a random time, now and then fails, dies or never answers,
with requests for the network's services and a power off at any moment. LOG is a
handheld's /run/bird/log/init, and COMMIT the source of its build. Then replay.blood
has to find a way through the model for every log, and none for the spoiled ones.
Needs Linux, cc and Blood. Everything is made in a temporary folder.
"""
import argparse
import concurrent.futures
import importlib.util
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "kernel/rocknix/tests"))
import gen  # noqa: E402

START, SKIPPED, UNMET, ENDED, FAILED, KILLED, STOP, GAVE_UP, SHUTDOWN, OFF, LATE = range(11)
USED = ("package.blood", "pid1.blood", "replay.blood", "run.blood")
STAND_IN = """rm -f made/$1; n=0; [ ! -e n/$1 ] || read n <n/$1; n=$((n+1)); echo $n >n/$1
k=0; while read a b c p; do k=$((k+1)); wait=$a life=$b code=$c path=$p; [ $k != $n ] || break; done <plan/$1
sleep $wait
[ "$path" = - ] || { mkdir -p ".${path%/*}"; : >".$path"; }
: >made/$1
[ $life != - ] || exec sleep 100
sleep $life
[ $code != kill ] || kill -9 $$
exit $code
"""
BUS = """for a; do n=${a#string:}; done; cd made
case $n in org.bluez) [ -e bluetooth ];; net.connman.iwd) [ -e iwd ];;
org.freedesktop.NetworkManager) [ -e NetworkManager ];; org.freedesktop.resolve1) [ -e systemd-resolved ];;
org.freedesktop.timesync1) [ -e systemd-timesyncd ];; esac
"""


def build(tmp):
    """bird-init with the real table, its programs replaced as test-bird-init.py does."""
    spec = importlib.util.spec_from_file_location("test_bird_init", gen.ROOT / "kernel/rocknix/tests/test-bird-init.py")
    test = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(test)
    # Conditions on files stay: the two blanks hide them from stand_ins.
    source = gen.text("tools/system/bird-init.h").replace('.if_exists = "', '.if_exists  = "')
    text, _names, ready = test.stand_ins(source)
    text = re.sub(r"\.wait_ms = (\d+)", lambda m: f".wait_ms = {int(m[1]) // 20}", text)
    (tmp / "table.h").write_text(text)
    subprocess.run(["cc", "-std=gnu11", "-O1", "-Wno-missing-field-initializers", f'-DBIRD_INIT_TABLE="{tmp}/table.h"',
                    '-DBIRD_PARTS', '-DTROOT="."', '-DBIRD_DBUS_SEND="./dbus-send"', "-o", tmp / "init", gen.ROOT / gen.INIT], check=True)
    return ready, re.findall(r'\.(?:if|unless)_exists\s*= "([^"]+)"', source)


def record(job):
    """One start with everything decided by its seed. Returns the log."""
    tmp, seed, ready, conditions = job
    rnd, root = random.Random(seed), tmp / f"run-{seed}"
    for folder in ("made", "n", "plan", "run", "tmp", "var", "storage", "sys/fs/cgroup"):
        (root / folder).mkdir(parents=True)
    for path in sorted(set(conditions), reverse=True):  # what lies in a folder before the folder
        if rnd.random() < 0.5 and not (root / path[1:]).exists():
            (root / path[1:]).parent.mkdir(parents=True, exist_ok=True)
            (root / path[1:]).touch()
    trouble = rnd.choice((0, 0, 0.1, 0.3))
    for s in gen.table():
        plan = []
        for _ in range(3):
            bad = rnd.random() < trouble
            wait = rnd.choice((0, 0, rnd.uniform(0, 0.08), rnd.uniform(0, 0.4)))
            life, code = "-", 0
            if not s["simple"]:
                life, code = "-" if bad and s["limit"] and rnd.random() < 0.5 else 0, int(bad)
            elif bad:
                life, code = rnd.uniform(0, 0.5), rnd.choice((0, 1, "kill"))
            path = ready.get(s["name"], "-")
            if bad and path != "-" and seed % 8 == 0:
                life, path = "-", "-"  # Stays and never answers.
            plan.append(f"{wait} {life} {code} {path}\n")
        (root / "plan" / s["name"]).write_text("".join(plan))
    (root / "stand-in").write_text(STAND_IN)
    (root / "dbus-send").write_text("#!/bin/sh\n" + BUS)
    (root / "dbus-send").chmod(0o755)
    (root / "systemctl").symlink_to(tmp / "init")
    env = {"BIRD_INIT_ROOT": ".", "PATH": "/usr/bin:/bin"}
    init = subprocess.Popen([tmp / "init"], env=env, cwd=root)
    end = time.monotonic() + rnd.choice((rnd.uniform(0, 0.5), rnd.uniform(0.3, 2.5), 12.5 if seed % 8 == 0 else 3))
    asked = []
    demand = [s["name"] for s in gen.table() if s["on_demand"]]
    while time.monotonic() < end and seed % 2:
        time.sleep(min(rnd.uniform(0, 0.4), max(0, end - time.monotonic())))
        verb = rnd.choice(("start", "start", "start", "restart", "stop"))
        asked.append(subprocess.Popen(["./systemctl", verb, rnd.choice(demand)], env=env, cwd=root,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    time.sleep(max(0, end - time.monotonic()))
    # A signal before it handles them ends it, which can't happen to PID 1.
    while init.poll() is None and not (root / "run/bird/log/init").exists():
        time.sleep(0.01)
    if init.poll() is None:
        init.send_signal(rnd.choice((signal.SIGPWR, signal.SIGTERM)))
    init.wait(90)
    for client in asked:
        client.kill()
        client.wait()
    log = (root / "run/bird/log/init").read_text()
    shutil.rmtree(root, ignore_errors=True)  # A killed one may still write here.
    return log


def events(log):
    """The log as (what, service) pairs."""
    names = [s["name"] for s in gen.table()]
    out = []
    for line in log.splitlines():
        line = line.partition(" ")[2]
        name, _, rest = line.partition(" ")
        if not rest or name in ("boot-mark", "bird-init", "machine-id"):
            continue
        if line.startswith("shutdown "):
            out.append((SHUTDOWN, 0))
        elif line == "all services stopped":
            out.append((OFF, 0))
        elif name.rstrip(":") in names:
            i = names.index(name.rstrip(":"))
            if found := re.match(r"exit (code|signal) (\d+) ", rest):
                what = KILLED if found[1] == "signal" else FAILED if int(found[2]) else ENDED
            elif rest.startswith("start pid"):
                what = START
            elif rest == "skipped: a requirement failed":
                what = SKIPPED
            elif rest.startswith("skipped: ") or rest == "masked":
                what = UNMET
            elif rest == "stop":
                what = STOP
            elif rest.endswith("counting it as up"):
                what = GAVE_UP
            elif rest.endswith("ms, the rest goes on"):
                what = LATE
            elif rest == "did not stop, killing":
                continue
            else:
                raise SystemExit(f"unknown line in a log: {line}")
            out.append((what, i))
        elif re.match(r"(start pid|exit|stop$|did not stop)", rest):
            continue  # a transient service, such as the USB link's
        elif not line.startswith("services left behind"):
            raise SystemExit(f"unknown line in a log: {line}")
    return out


def spoil(log, rnd):
    """A log that bird-init can't have written."""
    after = [s["after"] for s in gen.table()]
    names = [s["name"] for s in gen.table()]
    demand = {i for i, s in enumerate(gen.table()) if s["on_demand"]}
    ends = {i: k for k, (what, i) in reversed(list(enumerate(log))) if what in (ENDED, FAILED, KILLED)}
    ways = []
    for k, (what, i) in enumerate(log):
        if what != START or i in demand or (START, i) in log[:k]:
            continue
        shut = log.index((SHUTDOWN, 0)) if (SHUTDOWN, 0) in log else len(log)
        if k + 1 < shut and any(w == ENDED for w, _ in log[k + 1:shut]):
            ways.append(log[:k] + log[k + 1:])                 # never started
        ways.append(log[:k] + [log[k]] + log[k:])              # started twice
        for name in after[i]:
            j = names.index(name)
            if not gen.table()[j]["simple"] and j in ends and ends[j] < k:
                ways.append(log[:ends[j]] + [log[k]] + log[ends[j]:k] + log[k + 1:])  # too early
    return rnd.choice(ways) if ways else None


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("--runs", type=int, default=400)
    ask.add_argument("--seed", type=int, default=0)
    ask.add_argument("--at", metavar="COMMIT")
    ask.add_argument("logs", nargs="*", type=Path)
    ask = ask.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="replay-"))
    try:
        if ask.at:
            (tmp / "source").mkdir()
            tree = subprocess.run(["git", "-C", gen.ROOT, "archive", ask.at], check=True, capture_output=True).stdout
            subprocess.run(["tar", "-x", "-C", tmp / "source"], input=tree, check=True)
            uses, _late = gen.test_uses()
            gen.ROOT = tmp / "source"
            # An older test may not have the list, and a log shows neither who uses what nor the limits.
            names = {s["name"] for s in gen.table()}
            gen.test_uses = lambda: ({k: [x for x in v if x in names] for k, v in uses.items()}, [])
            gen.constant = lambda *_: 0
        if ask.logs:
            texts = [p.read_text() for p in ask.logs]
            gen.PARTS = any(" bird-parts " in t for t in texts)
        else:
            ready, conditions = build(tmp)
            jobs = [(tmp, ask.seed + n, ready, conditions) for n in range(ask.runs)]
            with concurrent.futures.ThreadPoolExecutor(6 * (os.cpu_count() or 1)) as pool:
                texts = list(pool.map(record, jobs))
        good = [events(t) for t in texts]
        rnd = random.Random(ask.seed)
        bad = [b for log in good if (b := spoil(log, rnd))]
        out = ["namespace sm", "pub fn recorded(n: u32) -> Vec<u16> {"]
        for n, log in enumerate(good + bad):
            out.append(f"    if n == {n}u32 {{ return [{', '.join(str(what << 8 | i) + 'u16' for what, i in log)}] }}")
        out += ["    []", "}", 'test "replay" {',
                f"    assert follow_all({len(good)}u32, {len(good) + len(bad)}u32)", "}"]
        shutil.copytree(HERE, tmp / "model", ignore=lambda _dir, names: [n for n in names if n not in USED])
        table = gen.emit()
        # The model names services that an older build does not have.
        named = set(re.findall(r"\bBIRD_\w+", (HERE / "pid1.blood").read_text()))
        table += "".join(f"pub const {name}: u8 = 63u8\n" for name in sorted(named) if f"const {name}:" not in table)
        (tmp / "model/table.blood").write_text(table)
        (tmp / "model/logs.blood").write_text("\n".join(out) + "\n")
        print(f"{len(good)} logs, {sum(map(len, good))} events, and {len(bad)} spoiled ones")
        subprocess.run(["blood", "pkg", "lock"], cwd=tmp / "model", check=True, capture_output=True)
        found = subprocess.run(["blood", "test", "-k", "replay", "--show-output", "--timeout=600"], cwd=tmp / "model",
                               capture_output=True, text=True)
        said = found.stdout + found.stderr
        print("\n".join(dict.fromkeys(said.splitlines())))
        for n in sorted({int(n) for n in re.findall(r" log (\d+) refused", said)})[:3]:
            print(f"---- log {n}\n{texts[n]}")
        return found.returncode
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
