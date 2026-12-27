#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The first game with the real supervisor.sh and the real bird-first.h: both are
killed, or told to end, at random moments. What must hold is what first.blood
says: one start, no menu over a running game, and the menu comes back.

    first.py [--runs 400] [--seed 1] [--plant NAME]

Stand-ins: the early menu, the menu, the game with its owner (run_game, recover),
PID 1. Linux, bash and a C compiler. Nothing outside a temporary folder is touched."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
BASH, CC = shutil.which("bash"), shutil.which("cc") or shutil.which("clang")

C = r'''
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define pidfd_open(pid, flags) (int)syscall(434, pid, flags)
#define GOVERNOR "governor"
#define SECOND_MARK "/.sd2/"
#define DECLINED 75
#define LEASE BIRD_RUN "/content-runner-%s.state"
HELPERS
static int ms(const char *name) { const char *v = getenv(name); return v ? atoi(v) : 0; }
static void note(const char *what)
{
    int fd = open("events", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
    dprintf(fd, "%s\n", what);
    close(fd);
}
/* A game holds the first of these for as long as it lives, a menu the second. */
static int alone(const char *file)
{
    int fd = open(file, O_RDWR | O_CREAT, 0600);
    if (!flock(fd, LOCK_EX | LOCK_NB))
        return fd;
    close(fd);
    return -1;
}
static int play(const char *request, bool script)
{
    char text[128], lease[160], state;
    unsigned long long start;
    int status, ready[2];
    if (!script) {
        usleep(ms("PREPARE") * 1000);
        if (ms("DECLINE"))
            return DECLINED;
    }
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    sigprocmask(SIG_BLOCK, &set, NULL);
    int signals = signalfd(-1, &set, SFD_CLOEXEC);
    start_ticks(getpid(), &state, &start);
    snprintf(text, sizeof(text), "%.8s-%d-%llu", "01234567", getpid(), start);
    snprintf(lease, sizeof(lease), LEASE, text);
    snprintf(text, sizeof(text), "%d %llu\n", getpid(), start);
    if (!store(lease, text) || pipe(ready))
        return 1;
    pid_t game = fork();
    if (!game) {        /* in a group of its own, so it outlives its owner */
        setsid();
        close(ready[0]);
        sigprocmask(SIG_UNBLOCK, &set, NULL);
        note(alone("screen") < 0 ? "TWICE" : "start");
        if (alone("menu") < 0)
            note("OVER");
        snprintf(text, sizeof(text), "%d\n", getpid());
        store("game", text);
        if (write(ready[1], "", 1) != 1)
            _exit(1);
        usleep(ms("GAME") * 1000);
        _exit(0);
    }
    close(ready[1]);
    if (read(ready[0], text, 1) != 1)
        puts("no game");
    unlink(request);
    struct pollfd p[] = { { .fd = pidfd_open(game, 0), .events = POLLIN }, { .fd = signals, .events = POLLIN } };
    poll(p, 2, -1);
    bool told = p[1].revents;
    kill(game, SIGKILL);
    waitpid(game, &status, 0);
    unlink("game");
    usleep(ms("CLOSE") * 1000);
    unlink(lease);
    return told ? 143 : ms("STATUS");
}
static int run_game(const char *request) { return play(request, false); }
/* Another process may get the processor just before the claim. */
static int late_link(const char *from, const char *to) { usleep(ms("LATE")); return link(from, to); }
#define link late_link
#include "bird-first.h"
static int recover(void)
{
    DIR *dir = opendir(BIRD_RUN);
    struct dirent *e;
    while ((e = readdir(dir))) {
        char path[400], text[128], state;
        unsigned long long start, now;
        int pid, game;
        snprintf(path, sizeof(path), BIRD_RUN "/%s", e->d_name);
        if (strncmp(e->d_name, "content-runner-", 15) || !strstr(e->d_name, ".state") || strstr(e->d_name, ".tmp") ||
            load(path, text, sizeof(text)) <= 0 || sscanf(text, "%d %llu", &pid, &start) != 2 ||
            (start_ticks(pid, &state, &now) && now == start && state != 'Z'))
            continue;
        if (load("game", text, sizeof(text)) > 0 && (game = atoi(text)) > 1) {
            kill(game, SIGKILL);
            for (int fd; (fd = alone("screen")) < 0;) { usleep(1000); }
            unlink("game");
        }
        unlink(path);
    }
    closedir(dir);
    return 0;
}
static void put(const char *path, const char *text) { store(path, text); }
int main(int argc, char **argv)
{
    const char *name = strrchr(argv[0], '/') + 1, *what = argc > 1 ? argv[1] : "";
    if (!strcmp(name, "bird-launcher") && argc == 2 && !strcmp(what, "early")) {
        put(BIRD_RUN "/bird-first-frame-ready", "");
        usleep(ms("CHOSEN") * 1000);
        put(BIRD_RUN "/bird-launch-request", "1\n-\nGame\n/storage/roms/GB/a.gb\n");
        put(BIRD_RUN "/bird-launch-action", "10\n");
        return 10;
    }
    if (!strcmp(name, "bird-launcher")) {
        alone("menu");
        int fd = alone("screen");
        note(fd < 0 ? "OVER" : "menu");
        close(fd);
        put(BIRD_RUN "/bird-first-frame-ready", "");
        pause();
    }
    if (!strcmp(name, "bird-pidwait")) {
        char state;
        unsigned long long now, start = argc > 3 ? strtoull(argv[3], NULL, 10) : 0;
        int pid = atoi(argc > 2 ? argv[2] : what), fd = pidfd_open(pid, 0);
        struct pollfd p = { .fd = fd, .events = POLLIN };
        if (fd >= 0 && (!start || (start_ticks(pid, &state, &now) && now == start)))
            poll(&p, 1, -1);
        return 0;
    }
    if (!strcmp(name, "run-content.sh"))
        return play(what, true);
    if (!strcmp(what, "run"))
        return run_game(argv[2]);
    if (!strcmp(what, "first"))
        return first_game();
    return !strcmp(what, "recover") ? recover() : 0;
}
'''

