/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A card that breaks on purpose, for the host tests of what our apps do with
 * damaged files (kernel/rocknix/tests/test-damaged-*.py).
 *
 * A test includes this file, then the program's own source, so that it can
 * call what is static there. The linker sends the program's file calls here
 * (CARD_WRAP in host.py), for its libraries too. Every path of the handheld is
 * put below a folder of our own, and one chosen call can fail, or be the moment
 * the power goes: then what was never synced is lost as well.
 *
 * Every case runs in a child, so an exit, a crash or an endless loop ends that
 * case alone. All chance comes from the seed: a case can be run again by its
 * number. */
#ifndef DAMAGED_CARD_H
#define DAMAGED_CARD_H
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ftw.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#pragma GCC diagnostic ignored "-Wunused-function"

/* ---- Chance ---- */

static uint64_t card_seed = 1;

static uint32_t chance(uint32_t below)
{
    card_seed ^= card_seed << 13;
    card_seed ^= card_seed >> 7;
    card_seed ^= card_seed << 17;
    return below ? (uint32_t)((card_seed * 0x2545F4914F6CDD1DULL) >> 32) % below : 0;
}

/* ---- Ways to damage a file ---- */

enum damage { INTACT, CUT_OFF, EMPTIED, ZERO_BLOCK, ALL_ZERO, ONE_BIT, SOME_BYTES, BYTES_IN, BYTES_OUT, NUMBER,
              LONG_LINE, NUL_IN, CRLF, BAD_UTF8, TWICE, WRONG_BLOCK, WIDE_NUMBER, DAMAGES };
static const char *const damage_names[DAMAGES] = {
    "intact", "cut off", "emptied", "zero block", "all zeros", "one bit", "some bytes", "bytes put in",
    "bytes taken out", "number changed", "very long line", "NUL in a line", "CRLF", "bad UTF-8", "said twice",
    "another file's block", "binary number changed" };

/* The bytes of `in`, damaged, in memory of their own. `from` and `to` say
 * which part of the result is not as it was (all of it counts when to < from). */
static uint8_t *damaged(const void *in, size_t n, enum damage how, size_t *size)
{
    size_t room = n * 2 + 300000, at = chance((uint32_t)n + 1), few = 1 + chance(40);
    uint8_t *out = malloc(room);
    if (!out)
        abort();
    memcpy(out, in, n);
    *size = n;
#define PUT_IN(count, value) do { \
        size_t more_ = (count); \
        memmove(out + at + more_, out + at, n - at); \
        for (size_t i_ = 0; i_ < more_; i_++) \
            out[at + i_] = (uint8_t)(value); \
        *size = n + more_; \
    } while (0)
    switch (how) {
    case INTACT: case DAMAGES:
        break;
    case CUT_OFF:
        *size = chance((uint32_t)n + 1);
        break;
    case EMPTIED:
        *size = 0;
        break;
    case ZERO_BLOCK: case WRONG_BLOCK: {
        static const size_t sizes[] = { 16, 64, 512, 4096, 32768 };
        size_t block = sizes[chance(5)];
        at = at / block * block;
        for (size_t i = at; i < at + block && i < n; i++)
            out[i] = how == ZERO_BLOCK ? 0 : (uint8_t)chance(256);
        break;
    }
    case ALL_ZERO:
        memset(out, 0, n);
        break;
    case ONE_BIT:
        if (at < n)
            out[at] ^= (uint8_t)(1 << chance(8));
        break;
    case SOME_BYTES:
        for (size_t i = 0; i < few && n; i++)
            out[chance((uint32_t)n)] = (uint8_t)chance(256);
        break;
    case BYTES_IN:
        PUT_IN(few, chance(256));
        break;
    case BYTES_OUT:
        if (few > n - at)
            few = n - at;
        memmove(out + at, out + at + few, n - at - few);
        *size = n - few;
        break;
    case NUMBER: {
        static const char *const numbers[] = {
            "0", "-1", "2147483647", "2147483648", "-2147483648", "4294967295", "4294967296", "9223372036854775807",
            "-9223372036854775808", "18446744073709551615", "99999999999999999999999999", "00000000000000000001",
            "1e999", "0x7fffffff", "65536", "1000000", "-7", "+", "nan" };
        while (at < n && !(out[at] >= '0' && out[at] <= '9'))
            at++;
        size_t end = at;
        while (at && at < n && out[at - 1] >= '0' && out[at - 1] <= '9')
            at--;
        while (end < n && out[end] >= '0' && out[end] <= '9')
            end++;
        if (at == end)
            break;
        const char *number = numbers[chance(sizeof(numbers) / sizeof(*numbers))];
        size_t length = strlen(number);
        memmove(out + at + length, out + end, n - end);
        memcpy(out + at, number, length);
        *size = n - (end - at) + length;
        break;
    }
    case LONG_LINE: {
        static const size_t lengths[] = { 100, 255, 256, 257, 511, 512, 1023, 1024, 4096, 65536, 250000 };
        PUT_IN(lengths[chance(11)], 'x');
        break;
    }
    case NUL_IN:
        PUT_IN(1, 0);
        break;
    case CRLF: {
        size_t to = 0;
        const uint8_t *text = in;
        for (size_t i = 0; i < n && to + 2 < room; i++) {
            if (text[i] == '\n')
                out[to++] = '\r';
            out[to++] = text[i];
        }
        *size = to;
        break;
    }
    case BAD_UTF8: {
        static const char *const bad[] = { "\xff", "\xc3", "\xe2\x82", "\xf0\x9f\x92", "\x80\x80", "\xed\xa0\x80", "\xf4\x90\x80\x80" };
        const char *text = bad[chance(7)];
        PUT_IN(strlen(text), text[i_]);
        break;
    }
    case TWICE: {
        size_t block = n - at < 1 ? 0 : 1 + chance((uint32_t)(n - at));
        memmove(out + at + block, out + at, n - at);
        *size = n + block;
        break;
    }
    case WIDE_NUMBER: {
        static const uint32_t wide[] = { 0, 1, 0x7fffffff, 0x80000000, 0xffffffff, 0xfffffffe, 0x10000, 0xffff, 0x7fff, 0x1000000 };
        uint32_t value = wide[chance(10)];
        size_t bytes = (size_t)1 << chance(3);
        at = at / bytes * bytes;
        if (at + bytes <= n)
            memcpy(out + at, &value, bytes);
        break;
    }
    }
