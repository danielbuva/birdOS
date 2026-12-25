#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A game that starts beside the sound server (bird-run.h: sound_late, join_sound):
when it is taken, and that the gate RetroArch waits for is made only once the
server answers and the volume is back, or after 3 s, or when the game is gone."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
cc = shutil.which("cc") or shutil.which("clang")
if not cc or sys.platform != "linux":
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)
FAKE = r'''
#define _GNU_SOURCE
#include <fcntl.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#define SECOND 1000000LL
struct game { enum { RETROARCH, PSP } app; int signals; char token[8]; bool join; };
static bool native = true, small;
static int64_t clock_us;
static int asked, up_at, fails_at, worker_ms, gone_at, started;
static int64_t now_us(void) { return clock_us; }
static bool small_player(const struct game *g) { (void)g; return small; }
static bool native_ask(const char *verb, const char *unit, char *reply, size_t n)
{
    if (strcmp(unit, "pipewire.service")) exit(99);
    if (!strcmp(verb, "start")) { started++; return true; }
    asked++;
    snprintf(reply, n, "%s", fails_at && asked >= fails_at ? "failed simple 0" :
             up_at && asked >= up_at ? "running simple 7" : "waiting simple 0");
    return true;
}
static pid_t restore_volume(const struct game *g);
/* The clock moves only here, and the game ends when the test says so. */
static int fake_poll(struct pollfd *p, int n, int ms)
{
    (void)p; (void)n;
    clock_us += ms * 1000;
    usleep(1000);
    return gone_at && clock_us >= gone_at * 1000LL;
}
#define poll fake_poll
'''
MAIN = r'''
#undef poll
static int restored;
static pid_t restore_volume(const struct game *g)
{
    (void)g;
    restored++;
    pid_t pid = fork();
    if (!pid) { usleep(worker_ms * 1000); _exit(0); }
    return pid;
}
int main(int argc, char **argv)
{
    struct game g = { .app = !strcmp(argv[1], "psp") ? PSP : RETROARCH, .signals = -1 };
    (void)argc;
    small = !strcmp(argv[1], "small");
    up_at = atoi(argv[2]);
    fails_at = atoi(argv[3]);
    worker_ms = atoi(argv[4]);
    gone_at = atoi(argv[5]);
    if (!strcmp(argv[1], "ask")) {
        bool late = sound_late(&g);
        printf("%d %d\n", late, started);
        return 0;
    }
    unlink(SOUND_GATE);
    pid_t left = join_sound(&g, -1);
    if (left > 0) { kill(left, 9); waitpid(left, NULL, 0); }
    printf("%d %d %d %d\n", !access(SOUND_GATE, F_OK), restored, left > 0, (int)(clock_us / 1000));
}
'''
source = (ROOT / "tools/system/bird-run.h").read_text()
functions = "".join(re.search(rf"^static [^\n]*\b{name}\(.*?^}}\n", source, re.M | re.S)[0]
                    for name in ("sound_late", "join_sound"))
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    defines = f'#define SOUND_LATE "{tmp}/sound-late"\n#define SOUND_GATE "{tmp}/gate"\n'
    (tmp / "late.c").write_text(FAKE + defines + "#include <signal.h>\n" + functions + MAIN)
    binary = tmp / "late"
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-o", binary, tmp / "late.c"], check=True)

    def run(*args):
        args = list(args) + ["0"] * (5 - len(args))
        done = subprocess.run([binary, *map(str, args)], capture_output=True, text=True, check=True, timeout=30)
        return tuple(map(int, done.stdout.split()))

    assert run("ask") == (0, 0), "off without its file"
    (tmp / "sound-late").touch()
    assert run("ask") == (1, 1)
    assert run("ask", 1) == (0, 0), "a running server changes nothing"
    gate, restored, left, ms = run("game", 40)
    assert (gate, restored, left) == (1, 1, 0) and 190 <= ms < 2000, (gate, restored, left, ms)
    gate, restored, left, ms = run("game")
    assert (gate, restored, left) == (1, 0, 0) and 3000 <= ms < 3100, "no server: the game goes on after 3 s"
    assert run("game", 0, 3)[:3] == (1, 0, 0), "a failed server does not hold the game"
    gate, restored, left, ms = run("game", 1, 0, 2000, 100)
    assert (gate, restored, left) == (1, 1, 1), "a game that ends leaves the worker to the caller"
