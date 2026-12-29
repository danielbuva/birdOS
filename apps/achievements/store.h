/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the achievements app and the emulators share: the files in the app's
 * HOME and the queue of unlocks. docs/ACHIEVEMENTS.md describes the format.
 *
 * An emulator only reads, and appends to `queue` and `wanted`. The app alone
 * replaces files, always as a new file that is renamed over the old one. */
#ifndef BIRD_CHEEVOS_STORE_H
#define BIRD_CHEEVOS_STORE_H

#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define BC_QUEUE_MAX (4u << 20)

static const char *bc_home = "/storage/.config/bird-apps/achievements";

struct bc_text { char *data; size_t used, room; bool failed; };

__attribute__((format(printf, 2, 3), unused))
static void bc_add(struct bc_text *t, const char *format, ...)
{
    va_list args;
    for (;;) {
        size_t left = t->room - t->used;
        va_start(args, format);
        int n = vsnprintf(t->data ? t->data + t->used : NULL, left, format, args);
        va_end(args);
        if (n < 0 || t->failed) {
            t->failed = true;
            return;
        }
        if ((size_t)n < left) {
            t->used += n;
            return;
        }
        size_t room = (t->room + n + 64) * 2;
        char *data = (char *)realloc(t->data, room);
        if (!data) {
            t->failed = true;
            return;
        }
        t->data = data;
        t->room = room;
    }
}

static const char *bc_path(char *out, size_t size, const char *name)
{
    int n = snprintf(out, size, "%s/%s", bc_home, name);
    return n > 0 && (size_t)n < size ? out : "";
}

/* A whole file with a 0 behind it, or NULL. The caller frees it. */
static char *bc_read_fd(int fd, size_t max, size_t *length)
{
    struct stat st;
    errno = 0;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size < 0 || (uint64_t)st.st_size > max)
        return NULL;
    size_t size = st.st_size, used = 0;
    char *data = (char *)malloc(size + 1);
    while (data && used < size) {
        ssize_t n = pread(fd, data + used, size - used, used);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            break;
        used += n;
    }
    if (!data || used != size) {
        free(data);
        return NULL;
    }
    data[size] = 0;
    if (length)
        *length = size;
    return data;
}

/* NULL with ENOENT: there is none. With any other error it is there and can't be
 * read, so nothing may be written over it. */
static char *bc_read(const char *path, size_t max, size_t *length)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return NULL;
    char *data = bc_read_fd(fd, max, length);
    int error = data || (errno && errno != ENOENT) ? errno : EIO;
    close(fd);
    errno = error;
    return data;
}

/* The same for lines of text. A power cut can leave zeros where bytes were
 * promised: they must not hide what follows. */
static char *bc_read_lines(const char *path, size_t max)
{
    size_t length = 0;
    char *text = bc_read(path, max, &length);
    for (char *zero = text; zero && (zero = (char *)memchr(zero, 0, length - (zero - text)));)
        *zero++ = '?';
    return text;
}

/* The next column of a line whose columns are separated by tabs. */
static char *bc_column(char **line)
{
    char *start = *line, *tab;
    if (!start)
        return (char *)"";
    if ((tab = strchr(start, '\t')))
        *tab++ = 0;
    *line = tab;
    return start;
}

static uint32_t bc_crc(const char *data, size_t size)
{
    uint32_t crc = ~0u;
    while (size--) {
        crc ^= (unsigned char)*data++;
        for (int i = 0; i < 8; i++)
            crc = crc >> 1 ^ (0xedb88320u & -(crc & 1));
    }
    return ~crc;
}

/* One title of the index `games`. */
struct bc_game { char hash[33]; unsigned id, count; long long fetched; };

/* exFAT keeps local time, so another time zone moves every date by quarter
 * hours. Compare what is left of it: a changed file still differs. */
static bool bc_same_file(const struct stat *st, long long size, long long mtime)
{
    return st->st_size == size && ((st->st_mtime - mtime) % 900) == 0;
}

