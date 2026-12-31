// SPDX-License-Identifier: GPL-2.0-or-later
/* Fast shutdown with a simulated clock and children. Never send a real signal. */
#define main bird_init_main
#define waitpid child_ended
#define kill send_signal
#define sigtimedwait wait_for_child
#define clock_gettime read_clock
#include "../../../../tools/system/bird-init.c"
#undef main
#include <assert.h>

enum { WIFI = 71, WRITER = 72 };
static long long elapsed, wifi, writer;
static int kills;

int read_clock(clockid_t clock, struct timespec *ts)
{
    assert(clock == CLOCK_MONOTONIC);
    ts->tv_sec = 1;
    ts->tv_nsec = elapsed;
    return 0;
}

pid_t child_ended(pid_t pid, int *status, int flags)
{
    assert(pid == -1 && !status && (flags & WNOHANG));
    if (wifi >= 0 && elapsed >= wifi) {
        wifi = -1;
        return WIFI;
    }
    if (writer >= 0 && elapsed >= writer) {
        writer = -1;
        return WRITER;
    }
    if (wifi < 0 && writer < 0) {
        errno = ECHILD;
        return -1;
    }
    return 0;
}

int send_signal(pid_t pid, int sig)
{
    assert(pid == WIFI && sig == SIGKILL && wifi > elapsed);
    assert(elapsed == 100 * MS && !kills);
    kills++;
    wifi = elapsed;
    return 0;
}

int wait_for_child(const sigset_t *mask, siginfo_t *info, const struct timespec *delay)
{
    assert(sigismember(mask, SIGCHLD) && !info && delay->tv_sec == 0);
    assert(delay->tv_nsec > 0 && delay->tv_nsec <= 100 * MS);
    elapsed += delay->tv_nsec;
    if (wifi >= 0 && wifi < elapsed)
        elapsed = wifi;
    if (writer >= 0 && writer < elapsed)
        elapsed = writer;
    return SIGCHLD;
}

static void check(enum state state, int radio_ms, int save_ms, bool term, int total_ms, int expected)
{
    int i = index_of("iwd", 3);
    assert(i >= 0 && SVC(i).stop_ms == 100);
    run[i].state = state;
    run[i].pid = radio_ms < 0 ? 0 : WIFI;
    elapsed = kills = 0;
    wifi = radio_ms * MS;
    writer = save_ms * MS;
    bool done = all_ended(700, term);
    assert(done == (total_ms < 700) && elapsed == total_ms * MS && kills == expected);
}

int main(void)
{
    check(RUNNING, 1000, 400, true, 400, 1);  /* the save gets its time */
    check(RUNNING, 1000,  99, true, 100, 1);  /* a wake does not reset the limit */
    check(STOPPING, 1000, -1, true, 100, 1);
    check(RUNNING,   80, 250, true, 250, 0);  /* never signal a reaped PID */
    check(RUNNING,  100, 250, true, 250, 0);
    check(STOPPED,   -1, 290, true, 290, 0);
    check(STOPPED,   -1, 900, true, 700, 0);
    check(RUNNING,  380,  15, false, 380, 0); /* KILL pass has no early deadline */
    check(STOPPED,   -1,  -1, true,   0, 0);
    return 0;
}
