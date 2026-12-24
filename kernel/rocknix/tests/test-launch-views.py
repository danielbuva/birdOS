#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A RetroArch launch waits until bird-mounts has ended: wait_views() in bird-run.h, against a stand-in for PID 1."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FAKE = r'''
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define SECOND 1000000LL
struct game { enum { RETROARCH, PSP } app; };
static bool native;
static char **answers;
static int asked, cancel_at;
static int64_t clock_us;
static int64_t now_us(void) { return clock_us; }
static int interrupted(const struct game *g, int ms)
{
    (void)g;
    clock_us += ms * 1000;
    return asked == cancel_at ? 143 : 0;
}
static bool native_ask(const char *verb, const char *unit, char *reply, size_t n)
{
    if (strcmp(verb, "state") || strcmp(unit, "bird-mounts"))
        exit(99);
    const char *now = answers[0];
    if (answers[1])
        answers++;
    asked++;
    snprintf(reply, n, "%s", now);
    return strcmp(now, "silent") != 0;
}
'''
MAIN = r'''
int main(int argc, char **argv)
{
    struct game g = { argv[1][0] == 'p' ? PSP : RETROARCH };
    (void)argc;
    native = argv[1][0] != '0';
    cancel_at = atoi(argv[2]);
    answers = argv + 3;
    int result = wait_views(&g);
    printf("%d %d %d\n", result, asked, (int)(clock_us / SECOND));
}
'''

cc = shutil.which("cc") or shutil.which("clang")
if not cc:
    print("SKIP: no C compiler")
    sys.exit(77)
source = (ROOT / "tools/system/bird-run.h").read_text()
function = re.search(r"^static int wait_views\(.*?^}\n", source, re.M | re.S)[0]
waits = re.search(r"^static int wait_contract\(.*?^}\n", source, re.M | re.S)[0]
assert waits.count("wait_views(g)") == waits.count("return") == 2, "a way out of wait_contract without the views"
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / "views"
    (Path(tmp) / "views.c").write_text(FAKE + function + MAIN)
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-o", binary, Path(tmp) / "views.c"], check=True)

    def views(*answers, native=1, cancel_at=-1):
        run = subprocess.run([binary, str(native), str(cancel_at), *answers], capture_output=True, text=True, check=True)
        return tuple(map(int, run.stdout.split()))

    waiting, running = "waiting oneshot 0", "running oneshot 41"
    assert views("done oneshot 0") == (0, 1, 0)
    assert views(waiting, running, running, "done oneshot 0") == (0, 4, 0)
    assert views("silent", running, "failed oneshot 0") == (0, 3, 0), "a failure must not refuse the game"
    assert views(running, cancel_at=3) == (143, 3, 0)
    result, _, seconds = views(running)
    assert (result, seconds) == (1, 30), "it must give up"
    assert views(running, native=0) == (0, 0, 0)
    assert views(running, native="psp") == (0, 0, 0), "only RetroArch opens them"
print("ok - a launch waits for RetroArch's views")