/* 1: listed, 0: not listed or another file by now, -1: no index. */
__attribute__((unused))
static int bc_find_game(const char *rom, struct bc_game *game)
{
    char path[512];
    struct stat st;
    char *text = bc_read_lines(bc_path(path, sizeof(path), "games"), 16u << 20);
    int found = 0;
    if (!text)
        return -1;
    size_t length = strlen(rom);
    for (char *line = text, *next; line && !found; line = next) {
        if ((next = strchr(line, '\n')))
            *next++ = 0;
        if (strncmp(line, rom, length) || line[length] != '\t')
            continue;
        bc_column(&line);
        long long size = atoll(bc_column(&line)), mtime = atoll(bc_column(&line));
        const char *hash = bc_column(&line);
        if (strlen(hash) != 32 || stat(rom, &st) || !bc_same_file(&st, size, mtime))
            break;
        memcpy(game->hash, hash, 33);
        game->id = strtoul(bc_column(&line), NULL, 10);
        game->count = strtoul(bc_column(&line), NULL, 10);
        game->fetched = atoll(bc_column(&line));
        found = 1;
    }
    free(text);
    return found;
}

/* ---- The queue ----
 *
 * One line for each fact, each with its own checksum. An unlock is a line U.
 * When the site has it, a line S follows, or R when the site refused it for
 * good. A line that a power cut tore has a wrong checksum and is skipped, and
 * the next line starts on a fresh one, so nothing older can be lost. */

struct bc_unlock {
    unsigned id, game;
    char hash[33], boot[37], user[64], agent[256];
    long long wall, uptime;     /* seconds, wall clock and since the start `boot` */
};

/* bad: lines whose checksum is wrong. One that a power cut tore is among them. */
struct bc_queue { struct bc_unlock *items; size_t count, lines, bad; bool failed; };

static void bc_line(char *out, size_t size, const char *format, ...)
{
    va_list args;
    va_start(args, format);
    int n = vsnprintf(out, size - 12, format, args);
    va_end(args);
    if (n < 0 || (size_t)n >= size - 12)
        *out = 0;
    else
        snprintf(out + n, 12, "\t%08x\n", bc_crc(out, n));
}

/* Printable, without the characters that separate our columns. */
static void bc_clean(char *out, size_t size, const char *in)
{
    size_t n = 0;
    for (; *in && n + 1 < size; in++)
        if ((unsigned char)*in >= ' ' && *in != 127)
            out[n++] = *in;
    out[n] = 0;
}

static struct bc_queue bc_parse_queue(char *text, size_t length)
{
    struct bc_queue q = {0};
    size_t room = 0;
    /* A power cut can leave zeros where bytes were promised. */
    for (size_t i = 0; i < length; i++)
        if (!text[i])
            text[i] = '?';
    for (char *line = text, *next; line && *line; line = next) {
        if (!(next = strchr(line, '\n'))) {
            q.bad++;                                /* torn */
            break;
        }
        *next++ = 0;
        char *mark = strrchr(line, '\t'), *end;
        if (!mark || strlen(mark + 1) != 8 ||
            strtoul(mark + 1, &end, 16) != bc_crc(line, mark - line) || *end) {
            q.bad += *line != 0;
            continue;
        }
        *mark = 0;
        q.lines++;
        const char *kind = bc_column(&line);
        unsigned id = strtoul(bc_column(&line), NULL, 10);
        if (!strcmp(kind, "U")) {
            if (q.count == room) {
                room = room * 2 + 16;
                struct bc_unlock *items = (struct bc_unlock *)realloc(q.items, room * sizeof(*items));
                if (!items) {
                    q.failed = true;
                    return q;
                }
                q.items = items;
            }
            struct bc_unlock *u = &q.items[q.count++];
            memset(u, 0, sizeof(*u));
            u->id = id;
            u->game = strtoul(bc_column(&line), NULL, 10);
            bc_clean(u->hash, sizeof(u->hash), bc_column(&line));
            u->wall = atoll(bc_column(&line));
            bc_clean(u->boot, sizeof(u->boot), bc_column(&line));
            u->uptime = atoll(bc_column(&line));
            bc_clean(u->user, sizeof(u->user), bc_column(&line));
            bc_clean(u->agent, sizeof(u->agent), bc_column(&line));
        } else if (!strcmp(kind, "S") || !strcmp(kind, "R")) {
            const char *user = bc_column(&line);
            for (size_t i = 0; i < q.count; i++)
                if (q.items[i].id == id && !strcmp(q.items[i].user, user)) {
                    memmove(q.items + i, q.items + i + 1, (--q.count - i) * sizeof(*q.items));
                    break;
                }
        }
    }
    return q;
}

