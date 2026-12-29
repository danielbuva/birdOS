/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_READ_H
#define BIRD_READ_H

#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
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

/* The whole lines of a file of ours, one by one, that may be damaged. One with a
 * zero byte (a block that never reached the card), one with no room in the
 * caller's buffer and a last one without its end are passed over, and no more
 * than `left` bytes are read. Each of these sets `damaged`. A read error is
 * for the caller to look for, with ferror. */
struct bird_lines {
    FILE *file;
    long left;
    bool damaged;
};

static inline bool bird_line(struct bird_lines *in, char *line, size_t size)
{
    for (;;) {
        size_t n = 0;
        bool good = true;
        int c = EOF;
        while (in->left > 0 && (c = getc_unlocked(in->file)) != EOF) {
            in->left--;
            if (c == '\n')
                break;
            if (c && n + 1 < size)
                line[n++] = (char)c;
            else
                good = false;
        }
        line[n] = 0;
        if (c != '\n') {
            in->damaged |= n || !good || in->left <= 0;
            return false;
        }
        if (good)
            return true;
        in->damaged = true;
    }
}
#endif