SHELL = (ROOT / "kernel/rocknix/stock-root/supervisor.sh").read_text()
FIRST = (ROOT / "tools/system/bird-first.h").read_text()
# Mistakes that the runs must notice.
PLANTS = {
    "no-excl": (SHELL, "\t{ : >\"$FIRST_GAME\"; } 2>/dev/null\n", ""),
    "no-rejoin": (SHELL, '[ ! -s "$FIRST_GAME" ] || [ -e "$HANDOFF_ACTION" ] || join_first_game || :\n', ""),
    "no-join": (SHELL, '\t\tjoin_first_game\n\t\tresult=$?', "\t\tresult=0"),
    "no-stop": (SHELL, "\tstop_first_game\n\tleave_logs", "\tleave_logs"),
    "no-link": (FIRST, "!link(tmp, FIRST_CLAIM)", "(usleep(ms(\"LATE\")), !rename(tmp, FIRST_CLAIM))"),
}


def build(at, plant):
    shell, first = SHELL, FIRST
    if plant:
        text, old, new = PLANTS[plant]
        assert text.count(old) == 1, plant
        shell, first = (text.replace(old, new), first) if text is SHELL else (shell, text.replace(old, new))
    run_h = (ROOT / "tools/system/bird-run.h").read_text()
    helpers = "".join(re.search(rf"^static [^\n]*\b{name}\(.*?^}}\n", run_h, re.M | re.S)[0]
                      for name in ("load", "store", "present", "start_ticks", "missing"))
    (at / "bird-first.h").write_text(first)
    (at / "all.c").write_text(C.replace("HELPERS", helpers))
    subprocess.run([CC, "-std=gnu11", "-O1", "-Wall", "-Wno-format-truncation", "-o", at / "all", at / "all.c", f"-I{at}",
                    '-DBIRD_RUN="run/bird"', '-DFIRST_PID="run/bird/initramfs-launcher.pid"', '-DFIRST_APPS="storage/bird-data/Bird/apps/installed.tsv"',
                    '-DFIRST_LAUNCHER="' + f'{at}/bird-launcher"', '-DFIRST_STATE="storage/bird-data/Bird/state"', '-DFIRST_PSP="psp"'], check=True)
    os.link(at / "all", at / "bird-launcher")    # the early menu
    return shell


