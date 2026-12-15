/* Single-title bookmarks for the two fixed MPV providers. Nothing in
 * watch_later is writable or executable input to this reader. */
#ifndef BIRD_MPV_POSITION_H
#define BIRD_MPV_POSITION_H

#ifndef BIRD_MPV_ABI
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#ifndef BIRD_STORAGE
#define BIRD_STORAGE "/storage"
#endif

enum bird_slot { BIRD_OWN, BIRD_STATE, BIRD_CONFIG, BIRD_SLOTS, BIRD_PREFS = BIRD_SLOTS };
struct bird_dirs { int fd[BIRD_SLOTS]; };

struct bird_position {
    char key[33], previous[64];
    double start;
    int64_t mtime;
};

static int bird_folder(enum bird_slot slot, bool create)
{
    static const char *const paths[][5] = {
        {".local", "state", "mpv", "bird-positions"},
        {".local", "state", "mpv", "watch_later"},
        {".config", "mpv", "watch_later"},
        {".config", "mpv"},
    };
    int flags = O_RDONLY | O_NOFOLLOW | O_DIRECTORY | O_CLOEXEC;
    int dir = openat(AT_FDCWD, BIRD_STORAGE, flags);
    for (const char *const *p = paths[slot]; dir >= 0 && *p; p++) {
        int next = openat(dir, *p, flags);
        if (next < 0 && create && errno == ENOENT && !mkdirat(dir, *p, 0700)) {
            if (!fsync(dir))
                next = openat(dir, *p, flags);
        }
        close(dir);
        dir = next;
    }
    return dir;
}

static struct bird_dirs bird_dirs_open(void)
{
    return (struct bird_dirs){{-2, -2, -2}};
}

static void bird_dirs_close(struct bird_dirs *dirs)
{
    for (int i = 0; i < BIRD_SLOTS; i++)
        if (dirs->fd[i] >= 0)
            close(dirs->fd[i]);
}

/* 0 denotes absence. Reject short reads, binary data, oversized input,
 * non-regular files and links. No partial record can authorize a write. */
static int bird_read(int dir, const char *key, char *buf, size_t size, int64_t *mtime)
{
    if (dir < 0)
        return 0;
    int fd = openat(dir, key, O_RDONLY | O_CLOEXEC | O_NONBLOCK | O_NOFOLLOW);
    if (fd < 0)
        return errno == ENOENT ? 0 : -1;
    struct stat s;
    int result = -1;
    if (!fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_nlink == 1 &&
        s.st_size > 0 && (uint64_t)s.st_size < size &&
        read(fd, buf, s.st_size + 1) == s.st_size && !memchr(buf, 0, s.st_size)) {
        buf[s.st_size] = 0;
        if (mtime)
            *mtime = s.st_mtime;
        result = s.st_size;
    }
    close(fd);
    return result;
}

/* MPV writes decimal seconds. Do not accept expressions, signed values,
 * exponents, duplicate start lines or another option as part of the value. */
static double bird_time(const char **text)
{
    const char *p = *text;
    if (*p < '0' || *p > '9')
        return -1;
    double value = 0;
    while (*p >= '0' && *p <= '9') {
        value = value * 10 + (*p++ - '0');
        if (value > INT32_MAX)
            return -1;
    }
    if (*p == '.') {
        const char *point = p++;
        double scale = 1;
        while (*p >= '0' && *p <= '9') {
            if (p - point > 6)
                return -1;
            scale *= 10;
            value += (*p++ - '0') / scale;
        }
        if (p == point + 1)
            return -1;
    }
    *text = p;
    return value;
}

static double bird_legacy(const char *p)
{
    double value = -1;
    while (*p) {
        p += strspn(p, " \t");
        if (!strncmp(p, "start", 5)) {
            p += 5;
            p += strspn(p, " \t");
            if (*p == '=') {
                p++;
                p += strspn(p, " \t");
                if (value >= 0 || (value = bird_time(&p)) < 0)
                    return -1;
                p += strspn(p, " \t\r");
                if (*p && *p != '\n')
                    return -1;
            }
        }
        p += strcspn(p, "\n");
        if (*p)
            p++;
    }
    return value;
}

