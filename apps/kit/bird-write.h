/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_WRITE_H
#define BIRD_WRITE_H

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Settings and temporary files. A pipe must not keep the screen waiting
 * for a reader or receive the contents if a reader is already there. */
static inline int bird_output(const char *path, int flags, mode_t mode)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC | flags, mode);
    if (fd < 0)
        return -1;
    struct stat st;
    if (!fstat(fd, &st)) {
        if (S_ISREG(st.st_mode))
            return fd;
        errno = EINVAL;
    }
    int error = errno;
    close(fd);
    errno = error;
    return -1;
}

static inline FILE *bird_create(const char *path)
{
    int fd = bird_output(path, O_TRUNC, 0666);
    if (fd < 0)
        return NULL;
    FILE *f = fdopen(fd, "w");
    if (!f) {
        int error = errno;
        close(fd);
        errno = error;
    }
    return f;
}

/* A retry can find a copy just after its rename, before the folder was synced.
 * The caller is finished with this buffer. */
static inline bool bird_keep_synced(char *kept)
{
    char *slash = strrchr(kept, '/');
    if (slash)
        slash[1] = 0;
    int dir = open(slash ? kept : ".", O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    if (dir < 0)
        return false;
    bool ok = !fsync(dir);
    return !close(dir) && ok;
}

/* Before a file that was not understood is written again: what the card holds
 * now stays beside it as NAME.damaged, the first time only. False: it could not
 * be kept, so leave the file alone. */
static inline bool bird_keep_damaged(const char *path)
{
    char kept[1100], fresh[1108], block[4096];
    struct stat st;
    ssize_t n = -1;
    if (snprintf(kept, sizeof(kept), "%s.damaged", path) >= (int)sizeof(kept))
        return false;
    if (!lstat(kept, &st))
        return S_ISREG(st.st_mode) && bird_keep_synced(kept);
    if (errno != ENOENT)
        return false;
    snprintf(fresh, sizeof(fresh), "%s.new", kept);
    int from = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (from < 0)
        return false;
    int to = !fstat(from, &st) && S_ISREG(st.st_mode) ? bird_output(fresh, O_TRUNC, 0600) : -1;
    while (to >= 0 && (n = read(from, block, sizeof(block))) > 0 && write(to, block, (size_t)n) == n) {}
    bool ok = !n && !fsync(to);
    if (to >= 0)
        ok = !close(to) && ok && !rename(fresh, kept);
    close(from);
    if (to >= 0 && !ok)
        unlink(fresh);
    return ok && bird_keep_synced(kept);
}
#endif