def journal(path, played, faults):
    """What is wrong with the playtime lines, as the readers of them take them (load_journal in playtime.c)."""
    lines = [line for line in path.read_text().split("\n") if line] if path.exists() else []
    if not all(re.fullmatch(r"[geq] [0-9a-f]{8} \d+ \d+( .*)?", line) for line in lines):
        return "a playtime line that Playtime can't read"
    letters = "".join(line[0] for line in lines).replace("q", "")
    if "gg" in letters or letters.count("g") > 1 or lines and not played:
        return "the game is in the playtime journal twice"
    if played and not faults and letters != "ge":
        return "the game is not whole in the playtime journal"
    return None


def one(tmp, shell, number, seed):
    pick = random.Random(f"{seed}/{number}")
    home = tmp / f"r{number}"
    for folder in ("run/bird/log", "flash/bird", "storage/bird-data/Bird/log", "storage/bird-data/Bird/state",
                   "storage/bird-data/Bird/apps", "bin"):
        (home / folder).mkdir(parents=True)
    for path in ("flash/bird/bird-launcher", "flash/bird/bird-pidwait", "flash/bird/run-content.sh", "bin/bird-scope"):
        os.link(tmp / "all", home / path)
    text = re.sub(r"(?<![\w.}])/(run/bird|flash|storage)\b", lambda m: f"{home}/{m[1]}", shell).replace("/opt/bird/", f"{tmp}/")
    (home / "supervisor.sh").write_text(text)
    (home / "bin/usleep").write_text('#!/bin/sh\nexec sleep 0.005\n')
    # PID 1's answer to `systemctl stop`: TERM to the program, KILL if it stays.
    (home / "bin/systemctl").write_text('#!/bin/sh\ncase "$*" in *"stop bird-first-game") : >"$HOME_DIR/stop" ;; esac\n')
    for tool in ("usleep", "systemctl"):
        (home / "bin" / tool).chmod(0o755)
    (home / "governor").touch()
    # The playtime app: whoever starts the game writes a line before it and one after it.
    played = pick.random() < .5
    if played:
        (home / "storage/bird-data/Bird/apps/installed.tsv").write_text("use\tplaytime\tplay-log\n")
    env = dict(PATH=f"{home}/bin:{os.environ['PATH']}", HOME_DIR=str(home), BIRD_CONTENT_CLIENT=f"{home}/bin/bird-scope",
               BIRD_CPU_GOVERNOR_PATH=f"{home}/governor", BIRD_PERFORMANCE_PROGRAM="/bin/true",
               CHOSEN=str(pick.choice((0, 20, 60, 120, 200))), PREPARE=str(pick.choice((0, 5, 40, 400))), LATE=str(pick.choice((0, 500, 1500, 3000, 6000))),
               DECLINE=str(int(pick.random() < .15)), GAME=str(pick.choice((0, 30, 150, 400))),
               CLOSE=str(pick.choice((0, 20))), STATUS=str(pick.choice((0, 0, 1))),
               BIRD_PANEL_EARLY="none", BIRD_SESSION_PID="none")
    out = open(home / "out", "w")

    def begin(*args):
        return subprocess.Popen(args, cwd=home, env=env, stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True)

    def end(process, sig=signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass

    def owners():
        found = [first.pid] if first.poll() is None else []
        for lease in home.glob("run/bird/content-runner-*.state"):
            try:
                found.append(int(lease.read_text().split()[0]))
            except (OSError, IndexError, ValueError):
                pass
        return found

    events = lambda: (home / "events").read_text().split() if (home / "events").exists() else []
    def record():
        path = home / "run/bird/first-game"
        return path.read_text().split() if path.exists() else []

    early = begin(str(tmp / "bird-launcher"), "early")
    (home / "run/bird/initramfs-launcher.pid").write_text(f"{early.pid}\n")
    order = pick.random() < .3
    supervisor = begin(BASH, str(home / "supervisor.sh")) if order else None
    time.sleep(pick.choice((0, .01, .05)))
    first = begin(str(home / "bin/bird-scope"), "first")
    if not order:
        time.sleep(pick.choice((0, .02, .1)))
        supervisor = begin(BASH, str(home / "supervisor.sh"))
    began = time.monotonic()
    plan = sorted((began + pick.random() * pick.choice((.15, .4, .8)), pick.choice(("shell", "shell", "owner", "off", "restart")))
                  for _ in range(pick.choice((0, 1, 1, 2, 2))))
    faults, off, killed, why, back, told = 0, False, None, None, None, False
    while not why:
        now = time.monotonic()
        early.poll()
        if plan and plan[0][0] <= now:
            what = plan.pop(0)[1]
            faults += 1
            if off:
                pass
            elif what == "shell" and supervisor:
                end(supervisor)
            elif what == "owner":
                for pid in owners()[:1]:
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
            elif what == "restart" and supervisor:      # `systemctl restart essway`
                end(supervisor, signal.SIGTERM)
                told = len(record()) == 3
            elif what == "off":
                told = len(record()) == 3
                off, killed = True, now + 2
                for process in (supervisor, first, early):
                    if process:
                        end(process, signal.SIGTERM)
        if (home / "stop").exists():
            (home / "stop").unlink()
            end(first, signal.SIGTERM)
        first.poll()
        if supervisor and supervisor.poll() is not None:
            # PID 1: the rest of its group, `bird-scope recover`, a pause, the next one.
            if told and supervisor.returncode == 0 and len(record()) == 3 and first.poll() is None:
                why = "the shell ended before its first game"
                break
            told = False
            end(supervisor)
            begin(str(home / "bin/bird-scope"), "recover").wait()
            supervisor, back = None, now + .1
        if not supervisor and not off and now > back:
            supervisor = begin(BASH, str(home / "supervisor.sh"))
        seen = events()
        starts = seen.count("start")
        if "TWICE" in seen or starts > 1:
            why = "started twice"
        elif "OVER" in seen:
            why = "a menu over a running game"
        elif off and not supervisor:
            alive = first.poll() is None
            if not alive:
                why = "ok off"
            elif now > killed:
                why = "the program was still there 2 s after a power off"
        elif off and now > killed:
            why = "the power off had to kill the shell"
        elif "menu" in seen and first.poll() is not None and not plan and supervisor:
            why = "ok" if starts or faults else "started by nobody"
            if why == "ok":
                why += " by the program" if record() else " by the shell"
        elif now - began > 15:
            why = "no menu came back"
        time.sleep(.003)
    if why.startswith("ok"):
        why = journal(home / "storage/bird-data/Bird/state/play-log", played, faults) or why
    text = (home / "out").read_text() + "".join(p.read_text() for p in home.glob("run/bird/*.log"))
    for process in (supervisor, first, early):
        if process:
            end(process)
            process.wait()
    if (home / "game").exists():
        try:
            os.kill(int((home / "game").read_text()), signal.SIGKILL)
        except (OSError, ValueError):
            pass
    out.close()
    shutil.rmtree(home, ignore_errors=True)
    return number, why, seen, faults, text


def runs(count, seed, plant=None):
    with tempfile.TemporaryDirectory(prefix="bird-first-") as tmp:
        tmp = Path(tmp)
        shell = build(tmp, plant)
        with ThreadPoolExecutor(8) as pool:
            return list(pool.map(lambda n: one(tmp, shell, n, seed), range(count)))


def main():
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--runs", type=int, default=400)
    arguments.add_argument("--seed", type=int, default=1)
    arguments.add_argument("--plant", choices=PLANTS)
    chosen = arguments.parse_args()
    results = runs(chosen.runs, chosen.seed, chosen.plant)
    counts = {}
    for number, why, seen, faults, text in results:
        counts[why] = counts.get(why, 0) + 1
        if not why.startswith("ok") and counts[why] <= 2:
            print(f"run {number}, {faults} faults: {why}\n  {seen}\n" + "\n".join("  | " + x for x in text.split("\n")[-14:]))
    print(", ".join(f"{n} {why}" for why, n in sorted(counts.items())))
    return any(not why.startswith("ok") for why in counts)


if __name__ == "__main__":
    sys.exit(main())
