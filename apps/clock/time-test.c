/* Calendar and clock changes, with only these process-local test clocks.
 * cc -std=gnu11 -Wall -Wextra -Werror -O1 time-test.c clock-data.c -Wl,--wrap=clock_gettime -o time-test
 * SPDX-License-Identifier: GPL-2.0-or-later */
#define _GNU_SOURCE
#include "clock-data.h"
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include <time.h>

static int64_t real_ms, boot_ms, sample_gap;
static int passed, failed;

int __wrap_clock_gettime(clockid_t id, struct timespec *out)
{
    assert(id == CLOCK_REALTIME || id == CLOCK_BOOTTIME);
    int64_t ms = id == CLOCK_REALTIME ? real_ms : boot_ms;
    *out = (struct timespec){ .tv_sec = ms / 1000, .tv_nsec = ms % 1000 * 1000000 };
    real_ms += sample_gap;
    boot_ms += sample_gap;
    return 0;
}

static int64_t utc(int y, int m, int d, int h, int min, int s)
{
    struct tm at = { .tm_year = y - 1900, .tm_mon = m - 1, .tm_mday = d,
                     .tm_hour = h, .tm_min = min, .tm_sec = s };
    return timegm(&at);
}

static void check(const char *name, int64_t expected, int64_t actual)
{
    bool ok = expected == actual;
    printf("%s\t%" PRId64 "\t%" PRId64 "\t%s\n", name, expected, actual, ok ? "PASS" : "FAIL");
    if (ok) passed++; else failed++;
}

static void at(int64_t seconds, int64_t since)
{
    real_ms = seconds * 1000;
    boot_ms = since;
}

static struct clock_data alarm_data(int hour, int minute, int days)
{
    struct clock_data d = { .alarms = 1 };
    d.alarm[0] = (struct alarm){ true, hour, minute, days, 0 };
    d.alarm[0].due = clock_alarm_next(&d.alarm[0], clock_now());
    return d;
}

static void alarm_cross(const char *label, int64_t start, int64_t target)
{
    char name[100];
    int64_t when = -1;
    at(start, 1000000);
    struct clock_data d = alarm_data(0, 0, 0);
    snprintf(name, sizeof(name), "%s alarm next", label);
    check(name, target, d.alarm[0].due);
    at(target - 1, 1001000);
    snprintf(name, sizeof(name), "%s alarm before", label);
    check(name, 0, clock_take(&d, &when));
    at(target, 1002000);
    snprintf(name, sizeof(name), "%s alarm at", label);
    check(name, RING_ALARM, clock_take(&d, &when));
    snprintf(name, sizeof(name), "%s alarm once", label);
    check(name, 0, clock_take(&d, &when));
}

static void timer_cross(const char *label, int64_t start)
{
    char name[100];
    int64_t when = -1;
    struct clock_data d = {0};
    at(start, 1000000);
    clock_timer_start(&d, 2000);
    snprintf(name, sizeof(name), "%s timer date", label);
    check(name, start + 2, d.end);
    at(start + 1, 1001000);
    snprintf(name, sizeof(name), "%s timer before", label);
    check(name, 1000, clock_next(&d));
    at(start + 2, 1002000);
    snprintf(name, sizeof(name), "%s timer at", label);
    check(name, RING_TIMER, clock_take(&d, &when));
    snprintf(name, sizeof(name), "%s timer due", label);
    check(name, start + 2, when);
    snprintf(name, sizeof(name), "%s timer once", label);
    check(name, 0, clock_take(&d, &when));
}

