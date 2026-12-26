#!/usr/bin/env python3
"""tools/system/drastic-slot.c: a DS slot's data is on the card before its name, and its name
before anything else goes on. A program stands in for DraStic."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("gcc") or shutil.which("clang")
if sys.platform != "linux" or not CC:
    print("SKIP: needs Linux and a C compiler")
    sys.exit(77)

GAME = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <unistd.h>
/* The library's own calls come here. */
int fsync(int fd)
{
    char name[64], path[4096] = "";
    snprintf(name, sizeof(name), "/proc/self/fd/%d", fd);
    if (readlink(name, path, sizeof(path) - 1) < 0) return -1;
    FILE *slot = fopen("nds/Game_0.dss", "r");
    char now[8] = "none";
    if (slot) { if (!fgets(now, sizeof(now), slot)) *now = 0; fclose(slot); }
    printf("%s %s\n", strrchr(path, '/') + 1, now);
    if (getenv("REFUSES")) { errno = EIO; return -1; }
    return (int)syscall(SYS_fsync, fd);
}
int main(int argc, char **argv)
{
    (void)argc;
    FILE *f = fopen(argv[1], "wb");
    if (!f || fputs("new", f) < 0 || fclose(f)) return 2;
    int result = rename(argv[1], argv[2]);
    printf("result %d %d\n", result, result ? errno : 0);
    return 0;
}
"""

with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    (tmp / "game.c").write_text(GAME)
    flags = ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror"]
    subprocess.run([CC, *flags, "-shared", "-fPIC", "-o", tmp / "slot.so", ROOT / "tools/system/drastic-slot.c", "-ldl"], check=True)
    subprocess.run([CC, *flags, "-rdynamic", "-o", tmp / "game", tmp / "game.c"], check=True)
    (tmp / "nds").mkdir()
    slot, stage = tmp / "nds/Game_0.dss", "nds/_savestate_temp.dss"

    def play(source, target, **more):
        return subprocess.run([tmp / "game", source, target], cwd=tmp, check=True, capture_output=True, text=True,
                              env={**os.environ, "LD_PRELOAD": str(tmp / "slot.so"), **more}).stdout.split("\n")[:-1]

    slot.write_text("old")
    assert play(stage, "nds/Game_0.dss") == ["_savestate_temp.dss old", "nds new", "result 0 0"]
    assert slot.read_text() == "new"
    # The card refuses the data: what was there stays.
    slot.write_text("old")
    assert play(stage, "nds/Game_0.dss", REFUSES="1") == ["_savestate_temp.dss old", "result -1 5"]
    assert slot.read_text() == "old"
    # Everything else is as it was, also what can't work.
    assert play("nds/a.tmp", "nds/a.cfg") == ["result 0 0"]
    assert play(stage, "none/Game_0.dss") == ["_savestate_temp.dss old", "result -1 2"]
print("DS slots reach the card in order: PASS")
