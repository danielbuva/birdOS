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
#ifdef BIRD_DEVICE_NO_STICKS
static int fail_rename;
static int rename_test(const char *from, const char *to)
{
    if (!fail_rename)
        return rename(from, to);
    --fail_rename;
    errno = EIO;
    return -1;
}
#define rename rename_test
#endif
#include "bird-dpad.h"
#undef rename
#ifdef BIRD_DEVICE_NO_STICKS
#define PLAYER "/usr/bin/bird-mpv"
#define READER_DIR "/usr/share/reader"
""" + cut("static void dpad_kiosk(") + cut("static void dpad_script(") + r"""
#endif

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

/* One game. An odd by simulates changing the per-game row. */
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
    const char *gb = ROMS "gb/A.gb", *longer = ROMS "gb/A.gb2", *n64 = ROMS "N64/B.z64";

#ifdef BIRD_DEVICE_NO_STICKS
    if (getenv("BIRD_TEST_REOPEN")) {
        assert(pad_choice() == PAD_STICK);
        play(gb, 1, 0);
        play(n64, 1, 0);
        return 0;
    }
#endif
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
    holds(DPAD_GAMES, "0\t" ROMS "N64/B.z64\n");
    play(n64, 0, 0);
    play(n64, 0, 1);
    holds(DPAD_GAMES, "");

    /* What the last game left is not the next one's. */
    put(DPAD_STICK, "1\n");
    play(gb, 0, 0);

