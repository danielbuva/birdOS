/* The clock chip has one alarm, and it switches on a handheld that is off
 * (apps/clock/README.md). Linux's driver clears it at every start, so the clock
 * sets it whenever it saves and whenever its waiter begins. No stdio: the waiter
 * is static and small.
 * SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef CLOCK_WAKE_H
#define CLOCK_WAKE_H
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

#define WAKE_ALARM "/sys/class/rtc/rtc0/wakealarm"
#define WAKE_EARLY 15           /* seconds for the start, so that it rings on time */

static const char *wake_path(void)
{
    const char *path = getenv("CLOCK_WAKEALARM");       /* tests look here */
    return path ? path : WAKE_ALARM;
}

static bool wake_write(const char *text, size_t length)
{
    int fd = open(wake_path(), O_WRONLY | O_TRUNC | O_CLOEXEC);
    bool ok = fd >= 0 && write(fd, text, length) == (ssize_t)length;
    if (fd >= 0)
        close(fd);
    return ok;
}

/* ms until the next alarm or timer. Zero or less: nothing to wake for.
 * False: the chip refused. */
static bool wake_set(int64_t ms)
{
    bool cleared = wake_write("0\n", 2);    /* a set alarm refuses another */
    if (ms <= 0)
        return cleared;
    /* "+N" counts on the chip's own clock, whatever date that shows. */
    uint64_t seconds = ms / 1000 > WAKE_EARLY ? ms / 1000 - WAKE_EARLY : (ms + 999) / 1000;
    char text[24], *end = text + sizeof(text), *at = end;
    *--at = '\n';
    do
        *--at = '0' + seconds % 10;
    while (seconds /= 10);
    *--at = '+';
    return wake_write(at, end - at);
}

#endif
