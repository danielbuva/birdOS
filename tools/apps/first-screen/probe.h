// SPDX-License-Identifier: GPL-2.0-or-later
/* Included only in a temporary copy of bird-kit.c. Stop just after the
 * store barrier and the app's callback, then at the first blocking wait.
 * The parent reads the panel. Never copy a picture in the measured process. */
#include <sys/statvfs.h>
#include <valgrind/callgrind.h>

static int probe_fd = -1;
static bool published, waiting;
/* The empty Scraper waits for its planner. Terminal waits for the shell.
 * The test copies of those two files set this until the result is drawn. */
__attribute__((weak)) int probe_pending;

static void checkpoint(char mark)
{
    if (probe_fd < 0) {
        probe_fd = atoi(getenv("PROBE_FD"));
        fcntl(probe_fd, F_SETFD, FD_CLOEXEC);
    }
    if (write(probe_fd, &mark, 1) != 1 ||
        (mark != 'D' && read(probe_fd, &mark, 1) != 1))
        _exit(125);
}

static void picture(void)
{
    if (!published) {
        published = true;
        CALLGRIND_DUMP_STATS_AT("panel");
        CALLGRIND_TOGGLE_COLLECT;
        checkpoint('P');
        CALLGRIND_TOGGLE_COLLECT;
    } else if (!RUNNING_ON_VALGRIND)
        checkpoint('D');
}

static void buttons(int timeout)
{
    if (!waiting && published && timeout != 0 && !probe_pending) {
        waiting = true;
        CALLGRIND_DUMP_STATS_AT("input");
        checkpoint('I');
        if (RUNNING_ON_VALGRIND)
            _exit(0);
    }
}

/* A startup dialog is a failure even if both builds draw it identically.
 * A later question such as Terminal's exit confirmation is expected. */
static void dialog(void)
{
    if (!waiting)
        _exit(126);
}

/* A fixed date for the clock. Monotonic time, input and timeouts stay real. */
int __real_clock_gettime(clockid_t clock, struct timespec *time);
int __wrap_clock_gettime(clockid_t clock, struct timespec *time)
{
    if (clock != CLOCK_REALTIME)
        return __real_clock_gettime(clock, time);
    static struct timespec start;
    struct timespec now;
    __real_clock_gettime(CLOCK_MONOTONIC, &now);
    if (!start.tv_sec)
        start = now;
    time->tv_sec = 1800000000 + now.tv_sec - start.tv_sec;
    time->tv_nsec = now.tv_nsec - start.tv_nsec;
    if (time->tv_nsec < 0) {
        time->tv_sec--;
        time->tv_nsec += 1000000000;
    }
    return 0;
}

time_t __wrap_time(time_t *t)
{
    struct timespec now;
    __wrap_clock_gettime(CLOCK_REALTIME, &now);
    if (t)
        *t = now.tv_sec;
    return now.tv_sec;
}

/* Keep the actual filesystem call. Only the free space shown varies while
 * the host is compiling programs and writing profiles. */
int __real_fstatvfs(int fd, struct statvfs *info);
int __wrap_fstatvfs(int fd, struct statvfs *info)
{
    int rc = __real_fstatvfs(fd, info);
    if (!rc)
        info->f_bavail = 1000000000 / info->f_frsize;
    return rc;
}