#undef PUT_IN
    return out;
}

/* ---- The card ---- */

enum fault { NO_FAULT, READ_FAILS, OPEN_FAILS, WRITE_FAILS, CARD_FULL, POWER_CUT };
static struct {
    char root[128];
    enum fault fault;
    int at;                     /* the call that fails, from 1; every later one too if `on` */
    bool on;
    enum fault next;            /* what fails from then on, if something else */
    const char *only;           /* only calls on a path that ends like this */
    int seen;                   /* calls of that kind so far */
    bool hit;
    void (*shrink)(const char *path);   /* called when a file has been mapped */
} card;

#define CARD_LOST 98            /* the child's status after a power cut */

struct card_file { dev_t dev; ino_t ino; off_t safe; char path[600]; };
static struct card_file card_dirty[256];
static int card_dirties;
static char card_fd_path[1024][600];
/* Renames that a power cut can still take back: their folder was not synced
 * since. The file that was replaced is kept for that. */
static struct { char from[600], to[600]; int undo; } card_names[64];     /* undo: 0, nothing was replaced */
static int card_name_count, card_undos;
static pthread_mutex_t card_naming = PTHREAD_MUTEX_INITIALIZER; /* a rename and its note are one step for the power, too */

int __real_open(const char *, int, ...);
int __real_openat(int, const char *, int, ...);
ssize_t __real_read(int, void *, size_t);
ssize_t __real_pread(int, void *, size_t, off_t);
ssize_t __real_write(int, const void *, size_t);
ssize_t __real_pwrite(int, const void *, size_t, off_t);
int __real_close(int);
int __real_fsync(int);
int __real_fdatasync(int);
int __real_syncfs(int);
int __real_rename(const char *, const char *);
int __real_renameat(int, const char *, int, const char *);
int __real_unlink(const char *);
int __real_unlinkat(int, const char *, int);
int __real_mkdir(const char *, mode_t);
int __real_stat(const char *, struct stat *);
int __real_lstat(const char *, struct stat *);
int __real_access(const char *, int);
DIR *__real_opendir(const char *);
void *__real_mmap(void *, size_t, int, int, int, off_t);
int __real_fileno(FILE *);
int __real_statvfs(const char *, struct statvfs *);
FILE *__real_fopen(const char *, const char *);
int __real_ftruncate(int, off_t);
int __real_fcntl(int, int, ...);
int __real_mkdirat(int, const char *, mode_t);

/* The handheld's folders are ours. Everything else (/proc, the test's own
 * files) stays what it is. Two paths can be in use at once, in rename. */
static const char *card_path(const char *path)
{
    static _Thread_local char mapped[4][1024];
    static _Thread_local int turn;
    static const char *const ours[] = { "/storage", "/run/bird", "/run/bird-data", "/tmp", "/roms", "/flash", "/games" };
    for (size_t i = 0; path && i < sizeof(ours) / sizeof(*ours); i++) {
        size_t n = strlen(ours[i]);
        if (!strncmp(path, ours[i], n) && (path[n] == '/' || !path[n]) &&
            strncmp(path, card.root, strlen(card.root))) {
            turn = (turn + 1) % 4;
            snprintf(mapped[turn], sizeof(mapped[turn]), "%s%s", card.root, path);
            return mapped[turn];
        }
    }
    return path;
}

