/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A DS slot reaches the card in the right order. DraStic writes it beside the
 * others and then gives it the slot's name. Linux keeps the data in memory for
 * about 35 seconds longer (C, 2026-12-26), and a power cut in that time could
 * take the new state and the one that it replaced. So here the data goes to the
 * card first, then the name. If the card refuses the data, the old slot stays. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <libgen.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int to_card(const char *path, int flags)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | flags), error = 0;
    if (fd < 0)
        return 0; /* rename() says what is wrong with it */
    if (fsync(fd))
        error = errno;
    close(fd);
    errno = error;
    return error ? -1 : 0;
}

int rename(const char *from, const char *to)
{
    int (*next)(const char *, const char *) = dlsym(RTLD_NEXT, "rename");
    size_t length = strlen(to);
    char folder[PATH_MAX];
    if (length < 4 || length >= sizeof(folder) || strcmp(to + length - 4, ".dss"))
        return next(from, to);
    if (to_card(from, 0)) {
        fputs("DraStic could not save the state. Check the storage.\n", stderr);
        return -1;
    }
    int result = next(from, to);
    if (!result)
        (void)to_card(dirname(strcpy(folder, to)), O_DIRECTORY);
    return result;
}
