/* SPDX-License-Identifier: GPL-2.0-or-later
 * The D-pad as the left stick, one game at a time (docs/DPAD_STICK.md). The pad
 * driver holds the mode. Menu + X and the in-game menu change it. Here a game
 * gets its mode at the start, and a changed one is remembered at the end.
 * supervisor.sh turns it off again before every menu, also after a crash. */
#ifndef BIRD_DPAD_H
#define BIRD_DPAD_H
#include <strings.h>
#ifndef DPAD_STICK
#define DPAD_STICK "/sys/devices/platform/rocknix-singleadc-joypad/dpad_stick"
#endif
#ifndef DPAD_STICKS
#define DPAD_STICKS "/sys/devices/platform/rocknix-singleadc-joypad/sticks"
#endif
#ifndef DPAD_GAMES
#define DPAD_GAMES DATA "/Bird/state/dpad-stick"
#endif
#ifdef BIRD_DEVICE_NO_STICKS
#include "bird-dpad-mode.h"
#endif
#define DPAD_MEMORY 16384       /* a line a game whose mode isn't the usual one */

static int dpad_started = -1;   /* the mode the game began with */

/* 0 or 1, or -1 where the kernel has no such thing. */
static int dpad_flag(const char *path)
{
    char text[8];
    return load(path, text, sizeof(text)) > 0 ? *text == '1' : -1;
}

static void dpad_set(int on)
{
    int fd = open(DPAD_STICK, O_WRONLY | O_CLOEXEC);
    if (fd < 0)
        return;
    if (write(fd, on ? "1\n" : "0\n", 2) != 2)
        puts("Bird D-pad mode unavailable");
    close(fd);
}

/* Without sticks an N64 game can't be played with a D-pad. */
static int dpad_usual(const char *game)
{
    static const char n64[] = ROMS "n64/";
    return !strncasecmp(game, n64, sizeof(n64) - 1) && !dpad_flag(DPAD_STICKS);
}

/* This game's line in the list, "0\tPATH\n" or "1\tPATH\n". */
static char *dpad_line(char *list, const char *game)
{
    size_t length = strlen(game);
    for (char *at = list; at && *at; at = strchr(at, '\n'), at += !!at)
        if ((*at == '0' || *at == '1') && at[1] == '\t' && !strncmp(at + 2, game, length) &&
            at[2 + length] == '\n')
            return at;
    return NULL;
}

static void dpad_begin(const char *game)
{
    static char list[DPAD_MEMORY];
    int now = dpad_flag(DPAD_STICK);
    dpad_started = -1;
    if (now < 0)
        return;
#ifdef BIRD_DEVICE_NO_STICKS
    int choice = pad_choice();
    if (choice == PAD_STICK || choice == PAD_BUTTONS) {
        /* Keeping dpad_started unset also prevents a global switch from
         * overwriting this game's exception on the way out. */
        if (choice != now)
            dpad_set(choice);
        return;
    }
#endif
    char *line = load(DPAD_GAMES, list, sizeof(list)) > 0 ? dpad_line(list, game) : NULL;
    dpad_started = line ? *line == '1' : dpad_usual(game);
    if (dpad_started != now)
        dpad_set(dpad_started);
}

static void dpad_end(const char *game)
{
    static char list[DPAD_MEMORY], next[DPAD_MEMORY];
    int now = dpad_flag(DPAD_STICK);
#ifdef BIRD_DEVICE_NO_STICKS
    if (now > 0)
        dpad_set(0);
    if (now < 0 || dpad_started < 0 || now == dpad_started || pad_choice() != PAD_PER_GAME)
        return;
#else
    if (now < 0 || dpad_started < 0)
        return;
    if (now)
        dpad_set(0);
    if (now == dpad_started)
        return;
#endif
    ssize_t got = load(DPAD_GAMES, list, sizeof(list));
    if (got < 0 && !missing(DPAD_GAMES))
        return;                 /* never replace what can't be read */
    if (got < 0)
        *list = 0;
    char *line = dpad_line(list, game);
    if (line) {
        char *after = strchr(line, '\n') + 1;
        memmove(line, after, strlen(after) + 1);
    }
    size_t need = now != dpad_usual(game) ? strlen(game) + 3 : 0;
    if (need >= sizeof(next))
        return;
    /* The oldest lines make room. */
    char *from = list;
    while (*from && strlen(from) + need >= sizeof(next)) {
        char *end = strchr(from, '\n');
        from = end ? end + 1 : from + strlen(from);
    }
    char *to = stpcpy(next, from);
    if (need) {
        *to++ = now ? '1' : '0';
        *to++ = '\t';
        stpcpy(stpcpy(to, game), "\n");
    }
    if (!store(DPAD_GAMES, next))
        puts("Bird D-pad mode not remembered");
}
#endif