static bool card_ours(const char *path)
{
    return *card.root && path && !strncmp(path, card.root, strlen(card.root));
}

static bool card_same_folder(const char *a, const char *b)
{
    const char *x = strrchr(a, '/'), *y = strrchr(b, '/');
    return x - a == y - b && !strncmp(a, b, (size_t)(x - a));
}

static const char *card_undo(int i)
{
    static char path[200];
    snprintf(path, sizeof(path), "%s/undo-%d", card.root, i);
    return path;
}

int __real_link(const char *, const char *);

static void card_lose(void)
{
    pthread_mutex_lock(&card_naming);
    /* All of a folder's new names, or none. */
    bool back[64];
    for (int i = 0; i < card_name_count; i++) {
        int first = 0;
        while (!card_same_folder(card_names[first].to, card_names[i].to))
            first++;
        back[i] = first < i ? back[first] : chance(2);
    }
    for (int i = card_name_count; i--;)
        if (back[i]) {
            __real_rename(card_names[i].to, card_names[i].from);
            if (card_names[i].undo)
                __real_rename(card_undo(card_names[i].undo), card_names[i].to);
            for (int k = 0; k < card_dirties; k++)
                if (!strcmp(card_dirty[k].path, card_names[i].to))
                    strcpy(card_dirty[k].path, card_names[i].from);
        }
    for (int i = 0; i < card_dirties; i++) {
        struct card_file *f = &card_dirty[i];
        struct stat st;
        int fd = f->safe < 0 ? -1 : __real_open(f->path, O_WRONLY | O_CLOEXEC);
        /* Renamed since: look for it by what it is. */
        if (fd >= 0 && (fstat(fd, &st) || st.st_ino != f->ino)) {
            __real_close(fd);
            fd = -1;
        }
        if (fd < 0)
            continue;
        /* exFAT and FAT keep the new length and lose the bytes, or keep neither. */
        if (st.st_size > f->safe && !__real_ftruncate(fd, f->safe) && chance(2))
            (void)!__real_ftruncate(fd, st.st_size);
        __real_close(fd);
    }
    _exit(CARD_LOST);
}

/* Is this the call that goes wrong? A full card still renames and deletes: such
 * a call asks for POWER_CUT, one that needs room for WRITE_FAILS. */
static bool card_next(enum fault kind, const char *path)
{
    if (!card.fault || !card_ours(path) || (card.hit && !card.on))
        return false;
    if (kind == POWER_CUT ? card.fault != WRITE_FAILS && card.fault != POWER_CUT :
        kind == WRITE_FAILS ? card.fault != WRITE_FAILS && card.fault != CARD_FULL && card.fault != POWER_CUT :
        card.fault != kind)
        return false;
    if (card.only) {
        size_t n = strlen(path), m = strlen(card.only);
        if (n < m || strcmp(path + n - m, card.only))
            return false;
    }
    return card.seen + 1 >= card.at;
}

static bool card_fails(enum fault kind, const char *path)
{
    int at = card.at;
    card.at = 0;
    bool counts = card_next(kind, path);
    card.at = at;
    if (!counts)
        return false;
    if (++card.seen < card.at)
        return false;
    card.hit = true;
    if (card.fault == POWER_CUT)
        card_lose();
    errno = card.fault == CARD_FULL ? ENOSPC : EIO;
    if (card.next) {
        card.fault = card.next, card.next = NO_FAULT;
        card.at = card.seen = 0, card.on = true;
    }
    return true;
}

static void card_wrote(int fd, off_t safe)
{
    struct stat st;
    if (fd < 0 || fd >= 1024 || !card_ours(card_fd_path[fd]) || fstat(fd, &st) || !S_ISREG(st.st_mode))
        return;
    for (int i = 0; i < card_dirties; i++)
        if (card_dirty[i].ino == st.st_ino && card_dirty[i].dev == st.st_dev) {
            if (card_dirty[i].safe < 0 || safe < card_dirty[i].safe)
                card_dirty[i].safe = safe;
            snprintf(card_dirty[i].path, sizeof(card_dirty[i].path), "%s", card_fd_path[fd]);
            return;
        }
    if (card_dirties < 256) {
        struct card_file *f = &card_dirty[card_dirties++];
        f->dev = st.st_dev, f->ino = st.st_ino, f->safe = safe;
        snprintf(f->path, sizeof(f->path), "%s", card_fd_path[fd]);
    }
}

/* The shared drive is exFAT. The rest is on ext4, whose journal keeps the order: a
 * file that is synced there takes every earlier change of a name with it. */
static bool card_journaled(const char *path)
{
    static const char *const shared[] = { "/storage/bird-data/", "/storage/roms/", "/storage/media/" };
    path += strlen(card.root);
    for (int i = 0; i < 3; i++)
        if (!strncmp(path, shared[i], strlen(shared[i])))
            return false;
    return true;
}

