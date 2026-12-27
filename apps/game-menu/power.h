// SPDX-License-Identifier: GPL-2.0-or-later
/* The POWER MODE row (docs/GAMING_STACK.md#modes): it changes the running game at once
 * and keeps the choice for this game. A part of game-menu.c. The row is there when the
 * program that started the game says which mode was chosen for it, in BIRD_PERF_CHOICE. */
#ifndef BIRD_RUN
#define BIRD_RUN "/run/bird"
#endif
/* Of bird-perf.h, the owner's half is not used here. */
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-function"
#include "bird-perf.h"
#pragma GCC diagnostic pop

#define POWER_CHOICES BIRD_PERF_ROOT "/storage/bird-data/Bird/state/play-choices"
#define POWER_MOST 32767 /* more and the menu can't change the file (launcher/bird-choices.h) */

/* A fourth mode is a line here and in bird-perf.h. */
static const struct { const char *word, *label, *note; } power_modes[] = {
    [PERF_BALANCED] = { "balanced", "BALANCED", "THE NORMAL MODE" },
    [PERF_PERFORMANCE] = { "performance", "PERFORMANCE", "GRAPHICS STAY AT FULL SPEED" },
    [PERF_SAVER] = { "saver", "SAVER", "LONGER BATTERY LIFE" },
};

/* The file's line for this game: its mode field, or NULL. */
static char *power_line(char *text, const char *path)
{
    size_t n = strlen(path);
    for (char *line = text; *line; line += *line == '\n') {
        char *end = line + strcspn(line, "\n");
        if (!strncmp(line, path, n) && line[n] == '\t') {
            char *mode = memchr(line + n + 1, '\t', (size_t)(end - line - n - 1));
            if (mode)
                return mode + 1;
        }
        line = end;
    }
    return NULL;
}

/* The file whole, "" without one. False: it is there and can't be taken in whole. */
static bool power_file(char *text, size_t size)
{
    int fd = open(POWER_CHOICES, O_RDONLY | O_CLOEXEC);
    text[0] = 0;
    if (fd < 0)
        return errno == ENOENT;
    size_t n = 0;
    ssize_t got;
    while (n < size - 1 && (got = read(fd, text + n, size - 1 - n)) > 0)
        n += (size_t)got;
    close(fd);
    text[n] = 0;
    return n < size - 1;
}

/* The mode this game plays in: its own line, else what its start was told, else the setting. */
static enum perf_mode power_now(const char *path, const char *core)
{
    static char text[POWER_MOST + 1], word[16];
    char *mode = power_file(text, sizeof(text)) ? power_line(text, path) : NULL;
    word[0] = 0;
    if (mode && *mode != '-')
        snprintf(word, sizeof(word), "%.*s", (int)strcspn(mode, "\t\n"), mode);
    else
        snprintf(word, sizeof(word), "%s", getenv("BIRD_PERF_CHOICE"));
    perf_override = word[0] ? word : NULL;
    enum perf_mode now = perf_mode();
    return now == PERF_SAVER && !perf_caps(core) ? PERF_BALANCED : now;
}

/* The game's line with this mode, its emulator and how it opens as they were. */
static bool power_keep(const char *path, const char *word)
{
    static char text[POWER_MOST + 1], out[POWER_MOST + 1];
    if (strpbrk(path, "\t\n") || !power_file(text, sizeof(text)))
        return false;
    char *mode = power_line(text, path);
    int n = mode ? snprintf(out, sizeof(out), "%.*s%s%s", (int)(mode - text), text, word, mode + strcspn(mode, "\t\n"))
                 : snprintf(out, sizeof(out), "%s%s%s\t-\t%s\n", text,
                            *text && text[strlen(text) - 1] != '\n' ? "\n" : "", path, word);
    if (n < 0 || n >= POWER_MOST)
        return false;
    int fd = open(POWER_CHOICES ".menu", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return false;
    bool ok = write(fd, out, (size_t)n) == n && !fsync(fd);
    if (close(fd) || !ok || rename(POWER_CHOICES ".menu", POWER_CHOICES)) {
        unlink(POWER_CHOICES ".menu");
        return false;
    }
    char folder[sizeof(POWER_CHOICES)];
    snprintf(folder, sizeof(folder), "%s", POWER_CHOICES);
    *strrchr(folder, '/') = 0;
    if ((fd = open(folder, O_RDONLY | O_DIRECTORY | O_CLOEXEC)) >= 0) {
        fsync(fd);
        close(fd);
    }
    return true;
}
