/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A screen can briefly wait for another program to finish with its files.
 * B leaves quietly. On failure, show the problem before returning false.
 * The caller owns fd and closes it to release the lock. */
#ifndef BIRD_LOCK_H
#define BIRD_LOCK_H
#include <errno.h>
#include <sys/file.h>
#include "bird-kit.h"

static inline bool kit_lock(int fd, const char *title)
{
    int64_t end = 0;
    while (fd >= 0) {
        if (!flock(fd, LOCK_EX | LOCK_NB))
            return true;
        if (errno != EWOULDBLOCK && errno != EINTR)
            break;
        if (!end)
            end = kit_now() + 2000;
        if (kit_now() >= end)
            break;
        struct kit_event e = kit_wait(50);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return false;
    }
    kit_message(title, "Couldn't open it.");
    return false;
}
#endif
