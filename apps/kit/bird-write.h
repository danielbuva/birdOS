/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_WRITE_H
#define BIRD_WRITE_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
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
#endif