static int bird_encode(char *buf, size_t size, double pos, int64_t mtime)
{
    return snprintf(buf, size, "bird-mpv-1 %.6f %lld\n", pos, (long long)mtime);
}

/* Do not replace foreign or future formats, even in the private directory. */
static bool bird_parse(struct bird_position *item, bool check_time)
{
    const char *p = item->previous;
    if (strncmp(p, "bird-mpv-1 ", 11))
        return false;
    p += 11;
    double start = bird_time(&p);
    if (start < 0 || *p++ != ' ')
        return false;
    int64_t mtime = 0;
    while (*p >= '0' && *p <= '9') {
        if (mtime > INT64_C(99999999999))
            return false;
        mtime = mtime * 10 + (*p++ - '0');
    }
    char buf[sizeof(item->previous)];
    bird_encode(buf, sizeof(buf), start, mtime);
    if (strcmp(buf, item->previous))
        return false;
    if (!check_time || item->mtime == mtime)
        item->start = start;
    return true;
}

static bool bird_lookup(struct bird_dirs *dirs, struct bird_position *item,
                        const char *name, int64_t mtime, bool check_time)
{
    unsigned char digest[16];
    static const char hex[] = "0123456789ABCDEF";
    av_md5_sum(digest, (const unsigned char *)name, strlen(name));
    *item = (struct bird_position){.start = -1, .mtime = mtime};
    for (int i = 0; i < 16; i++) {
        item->key[i * 2] = hex[digest[i] >> 4];
        item->key[i * 2 + 1] = hex[digest[i] & 15];
    }
    for (int i = 0; i < BIRD_SLOTS; i++) {
        if (dirs->fd[i] == -2)
            dirs->fd[i] = bird_folder(i, false);
        if (i == BIRD_OWN) {
            int n = bird_read(dirs->fd[i], item->key, item->previous,
                              sizeof(item->previous), NULL);
            if (n != 0)
                return n > 0 && bird_parse(item, check_time);
        } else {
            char buf[16385];
            int64_t when;
            if (bird_read(dirs->fd[i], item->key, buf, sizeof(buf), &when) > 0 &&
                (!check_time || when == mtime)) {
                item->start = bird_legacy(buf);
                if (item->start >= 0)
                    break;
            }
        }
    }
    return true;
}

static bool bird_store(const struct bird_position *item, double pos)
{
    if (!(pos >= 0 && pos <= INT32_MAX) || item->mtime < 0 || item->mtime > INT64_C(999999999999))
        return false;
    char buf[sizeof(item->previous)], tmp[72], prior[sizeof(buf)];
    int len = bird_encode(buf, sizeof(buf), pos, item->mtime);
    if (len <= 0 || (size_t)len >= sizeof(buf))
        return false;
    if (!strcmp(item->previous, buf))
        return true;
    int dir = bird_folder(BIRD_OWN, true);
    if (dir < 0)
        return false;
    bool ok = false;
    int fd = -1;
    for (int i = 0; i < 4; i++) {
        snprintf(tmp, sizeof(tmp), ".%s.%d.%d", item->key, getpid(), i);
        fd = openat(dir, tmp, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (fd >= 0 || errno != EEXIST)
            break;
    }
    if (fd >= 0) {
        struct stat opened, staged;
        bool complete = write(fd, buf, len) == len && !fsync(fd);
        bool known = !fstat(fd, &opened);
        complete = close(fd) == 0 && complete;
        if (known && !fstatat(dir, tmp, &staged, AT_SYMLINK_NOFOLLOW) &&
            opened.st_dev == staged.st_dev && opened.st_ino == staged.st_ino &&
            staged.st_nlink == 1) {
            /* One foreground owner. Refuse an edit since load. A new file
             * must never clobber an unexpected entry, even a dangling link. */
            if (complete && staged.st_size == len) {
                if (!*item->previous)
                    ok = !renameat2(dir, tmp, dir, item->key, RENAME_NOREPLACE);
                else if (bird_read(dir, item->key, prior, sizeof(prior), NULL) > 0 &&
                         !strcmp(prior, item->previous))
                    ok = !renameat(dir, tmp, dir, item->key);
            }
            if (!ok)
                unlinkat(dir, tmp, 0);
            else
                ok = !fsync(dir);
        }
    }
    close(dir);
    return ok;
}
#endif
