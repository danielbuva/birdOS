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
#include <sys/syscall.h>

#define POWER_CHOICES BIRD_PERF_ROOT "/storage/bird-data/Bird/state/play-choices"
#define POWER_MOST 32767 /* more and the menu can't change the file (launcher/bird-choices.h) */

/* A fourth mode is a line here and in bird-perf.h. */
static const struct { const char *word, *label, *note; } power_modes[] = {
    [PERF_BALANCED] = { "balanced", "BALANCED", "THE NORMAL MODE" },
    [PERF_PERFORMANCE] = { "performance", "PERFORMANCE", "GRAPHICS STAY AT FULL SPEED" },
    [PERF_SAVER] = { "saver", "SAVER", "LONGER BATTERY LIFE" },
};

/* The program whose game it is: the one the host says it has paused, else the host. */
static pid_t power_host, power_game;

static bool power_lives(void)
{
    char path[40], text[256];
    snprintf(path, sizeof(path), "/proc/%d/stat", (int)(power_game > 1 ? power_game : power_host));
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, text, sizeof(text) - 1);
    if (fd >= 0)
        close(fd);
    if (n <= 0)
        return false;
    text[n] = 0;
    const char *state = strrchr(text, ')');
    return state && state[1] == ' ' && state[2] != 'Z' && state[2] != 'X';
}

/* The GPU's half waits until the game goes on. A small program of this one does it:
 * it hears the chosen mode through a pipe, whose end it sees however the menu ends
 * (a host ends it soon after a row is picked), and then writes, when the game has
 * drawn again. */
#ifndef POWER_GO_ON_MS
#define POWER_GO_ON_MS 300 /* the GPU stays awake 50 ms after a picture */
#endif
static int power_pipe = -1;

static void power_later(int mode)
{
    if (power_pipe < 0) {
        int ends[2];
        if (pipe2(ends, O_CLOEXEC))
            return;
        pid_t pid = fork();
        if (!pid) {
            /* Nothing of the menu's: its socket's end tells the host to go on. */
            if (ends[0] != 3)
                dup2(ends[0], 3);
            syscall(SYS_close_range, 4u, ~0u, 0);
            signal(SIGPIPE, SIG_IGN);
            signed char word, last = -1;
            ssize_t n;
            while ((n = read(3, &word, 1)) == 1 || (n < 0 && errno == EINTR))
                if (n == 1)
                    last = word;
            if (last >= 0 && last < (int)(sizeof(power_modes) / sizeof(*power_modes))) {
                usleep(POWER_GO_ON_MS * 1000);
                bird_perf_gpu(power_modes[last].word, power_lives);
            }
            _exit(0);
        }
        close(ends[0]);
        if (pid < 0) {
            close(ends[1]);
            return;
        }
        power_pipe = ends[1];
    }
    signed char word = (signed char)mode;
    if (write(power_pipe, &word, 1) != 1) {}
}

/* The game is ending: nothing is left to do. */
static void power_forget(void)
{
    signed char none = -1;
    if (power_pipe >= 0 && write(power_pipe, &none, 1) != 1) {}
}

/* The file's line for this game: its mode field, or NULL. By length: a zero byte in
 * a damaged line doesn't end the file. */
static char *power_line(char *text, size_t length, const char *path)
{
    size_t n = strlen(path);
    for (char *line = text, *last = text + length; line < last;) {
        char *end = memchr(line, '\n', (size_t)(last - line));
        if (!end)
            end = last;
        if ((size_t)(end - line) > n && !memcmp(line, path, n) && line[n] == '\t') {
            char *mode = memchr(line + n + 1, '\t', (size_t)(end - line) - n - 1);
            if (mode)
                return mode + 1;
        }
        line = end + 1;
    }
    return NULL;
}

/* The file whole: its length, 0 without one. -1: it is there and can't be taken in
 * whole. A card that fails in the middle gives the first part without a word. */
static ssize_t power_file(char *text, size_t size)
{
    int fd = open(POWER_CHOICES, O_RDONLY | O_CLOEXEC);
    text[0] = 0;
    if (fd < 0)
        return errno == ENOENT ? 0 : -1;
    size_t n = 0;
    ssize_t got;
    while (n < size - 1 && ((got = read(fd, text + n, size - 1 - n)) > 0 || (got < 0 && errno == EINTR)))
        n += got > 0 ? (size_t)got : 0;
    close(fd);
    text[n] = 0;
    return n < size - 1 && !got ? (ssize_t)n : -1;
}

/* The mode this game plays in: its own line, else what its start was told, else the setting. */
static enum perf_mode power_now(const char *path, const char *core)
{
    static char text[POWER_MOST + 1], word[16];
    ssize_t length = power_file(text, sizeof(text));
    char *mode = length > 0 ? power_line(text, (size_t)length, path) : NULL;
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
    ssize_t length = strpbrk(path, "\t\n") ? -1 : power_file(text, sizeof(text));
    if (length < 0)
        return false;
    char *mode = power_line(text, (size_t)length, path), *rest = mode, *last = text + length;
    while (mode && rest < last && *rest != '\t' && *rest != '\n')
        rest++;
    size_t n = mode ? (size_t)(mode - text) : (size_t)length;
    memcpy(out, text, n);
    int more = mode ? snprintf(out + n, sizeof(out) - n, "%s", word)
                    : snprintf(out + n, sizeof(out) - n, "%s%s\t-\t%s\n", n && text[n - 1] != '\n' ? "\n" : "", path, word);
    size_t left = mode ? (size_t)(last - rest) : 0;
    if (more < 0 || n + (size_t)more + left >= POWER_MOST)
        return false;
    memcpy(out + n + more, mode ? rest : text, left);
    n += (size_t)more + left;
    int fd = open(POWER_CHOICES ".menu", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0)
        return false;
    bool ok = write(fd, out, n) == (ssize_t)n && !fsync(fd);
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
