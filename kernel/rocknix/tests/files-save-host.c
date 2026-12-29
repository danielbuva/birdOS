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

#ifdef __APPLE__
#define st_atim st_atimespec
#define st_mtim st_mtimespec

static char *memrchr(char *s, int what, size_t n)
{
    while (n)
        if (s[--n] == what)
            return s + n;
    return NULL;
}
#endif

static const char *fault;

static FILE *journal_stream(int fd, const char *mode)
{
    if (!strcmp(fault, "stream")) {
        errno = ENOMEM;
        return NULL;
    }
    return fdopen(fd, mode);
}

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
    if (!strcmp(fault, "memory") && !strcmp(to, "A.txt")) {
        errno = EIO;  /* Neither the staged file nor the old one can move back. */
        return -1;
    }
    if (!strcmp(fault, "race") && !strcmp(to, "B.srm")) {
        int fd = openat(b, to, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0 || write(fd, "two", 3) != 3 || close(fd))
            abort();
    }
    if (!flags)
        return renameat(a, from, b, to);
#ifdef __APPLE__
    if (flags != 1)
        abort();
    return renameatx_np(a, from, b, to, RENAME_EXCL);
#else
    return (int)syscall(SYS_renameat2, a, from, b, to, flags);
#endif
}

#define FILES_UNSAVED "run/unsaved-*"
#define FILES_SAVES "run/saves.lock"
#define syncfs(fd) (0)
#define fstatat look
#define fdopen journal_stream
#define asprintf(out, fmt, ...) (!strcmp(fault, "memory") && !strcmp(fmt, "%s%s\t%s\n") \
                              ? (errno = ENOMEM, -1) : asprintf(out, fmt, __VA_ARGS__))
#define renameat(a, from, b, to) move(a, from, b, to, 0)
#define syscall(number, a, from, b, to, flags) move(a, from, b, to, flags)
#include "bird-files.h"

static bool refused(struct files *files, char *path)
{
    struct files_item item = {.path = path, .seen = {true, 3, 1700000000}};
    int fd = files_stage(files, &item.stage);
    if (fd < 0 || write(fd, "new", 3) != 3 || close(fd))
        abort();
    files_commit(files, &item, 1);
    free(item.kept);
    return item.result == FILES_FAILED;
}

int main(int argc, char **argv)
{
    struct files files;
    if (argc != 3)
        return 2;
    fault = argv[2];
    if (!files_open(&files, "card"))
        return 1;
    if (!strcmp(argv[1], "batch"))
        return !(refused(&files, "Downloads/A.txt") && refused(&files, "Downloads/B.txt"));
    if (!strcmp(argv[1], "move"))
        return files_move(files.root, "Downloads/A.srm", "Downloads/B.srm") != 0;
    return strcmp(argv[1], "open") ? 2 : 0;
}
