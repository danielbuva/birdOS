/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_READ_H
#define BIRD_READ_H

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>

/* A settings file or journal can be missing (ENOENT). A pipe in its place
 * must never leave the app waiting for another program to start writing. */
static inline FILE *bird_read_size(const char *path, off_t *size)
{
    struct stat st;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return NULL;
    if (!fstat(fd, &st)) {
        if (S_ISREG(st.st_mode)) {
            if (size)
                *size = st.st_size;
            FILE *f = fdopen(fd, "r");
            if (f)
                return f;
        } else
            errno = EINVAL;
    }
    int error = errno;
    close(fd);
    errno = error;
    return NULL;
}

static inline FILE *bird_read(const char *path)
{
    return bird_read_size(path, NULL);
}
#endif
