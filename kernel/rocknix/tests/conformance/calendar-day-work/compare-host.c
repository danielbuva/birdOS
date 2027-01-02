/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Calendar's ordinary month drawing only, independent constructed UTC dates. */
#define _GNU_SOURCE
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <string.h>
#include "bird-kit.h"

static unsigned total_formats, day_formats;
static bool measuring;
int __wrap_snprintf(char *out, size_t size, const char *format, ...)
{
    if (measuring) {
        total_formats++;
        if (strcmp(format, "%d") == 0)
            day_formats++;
    }
    va_list ap;
    va_start(ap, format);
    int n = vsnprintf(out, size, format, ap);
    va_end(ap);
    return n;
}

#define main clock_program_main
#include CLOCK_SOURCE
#undef main

static struct kit_event no_input(int timeout, void *arg)
{
    (void)timeout; (void)arg;
    return (struct kit_event){KIT_QUIT, 0};
}

int main(void)
{
    static const int dates[][2] = {
        {1970, 1}, {2000, 2}, {2001, 2}, {2099, 12},
        {2026, 1}, {2026, 2}, {2026, 3}, {2026, 4}, {2026, 5}, {2026, 6},
        {2026, 7}, {2026, 8}, {2026, 9}, {2026, 10}, {2026, 11}, {2026, 12},
        {2027, 1}, {2027, 2}, {2027, 3}, {2027, 4}, {2027, 5}, {2027, 6},
        {2027, 7}, {2027, 8}
    };
    assert(setenv("TZ", "UTC", 1) == 0);
    tzset();
    kit_open_inside(no_input, NULL);
    for (int monday = 0; monday < 2; monday++) {
        data.monday = monday;
        for (size_t i = 0; i < sizeof(dates) / sizeof(*dates); i++) {
            /* Exercise both today highlight and an ordinary different month. */
            struct tm today = { .tm_year = dates[i][0] - 1900,
                                .tm_mon = dates[i][1] - 1,
                                .tm_mday = (i % 2) ? 14 : 1, .tm_hour = 12 };
            if (!(i % 3))
                today.tm_mon = (today.tm_mon + 1) % 12;
            int month = (dates[i][0] - 1970) * 12 + dates[i][1] - 1;
            total_formats = day_formats = 0;
            measuring = true;
            month_draw(month, &today);
            measuring = false;
            assert(fwrite(kit_canvas(), sizeof(uint32_t), (size_t)KIT_W * KIT_H, stdout) == (size_t)KIT_W * KIT_H);
            fprintf(stderr, "%u %u\n", total_formats, day_formats);
        }
    }
    return 0;
}
