/* Waits for the next alarm or timer, for as long as the clock is not open.
 *
 * Static and tiny, with no heap of its own: it sleeps on one or two kernel timers and
 * wakes for nothing else. At the time it becomes "bin/clock ring". birdOS starts it
 * (docs/APPS.md, "on waiting") while $HOME/waiting exists, and ends it before the clock
 * opens. The *_ALARM clocks also wake a handheld that sleeps deeply, should birdOS do that. */
#define _GNU_SOURCE
#include "wake.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define DAY 86400

static int64_t number(const char **at)
{
    int64_t n = 0;
    while (**at == ' ')
        ++*at;
    while (**at >= '0' && **at <= '9' && n < INT64_MAX / 20)
        n = n * 10 + *(*at)++ - '0';
    return n;
}

static ssize_t get(const char *path, char *buffer, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t n = fd < 0 ? -1 : read(fd, buffer, size - 1);
    if (fd >= 0)
        close(fd);
    buffer[n > 0 ? n : 0] = 0;
    return n;
}

static int arm(int wakes, int plain, int64_t ms)
{
    struct itimerspec at = { .it_value = { ms / 1000, ms % 1000 * 1000000 } };
    if (!at.it_value.tv_sec && !at.it_value.tv_nsec)
        at.it_value.tv_nsec = 1;
    int fd = timerfd_create(wakes, TFD_CLOEXEC);
    if (fd < 0 || timerfd_settime(fd, TFD_TIMER_ABSTIME, &at, NULL)) {
        if (fd >= 0)
            close(fd);
        fd = timerfd_create(plain, TFD_CLOEXEC);
        if (fd >= 0 && timerfd_settime(fd, TFD_TIMER_ABSTIME, &at, NULL)) {
            close(fd);
            fd = -1;
        }
    }
    return fd;
}

static int64_t now(int clock)
{
    struct timespec t;
    clock_gettime(clock, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

int main(int argc, char **argv)
{
    char path[512], text[512], boot[64];
    const char *home = getenv("HOME"), *run = getenv("KIT_RUN"), *app = getenv("BIRD_APP");
    (void)argc;
    (void)argv;
    if (!home || strlen(home) > 400 || (run && strlen(run) > 400) || (app && strlen(app) > 400))
        return 2;
    strcat(strcpy(path, home), "/waiting");
    if (get(path, text, sizeof(text)) < 12 || strncmp(text, "bird-wait 1\n", 12))
        return 0;
    get("/proc/sys/kernel/random/boot_id", boot, sizeof(boot));
    boot[strcspn(boot, "\n")] = 0;

    int64_t real = 0, since = 0;
    for (const char *line = text; line; line = strchr(line, '\n'), line = line ? line + 1 : NULL) {
        const char *at = line + 5;
        if (!strncmp(line, "real ", 5))
            real = number(&at) * 1000;
        else if (!strncmp(line, "boot ", 5)) {
            size_t n = strcspn(at, " \n");
            int same = n == strlen(boot) && !strncmp(at, boot, n);
            at += n;
            int64_t end = number(&at), date = number(&at) * 1000;
            if (same)
                since = end;
            else if (!real || date < real)      /* it was restarted: go by the clock */
                real = date;
        }
    }
    if (!real && !since)
        return 0;

    /* A lock keeps standby from switching off, from a day before the time. It goes on
     * into the ringing, and the kernel drops it however this ends. */
    strcat(strcpy(path, run ? run : "/run/bird"), "/stay-on");
    int lock = open(path, O_RDWR | O_CREAT | O_NOFOLLOW, 0600);
    int64_t left = since ? since - now(CLOCK_BOOTTIME) : INT64_MAX;
    if (real && real - now(CLOCK_REALTIME) < left)
        left = real - now(CLOCK_REALTIME);
    wake_set(left);                     /* this start cleared the chip's alarm */
    int soon = left <= DAY * 1000LL;
    if (soon && lock >= 0)
        flock(lock, LOCK_SH);

    struct pollfd timer[3] = {
        { real ? arm(CLOCK_REALTIME_ALARM, CLOCK_REALTIME, real) : -1, POLLIN, 0 },
        { since ? arm(CLOCK_BOOTTIME_ALARM, CLOCK_BOOTTIME, since) : -1, POLLIN, 0 },
        { soon ? -1 : arm(CLOCK_BOOTTIME_ALARM, CLOCK_BOOTTIME,
                          now(CLOCK_BOOTTIME) + left - DAY * 1000LL), POLLIN, 0 },
    };
    if (timer[0].fd < 0 && timer[1].fd < 0)
        return 1;
    for (;;) {
        if (poll(timer, 3, -1) < 0 && errno != EINTR)
            return 1;
        if (timer[2].revents) {
            flock(lock, LOCK_SH);
            timer[2].fd = -1;
            timer[2].revents = 0;
        }
        if (timer[0].revents || timer[1].revents)
            break;
    }
    if (app)
        strcat(strcpy(path, app), "/bin/clock");
    else
        strcpy(path, "bin/clock");
    execl(path, path, "ring", (char *)NULL);
    return 127;
}
