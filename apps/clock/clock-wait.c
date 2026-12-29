/* Waits for the next alarm or timer, for as long as the clock is not open.
 *
 * Static, with no heap of its own. It sleeps on kernel timers and wakes for
 * nothing else. At the time it becomes "bin/clock ring". birdOS starts it
 * while $HOME/waiting exists (docs/APPS.md, "on waiting") and ends it before
 * the clock opens. The *_ALARM clocks can also wake a handheld from deep sleep. */
#define _GNU_SOURCE
#include "clock-events.h"
#include "wake.h"
#include <sys/stat.h>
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

static int read_events(const char *path, struct clock_data *data)
{
    struct stat st;
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return errno == ENOENT ? 0 : -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode)) {
        close(fd);
        return -1;
    }
    /* What the app writes fits in one read. Keep its line and file
     * limits here too, without a heap or a second read of a short file. */
    char block[1024], line[256];
    size_t used = 0;
    off_t left = st.st_size < (1 << 20) ? st.st_size : (1 << 20);
    while (left > 0) {
        ssize_t n = read(fd, block, left < (off_t)sizeof(block) ? (size_t)left : sizeof(block));
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0) {
            close(fd);
            return -1;
        }
        left -= n;
        for (ssize_t i = 0; i < n; i++) {
            if (block[i] == '\n') {
                if (used < sizeof(line)) {
                    line[used] = 0;
                    clock_event(data, line);
                }
                used = 0;
            } else if (block[i] && used + 1 < sizeof(line))
                line[used++] = block[i];
            else
                used = sizeof(line);
        }
    }
    return close(fd);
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
    char path[512];
    const char *home = getenv("HOME"), *run = getenv("KIT_RUN"), *app = getenv("BIRD_APP");
    if (!home || strlen(home) > 400 || (run && strlen(run) > 400) || (app && strlen(app) > 400))
        return 2;
    /* The hook only needs the presence of waiting. Its times may be stale
     * or incomplete. Read the same times the clock will use when it rings. */
    strcat(strcpy(path, home), "/clock.tsv");
    struct clock_data data = { 0 };
    if (read_events(path, &data))
        return 1;

    int64_t real = earliest_alarm(&data) * 1000, since = 0;
    if (data.timer == TIMER_RUNS) {
        char boot[64] = "";
        int fd = open("/proc/sys/kernel/random/boot_id", O_RDONLY | O_CLOEXEC);
        if (fd >= 0) {
            ssize_t n = read(fd, boot, sizeof(boot) - 1);
            close(fd);
            if (n <= 0)
                return 1;
            boot[strcspn(boot, "\n")] = 0;
        }
        if (!strcmp(boot, data.boot))
            since = data.end_boot ? data.end_boot : 1;
        else if (!real || data.end * 1000 < real)
            real = data.end ? data.end * 1000 : 1;
    }
    if (!real && !since)
        return 0;

    /* A lock keeps standby from switching off, from a day before the time. It goes on
     * into the ringing, and the kernel drops it however this ends. */
    strcat(strcpy(path, run ? run : "/run/bird"), "/stay-on");
    int lock = argc == 2 ? atoi(argv[1]) : open(path, O_RDWR | O_CREAT | O_NOFOLLOW, 0600);
    int64_t left = since ? since - now(CLOCK_BOOTTIME) : INT64_MAX;
    if (real && real - now(CLOCK_REALTIME) < left)
        left = real - now(CLOCK_REALTIME);
    wake_set(left);                     /* this start cleared the chip's alarm */
    int soon = left <= DAY * 1000LL;
    if (lock >= 0 && (soon || argc == 2))
        flock(lock, soon ? LOCK_SH : LOCK_UN);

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
    /* Carry the same open file through ringing and back. A fresh one each
     * time would keep every earlier lock until the last alarm ended. */
    char digits[12] = { 0 };
    char *held = digits + sizeof(digits) - 1;
    if (lock >= 0) {
        unsigned value = lock;
        do {
            *--held = '0' + value % 10;
        } while ((value /= 10));
    }
    execl(path, path, "ring", lock >= 0 ? held : NULL, (char *)NULL);
    return 127;
}
