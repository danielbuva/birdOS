#!/usr/bin/env python3
"""A start straight into a game has a limit (bird-owner.h: limit_start, limit_stop),
which time on a screen that waits for the person doesn't count against (shown)."""
import pathlib, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[3]
if sys.platform != "linux" or not shutil.which("cc"):
    print("SKIP: needs Linux timers and a C compiler")
    sys.exit(77)
owner = (ROOT / "tools/system/bird-owner.h").read_text()
start = owner.index("/* A start straight into a game")
end = owner.index("#ifndef ASK", start)
run = (ROOT / "tools/system/bird-run.h").read_text()
# The arming and the two ends stay where they matter.
assert run.index("bool black = limit_wanted();") < run.index("second_ready(g.path)) {") < run.index("if (black)\n        limit_start();")
straight = (ROOT / "launcher/bird-straight.h").read_text()
assert "fixed_unlink(STRAIGHT_BLACK_MARKER);" in straight[straight.index("static void straight_menu("):]
assert run.index("limit_stop();\n        result = limit_ran_out") < run.index("play(g, s) : 1;\n    }")

program = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/pidfd.h>
#include <sys/signalfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define LIMIT_SECONDS 1
#define BIRD_RUN "."
""" + owner[start:end] + r"""
static int fired(int fd, int ms)
{
    struct pollfd p = { .fd = fd, .events = POLLIN };
    struct signalfd_siginfo info;
    return poll(&p, 1, ms) == 1 && read(fd, &info, sizeof(info)) == sizeof(info) && info.ssi_signo == SIGTERM;
}
#define CHECK(x) do { if (!(x)) { printf("line %d\n", __LINE__); return 1; } } while (0)
int main(void)
{
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGTERM);
    sigprocmask(SIG_BLOCK, &set, NULL);
    int fd = signalfd(-1, &set, SFD_CLOEXEC | SFD_NONBLOCK);
#define MARK(name) do { FILE *f = fopen("./" name, "w"); CHECK(f); fclose(f); } while (0)
    /* A menu start: no mark, no limit. */
    CHECK(!limit_wanted());
    /* Black start, its game, a menu, then a second game after that menu removed its
     * first-frame mark: only the first has the limit. */
    MARK("bird-black-ready");
    CHECK(limit_wanted());
    MARK("bird-first-frame-ready");
    unlink("./bird-first-frame-ready");
    CHECK(!limit_wanted());
    /* Black, a button, the menu (which takes the mark away: straight_menu), a tool,
     * the menu again, then a game: no limit. */
    MARK("bird-black-ready");
    MARK("bird-first-frame-ready");
    unlink("./bird-black-ready");
    unlink("./bird-first-frame-ready");
    CHECK(!limit_wanted());
    /* A tool before any game reads the mark too: one black start, one reading. */
    MARK("bird-black-ready");
    MARK("bird-first-frame-ready");
    CHECK(!limit_wanted());
    unlink("./bird-first-frame-ready");
    CHECK(!limit_wanted());
    /* In time: no signal, ever. */
    limit_start();
    limit_stop();
    CHECK(!limit_ran_out && !fired(fd, 1300));
    /* Too long: TERM, and it is noted. */
    limit_start();
    CHECK(fired(fd, 2000));
    limit_stop();
    CHECK(limit_ran_out);
    /* A screen waits longer than the limit: no signal, and the rest of the time goes on after. */
    limit_start();
    pid_t pid = fork();
    if (!pid) {
        usleep(1500000);
        _exit(1);
    }
    CHECK(shown(pid, fd) == 1);
    CHECK(!fired(fd, 300));
    CHECK(fired(fd, 1500));
    limit_stop();
    CHECK(limit_ran_out);
    /* Without a limit, as every start with a menu. */
    limit_ran_out = false;
    pid = fork();
    if (!pid)
        _exit(0);
    CHECK(shown(pid, fd) == 0);
    limit_hold();
    limit_go();
    limit_stop();
    CHECK(!limit_ran_out && !fired(fd, 0));
    return 0;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    source = pathlib.Path(tmp, "limit.c")
    source.write_text(program)
    subprocess.run(["cc", "-O2", "-Wall", "-Wextra", "-Werror", "-o", tmp + "/limit", str(source), "-lrt"], check=True)
    subprocess.run([tmp + "/limit"], check=True, cwd=tmp)
print("ok")