static void walls(void)
{
    int64_t base = utc(2026, 12, 27, 7, 0, 0), when = -1;
    clock_zone("UTC");
    at(base, 1000000);
    struct clock_data d = alarm_data(8, 0, 0);
    at(base - 3600, 1001000);
    check("external wall backward alarm remaining", 7200000, clock_next(&d));
    check("external wall backward alarm no ring", 0, clock_take(&d, &when));
    at(base + 3900, 1002000);
    check("external wall forward alarm within limit", RING_ALARM, clock_take(&d, &when));
    check("external wall forward alarm original date", base + 3600, when);
    check("external wall forward alarm once", 0, clock_take(&d, &when));
    at(base, 1003000);
    d = alarm_data(8, 0, 127);
    at(base + 4201, 1004000);
    check("external wall forward late alarm silent", 0, clock_take(&d, &when));
    check("external wall forward late alarm missed", 1, d.misses);
    check("external wall forward late alarm missed date", base + 3600, d.missed[0].when);
    check("external wall forward late alarm next day", base + 3600 + 86400, d.alarm[0].due);
    at(base, 1005000);
    d = alarm_data(8, 0, 0);
    at(base + 3600 + LATE, 1006000);
    check("exact alarm lateness threshold rings", RING_ALARM, clock_take(&d, &when));
    at(base, 1007000);
    d = alarm_data(8, 0, 0);
    at(base - 3600, 1008000);
    clock_alarms_again(&d);
    check("explicit wall backward alarm next local hour", base + 3600, d.alarm[0].due);
    at(base + 7200, 1009000);
    clock_alarms_again(&d);
    check("explicit wall forward alarm next local day", base + 3600 + 86400, d.alarm[0].due);

    for (int i = 0; i < 2; i++) {
        const char *word = i ? "forward" : "backward";
        char name[120];
        at(base, 2000000);
        d = (struct clock_data){0};
        clock_timer_start(&d, 30000);
        int64_t changed = base + (i ? 7200 : -7200);
        at(changed, 2001350);
        snprintf(name, sizeof(name), "wall %s timer unchanged", word);
        check(name, 28650, clock_timer_left(&d));
        snprintf(name, sizeof(name), "wall %s timer countdown", word);
        check(name, 28650, clock_next(&d));
        clock_alarms_again(&d);
        snprintf(name, sizeof(name), "wall %s timer restart date rounded up", word);
        check(name, changed + 29, d.end);
        struct clock_data other = d;
        strcpy(other.boot, "other-start");
        at(changed + 28, 100);
        snprintf(name, sizeof(name), "wall %s timer reboot before due", word);
        check(name, 1000, clock_timer_left(&other));
        at(changed + 29, 1000);
        snprintf(name, sizeof(name), "wall %s timer reboot due", word);
        check(name, RING_TIMER, clock_take(&other, &when));
        at(changed + 30, 2030000);
        snprintf(name, sizeof(name), "wall %s timer same boot due", word);
        check(name, RING_TIMER, clock_take(&d, &when));
    }
    at(base, 3000000);
    d = (struct clock_data){0};
    clock_timer_start(&d, 1000);
    at(base + 602, 3602000);
    check("late timer silent", 0, clock_take(&d, &when));
    check("late timer recorded", 1, d.misses);
    check("late timer original date", base + 1, d.missed[0].when);

    at(base, 4000000);
    real_ms += 900;
    d = (struct clock_data){0};
    clock_timer_start(&d, 1000);
    check("fractional start timer restart not early", base + 2, d.end);
    at(base, 4000000);
    d = (struct clock_data){0};
    clock_timer_start(&d, 2000);
    real_ms += 350;
    boot_ms += 350;
    clock_alarms_again(&d);
    check("fractional zone change preserves timer date", base + 2, d.end);
    strcpy(d.boot, "other-start");
    d.end = base + 2;
    clock_alarms_again(&d);
    check("after reboot zone change keeps wall deadline", base + 2, d.end);
    at(base, 4000000);
    d = (struct clock_data){0};
    clock_timer_start(&d, 1000);
    at(base + 2, 4002300);
    real_ms += 200;
    clock_alarms_again(&d);
    check("already expired rebase rounds signed deadline", base + 1, d.end);
    at(base, 4000000);
    d = (struct clock_data){0};
    clock_timer_start(&d, 2020);
    real_ms += 900;
    boot_ms += 900;
    sample_gap = 200;
    clock_alarms_again(&d);
    sample_gap = 0;
    check("rebase with clock sample gap does not expire early", base + 3, d.end);
    d.timer = TIMER_PAUSED;
    d.left = 6789;
    at(base + 10000, 4001000);
    clock_alarms_again(&d);
    check("paused timer unaffected by wall change", 6789, clock_timer_left(&d));
}

static void zones(void)
{
    int64_t now = utc(2026, 3, 29, 0, 30, 0);
    at(now, 1000000);
    clock_zone("Europe/Berlin");
    struct clock_data d = alarm_data(7, 0, 127);
    check("Berlin spring day 07:00", utc(2026, 3, 29, 5, 0, 0), d.alarm[0].due);
    clock_timer_start(&d, 30000);
    clock_zone("America/New_York");
    clock_alarms_again(&d);
    check("change city to New York 07:00", utc(2026, 3, 29, 11, 0, 0), d.alarm[0].due);
    check("change city timer elapsed unchanged", 30000, clock_timer_left(&d));
    clock_zone("Europe/Berlin");
    clock_alarms_again(&d);
    check("change back to Berlin 07:00", utc(2026, 3, 29, 5, 0, 0), d.alarm[0].due);
    struct alarm a = { true, 7, 0, 127, 0 };
    check("Berlin autumn day 07:00", utc(2026, 10, 25, 6, 0, 0),
          clock_alarm_next(&a, utc(2026, 10, 24, 12, 0, 0)));

}

/* A daily alarm is armed before each change, then polled on both sides of
 * the clock change. UTC moves forward throughout; only local time jumps. */