#ifdef BIRD_DEVICE_NO_STICKS
    /* First use retains both kinds of exception. The global setting
     * takes precedence, even over the N64 default, across processes. */
    const char saved[] = "1\t" ROMS "gb/A.gb\n0\t" ROMS "N64/B.z64\n";
    put(DPAD_GAMES, saved);
    assert(pad_choice() == PAD_PER_GAME);
    play(gb, 1, 0);
    play(n64, 0, 0);
    assert(pad_choose(PAD_STICK, NULL));
    assert(pad_choice() == PAD_STICK && pad_live(DPAD_STICK) == 0);
    play(n64, 1, 0);
    play(longer, 1, 0);
    put(BIRD_DPAD_DIR "/lock", "1\n");
    assert(!pad_choose(PAD_BUTTONS, NULL));
    assert(pad_choice() == PAD_STICK && missing(BIRD_DPAD_MODE ".new"));
    assert(!unlink(BIRD_DPAD_DIR "/lock"));
    char *video[] = {PLAYER, NULL}, *reader[] = {"env", "-C", READER_DIR, NULL};
    char *book[] = {"env", "BIRD_EBOOK_PATH=x", NULL}, *game[] = {"env", "x", NULL};
    char **arrows[] = {video, reader, book};
    for (int i = 0; i < 3; i++) {
        dpad_script(arrows[i]);
        assert(!missing(BIRD_DPAD_ARROWS) && pad_live(DPAD_STICK) == 0);
    }
    dpad_script(game);
    assert(missing(BIRD_DPAD_ARROWS) && pad_live(DPAD_STICK) == 1);
    dpad_set(0); /* supervisor resets before the menu */
    holds(DPAD_GAMES, saved);
    dpad_begin(gb);
    assert(pad_choose(PAD_BUTTONS, DPAD_STICK));
    assert(pad_live(DPAD_STICK) == 0);
    dpad_end(gb);
    play(gb, 0, 0);
    play(ROMS "n64/C.z64", 0, 0);
    assert(pad_choose(PAD_PER_GAME, NULL));
    play(gb, 1, 0);
    play(n64, 0, 0);
    dpad_begin(n64);
    assert(pad_choose(PAD_STICK, DPAD_STICK));
    assert(pad_live(DPAD_STICK) == 1);
    dpad_end(n64);
    assert(pad_live(DPAD_STICK) == 0);
    holds(DPAD_GAMES, saved);

    /* The driver's mode stays put on an I/O error. Neither a bad temp
     * nor a failed rename may overwrite the card's existing choice. */
    assert(!pad_choose(PAD_BUTTONS, BIRD_DPAD_DIR "/missing"));
    assert(!pad_choose(PAD_PER_GAME, DPAD_STICK));
    assert(!pad_choose(3, NULL));
    assert(pad_apply(DPAD_STICK, PAD_STICK));
    fail_rename = 1;
    assert(!pad_choose(PAD_BUTTONS, DPAD_STICK));
    assert(!fail_rename && pad_choice() == PAD_STICK && pad_live(DPAD_STICK) == 1);
    assert(!pad_choose(PAD_TOGGLE, NULL) && !pad_choose(PAD_CYCLE, NULL));
    assert(pad_update(PAD_CYCLE, DPAD_STICK) == PAD_BAD);
    assert(pad_update(PAD_BAD, NULL) == PAD_BAD);
    /* A game can start with a live stick while the file says per game. */
    assert(pad_choose(PAD_PER_GAME, NULL));
    fail_rename = 1;
    assert(pad_update(PAD_TOGGLE, DPAD_STICK) == PAD_BAD);
    assert(!fail_rename && pad_choice() == PAD_PER_GAME && pad_live(DPAD_STICK) == 1);
    assert(pad_update(PAD_TOGGLE, DPAD_STICK) == PAD_BUTTONS);
    assert(pad_choice() == PAD_BUTTONS && pad_live(DPAD_STICK) == 0);
    assert(pad_update(PAD_TOGGLE, DPAD_STICK) == PAD_STICK);
    assert(pad_choice() == PAD_STICK && pad_live(DPAD_STICK) == 1);
    assert(missing(BIRD_DPAD_MODE ".new"));
    dpad_set(0);
    assert(!symlink(DPAD_GAMES, BIRD_DPAD_MODE ".new"));
    assert(!pad_choose(PAD_BUTTONS, NULL));
    assert(!unlink(BIRD_DPAD_MODE ".new"));
    assert(pad_choice() == PAD_STICK);
    assert(!unlink(BIRD_DPAD_MODE) && !mkdir(BIRD_DPAD_MODE, 0700));
    assert(!pad_choose(PAD_STICK, DPAD_STICK));
    assert(pad_live(DPAD_STICK) == 0 && !rmdir(BIRD_DPAD_MODE));
    put(BIRD_DPAD_MODE, "1\njunk");
    assert(pad_choice() == PAD_BAD);
    assert(pad_update(PAD_TOGGLE, NULL) == PAD_BAD);
    assert(pad_update(PAD_CYCLE, NULL) == PAD_BAD);
    play(n64, 0, 1);
    holds(DPAD_GAMES, saved);
    holds(BIRD_DPAD_MODE, "1\njunk");
    assert(!unlink(BIRD_DPAD_MODE));
    put(DPAD_GAMES, "");
    puts("PASS global override, per-game recovery, failed writes and reset");
#endif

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
#ifdef BIRD_DEVICE_NO_STICKS
    assert(pad_choose(PAD_STICK, NULL));
#endif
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
    sp = folder / "sp"
    sp.mkdir()
    subprocess.run([shutil.which("clang") or "cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Werror",
                    f"-I{ROOT / 'tools/system'}", f"-I{ROOT / 'launcher'}",
                    "-include", ROOT / "devices/rg35xxsp/bird-device-contract.h",
                    f'-DBIRD_DPAD_ARROWS="{sp}/arrows"', f'-DBIRD_DPAD_DIR="{sp}"', f'-DDPAD_STICK="{sp}/stick"',
                    f'-DDPAD_STICKS="{sp}/sticks"', f'-DDPAD_GAMES="{sp}/games"',
                    source, "-o", sp / "check"], check=True)
    subprocess.run([sp / "check"], check=True)
    subprocess.run([sp / "check"], check=True, env={"BIRD_TEST_REOPEN": "1"})