static void card_name_kept(int i)
{
    memmove(&card_names[i], &card_names[i + 1], (size_t)(--card_name_count - i) * sizeof(*card_names));
}

static void card_synced(int fd)
{
    struct stat st;
    if (fd < 0 || fstat(fd, &st))
        return;
    if (!S_ISDIR(st.st_mode) && fd < 1024 && card_ours(card_fd_path[fd]) && card_journaled(card_fd_path[fd]))
        for (int i = card_name_count; i--;)
            if (card_journaled(card_names[i].to))
                card_name_kept(i);
    if (S_ISDIR(st.st_mode))
        for (int i = card_name_count; i--;) {
            const char *name = strrchr(card_names[i].to, '/');
            size_t length = strlen(card_fd_path[fd]);
            while (length && card_fd_path[fd][length - 1] == '/')
                length--;
            if (length == (size_t)(name - card_names[i].to) &&
                !strncmp(card_names[i].to, card_fd_path[fd], (size_t)(name - card_names[i].to)))
                card_name_kept(i);
        }
    for (int i = 0; i < card_dirties; i++)
        if (S_ISDIR(st.st_mode) ? false : card_dirty[i].ino == st.st_ino && card_dirty[i].dev == st.st_dev)
            card_dirty[i].safe = -1;
}

static const char *card_name(int fd)
{
    return fd >= 0 && fd < 1024 ? card_fd_path[fd] : "";
}

static int card_opened(int fd, const char *path, int flags)
{
    if (fd >= 0 && fd < 1024) {
        snprintf(card_fd_path[fd], sizeof(card_fd_path[fd]), "%s", path);
        if (flags & O_TRUNC)
            card_wrote(fd, 0);
    }
    return fd;
}

int __wrap_open(const char *path, int flags, ...)
{
    va_list list;
    va_start(list, flags);
    mode_t mode = flags & (O_CREAT | O_TMPFILE) ? (mode_t)va_arg(list, int) : 0;
    va_end(list);
    path = card_path(path);
    /* An open file by its number is that file again. */
    const char *name = strncmp(path, "/proc/self/fd/", 14) ? path : card_name(atoi(path + 14));
    if (card_fails(flags & (O_CREAT | O_TRUNC) ? WRITE_FAILS : OPEN_FAILS, name))
        return -1;
    return card_opened(__real_open(path, flags, mode), name, flags);
}

int __real_mkstemp(char *);
int __wrap_mkstemp(char *path)
{
    char mapped[1100];
    snprintf(mapped, sizeof(mapped), "%s", card_path(path));
    if (card_fails(WRITE_FAILS, mapped))
        return -1;
    int fd = card_opened(__real_mkstemp(mapped), mapped, O_CREAT);
    memcpy(path + strlen(path) - 6, mapped + strlen(mapped) - 6, 6);
    return fd;
}

char *__real_realpath(const char *, char *);
char *__wrap_realpath(const char *path, char *to) { return __real_realpath(card_path(path), to); }

static const char *card_at(int folder, const char *path)
{
    static _Thread_local char whole[2][1700];
    static _Thread_local int turn;
    if (*path == '/' || folder == AT_FDCWD || folder < 0 || folder >= 1024)
        return path;
    turn ^= 1;
    snprintf(whole[turn], sizeof(whole[turn]), "%s/%s", card_fd_path[folder], path);
    return whole[turn];
}

int __wrap_openat(int folder, const char *path, int flags, ...)
{
    va_list list;
    va_start(list, flags);
    mode_t mode = flags & (O_CREAT | O_TMPFILE) ? (mode_t)va_arg(list, int) : 0;
    va_end(list);
    path = card_path(path);
    if (card_fails(flags & (O_CREAT | O_TRUNC) ? WRITE_FAILS : OPEN_FAILS, card_at(folder, path)))
        return -1;
    return card_opened(__real_openat(folder, path, flags, mode), card_at(folder, path), flags);
}

/* Not 0: a longer read gives this much before the card fails, as the kernel does it. */
static size_t card_short;

ssize_t __wrap_read(int fd, void *to, size_t n)
{
    static int told = -1;
    if (card_short && n > card_short && told != fd && card_next(READ_FAILS, card_name(fd))) {
        told = fd;
        return __real_read(fd, to, card_short);
    }
    if (told == fd) {
        told = -1;
        errno = EIO;
        return -1;
    }
    return card_fails(READ_FAILS, card_name(fd)) ? -1 : __real_read(fd, to, n);
}

ssize_t __wrap_pread(int fd, void *to, size_t n, off_t at)
{
    return card_fails(READ_FAILS, card_name(fd)) ? -1 : __real_pread(fd, to, n, at);
}

