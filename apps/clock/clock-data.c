#define _GNU_SOURCE
#include "clock-events.h"
#include "wake.h"
#include "../kit/bird-read.h"
#include "../kit/bird-write.h"
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static const char *home(const char *name, char *path, size_t size)
{
    const char *base = getenv("HOME");
    snprintf(path, size, "%s/%s", base && *base ? base : "/tmp", name);
    return path;
}

int64_t clock_now(void)
{
    /* Use the same clock as clock_next(). Just after a timer fires, time()
     * can still give the preceding second. Then clock_take() misses the
     * alarm and a question on the screen has no timer left to wake it. */
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t);
    return t.tv_sec;
}

int64_t clock_boot_ms(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static void this_boot(char *out, size_t size)
{
    FILE *file = fopen("/proc/sys/kernel/random/boot_id", "re");
    *out = 0;
    if (!file)
        return;
    if (fgets(out, (int)size, file))
        out[strcspn(out, "\n")] = 0;
    fclose(file);
}

void clock_zone(const char *zone)
{
    char value[80];
    snprintf(value, sizeof(value), ":%s", zone);
    setenv("TZ", value, 1);
    tzset();
}

/* One line. False: it is not understood. */
static bool load_line(struct clock_data *data, const char *line)
{
    char zone[64];
    int a, end = 0;
    int64_t when;
    if (clock_event(data, line))
        return true;
    if (sscanf(line, "zone\t%63[A-Za-z0-9_+/-]%n", zone, &end) == 1 && !line[end] && !strstr(zone, ".."))
        strcpy(data->zone, zone);
    else if (sscanf(line, "hours\t%d", &a) == 1)
        data->twelve = a == 12;
    else if (sscanf(line, "week\t%d", &a) == 1)
        data->monday = a == 1;
    else if (sscanf(line, "sound\t%d", &a) == 1)
        data->sound = a;
    else if (sscanf(line, "length\t%d", &a) == 1 && a > 0 && a < 360000)
        data->length = a;
    else if (sscanf(line, "missed\t%d\t%" SCNd64, &a, &when) == 2 && data->misses < MISSED &&
             (a == RING_ALARM || a == RING_TIMER) && when >= 0 && when < CLOCK_LIMIT)
        data->missed[data->misses++] = (struct missed){ a, when };
    else
        return false;
    return true;
}

void clock_load(struct clock_data *data)
{
    char path[512], line[256];
    *data = (struct clock_data){ .zone = "UTC", .length = 300 };
    FILE *file = bird_read(home("clock.tsv", path, sizeof(path)));
    if (!file && errno != ENOENT)
        exit(1);                /* Leave unreadable settings alone. */
    if (file) {
        struct bird_lines in = { file, 1 << 20, false };
        bool first = true;
        for (; bird_line(&in, line, sizeof(line)); first = false)
            if (!(first && !strcmp(line, "bird-clock 1")) && !load_line(data, line))
                data->damaged = true;
        if (ferror(file))
            exit(1);
        data->damaged |= in.damaged;
        fclose(file);
    }
    clock_zone(data->zone);
    for (int i = 0; i < data->alarms; i++)
        if (data->alarm[i].on && !data->alarm[i].due)
            data->alarm[i].due = clock_alarm_next(&data->alarm[i], clock_now());
}

/* A new file beside the old one, on the card, then in its place. */
static bool replace(const char *name, const char *text)
{
    char path[512], fresh[520];
    home(name, path, sizeof(path));
    snprintf(fresh, sizeof(fresh), "%s.new", path);
    int fd = bird_output(fresh, O_TRUNC, 0600);
    if (fd < 0)
        return false;
    size_t length = strlen(text);
    bool ok = write(fd, text, length) == (ssize_t)length && !fsync(fd);
    ok = !close(fd) && ok && !rename(fresh, path);
    if (!ok) {
        unlink(fresh);
        return false;
    }
    return bird_keep_synced(path);
}

/* An earlier version of the clock also reads times from the hook file. */
static bool waiting_note(const struct clock_data *data, int64_t alarm)
{
    char text[160];
    int n = snprintf(text, sizeof(text), "bird-wait 1\n");
    if (alarm)
        n += snprintf(text + n, sizeof(text) - n, "real %" PRId64 "\n", alarm);
    if (data->timer == TIMER_RUNS)
        snprintf(text + n, sizeof(text) - n, "boot %s %" PRId64 " %" PRId64 "\n",
                 data->boot, data->end_boot, data->end);
    return replace("waiting", text);
}

static bool refused;            /* the chip didn't take the last time */

bool clock_wakes(void)
{
    return !refused && !access(wake_path(), W_OK);
}

bool clock_save(const struct clock_data *data)
{
    char text[2048], path[512];
    int n = snprintf(text, sizeof(text), "bird-clock 1\nzone\t%s\nhours\t%d\nsound\t%d\nlength\t%d\n",
                     data->zone, data->twelve ? 12 : 24, data->sound, data->length);
    if (data->monday)
        n += snprintf(text + n, sizeof(text) - n, "week\t1\n");
#define ADD(...) n += snprintf(text + n, sizeof(text) - n, __VA_ARGS__)
    for (int i = 0; i < data->alarms; i++) {
        const struct alarm *a = &data->alarm[i];
        ADD("alarm\t%d\t%d\t%d\t%d\t%" PRId64 "\n", a->on, a->hour, a->minute, a->days, a->due);
    }
    if (data->timer == TIMER_RUNS)
        ADD("timer\t%s\t%" PRId64 "\t%" PRId64 "\n", data->boot, data->end_boot, data->end);
    if (data->timer == TIMER_PAUSED)
        ADD("paused\t%" PRId64 "\n", data->left);
    if (data->snooze)
        ADD("snooze\t%" PRId64 "\t%d\n", data->snooze, data->snoozes);
    for (int i = 0; i < data->misses; i++)
        ADD("missed\t%d\t%" PRId64 "\n", data->missed[i].what, data->missed[i].when);
#undef ADD
    if (data->damaged && !bird_keep_damaged(home("clock.tsv", path, sizeof(path))))
        return false;

    /* A power cut may leave a hook with nothing to do. It must never leave
     * an alarm that no one will start. Keep the hook until a pause is safe. */
    int64_t alarm = earliest_alarm(data);
    bool active = alarm || data->timer == TIMER_RUNS;
    home("waiting", path, sizeof(path));
    bool first = active && access(path, F_OK);
    if (first && (errno != ENOENT || !waiting_note(data, alarm)))
        return false;
    if (!replace("clock.tsv", text))
        return false;          /* clock-wait sets the chip from what the file holds */
    refused = !wake_set(clock_next(data));
    if (active)
        return first || waiting_note(data, alarm);
    if (unlink(path))
        return errno == ENOENT;
    return bird_keep_synced(path);
}

unsigned long clock_saved_as(void)
{
    char path[512];
    struct stat st;
    return stat(home("clock.tsv", path, sizeof(path)), &st) ? 0 :
           (unsigned long)st.st_ino * 1000003UL + (unsigned long)st.st_mtim.tv_nsec +
           (unsigned long)st.st_mtim.tv_sec;
}

int64_t clock_alarm_next(const struct alarm *alarm, int64_t now)
{
    time_t t = now;
    struct tm today;
    localtime_r(&t, &today);
    for (int day = 0; day < 9; day++) {
        struct tm at = { .tm_year = today.tm_year, .tm_mon = today.tm_mon,
                         .tm_mday = today.tm_mday + day, .tm_hour = alarm->hour,
                         .tm_min = alarm->minute, .tm_isdst = -1 };
        time_t due = mktime(&at);
        if (due > now && (!alarm->days || alarm->days & 1 << at.tm_wday))
            return due;
    }
    return 0;
}

static inline __attribute__((always_inline)) bool timer_this_boot(const struct clock_data *data)
{
    static char boot[40];
    if (!*boot)
        this_boot(boot, sizeof(boot));
    return !strcmp(boot, data->boot);
}

/* The restart date is kept in whole seconds. Round the absolute time up,
 * including the wall clock's fraction, so a restart never rings early.
 * Splitting ms first also keeps the fractional arithmetic bounded. */
static int64_t timer_date(const struct timespec *now, int64_t ms)
{
    int64_t part = now->tv_nsec + ms % 1000 * 1000000;
    return (int64_t)now->tv_sec + ms / 1000 + (part > 0 ? (part + 999999999) / 1000000000 : 0);
}

void clock_alarms_again(struct clock_data *data)
{
    struct timespec now;
    /* After a restart the existing wall deadline is already the only one.
     * Sample the remaining time first so time spent choosing alarms can't
     * pull the remembered wall deadline earlier. */
    bool rebase = data->timer == TIMER_RUNS && timer_this_boot(data);
    int64_t left = rebase ? data->end_boot - clock_boot_ms() : 0;
    clock_gettime(CLOCK_REALTIME, &now);
    for (int i = 0; i < data->alarms; i++)
        data->alarm[i].due = data->alarm[i].on ? clock_alarm_next(&data->alarm[i], now.tv_sec) : 0;
    if (rebase)
        data->end = timer_date(&now, left);
}

void clock_timer_start(struct clock_data *data, int64_t ms)
{
    struct timespec now;
    data->timer = TIMER_RUNS;
    this_boot(data->boot, sizeof(data->boot));
    data->end_boot = clock_boot_ms() + ms;
    clock_gettime(CLOCK_REALTIME, &now);
    data->end = timer_date(&now, ms);
}

int64_t clock_timer_left(const struct clock_data *data)
{
    if (data->timer == TIMER_PAUSED)
        return data->left;
    if (data->timer != TIMER_RUNS)
        return 0;
    /* Within one start, setting the clock doesn't move a timer. */
    return timer_this_boot(data) ? data->end_boot - clock_boot_ms()
                                 : (data->end - clock_now()) * 1000;
}

int64_t clock_next(const struct clock_data *data)
{
    int64_t alarm = earliest_alarm(data), next = -1;
    if (alarm) {
        struct timespec t;
        clock_gettime(CLOCK_REALTIME, &t);
        next = alarm * 1000 - ((int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000);
        next = next < 0 ? 0 : next;
    }
    if (data->timer == TIMER_RUNS) {
        int64_t left = clock_timer_left(data);
        left = left < 0 ? 0 : left;
        if (next < 0 || left < next)
            next = left;
    }
    return next;
}

void clock_miss(struct clock_data *data, enum ring what, int64_t when)
{
    if (data->misses == MISSED) {
        memmove(data->missed, data->missed + 1, sizeof(data->missed[0]) * (MISSED - 1));
        data->misses--;
    }
    data->missed[data->misses++] = (struct missed){ what, when };
}

enum ring clock_take(struct clock_data *data, int64_t *when)
{
    int64_t now = clock_now();
    enum ring ring = 0;
    if (data->timer == TIMER_RUNS && clock_timer_left(data) <= 0) {
        int64_t end = now + clock_timer_left(data) / 1000;
        data->timer = TIMER_IDLE;
        if (now - end > LATE)
            clock_miss(data, RING_TIMER, end);
        else {
            ring = RING_TIMER;
            *when = end;
        }
    }
    if (data->snooze && data->snooze <= now) {
        if (now - data->snooze > LATE) {
            clock_miss(data, RING_ALARM, data->snooze);
            data->snoozes = 0;
        } else {
            ring = RING_ALARM;
            *when = data->snooze;
        }
        data->snooze = 0;
    }
    for (int i = 0; i < data->alarms; i++) {
        struct alarm *a = &data->alarm[i];
        if (!a->on || !a->due || a->due > now)
            continue;
        if (now - a->due > LATE)
            clock_miss(data, RING_ALARM, a->due);
        else {
            /* A fresh alarm replaces what was left of an older one. */
            ring = RING_ALARM;
            *when = a->due;
            data->snooze = data->snoozes = 0;
        }
        a->on = a->days != 0;
        a->due = a->on ? clock_alarm_next(a, now) : 0;
    }
    return ring;
}

void clock_text(const struct clock_data *data, char *out, int size, int hour, int minute)
{
    if (data->twelve)
        snprintf(out, size, "%d:%02d %s", hour % 12 ? hour % 12 : 12, minute, hour < 12 ? "AM" : "PM");
    else
        snprintf(out, size, "%02d:%02d", hour, minute);
}
