/* SPDX-License-Identifier: GPL-2.0-or-later
 * The clock and its small waiting program read the same times from clock.tsv.
 * No time zone lookup is needed for a date that was set in the app. */
#ifndef CLOCK_EVENTS_H
#define CLOCK_EVENTS_H
#include "clock-data.h"
#include <string.h>

#define CLOCK_LIMIT 4102444800LL    /* the start of 2100 */

/* A whole decimal field after a tab. No valid time needs more than 13 digits. */
static inline int64_t clock_field(const char **at)
{
    const char *p = *at;
    if (*p != '\t' || p[1] < '0' || p[1] > '9')
        return -1;
    int64_t value = 0;
    while (*++p >= '0' && *p <= '9') {
        if (value >= CLOCK_LIMIT * 1000)
            return -1;
        value = value * 10 + *p - '0';
    }
    if (*p && *p != '\t')
        return -1;
    *at = p;
    return value;
}

static inline bool clock_event(struct clock_data *data, const char *line)
{
    if (!strncmp(line, "alarm\t", 6)) {
        line += 5;
        int64_t on = clock_field(&line), hour = clock_field(&line), minute = clock_field(&line);
        int64_t days = clock_field(&line), due = clock_field(&line);
        if (*line || data->alarms >= ALARMS || on < 0 || on > 1 || hour < 0 || hour >= 24 ||
            minute < 0 || minute >= 60 || days < 0 || days > 127 || due < 0)
            return false;
        data->alarm[data->alarms++] = (struct alarm){ on, hour, minute, days, due < CLOCK_LIMIT ? due : 0 };
    } else if (!strncmp(line, "timer\t", 6)) {
        const char *boot = line + 6;
        size_t size = strcspn(boot, " \t\r\n");
        line = boot + size;
        int64_t end = clock_field(&line), date = clock_field(&line);
        if (*line || !size || size >= sizeof(data->boot) || end < 0 || end >= CLOCK_LIMIT * 1000 ||
            date < 0 || date >= CLOCK_LIMIT)
            return false;
        memcpy(data->boot, boot, size);
        data->boot[size] = 0;
        data->end_boot = end;
        data->end = date;
        data->timer = TIMER_RUNS;
    } else if (!strncmp(line, "paused\t", 7)) {
        line += 6;
        int64_t left = clock_field(&line);
        if (*line || left <= 0 || left >= 2 * 360000000)
            return false;
        data->left = left;
        data->timer = TIMER_PAUSED;
    } else if (!strncmp(line, "snooze\t", 7)) {
        line += 6;
        int64_t due = clock_field(&line), count = clock_field(&line);
        if (*line || due < 0 || due >= CLOCK_LIMIT || count < 0 || count > SNOOZES)
            return false;
        data->snooze = due;
        data->snoozes = count;
    } else
        return false;
    return true;
}

static inline int64_t earliest_alarm(const struct clock_data *data)
{
    int64_t next = data->snooze;
    for (int i = 0; i < data->alarms; i++)
        if (data->alarm[i].on && data->alarm[i].due && (!next || data->alarm[i].due < next))
            next = data->alarm[i].due;
    return next;
}
#endif
