/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Sets the screen colours after a start and after the app, behind the menu
 * (docs/APPS.md, "on waiting"). With night hours it stays and sleeps on one
 * timer: two wakeups a day. Otherwise it is gone at once. */
#include <errno.h>
#include <sys/timerfd.h>
#include "colour.h"

/* The next 21:00 or 7:00. */
static time_t next_change(time_t now)
{
    struct tm tm;
    localtime_r(&now, &tm);
    tm.tm_min = tm.tm_sec = 0;
    tm.tm_isdst = -1;
    if (tm.tm_hour < EVENING_UNTIL)
        tm.tm_hour = EVENING_UNTIL;
    else if (tm.tm_hour < EVENING_FROM)
        tm.tm_hour = EVENING_FROM;
    else {
        tm.tm_hour = EVENING_UNTIL;
        tm.tm_mday++;
    }
    return mktime(&tm);
}

int main(void)
{
    struct screen screen;
    screen_load(&screen);
    volatile uint32_t *regs = screen_open();
    if (!regs)
        return 1;
    bool hours = screen.value[NIGHT] && screen.value[WHEN] == 1;
    int timer = hours ? timerfd_create(CLOCK_REALTIME, TFD_CLOEXEC) : -1;
    for (;;) {
        int m[9];
        struct itimerspec at = {0};
        uint64_t fired;
        screen_matrix(&screen, screen_evening(), m);
        bool written = screen_write(regs, m);
        if (timer < 0)
            return !written;
        /* The screen may be off and not take a write: the hours go on, and it
         * is tried again soon. */
        at.it_value.tv_sec = written ? next_change(time(NULL)) : time(NULL) + 300;
        /* A clock that is set ends the sleep, and the hour is read again. */
        if (timerfd_settime(timer, TFD_TIMER_ABSTIME | TFD_TIMER_CANCEL_ON_SET, &at, NULL))
            return 1;
        if (read(timer, &fired, sizeof(fired)) < 0 && errno != ECANCELED && errno != EINTR)
            return 1;
    }
}
