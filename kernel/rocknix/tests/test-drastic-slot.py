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
    /* Linux tells of refused data once. */
    static int told;
    if (getenv("REFUSES") && !told++) { errno = EIO; return -1; }
    return (int)syscall(SYS_fsync, fd);
}
int main(int argc, char **argv)
{
    (void)argc;
    /* DraStic deletes the slot when it can't have the name, and asks again. */
    int (*gone)(const char *) = getenv("UNLINK") ? unlink : remove;
    for (int save = getenv("TWICE") ? 0 : 1; save < 2; save++) {
        FILE *f = fopen(argv[1], "wb");
        if (!f || fputs(save ? "new" : "lost", f) < 0 || fclose(f)) return 2;
        int result = rename(argv[1], argv[2]);
        printf("result %d %d\n", result, result ? errno : 0);
        if (!result) continue;
        gone(argv[2]);
        result = rename(argv[1], argv[2]);
        printf("again %d %d\n", result, result ? errno : 0);
    }
    if (getenv("DELETE")) printf("deleted %d\n", gone(argv[2]));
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
    # The card refuses the data: what was there stays, also when DraStic deletes it and asks again.
    for more in ({}, {"UNLINK": "1"}):
        slot.write_text("old")
        assert play(stage, "nds/Game_0.dss", REFUSES="1", **more) == ["_savestate_temp.dss old", "result -1 5", "again -1 5"]
        assert slot.read_text() == "old"
        # The next save is a new one, and a slot can be deleted again.
        assert play(stage, "nds/Game_0.dss", REFUSES="1", TWICE="1", DELETE="1", **more) == [
            "_savestate_temp.dss old", "result -1 5", "again -1 5", "_savestate_temp.dss old", "nds new", "result 0 0", "deleted 0"]
        assert not slot.exists()
    # Everything else is as it was, also what can't work.
    assert play("nds/a.tmp", "nds/a.cfg") == ["result 0 0"]
    assert play(stage, "none/Game_0.dss") == ["_savestate_temp.dss none", "result -1 2", "_savestate_temp.dss none", "again -1 2"]
print("DS slots reach the card in order: PASS")
