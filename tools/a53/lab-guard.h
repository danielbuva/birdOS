// Lab only. One process does the work, the other only waits and cleans up, so
// a crash, a hang, a signal or the time limit never leaves the unit changed.
#ifndef BIRD_LAB_GUARD_H
#define BIRD_LAB_GUARD_H

#include <errno.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static int64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000ll + t.tv_nsec;
}

static void sleep_until(int64_t when)
{
    struct timespec t = { .tv_sec = when / 1000000000, .tv_nsec = when % 1000000000 };
    while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL) == EINTR)
        ;
}

/* The child dies with its parent: closing its files is the last way back. */
static pid_t fork_tied(void)
{
    pid_t parent = getpid(), child = fork();
    if (!child) {
        prctl(PR_SET_PDEATHSIG, SIGKILL);
        if (getppid() != parent)
            _exit(1);
    }
    return child;
}

/* Runs work() in a child for at most limit seconds. NULL if it ended well,
 * else what stopped it. The caller puts things back in either case. */
static const char *guarded(int (*work)(void), double limit)
{
    sigset_t ends, old;
    int status = -1, got = 0;
    int64_t end = now_ns() + (int64_t)(limit * 1e9);

    sigemptyset(&ends);
    sigaddset(&ends, SIGCHLD);
    sigaddset(&ends, SIGINT);
    sigaddset(&ends, SIGTERM);
    sigaddset(&ends, SIGHUP);
    sigprocmask(SIG_BLOCK, &ends, &old);
    signal(SIGPIPE, SIG_IGN);
    pid_t child = fork_tied();
    if (child < 0)
        return "could not start";
    if (!child) {
        sigprocmask(SIG_SETMASK, &old, NULL);
        signal(SIGINT, SIG_IGN);                /* Ctrl-C is the parent's */
        _exit(work());
    }
    for (;;) {
        int64_t left = end - now_ns();
        struct timespec t = { .tv_sec = left / 1000000000, .tv_nsec = left % 1000000000 };
        got = left <= 0 ? -1 : sigtimedwait(&ends, NULL, &t);
        if (got < 0 && left > 0 && errno == EINTR)
            continue;
        if (got == SIGCHLD && waitpid(child, &status, WNOHANG) != child)
            continue;
        break;
    }
    if (got == SIGCHLD)
        return WIFEXITED(status) && !WEXITSTATUS(status) ? NULL : "the working half failed";
    kill(child, SIGKILL);
    waitpid(child, &status, 0);
    return got < 0 ? "time limit" : "signal";
}

/* Loops that never rest, to see what a busy unit does. They end with the caller. */
static bool start_busy(int count)
{
    while (count-- > 0) {
        pid_t child = fork_tied();
        if (child < 0)
            return false;
        if (!child)
            for (volatile unsigned n = 0;; n++)
                ;
    }
    return true;
}

#endif
