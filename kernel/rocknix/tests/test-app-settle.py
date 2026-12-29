#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""App tests go on as soon as an app is done with a press (apps/kit/try_app.py, settle).
An app that is not done must get all the time the test gives it: here each one changes
its screen late, in every way an app can, and the test has to see the change."""
import contextlib
import io
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps/kit"))
import try_app  # noqa: E402

CC = shutil.which("clang") or shutil.which("cc")
if not sys.platform.startswith("linux") or not CC:
    print("SKIP: needs Linux and a compiler")
    sys.exit(77)

# It waits for a button, then changes the first pixel 150 ms later in the way it is asked to.
APP = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/timerfd.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define LATE 150
static int screen;
static void work(int ms)
{
    struct timespec from, now;
    clock_gettime(CLOCK_MONOTONIC, &from);
    do clock_gettime(CLOCK_MONOTONIC, &now);
    while ((now.tv_sec - from.tv_sec) * 1000 + (now.tv_nsec - from.tv_nsec) / 1000000 < ms);
}
static void nap(void) { usleep(LATE * 1000); }
static void draw(void) { if (pwrite(screen, "\1\2\3\4", 4, 0) != 4) exit(9); }
static void *later(void *data) { nap(); draw(); return data; }
/* Two threads work in turn, so that each is seen to wait while the other one works. */
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t turned = PTHREAD_COND_INITIALIZER;
static int turn;
static void *relay(void *mine)
{
    for (int round = 0; round < LATE * 5; round++) {
        pthread_mutex_lock(&lock);
        while (turn != !!mine) pthread_cond_wait(&turned, &lock);
        pthread_mutex_unlock(&lock);
        struct timespec from, now;
        clock_gettime(CLOCK_MONOTONIC, &from);
        do clock_gettime(CLOCK_MONOTONIC, &now);
        while ((now.tv_sec - from.tv_sec) * 1000000000L + now.tv_nsec - from.tv_nsec < 100000);
        pthread_mutex_lock(&lock);
        turn = !mine;
        pthread_cond_signal(&turned);
        pthread_mutex_unlock(&lock);
    }
    return mine;
}
static void press(int pad)
{
    char event[48];
    struct pollfd file = { .fd = pad, .events = POLLIN };
    if (poll(&file, 1, -1) != 1 || read(pad, event, sizeof(event)) != sizeof(event)) exit(8);
}
int main(int argc, char **argv)
{
    const char *way = argc > 1 ? argv[1] : "";
    if (!strcmp(way, "paint")) {
        screen = atoi(argv[2]);
        later(NULL);
        return 0;
    }
    int pad = open(getenv("KIT_PAD"), O_RDWR), pair[2];
    screen = open(getenv("KIT_FB"), O_RDWR);
    if (!strcmp(way, "start")) nap(), draw();
    press(pad);                 /* down */
    press(pad);                 /* and up */
    if (!strcmp(way, "poll")) poll(NULL, 0, LATE), draw();
    else if (!strcmp(way, "ppoll")) ppoll(NULL, 0, &(struct timespec){ .tv_nsec = LATE * 1000000 }, NULL), draw();
    else if (!strcmp(way, "relay")) {
        pthread_t thread;
        if (pthread_create(&thread, NULL, relay, &lock)) return 7;
        relay(NULL), draw();
    } else if (!strcmp(way, "work")) work(LATE), draw();
    else if (!strcmp(way, "thread")) {
        pthread_t thread;
        if (pthread_create(&thread, NULL, later, NULL)) return 7;
    } else if (!strcmp(way, "join")) {
        pthread_t thread;
        if (pthread_create(&thread, NULL, later, NULL) || pthread_join(thread, NULL)) return 7;
    } else if (!strcmp(way, "child")) {
        if (!fork()) { later(NULL); _exit(0); }
    } else if (!strcmp(way, "wait")) {
        if (!fork()) { later(NULL); _exit(0); }
        wait(NULL);
    } else if (!strcmp(way, "let-go") || !strcmp(way, "clean-env")) {
        if (!fork()) {
            if (!fork()) {
                setsid();
                if (!strcmp(way, "clean-env")) {
                    char fd[32], *empty[] = {NULL};
                    snprintf(fd, sizeof(fd), "%d", screen);
                    execle(argv[0], argv[0], "paint", fd, NULL, empty);
                    _exit(10);
                }
                later(NULL);
            }
            _exit(0);
        }
        wait(NULL);
    } else if (!strcmp(way, "timerfd")) {
        struct itimerspec at = { .it_value = { 0, LATE * 1000000 } };
        int timer = timerfd_create(CLOCK_MONOTONIC, 0);
        struct pollfd file = { .fd = timer, .events = POLLIN };
        timerfd_settime(timer, 0, &at, NULL);
        poll(&file, 1, -1), draw();
    } else if (!strcmp(way, "socket") || !strcmp(way, "pipe")) {
        char byte;
        if (*way == 's' ? socketpair(AF_UNIX, SOCK_STREAM, 0, pair) : pipe(pair)) return 7;
        if (!fork()) { nap(); if (write(pair[1], "x", 1) != 1) _exit(1); _exit(0); }
        if (read(pair[0], &byte, 1) == 1) draw();
    } else if (!strcmp(way, "pixel")) draw();
    else if (!strcmp(way, "count"))
        for (int count = 1;; count++) {
            if (pwrite(screen, &count, 4, 0) != 4) return 9;
            press(pad);
            press(pad);
            work(3);
        }
    press(pad);
    press(pad);
    return 0;
}
"""


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "late.c").write_text(APP)
        subprocess.run([CC, "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-misleading-indentation", "-o", tmp / "late",
                        tmp / "late.c", "-lpthread"], check=True)
        drawn = bytes((1, 2, 3, 4))

        def run(way):
            app = try_app.App([str(tmp / "late"), way])
            try:
                app.settle(1 if way == "start" else 5)
                before = app.pixels()[:4]
                began = time.monotonic()
                app.press("a", settle=1)
                return before, app.pixels()[:4], time.monotonic() - began
            finally:
                app.press("b", settle=0)
                app.end()

        assert run("start")[0] == drawn, "a slow start was cut short"
        for way in ("poll", "ppoll", "relay", "work", "thread", "join", "child", "wait", "let-go", "clean-env",
                    "timerfd", "socket", "pipe"):
            for _ in range(5 if way == "relay" else 1):  # A look has to fall between its two threads.
                before, after, _ = run(way)
                assert before == bytes(4) and after == drawn, f"a change 150 ms after the press was missed: {way}"
        print("ok - thirteen kinds of late change after a press, and a slow start, were all waited for")

        # A program that was just woken by a press still looks as if it waited for one.
        app = try_app.App([str(tmp / "late"), "count"])
        try:
            for number in range(1, 501):
                app.press("a", settle=5)
                assert app.pixels()[:4] == number.to_bytes(4, "little"), f"press {number} was not waited for"
        finally:
            app.process.kill()
            app.end()
        print("ok - each of 500 presses was seen on the screen right after it")

        _, after, took = run("pixel")
        assert after == drawn
        if try_app.WAITS and os.path.exists("/proc/self/syscall"):
            assert took < 0.5, f"an app that was done held the test up for {took:.2f} s"
            print("ok - an app that waits for a button is not waited for")
        else:
            print("skip - this computer doesn't say what a program waits for, so every wait is a full one")

    # Two that wait for each other, one that fails and one after it: all run, and the failure counts.
    meet, ran = threading.Barrier(2, timeout=20), []

    def fails():
        raise AssertionError("planned")
    told = io.StringIO()
    with contextlib.redirect_stdout(told):
        failed = try_app.beside({"one": meet.wait, "two": fails, "three": meet.wait, "four": lambda: ran.append(4)})
    assert failed == 1 and ran == [4], (failed, ran)
    assert told.getvalue() == "ok: one\nFAIL: two: planned\nok: three\nok: four\n3 passed, 1 failed\n", told.getvalue()
    print("ok - cases run beside each other, are told in order, and one that fails is counted")


main()