ssize_t __wrap_write(int fd, const void *from, size_t n)
{
    struct stat st = {0};
    if (!card_ours(card_name(fd)))
        return __real_write(fd, from, n);
    off_t was = fstat(fd, &st) ? 0 : st.st_size, at = lseek(fd, 0, SEEK_CUR);
    if (__real_fcntl(fd, F_GETFL) & O_APPEND)
        at = was;
    card_wrote(fd, at < was ? at : was);
    /* Half of it lands first. Linux says so when the card is full, and the next call fails. */
    static int told;
    if (n > 1 && card.fault != WRITE_FAILS && card_next(WRITE_FAILS, card_name(fd))) {
        if (card.fault == CARD_FULL && told != fd + 1) {
            told = fd + 1;
            return __real_write(fd, from, n / 2);
        }
        if (card.fault != CARD_FULL)
            (void)!__real_write(fd, from, n / 2);
    }
    told = 0;
    return card_fails(WRITE_FAILS, card_name(fd)) ? -1 : __real_write(fd, from, n);
}

ssize_t __wrap_pwrite(int fd, const void *from, size_t n, off_t at)
{
    if (card_ours(card_name(fd)))
        card_wrote(fd, at);
    return card_fails(WRITE_FAILS, card_name(fd)) ? -1 : __real_pwrite(fd, from, n, at);
}

int __wrap_dprintf(int fd, const char *format, ...)
{
    char *text;
    va_list list;
    va_start(list, format);
    int n = vasprintf(&text, format, list);
    va_end(list);
    if (n >= 0)
        n = (int)__wrap_write(fd, text, (size_t)n);
    int error = errno;
    free(text);
    errno = error;
    return n;
}

int __wrap_ftruncate(int fd, off_t size)
{
    card_wrote(fd, size);
    return card_fails(WRITE_FAILS, card_name(fd)) ? -1 : __real_ftruncate(fd, size);
}

int __wrap_fcntl(int fd, int what, ...)
{
    va_list list;
    va_start(list, what);
    long value = va_arg(list, long);
    va_end(list);
    int result = __real_fcntl(fd, what, value);
    if ((what == F_DUPFD || what == F_DUPFD_CLOEXEC) && result >= 0 && result < 1024)
        strcpy(card_fd_path[result], card_name(fd));
    return result;
}

int __wrap_mkdirat(int folder, const char *path, mode_t mode)
{
    struct stat st;
    /* What is there already changes nothing. */
    if (fstatat(folder, card_path(path), &st, 0) && card_fails(WRITE_FAILS, card_at(folder, card_path(path))))
        return -1;
    return __real_mkdirat(folder, card_path(path), mode);
}

int __wrap_close(int fd)
{
    if (fd >= 0 && fd < 1024)
        *card_fd_path[fd] = 0;
    return __real_close(fd);
}

int __wrap_fsync(int fd)
{
    if (card_fails(WRITE_FAILS, card_name(fd)))
        return -1;
    card_synced(fd);
    return 0;
}

int __wrap_fdatasync(int fd)
{
    return __wrap_fsync(fd);
}

int __wrap_syncfs(int fd)
{
    if (card_fails(WRITE_FAILS, card_name(fd)))
        return -1;
    card_dirties = card_name_count = 0;
    return 0;
}

static void card_renaming(const char *b)
{
    pthread_mutex_lock(&card_naming);
    if (card.fault == POWER_CUT && card_ours(b) && card_name_count < 64)
        card_names[card_name_count].undo = __real_link(b, card_undo(++card_undos)) ? 0 : card_undos;
}

static void card_renamed(const char *a, const char *b, bool done)
{
    if (!done) {
        pthread_mutex_unlock(&card_naming);
        return;
    }
    if (card.fault == POWER_CUT && card_ours(b) && card_name_count < 64) {
        snprintf(card_names[card_name_count].from, 600, "%s", a);
        snprintf(card_names[card_name_count++].to, 600, "%s", b);
    }
    for (int i = 0; i < card_dirties; i++)
        if (!strcmp(card_dirty[i].path, a))
            snprintf(card_dirty[i].path, sizeof(card_dirty[i].path), "%s", b);
    pthread_mutex_unlock(&card_naming);
}

int __wrap_rename(const char *a, const char *b)
{
    a = card_path(a), b = card_path(b);
    if (card_fails(POWER_CUT, b))
        return -1;
    card_renaming(b);
    int result = __real_rename(a, b);
    card_renamed(a, b, !result);
    return result;
}

int __wrap_renameat(int from, const char *a, int to, const char *b)
{
    a = card_path(a), b = card_path(b);
    char one[1700];
    snprintf(one, sizeof(one), "%s", card_at(from, a));
    if (card_fails(POWER_CUT, card_at(to, b)))
        return -1;
    card_renaming(card_at(to, b));
    int result = __real_renameat(from, a, to, b);
    card_renamed(one, card_at(to, b), !result);
    return result;
}

