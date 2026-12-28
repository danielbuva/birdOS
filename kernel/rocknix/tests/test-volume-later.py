#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The volume check of a game that opens while the start still reads ahead
(bird-run.h: restore_volume_later): it comes after that reading, or 4 s later, at once
in every other game, never twice, and ends with the game."""
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("cc") or shutil.which("clang")
if not cc or sys.platform != "linux":
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)
FAKE = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define SECOND 1000000LL
struct game { char token[8]; };
static bool native = true;
static const char *answer;   /* a file with bird-init's word for the unit, "" as if it gave none */
static int64_t now_us(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * SECOND + t.tv_nsec / 1000;
}
static bool native_ask(const char *verb, const char *unit, char *reply, size_t n)
{
    if (strcmp(verb, "state") || strcmp(unit, "bird-readahead")) exit(99);
    FILE *f = fopen(answer, "r");
    bool ok = f && fgets(reply, n, f);
    if (f) fclose(f);
    return ok;
}
'''
MAIN = r'''
int main(int argc, char **argv)
{
    struct game g = { "token" };
    (void)argc;
    answer = argv[1];
    native = strcmp(argv[2], "systemd");
    sigset_t all;                    /* bird-run reads its signals from a descriptor */
    sigfillset(&all);
    sigprocmask(SIG_SETMASK, &all, NULL);
    pid_t pid = restore_volume_later(&g);
    int status;
    if (!strcmp(argv[2], "lets-go")) {
        usleep(200000);
        volume_stop(pid);
        return !(waitpid(pid, &status, WNOHANG) < 0 && errno == ECHILD);   /* collected */
    }
    if (!strcmp(argv[2], "dies")) {
        usleep(200000);
        _exit(0);
    }
    if (!strcmp(argv[2], "ends")) {
        usleep(200000);
        kill(pid, SIGTERM);
    }
    return waitpid(pid, &status, 0) != pid || status;
}
'''
source = (ROOT / "tools/system/bird-run.h").read_text()
functions = "".join(re.search(rf"^static [^\n;]*\b{name}\([^;]*?\)\n.*?^}}\n", source, re.M | re.S)[0]
                    for name in ("spawn", "restore_volume", "still_reading", "restore_volume_later", "volume_stop"))
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    worker, log, state = tmp / "timeout", tmp / "log", tmp / "state"
    worker.write_text(f'#!/bin/sh\necho "$*" >>{log}\n')
    worker.chmod(0o755)
    (tmp / "later.c").write_text(FAKE + functions.replace("/usr/bin/timeout", str(worker)) + MAIN)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-o", tmp / "later", tmp / "later.c"], check=True)
    ran = "--signal=TERM --kill-after=1s 3s /flash/bird/bird-volume.sh restore token\n"

    def game(word, how="plain", then=None, after=0):
        log.unlink(missing_ok=True)
        state.write_text(word)
        start = time.monotonic()
        child = subprocess.Popen([tmp / "later", state, how])
        if then:
            time.sleep(after)
            assert not log.exists(), "the worker did not wait"
            state.write_text(then)
        code = child.wait(timeout=20)
        return code, log.read_text() if log.exists() else "", time.monotonic() - start

    # Read, left out, stopped by bird-init or not known: a game as every other.
    for word in ("done oneshot 0", "skipped oneshot 0", "failed oneshot 0", "stopped oneshot 0", ""):
        code, text, took = game(word)
        assert (code, text) == (0, ran) and took < 1, (word, code, text, took)
    assert game("running oneshot 5", "systemd")[:2] == (0, ran)
    for word in ("waiting oneshot 0", "starting oneshot 5", "running oneshot 5"):
        code, text, took = game(word, then="done oneshot 0", after=.3)
        assert (code, text) == (0, ran) and .3 <= took < 2, (word, code, text, took)
    code, text, took = game("running oneshot 5")
    assert (code, text) == (0, ran) and 4 <= took < 6, ("a read that hangs", code, text, took)
    code, text, took = game("running oneshot 5", "ends")
    assert (code, text) == (1, "") and took < 2, ("a game that ends", code, text, took)
    # A game let go to close behind the menu: the waiting worker is ended and collected.
    code, text, took = game("running oneshot 5", "lets-go")
    assert (code, text) == (0, "") and took < 2, ("a game let go", code, text, took)
    # Its owner gone without a word: the worker goes too, and never runs the check.
    code, text, took = game("running oneshot 5", "dies")
    time.sleep(4.5)
    assert code == 0 and not log.exists(), ("an owner that dies", code, log.exists())
    # Every place that lets a game go has stopped the check first.
    for stop, before in enumerate(source.split("\n        let_go(g, clip);\n")[:-1]):
        nearby = before[-200:]
        assert "volume_stop(volume);" in nearby or "stopped above" in nearby, stop
