/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * One line in the playtime journal (docs/PLAYTIME.md). For the two base
 * programs that see what the supervisor can't: standby sees sleep and wake,
 * powerstate sees the battery change. Without an app that asked for the log
 * ("use play-log" in the installed list) this is one failed open.
 *
 * Freestanding: a program without libc defines the PL_ calls before this.
 */
#ifndef BIRD_PLAYLOG_H
#define BIRD_PLAYLOG_H

#ifndef PL_APPS
#define PL_APPS "/storage/bird-data/Bird/apps/installed.tsv"
#define PL_LOG "/storage/bird-data/Bird/state/play-log"
#define PL_BOOT "/proc/sys/kernel/random/boot_id"
#endif

#ifndef PL_OPEN
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
#define PL_OPEN(path, flags) open(path, (flags) | O_CLOEXEC, 0644)
#define PL_READ(fd, buf, n) read(fd, buf, n)
#define PL_WRITE(fd, buf, n) write(fd, buf, n)
#define PL_CLOSE(fd) close(fd)
#define PL_SYNC(fd) fdatasync(fd)
#define PL_APPEND (O_WRONLY | O_APPEND | O_CREAT)
static inline void pl_now(long long *uptime, long long *epoch)
{
    struct timespec up = {0}, wall = {0};
    clock_gettime(CLOCK_BOOTTIME, &up);
    clock_gettime(CLOCK_REALTIME, &wall);
    *uptime = up.tv_sec;
    *epoch = wall.tv_sec;
}
#define PL_NOW(up, epoch) pl_now(up, epoch)
#endif

static inline int pl_wanted(void)
{
    /* The installed list is at most 8 KB (docs/APPS.md). */
    static const char want[] = "\tplay-log\n";
    char list[8193];
    long size = 0, n;
    int fd = PL_OPEN(PL_APPS, 0 /* O_RDONLY */);
    if (fd < 0)
        return 0;
    while (size < 8192 && (n = PL_READ(fd, list + size, 8192 - size)) > 0)
        size += n;
    PL_CLOSE(fd);
    for (long i = 0; i + (long)sizeof(want) - 1 <= size; i++) {
        unsigned j = 0;
        while (want[j] && list[i + j] == want[j])
            j++;
        if (!want[j])
            return 1;
    }
    return 0;
}

static inline char *pl_number(char *out, long long value)
{
    char digits[20];
    int n = 0;
    if (value < 0)
        value = 0;
    do
        digits[n++] = '0' + value % 10;
    while ((value /= 10));
    while (n)
        *out++ = digits[--n];
    return out;
}

/* type: 's' asleep, 'w' awake, 'a' still alive. `sync` waits for the card,
 * only where nobody is waiting: the screen is already off. */
static inline void bird_playlog(char type, int sync)
{
    char line[80], *p = line;
    long long uptime = 0, epoch = 0;
    int fd;
    if (!pl_wanted() || (fd = PL_OPEN(PL_BOOT, 0)) < 0)
        return;
    *p++ = '\n';
    *p++ = type;
    *p++ = ' ';
    long got = PL_READ(fd, p, 8);
    PL_CLOSE(fd);
    if (got != 8)
        return;
    p += 8;
    PL_NOW(&uptime, &epoch);
    *p++ = ' ';
    p = pl_number(p, uptime);
    *p++ = ' ';
    p = pl_number(p, epoch);
    *p++ = '\n';
    if ((fd = PL_OPEN(PL_LOG, PL_APPEND)) < 0)
        return;
    if (PL_WRITE(fd, line, p - line) == p - line && sync)
        PL_SYNC(fd);
    PL_CLOSE(fd);
}

#endif
