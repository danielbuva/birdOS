/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * One line in the playtime journal (docs/PLAYTIME.md). For the two base
 * programs that see what the supervisor can't: standby sees sleep and wake,
 * powerstate sees the battery change. Without an app that asked for the log
 * ("use play-log" in the installed list) this is one failed open.
 *
 * With "use battery-log" the same moments also go to a second journal with the
 * charge and the cable, for the battery history (apps/battery/README.md). It is
 * a file of its own because the playtime app trims its journal.
 *
 * Freestanding: a program without libc defines the PL_ calls before this.
 */
#ifndef BIRD_PLAYLOG_H
#define BIRD_PLAYLOG_H

#ifndef PL_APPS
#define PL_APPS "/storage/bird-data/Bird/apps/installed.tsv"
#define PL_LOG "/storage/bird-data/Bird/state/play-log"
#define PL_BATTERY_LOG "/storage/bird-data/Bird/state/battery-log"
#define PL_CAPACITY "/sys/class/power_supply/battery/capacity"
#define PL_STATUS "/sys/class/power_supply/battery/status"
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

enum { PL_WANT_PLAY = 1, PL_WANT_BATTERY = 2 };

static inline int pl_wanted(void)
{
    /* The installed list is at most 16 KB (docs/APPS.md). */
    static const char *const want[] = {"\tplay-log\n", "\tbattery-log\n"};
    char list[16385];
    long size = 0, n;
    int fd = PL_OPEN(PL_APPS, 0 /* O_RDONLY */), found = 0;
    if (fd < 0)
        return 0;
    while (size < (long)sizeof(list) && (n = PL_READ(fd, list + size, sizeof(list) - size)) > 0)
        size += n;
    PL_CLOSE(fd);
    for (long i = 0; i < size; i++)
        for (int w = 0; w < 2; w++) {
            unsigned j = 0;
            while (want[w][j] && i + j < size && list[i + j] == want[w][j])
                j++;
            if (!want[w][j])
                found |= 1 << w;
        }
    return found;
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

/* The charge in percent, then 'd' on battery or 'c' on a cable. */
static inline char *pl_battery(char *p)
{
    char text[16];
    int fd = PL_OPEN(PL_CAPACITY, 0);
    long n;
    if (fd < 0)
        return 0;
    n = PL_READ(fd, text, sizeof(text));
    PL_CLOSE(fd);
    if (n < 1 || text[0] < '0' || text[0] > '9')
        return 0;
    for (long i = 0; i < n && i < 3 && text[i] >= '0' && text[i] <= '9'; i++)
        *p++ = text[i];
    if ((fd = PL_OPEN(PL_STATUS, 0)) < 0)
        return 0;
    n = PL_READ(fd, text, 1);
    PL_CLOSE(fd);
    if (n != 1)
        return 0;
    *p++ = ' ';
    *p++ = text[0] == 'D' ? 'd' : 'c'; /* Discharging */
    return p;
}

static inline void pl_append(const char *path, const char *line, long size, int sync)
{
    int fd = PL_OPEN(path, PL_APPEND);
    if (fd < 0)
        return;
    if (PL_WRITE(fd, line, size) == size && sync)
        PL_SYNC(fd);
    PL_CLOSE(fd);
}

/* type: 's' asleep, 'w' awake, 'a' still alive. `sync` waits for the card,
 * only where nobody is waiting: the screen is already off. */
static inline void bird_playlog(char type, int sync)
{
    char line[80], *p = line;
    long long uptime = 0, epoch = 0;
    int fd, wanted = pl_wanted();
    if (!wanted || (fd = PL_OPEN(PL_BOOT, 0)) < 0)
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
    if (wanted & PL_WANT_PLAY) {
        *p = '\n';
        pl_append(PL_LOG, line, p + 1 - line, sync);
    }
    if (wanted & PL_WANT_BATTERY) {
        char *end;
        *p++ = ' ';
        if ((end = pl_battery(p))) {
            *end++ = '\n';
            pl_append(PL_BATTERY_LOG, line, end - line, sync);
        }
    }
}

#endif