/* Open and lock the queue. The app may have replaced the file while we waited. */
static int bc_lock_queue(void)
{
    char path[512];
    struct stat now, held;
    bc_path(path, sizeof(path), "queue");
    for (int i = 0; i < 100; i++) {
        int fd = open(path, O_RDWR | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (fd < 0)
            return -1;
        while (flock(fd, LOCK_EX))
            if (errno != EINTR) {
                close(fd);
                return -1;
            }
        if (!fstat(fd, &held) && !stat(path, &now) && held.st_ino == now.st_ino &&
            held.st_dev == now.st_dev)
            return fd;
        close(fd);
    }
    return -1;
}

static bool bc_sync_home(void)
{
    int fd = open(bc_home, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool ok = fd >= 0 && !fsync(fd);
    if (fd >= 0)
        close(fd);
    return ok;
}

/* True only when the line is on the card. A failed write leaves the file as it was. */
static bool bc_append(int fd, const char *line)
{
    char text[1200], last = '\n';
    struct stat st;
    if (!*line || fstat(fd, &st) || (st.st_size && pread(fd, &last, 1, st.st_size - 1) != 1))
        return false;
    int n = snprintf(text, sizeof(text), "%s%s", last == '\n' ? "" : "\n", line);
    if (n <= 0 || (size_t)n >= sizeof(text))
        return false;
    if (write(fd, text, n) != n || fdatasync(fd)) {
        int cut = ftruncate(fd, st.st_size);
        (void)cut;
        return false;
    }
    return st.st_size || bc_sync_home();
}

static struct bc_queue bc_load_queue(int fd)
{
    struct bc_queue q = {0};
    size_t length;
    char *text = bc_read_fd(fd, BC_QUEUE_MAX, &length);
    if (!text) {
        q.failed = true;
        return q;
    }
    q = bc_parse_queue(text, length);
    free(text);
    return q;
}

__attribute__((unused))
static void bc_now(struct bc_unlock *u)
{
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    u->wall = t.tv_sec;
#ifdef CLOCK_BOOTTIME
    clock_gettime(CLOCK_BOOTTIME, &t);
#else
    clock_gettime(CLOCK_MONOTONIC, &t);
#endif
    u->uptime = t.tv_sec;
    int fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? 0 : read(fd, u->boot, 36);
    u->boot[n == 36 ? 36 : 0] = 0;
    if (fd >= 0)
        close(fd);
}

/* Keep one unlock. Asking twice for the same one is fine and writes once. */
__attribute__((unused))
static bool bc_keep(const struct bc_unlock *u)
{
    char line[1100], user[64], agent[256];
    int fd = bc_lock_queue();
    if (fd < 0)
        return false;
    struct bc_queue q = bc_load_queue(fd);
    bool ok = !q.failed, known = false;
    bc_clean(user, sizeof(user), u->user);
    bc_clean(agent, sizeof(agent), u->agent);
    for (size_t i = 0; i < q.count; i++)
        known |= q.items[i].id == u->id && !strcmp(q.items[i].user, user);
    if (ok && !known) {
        bc_line(line, sizeof(line), "U\t%u\t%u\t%s\t%lld\t%s\t%lld\t%s\t%s", u->id, u->game,
                u->hash, u->wall, u->boot, u->uptime, user, agent);
        ok = bc_append(fd, line);
    }
    free(q.items);
    close(fd);
    return ok;
}

#endif
