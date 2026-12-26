#!/usr/bin/env python3
"""The D-pad's mode for one game (tools/system/bird-dpad.h): what a game starts
with, what is remembered of a change, and that it never outlives the game.
The mode itself is the pad driver's (tools/system/check-gamepad.c)."""
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[3]
run = (ROOT / "tools/system/bird-run.h").read_text()


def cut(start):
    at = run.index(start)
    return run[at:run.index("\n}\n", at) + 3]


assert run.index("dpad_begin(g.path);") < run.index("session(&g, &s, request);") < run.index("dpad_end(g.path);")
assert '#include "bird-dpad.h"' in run

HARNESS = r"""
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define ROMS "/storage/roms/"
""" + cut("static ssize_t load(") + cut("static bool store(") + cut("static bool missing(") + r"""
#include "bird-dpad.h"

static void put(const char *path, const char *text)
{
    FILE *file = fopen(path, "w");
    assert(file && fputs(text, file) >= 0 && !fclose(file));
}

static void holds(const char *path, const char *want)
{
    static char text[DPAD_MEMORY];
    if (load(path, text, sizeof(text)) < 0)
        *text = 0;
    if (strncmp(text, want, strlen(want)) || (!*want && *text)) {
        fprintf(stderr, "%s holds \"%s\", not \"%s\"\n", path, text, want);
        exit(1);
    }
}

/* One game. by: the person presses Menu + X that many times. */
static void play(const char *game, int starts, int by)
{
    dpad_begin(game);
    holds(DPAD_STICK, starts ? "1" : "0");
    if (by & 1)
        dpad_set(!starts);
    dpad_end(game);
    holds(DPAD_STICK, "0");     /* never left on for what comes next */
}

int main(void)
{
    const char *gb = ROMS "gb/A.gb", *longer = ROMS "gb/A.gb2", *n64 = ROMS "n64/B.z64";

    /* A kernel without the mode: nothing is read or written. */
    dpad_begin(gb);
    dpad_end(gb);
    assert(missing(DPAD_STICK) && missing(DPAD_GAMES));

    put(DPAD_STICK, "0\n");
    put(DPAD_STICKS, "1\n");
    play(gb, 0, 0);
    play(n64, 0, 0);
    assert(missing(DPAD_GAMES));                /* nothing changed, nothing written */
    play(gb, 0, 1);
    holds(DPAD_GAMES, "1\t" ROMS "gb/A.gb\n");
    play(longer, 0, 0);                         /* a name that begins alike */
    play(gb, 1, 0);
    play(gb, 1, 2);                             /* there and back */
    holds(DPAD_GAMES, "1\t" ROMS "gb/A.gb\n");
    play(gb, 1, 1);                             /* back to the usual: forgotten */
    holds(DPAD_GAMES, "");

    /* Without sticks an N64 game starts with the stick, and can be told not to. */
    put(DPAD_STICKS, "0\n");
    play(gb, 0, 0);
    play(n64, 1, 1);
    holds(DPAD_GAMES, "0\t" ROMS "n64/B.z64\n");
    play(n64, 0, 0);
    play(n64, 0, 1);
    holds(DPAD_GAMES, "");

    /* What the last game left is not the next one's. */
    put(DPAD_STICK, "1\n");
    play(gb, 0, 0);

    /* A full list gives up its oldest line. */
    char name[200];
    for (int i = 0; i < 200; i++) {
        snprintf(name, sizeof(name), ROMS "gb/%0100d", i);
        play(name, 0, 1);
    }
    play(name, 1, 0);
    snprintf(name, sizeof(name), ROMS "gb/%0100d", 0);
    play(name, 0, 0);

    /* A list that can't be read whole stays as it is. */
    FILE *file = fopen(DPAD_GAMES, "w");
    for (int i = 0; i < DPAD_MEMORY + 1; i++)
        fputc('x', file);
    fclose(file);
    play(gb, 0, 1);
    struct stat st;
    assert(!stat(DPAD_GAMES, &st) && st.st_size == DPAD_MEMORY + 1);
    puts("PASS D-pad per game");
    return 0;
}
"""

with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    source = folder / "check.c"
    source.write_text(HARNESS)
    subprocess.run([shutil.which("clang") or "cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                    f"-I{ROOT / 'tools/system'}", f'-DDPAD_STICK="{folder}/stick"',
                    f'-DDPAD_STICKS="{folder}/sticks"', f'-DDPAD_GAMES="{folder}/games"',
                    source, "-o", folder / "check"], check=True)
    subprocess.run([folder / "check"], check=True)