static void daylight_alarms(void)
{
    clock_zone("Europe/Berlin");
    const int64_t spring = utc(2026, 3, 29, 1, 30, 0);
    const int64_t spring_start = utc(2026, 3, 29, 0, 30, 0);
    const int64_t spring_next = utc(2026, 3, 30, 0, 30, 0);
    int64_t when = -1;
    at(spring_start, 1000000);
    struct clock_data d = alarm_data(2, 30, 127);
    check("Berlin spring missing 02:30 due at 03:30", spring, d.alarm[0].due);
    at(utc(2026, 3, 29, 0, 59, 59), 2799000);
    check("Berlin spring before jump", 0, clock_take(&d, &when));
    at(utc(2026, 3, 29, 1, 0, 0), 2800000);
    check("Berlin spring after jump", 1800000, clock_next(&d));
    check("Berlin spring no ring at jump", 0, clock_take(&d, &when));
    at(spring - 1, 4599000);
    check("Berlin spring one second before due", 1000, clock_next(&d));
    check("Berlin spring no early ring", 0, clock_take(&d, &when));
    at(spring, 4600000);
    check("Berlin spring rings at 03:30", RING_ALARM, clock_take(&d, &when));
    check("Berlin spring ring date", spring, when);
    check("Berlin spring rings once", 0, clock_take(&d, &when));
    check("Berlin spring next day due", spring_next, d.alarm[0].due);
    at(spring_next, 1000000 + (spring_next - spring_start) * 1000);
    check("Berlin spring next day rings", RING_ALARM, clock_take(&d, &when));
    check("Berlin spring next day ring date", spring_next, when);
    check("Berlin spring next day once", 0, clock_take(&d, &when));

    const int64_t autumn_start = utc(2026, 10, 24, 12, 0, 0);
    const int64_t first = utc(2026, 10, 25, 0, 30, 0);
    const int64_t second = utc(2026, 10, 25, 1, 30, 0);
    const int64_t next = utc(2026, 10, 26, 1, 30, 0);
    at(autumn_start, 1000000);
    d = alarm_data(2, 30, 127);
    int64_t due = d.alarm[0].due;
    /* The policy requires one ring, not a particular choice of occurrence. */
    check("Berlin autumn valid occurrence", 1, due == first || due == second);
    const struct { const char *label; int64_t t; } polls[] = {
        {"before first 02:30", first - 1}, {"first 02:30", first},
        {"after first 02:30", first + 1}, {"before backward jump", second - 1801},
        {"after backward jump", second - 1800}, {"before repeated 02:30", second - 1},
        {"repeated 02:30", second}, {"after repeated 02:30", second + 1},
    };
    int rings = 0;
    for (size_t i = 0; i < sizeof(polls) / sizeof(*polls); i++) {
        char label[100];
        int64_t t = polls[i].t;
        at(t, 1000000 + (t - autumn_start) * 1000);
        int64_t target = t <= due ? due : next;
        snprintf(label, sizeof(label), "Berlin autumn %s remaining", polls[i].label);
        check(label, (target - t) * 1000, clock_next(&d));
        enum ring ring = clock_take(&d, &when);
        rings += ring == RING_ALARM;
        snprintf(label, sizeof(label), "Berlin autumn %s ring", polls[i].label);
        check(label, t == due ? RING_ALARM : 0, ring);
        if (t == due) {
            check("Berlin autumn ring date", due, when);
            check("Berlin autumn same instant once", 0, clock_take(&d, &when));
        }
    }
    check("Berlin autumn both occurrences total rings", 1, rings);
    check("Berlin autumn next day due", next, d.alarm[0].due);
    at(next - 1, 1000000 + (next - 1 - autumn_start) * 1000);
    check("Berlin autumn next day before", 0, clock_take(&d, &when));
    at(next, 1000000 + (next - autumn_start) * 1000);
    check("Berlin autumn next day rings", RING_ALARM, clock_take(&d, &when));
    check("Berlin autumn next day ring date", next, when);
    check("Berlin autumn next day once", 0, clock_take(&d, &when));
}

int main(void)
{
    clock_zone("UTC");
    puts("case\texpected\tactual\tresult");
    const struct { const char *name; int y, m, d, yy, mm, dd; } dates[] = {
        {"midnight",2026,12,27,2026,12,28}, {"month end",2027,1,31,2027,2,1},
        {"year end",2026,12,31,2027,1,1}, {"leap entry",2028,2,28,2028,2,29},
        {"leap exit",2028,2,29,2028,3,1}, {"nonleap February",2027,2,28,2027,3,1},
    };
    for (size_t i = 0; i < sizeof(dates)/sizeof(*dates); i++) {
        int64_t start = utc(dates[i].y,dates[i].m,dates[i].d,23,59,58);
        int64_t target = utc(dates[i].yy,dates[i].mm,dates[i].dd,0,0,0);
        alarm_cross(dates[i].name,start,target);
        timer_cross(dates[i].name,start);
    }
    walls();
    zones();
    daylight_alarms();
    printf("%d passed, %d failed\n", passed, failed);
    return failed != 0;
}
