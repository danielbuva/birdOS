#!/usr/bin/env python3
"""When a game asks for the hang guard (docs/HANG_GUARD.md): the loop that waits for it, cut out of bird-run.h."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC") or shutil.which("cc")
if not CC:
    print("SKIP: no C compiler")
    sys.exit(77)
source = (ROOT / "tools/system/bird-run.h").read_text()
guard = re.search(r"^#define HANG_GUARD .*?^static void hang_guard_off.*?^}\n", source, re.M | re.S)[0]
loop = re.search(r"^    int wait = shown \? bird_perf_wait.*?^    hang_guard_off\(\);\n", source, re.M | re.S)[0]
HOST = r'''
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static const int *script; static int asked[8], n, settled;
static int poll_(struct pollfd *p, int count, int ms)
{
    (void)p; (void)count;
    asked[n] = ms;
    int answer = script[n++];
    if (answer < 0) { errno = EINTR; return -1; }
    return answer;
}
static int perf;
static int bird_perf_wait(void) { return perf; }
static void bird_perf_settle(void) { settled++; }
#define poll poll_
struct game { bool app; };
''' + guard + r'''
static void play(bool shown, bool app)
{
    struct game one = { app }, *g = &one;
    struct pollfd p[2] = { 0 };
    n = settled = 0;
''' + loop + r'''
}
static const char *said(void)
{
    static char text[16];
    int fd = open(HANG_GUARD, O_RDONLY);
    long got = fd < 0 ? 0 : read(fd, text, 15);
    text[got > 0 ? got : 0] = 0;
    close(fd);
    return text;
}
int main(void)
{
    perf = -1;
    script = (int[]){ -1, 0, 1 };                       /* an ordinary game, with a signal in between */
    play(true, false);
    assert(n == 3 && asked[0] == 10000 && asked[1] == 10000 && asked[2] == -1 && !settled);
    assert(!strcmp(said(), "0\n") && hang_guard == -1);
    unlink(HANG_GUARD);
    play(true, false);                                  /* a kernel without the guard */
    assert(n == 3 && asked[2] == -1 && access(HANG_GUARD, F_OK));
    close(open(HANG_GUARD, O_CREAT | O_WRONLY, 0600));
    script = (int[]){ 1 };                              /* left before ten seconds: never asked */
    play(true, false);
    assert(n == 1 && !*said());
    play(true, true);                                   /* a book or a film */
    assert(n == 1 && asked[0] == -1 && !*said());
    perf = 3000;
    script = (int[]){ 0, 0, 1 };                        /* a power mode settles first */
    play(true, false);
    assert(n == 3 && asked[0] == 3000 && asked[1] == 10000 && asked[2] == -1 && settled == 1 && !strcmp(said(), "0\n"));
    script = (int[]){ 0 };                              /* its compositor didn't come: no wait at all */
    play(false, false);
    assert(n == 1 && asked[0] == 0 && !settled);
    puts("ok - from ten seconds in to the end, games only, nothing without the kernel's file");
}
'''
with tempfile.TemporaryDirectory(prefix="bird-hang-") as tmp:
    (Path(tmp) / "sys/kernel/bird_hang").mkdir(parents=True)
    (Path(tmp) / "sys/kernel/bird_hang/game").touch()
    (Path(tmp) / "t.c").write_text(HOST)
    subprocess.run([CC, "-std=gnu11", "-Wall", "-Wextra", "-Werror", f'-DBIRD_PERF_ROOT="{tmp}"', f"{tmp}/t.c", "-o", f"{tmp}/t"], check=True)
    subprocess.run([f"{tmp}/t"], check=True)

system = ROOT / "tools/system"
standby = (system / "bird-standby.c").read_text()
for name, value in (("park", 1), ("unpark", 0)):
    body = re.search(rf"^static void {name}\(void\)\n{{.*?^}}", standby, re.M | re.S)[0]
    assert f'put(HANG_ASLEEP, "{value}\\n");' in body, name
patch, recipe = (system / "hang-guard.patch").read_text(), (system / "kernel.sh").read_text()
assert "+	if (READ_ONCE(pictures_lately) > GAME_SHOWS) {" in patch and "+	bird_hang_picture();" in patch
assert "+int __read_mostly watchdog_user_enabled;" in patch, "off until a game asks"
assert '+	panic("bird-hang: core %d hung in a game", cpu);' in patch, "bird-crashlog.c looks for it"
assert re.search(r"^hang_guard=0\nhang_guard_test=0$", recipe, re.M), "no handheld has tried it"
print("ok - standby says so, the patch is off by default")
