/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A lab copy of libdrastouch.so that says when our rename() runs and what the card took.
 * tools/system/drastic-slot.c is built with -Dfsync=lab_fsync, nothing else changes:
 *
 *     $CC -Dfsync=lab_fsync -c tools/system/drastic-slot.c -o slot.o
 *     $CC -shared -fPIC -mcpu=cortex-a53 -O2 -Itools/system -o libdrastouch-lab.so \
 *         libdrastouch.c tools/system/drastic-save.c slot.o tools/a53/gaming-trial/ds/slot-lab.c -ldl
 *
 * (-fPIC -mcpu=cortex-a53 -O2 for the first line too.) Each wait for the card is a line in
 * /run/bird-lab/slot.log. A slot without a line there didn't come through our library. While
 * the file /run/bird-lab/refuse exists, the card refuses the data. Never part of a build. */
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>

int lab_fsync(int fd);
int lab_fsync(int fd)
{
    struct timespec from, to;
    char link[64], path[PATH_MAX];
    snprintf(link, sizeof(link), "/proc/self/fd/%d", fd);
    ssize_t length = readlink(link, path, sizeof(path) - 1);
    path[length < 0 ? 0 : length] = 0;
    int refuse = !access("/run/bird-lab/refuse", F_OK);
    clock_gettime(CLOCK_MONOTONIC, &from);
    int result = refuse ? -1 : fsync(fd), error = refuse ? EIO : errno;
    clock_gettime(CLOCK_MONOTONIC, &to);
    FILE *log = fopen("/run/bird-lab/slot.log", "ae");
    if (log) {
        fprintf(log, "%lld.%03ld %s: %.1f ms, %s\n", (long long)from.tv_sec, from.tv_nsec / 1000000, path,
                (double)(to.tv_sec - from.tv_sec) * 1e3 + (double)(to.tv_nsec - from.tv_nsec) / 1e6,
                refuse ? "refused by the lab" : result ? "failed" : "on the card");
        fclose(log);
    }
    errno = error;
    return result;
}