long __real_syscall(long, ...);
long __wrap_syscall(long number, long a, long b, long c, long d, long e, long f)
{
    if (number != SYS_renameat2)
        return __real_syscall(number, a, b, c, d, e, f);
    char one[1700];
    snprintf(one, sizeof(one), "%s", card_at((int)a, (const char *)b));
    if (card_fails(POWER_CUT, card_at((int)c, (const char *)d)))
        return -1;
    card_renaming(card_at((int)c, (const char *)d));
    long result = __real_syscall(number, a, b, c, d, e, f);
    card_renamed(one, card_at((int)c, (const char *)d), !result);
    return result;
}

int __wrap_link(const char *a, const char *b)
{
    a = card_path(a), b = card_path(b);
    return card_fails(WRITE_FAILS, b) ? -1 : __real_link(a, b);
}

int __wrap_unlink(const char *path)
{
    path = card_path(path);
    return card_fails(POWER_CUT, path) ? -1 : __real_unlink(path);
}

int __wrap_unlinkat(int folder, const char *path, int flags)
{
    path = card_path(path);
    return card_fails(POWER_CUT, card_at(folder, path)) ? -1 : __real_unlinkat(folder, path, flags);
}

int __wrap_mkdir(const char *path, mode_t mode)
{
    path = card_path(path);
    return card_fails(WRITE_FAILS, path) ? -1 : __real_mkdir(path, mode);
}

/* A folder that can't be read has no answer about its names either. */
int __wrap_stat(const char *path, struct stat *st)
{
    path = card_path(path);
    return card_fails(OPEN_FAILS, path) ? -1 : __real_stat(path, st);
}

int __wrap_lstat(const char *path, struct stat *st)
{
    path = card_path(path);
    return card_fails(OPEN_FAILS, path) ? -1 : __real_lstat(path, st);
}

int __wrap_access(const char *path, int mode)
{
    path = card_path(path);
    return card_fails(OPEN_FAILS, path) ? -1 : __real_access(path, mode);
}

DIR *__wrap_opendir(const char *path)
{
    path = card_path(path);
    DIR *dir = card_fails(OPEN_FAILS, path) ? NULL : __real_opendir(path);
    if (dir)
        card_opened(dirfd(dir), path, O_RDONLY);
    return dir;
}

/* The end of a folder and one that can't be read on look the same but for errno. */
struct dirent *__real_readdir(DIR *);
struct dirent *__wrap_readdir(DIR *dir)
{
    return card_fails(READ_FAILS, card_name(dirfd(dir))) ? NULL : __real_readdir(dir);
}

int __real_closedir(DIR *);
int __wrap_closedir(DIR *dir)
{
    int fd = dirfd(dir);
    if (fd >= 0 && fd < 1024)
        *card_fd_path[fd] = 0;
    return __real_closedir(dir);
}

int __wrap_statvfs(const char *path, struct statvfs *info)
{
    return __real_statvfs(card_path(path), info);
}

void *__wrap_mmap(void *at, size_t n, int access, int flags, int fd, off_t from)
{
    char path[600];
    snprintf(path, sizeof(path), "%s", card_name(fd));
    if (card_fails(OPEN_FAILS, path))
        return MAP_FAILED;
    void *map = __real_mmap(at, n, access, flags, fd, from);
    if (map != MAP_FAILED && card.shrink && card_ours(path))
        card.shrink(path);
    return map;
}

/* stdio, over the calls above. */
static struct { FILE *file; int fd; char buffer[4096]; } card_streams[64];

static ssize_t card_cookie_read(void *cookie, char *to, size_t n) { return __wrap_read((int)(intptr_t)cookie, to, n); }
static ssize_t card_cookie_write(void *cookie, const char *from, size_t n)
{
    size_t done = 0;
    while (done < n) {
        ssize_t some = __wrap_write((int)(intptr_t)cookie, from + done, n - done);
        if (some <= 0)
            return done ? (ssize_t)done : 0;
        done += (size_t)some;
    }
    return (ssize_t)done;
}
static int card_cookie_seek(void *cookie, off64_t *at, int from)
{
    off_t now = lseek((int)(intptr_t)cookie, *at, from);
    if (now < 0)
        return -1;
    *at = now;
    return 0;
}
static int card_cookie_close(void *cookie)
{
    int fd = (int)(intptr_t)cookie;
    for (int i = 0; i < 64; i++)
        if (card_streams[i].file && card_streams[i].fd == fd)
            card_streams[i].file = NULL;
    return __wrap_close(fd);
}

