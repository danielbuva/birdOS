#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""A game's time on its page (launcher/bird-played.h): the Playtime app's totals
and the journal since, with sleep, a start with no end and other people."""

import pathlib
import subprocess
import sys
import tempfile

root = pathlib.Path(__file__).resolve().parents[3]

PROGRAM = r'''
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
typedef uint32_t u32;
typedef uint64_t u64;
#define CATALOG_PATH_MAX_BYTES 1023U
static long fixed_open(const char *path, int flags) { return open(path, flags); }
static long sys_read(int fd, void *to, u64 length) { return read(fd, to, length); }
static long sys_close(int fd) { return close(fd); }
static char person_id[20];
static const char *totals, *journal;
#define PLAYED_TOTALS totals
#define PLAYED_LOG journal
#include "bird-played.h"
int main(int argc, char **argv) {
    totals = argv[1], journal = argv[2];
    if (argc > 4) strcpy(person_id, argv[4]);
    printf("%llu\n", (unsigned long long)played_seconds(argv[3]));
    return 0;
}
'''

GAME, OTHER = "/storage/roms/GBA/A Game.gba", "/storage/roms/GBA/Other.gba"
TOTALS = f"""bird-playtime 1
b 11111111
t 1000 3 1700000000 {GAME}
t 70 1 1700000000 @kim {GAME}
t 9 1 1700000000 {OTHER}
"""
# 11111111 is in the totals already. 22222222: 100 s with 30 s asleep, then a
# start the power cut ended 50 s later. 33333333: kim plays 40 s.
LOG = f"""
g 11111111 10 0 {GAME}

e 11111111 500 0 0

g 22222222 100 0 {GAME}

s 22222222 120 0

w 22222222 150 0

e 22222222 200 0 0

g 22222222 300 0 {OTHER}

e 22222222 310 0 0

g 22222222 400 0 {GAME}

a 22222222 450 0

u 33333333 5 0 kim

g 33333333 5 0 {GAME}

e 33333333 45 0 0

g 33333333 60 0 {GAME}
"""

with tempfile.TemporaryDirectory() as folder:
    folder = pathlib.Path(folder)
    (folder / "main.c").write_text(PROGRAM)
    (folder / "totals").write_text(TOTALS)
    (folder / "log").write_text(LOG)
    subprocess.run(["clang", "-std=gnu11", "-Wall", "-Werror", "-I", root / "launcher",
                    folder / "main.c", "-o", folder / "played"], check=True)

    def played(*args, totals="totals", log="log"):
        return int(subprocess.check_output([folder / "played", folder / totals, folder / log,
                                            *args]))

    # 1000 counted, 70 + 50 in the second boot, and the third's last start has
    # no later line, so it adds nothing.
    assert played(GAME) == 1000 + 70 + 50, played(GAME)
    assert played(GAME, "kim") == 70 + 40, played(GAME, "kim")
    assert played(GAME, "sam") == 0
    assert played(OTHER) == 9 + 10
    assert played(GAME, totals="none", log="none") == 0

print("played: ok")
