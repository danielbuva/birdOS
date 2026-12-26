/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Faults in the app's file calls, with the clock set by the test. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#ifdef __APPLE__
#define CLOCK_BOOTTIME CLOCK_MONOTONIC
#endif

static FILE *card_open(const char *path, const char *mode)
{
    const char *fail = getenv("FAIL_OPEN");
    if (fail && !strcmp(strrchr(path, '/') + 1, fail)) {
        errno = EIO;
        return NULL;
    }
    return fopen(path, mode);
}

#define fopen card_open
#include "../../../apps/playtime/playtime.c"