FILE *__wrap_fdopen(int fd, const char *mode)
{
    char plain[4] = { mode[0], strchr(mode, '+') ? '+' : 0, 0, 0 };
    if (fd < 0) {
        errno = EBADF;
        return NULL;
    }
    FILE *file = fopencookie((void *)(intptr_t)fd, plain, (cookie_io_functions_t){
        card_cookie_read, card_cookie_write, card_cookie_seek, card_cookie_close });
    for (int i = 0; file && i < 64; i++)
        if (!card_streams[i].file) {
            setvbuf(file, card_streams[i].buffer, _IOFBF, 4096);        /* as for a file */
            card_streams[i].file = file;
            card_streams[i].fd = fd;
            break;
        }
    return file;
}

FILE *__wrap_fopen(const char *path, const char *mode)
{
    int flags = strchr(mode, '+') ? O_RDWR : *mode == 'r' ? O_RDONLY : O_WRONLY;
    flags |= *mode == 'w' ? O_CREAT | O_TRUNC : *mode == 'a' ? O_CREAT | O_APPEND : 0;
    if (strchr(mode, 'x'))
        flags |= O_EXCL;
    int fd = __wrap_open(path, flags | O_CLOEXEC, 0666);
    return fd < 0 ? NULL : __wrap_fdopen(fd, mode);
}

int __wrap_fileno(FILE *file)
{
    for (int i = 0; i < 64; i++)
        if (card_streams[i].file == file)
            return card_streams[i].fd;
    return __real_fileno(file);
}

/* No program is started and nothing goes over a network. */
pid_t __real_fork(void);
pid_t __wrap_fork(void) { errno = EAGAIN; return -1; }
int __wrap_execl(const char *path, const char *arg, ...) { errno = ENOENT; return -1; }
int __wrap_execlp(const char *path, const char *arg, ...) { errno = ENOENT; return -1; }
int __wrap_execv(const char *path, char *const args[]) { errno = ENOENT; return -1; }
int __wrap_execvp(const char *path, char *const args[]) { errno = ENOENT; return -1; }
int __wrap_execve(const char *path, char *const args[], char *const env[]) { errno = ENOENT; return -1; }
int __wrap_fexecve(int fd, char *const args[], char *const env[]) { errno = ENOENT; return -1; }
int __wrap_posix_spawn(pid_t *pid, const char *path, const void *actions, const void *attributes, char *const args[],
                       char *const env[]) { return ENOENT; }
int __wrap_posix_spawnp(pid_t *pid, const char *path, const void *actions, const void *attributes, char *const args[],
                        char *const env[]) { return ENOENT; }
int __wrap_socket(int domain, int type, int protocol) { errno = EACCES; return -1; }
int __wrap_getaddrinfo(const char *host, const char *service, const void *hints, void **list) { return -2; }

/* ---- For the tests ---- */

static int card_drop_one(const char *path, const struct stat *st, int type, struct FTW *where)
{
    (void)st, (void)type;
    return where->level ? remove(path) : 0;
}

/* An empty card. */
static void card_clear(void)
{
    nftw(card.root, card_drop_one, 16, FTW_DEPTH | FTW_PHYS);
    card.fault = NO_FAULT;
    card.hit = card.on = false;
    card.only = NULL;
    card.seen = 0;
    card_dirties = card_name_count = 0;
}

static void card_start(void)
{
    const char *base = getenv("TMPDIR");
    snprintf(card.root, sizeof(card.root), "%s/bird-damaged-XXXXXX",
             base && strlen(base) < 90 ? base : __real_access("/dev/shm", W_OK) ? "/var/tmp" : "/dev/shm");
    if (!mkdtemp(card.root)) {
        perror("mkdtemp");
        exit(2);
    }
}

static void card_end(void)
{
    card_clear();
    rmdir(card.root);
}

static void card_folders(const char *path)
{
    char folder[1024];
    snprintf(folder, sizeof(folder), "%s", path);
    for (char *c = folder + 1; *c; c++)
        if (*c == '/') {
            *c = 0;
            __real_mkdir(folder, 0755);
            *c = '/';
        }
}

static void card_put(const char *path, const void *bytes, size_t n)
{
    path = card_path(path);
    card_folders(path);
    int fd = __real_open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0 || __real_write(fd, bytes, n) != (ssize_t)n) {
        perror(path);
        abort();
    }
    __real_close(fd);
}

static void card_put_text(const char *path, const char *text) { card_put(path, text, strlen(text)); }

static void card_put_folder(const char *path)
{
    path = card_path(path);
    card_folders(path);
    __real_mkdir(path, 0755);
}

/* With a NUL after it, or NULL when there is none. */
static char *card_get(const char *path, size_t *size)
{
    struct stat st;
    int fd = __real_open(card_path(path), O_RDONLY | O_CLOEXEC);
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode)) {
        if (fd >= 0)
            __real_close(fd);
        return NULL;
    }
    char *bytes = malloc((size_t)st.st_size + 1);
    ssize_t n = __real_read(fd, bytes, (size_t)st.st_size);
    __real_close(fd);
    if (n != st.st_size)
        abort();
    bytes[n] = 0;
    if (size)
        *size = (size_t)n;
    return bytes;
}

