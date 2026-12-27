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
#include <sys/stat.h>
#include <unistd.h>
#include "drastic-slot.h"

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

static struct { char from[PATH_MAX], slot[PATH_MAX]; struct stat was; } refused;

static bool still_refused(const char *slot)
{
    struct stat now;
    return *refused.slot && !strcmp(refused.slot, slot) && !stat(refused.from, &now) &&
           now.st_dev == refused.was.st_dev && now.st_ino == refused.was.st_ino && now.st_size == refused.was.st_size &&
           now.st_mtim.tv_sec == refused.was.st_mtim.tv_sec && now.st_mtim.tv_nsec == refused.was.st_mtim.tv_nsec;
}

/* DraStic can call either, and the one in libc doesn't come back here for the other. */
int unlink(const char *path)
{
    int (*next)(const char *) = dlsym(RTLD_NEXT, "unlink");
    if (!still_refused(path))
        return next(path);
    errno = EIO;
    return -1;
}

int remove(const char *path)
{
    int (*next)(const char *) = dlsym(RTLD_NEXT, "remove");
    if (!still_refused(path))
        return next(path);
    errno = EIO;
    return -1;
}

static int name_slot(const char *from, const char *to)
{
    int (*next)(const char *, const char *) = dlsym(RTLD_NEXT, "rename");
    size_t length = strlen(to);
    char folder[PATH_MAX];
    if (length < 4 || length >= sizeof(folder) || strcmp(to + length - 4, ".dss"))
        return next(from, to);
    if (still_refused(to) && !strcmp(from, refused.from)) {
        errno = EIO;
        return -1;
    }
    *refused.slot = 0;
    if (to_card(from, 0)) {
        int error = errno;
        if (strlen(from) < sizeof(refused.from) && !stat(from, &refused.was)) {
            strcpy(refused.from, from);
            strcpy(refused.slot, to);
        }
        fputs("DraStic could not save the state. Check the storage.\n", stderr);
        errno = error;
        return -1;
    }
    int result = next(from, to);
    if (!result)
        (void)to_card(dirname(strcpy(folder, to)), O_DIRECTORY);
    return result;
}

int rename(const char *from, const char *to)
{
    int result = name_slot(from, to), error = errno;
    if (strstr(from, DRASTIC_SLOT_BESIDE))
        __atomic_store_n(&drastic_slot_open, false, __ATOMIC_RELEASE);
    errno = error;
    return result;
}
