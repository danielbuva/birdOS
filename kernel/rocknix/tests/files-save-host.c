/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Real file operations in a disposable directory, with a card error or
 * another writer at a particular call. No shared drive is flushed. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

static const char *fault;

static int look(int fd, const char *name, struct stat *info, int flags)
{
    if (!strcmp(fault, "lookup") && !strcmp(name, "B.srm")) {
        errno = EIO;
        return -1;
    }
    return fstatat(fd, name, info, flags);
}

static int move(int a, const char *from, int b, const char *to, int flags)
{
    if (!strcmp(fault, "race") && !strcmp(to, "B.srm")) {
        int fd = openat(b, to, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0 || write(fd, "two", 3) != 3 || close(fd))
            abort();
    }
    if (!flags)
        return renameat(a, from, b, to);
    return (int)syscall(SYS_renameat2, a, from, b, to, flags);
}

#define FILES_UNSAVED "run/unsaved-*"
#define FILES_SAVES "run/saves.lock"
#define syncfs(fd) (0)
#define fstatat look
#define renameat(a, from, b, to) move(a, from, b, to, 0)
#define syscall(number, a, from, b, to, flags) move(a, from, b, to, flags)
#include "bird-files.h"

int main(int argc, char **argv)
{
    struct files files;
    if (argc != 3)
        return 2;
    fault = argv[2];
    if (!files_open(&files, "card"))
        return 1;
    if (!strcmp(argv[1], "move"))
        return files_move(files.root, "Downloads/A.srm", "Downloads/B.srm") != 0;
    return strcmp(argv[1], "open") ? 2 : 0;
}