static bool card_is(const char *path, const void *bytes, size_t n)
{
    size_t size = 0;
    char *now = card_get(path, &size);
    bool same = now && size == n && !memcmp(now, bytes, n);
    free(now);
    return same;
}

/* ---- Cases ---- */

static struct {
    long number;
    char what[256];
} *card_now;                     /* shared with the child, so a crash can be told */
static long card_wrong;

/* What a case found wrong. The run goes on, to show how many there are. */
static void __attribute__((format(printf, 1, 2))) bad(const char *format, ...)
{
    va_list list;
    card_wrong++;
    if (card_wrong > 12)
        return;
    printf("WRONG case %ld (%s): ", card_now->number, card_now->what);
    va_start(list, format);
    vprintf(format, list);
    va_end(list);
    putchar('\n');
    fflush(stdout);
}

static void __attribute__((format(printf, 1, 2))) doing(const char *format, ...)
{
    va_list list;
    va_start(list, format);
    vsnprintf(card_now->what, sizeof(card_now->what), format, list);
    va_end(list);
}

void __sanitizer_print_stack_trace(void);

/* An endless loop: say where. */
static void too_long(int sig)
{
    __sanitizer_print_stack_trace();
    _exit(96);
}

/* Where a child's own words go: a path of the handheld, or nowhere. */
static const char *child_says;

/* Runs in a child: 4 seconds of processor time, 20 of the clock. Its status,
 * or -1 after a crash or an endless loop, which is wrong already. */
static int in_child(int (*run)(void *), void *data)
{
    fflush(stdout);
    if (child_says)
        card_put(child_says, "", 0);
    pid_t pid = __real_fork();
    if (!pid) {
        struct rlimit limit = { 4, 6 };
        setrlimit(RLIMIT_CPU, &limit);
        signal(SIGXCPU, too_long);
        signal(SIGALRM, too_long);
        alarm(20);
        int out = child_says ? __real_open(card_path(child_says), O_WRONLY | O_CREAT | O_TRUNC, 0600) :
                  __real_open(getenv("DAMAGED_SHOW") ? "/dev/stderr" : "/dev/null", O_WRONLY);
        dup2(out, 1);
        __real_close(out);
        out = run(data);
        fflush(stdout);
        if (card.fault == POWER_CUT)    /* right after the last call */
            card_lose();
        _exit(out);
    }
    int status = 0;
    if (pid < 0 || waitpid(pid, &status, 0) != pid) {
        perror("fork");
        exit(2);
    }
    if (WIFEXITED(status) && WEXITSTATUS(status) != 97 && WEXITSTATUS(status) != 96)
        return WEXITSTATUS(status);
    if (WIFSIGNALED(status) ? WTERMSIG(status) == SIGKILL : WEXITSTATUS(status) == 96)
        bad("did not come to an end");
    else if (WIFSIGNALED(status))
        bad("ended by signal %d", WTERMSIG(status));
    else
        bad("memory error");
    return -1;
}

/* Each test names its own: one case from the state chance() is in. */
static void one_case(void);

const char *__asan_default_options(void);
const char *__asan_default_options(void)
{
    return "exitcode=97:detect_leaks=0:max_allocation_size_mb=512:handle_segv=1:allocator_may_return_null=1";
}
const char *__ubsan_default_options(void);
const char *__ubsan_default_options(void) { return "exitcode=97:print_stacktrace=1:halt_on_error=1"; }

/* The kind of case: each in turn, or the one that the environment asks for. */
static int kind_of(int kinds)
{
    const char *one = getenv("DAMAGED_KIND");
    return one ? atoi(one) : (int)chance((uint32_t)kinds);
}

/* COUNT [SEED [ONLY]]: cases to run, where chance begins, or one case alone. */
static int run_cases(int argc, char **argv)
{
    long count = argc > 1 ? atol(argv[1]) : 1000, only = argc > 3 ? atol(argv[3]) : -1;
    uint64_t seed = argc > 2 ? strtoull(argv[2], NULL, 0) : 1;
    card_now = __real_mmap(NULL, sizeof(*card_now), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    card_start();
    for (long i = only < 0 ? 0 : only; i < (only < 0 ? count : only + 1); i++) {
        card_seed = (seed * 1000003 + (uint64_t)i) * 0x9E3779B97F4A7C15ULL | 1;
        chance(0), chance(0);
        card_now->number = i;
        *card_now->what = 0;
        card_clear();
        one_case();
        if (card_wrong > 12)
            break;
    }
    card_end();
    printf("%ld cases, %ld wrong\n", only < 0 ? count : 1, card_wrong);
    return card_wrong != 0;
}
#endif
