/* Clock, alarms, timer and stopwatch (apps/clock/README.md).
 *
 * clock [clock|alarm|timer|stopwatch]   that page first
 * clock ring                            started by clock-wait: no screen, only sound */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/rtc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>
#include "../kit/bird-kit-layout.h"
#include "../kit/bird-write.h"
#include "clock-data.h"
#include "ring.h"
#include "zones.h"

#define COUNT(a) ((int)(sizeof(a) / sizeof(*(a))))
#define DIGITS_Y 150
#define CENTER_DIGITS_Y(scale) ((KIT_H - 7 * (scale)) / 2)
#define BODY_Y ((KIT_H - 480) / 2)

enum page { CLOCK, ALARM, TIMER, STOPWATCH, PAGES };
static const char *const names[] = { "CLOCK", "ALARM", "TIMER", "STOPWATCH" };
static const char *const day_names[] = { "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT" };
static const char *const month_names[] = { "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST",
    "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER" };
static struct clock_data data;
static unsigned long saved_as;
static bool quit;
static struct pollfd due = { -1, POLLIN, 0 };
static pid_t sound;             /* already ringing, the screen follows */

static void due_now(void *unused);

static void due_arm(void)
{
    int64_t ms = clock_next(&data);
    struct itimerspec in = { 0 };
    if (ms < 0) {
        if (due.fd >= 0) {
            kit_watch(NULL, 0, NULL, NULL);
            close(due.fd);
            due.fd = -1;
        }
        return;
    }
    if (due.fd < 0) {
        due.fd = timerfd_create(CLOCK_BOOTTIME, TFD_CLOEXEC | TFD_NONBLOCK);
        if (due.fd < 0)
            exit(1);            /* Show the app error instead of missing the timer. */
        kit_watch(&due, 1, due_now, NULL);
    }
    in.it_value = (struct timespec){ ms / 1000, ms % 1000 * 1000000 + 1 };
    if (timerfd_settime(due.fd, 0, &in, NULL))
        exit(1);
}

/* clock-wait may have rung, and saved, while standby had this program frozen. */
static bool saved_elsewhere(void)
{
    if (saved_as == clock_saved_as())
        return false;
    clock_load(&data);
    saved_as = clock_saved_as();
    due_arm();
    return true;
}

/* Something is due, also in the middle of a list or a question. The sound starts at
 * once, and page_wait() brings its screen. */
static void due_now(void *unused)
{
    uint64_t times;
    (void)unused;
    (void)!read(due.fd, &times, sizeof(times));
    struct clock_data copy;
    int64_t when;
    if (saved_elsewhere()) {
        kit_post();             /* Wake a page with no tick of its own. */
        return;
    }
    if (clock_next(&data)) {
        due_arm();
        return;
    }
    copy = data;
    enum ring what = clock_take(&copy, &when);
    if (what && !sound)
        sound = sound_start(data.sound, what == RING_TIMER);
    kit_post();
}

static void save(void)
{
    kit_show();                 /* the answer to a button first, then the card */
    /* A question can move or delete the ringing alarm. With nothing else due,
     * page_wait() will have no ringing screen to stop its sound. */
    if (sound && clock_next(&data) != 0) {
        sound_stop(sound);
        sound = 0;
    }
    bool saved = clock_save(&data);
    saved_as = clock_saved_as();
    due_arm();
    if (!saved)
        kit_message("NOT SAVED", "Couldn't save your changes. Open Clock again to check your alarms and timer.");
}

/* ---- Big digits: only the ones that changed are drawn ---- */

struct digits {
    int y, scale;
    char shown[16];
};

static void digits_draw(struct digits *d, const char *text, uint32_t color)
{
#if KIT_NARROW
    int length = (int)strlen(text), scale = d->scale;
    /* Long elapsed times gain hours and more digits. On the narrower screen,
     * use one uniform smaller scale for the whole band, never squeeze glyphs. */
    if (length && length * 6 * scale > KIT_W)
        scale = KIT_W / (6 * length);
    int step = 6 * scale, x = (KIT_W - length * step + scale) / 2;
    int y = d->y + (7 * (d->scale - scale)) / 2;
#else
    int step = 6 * d->scale, length = (int)strlen(text), x = (KIT_W - length * step + d->scale) / 2;
#endif
    bool all = strlen(d->shown) != (size_t)length;
    /* A page starts blank. Only a change of width needs to erase the whole line. */
    if (all && *d->shown)
        kit_fill(0, d->y, KIT_W, 7 * d->scale, KIT_BACK);
    for (int i = 0; i < length; i++)
        if (all || d->shown[i] != text[i]) {
            char one[2] = { text[i], 0 };
#if KIT_NARROW
            if (!all)
                kit_fill(x + i * step, y, step, 7 * scale, KIT_BACK);
            kit_text(x + i * step, y, scale, color, one);
#else
            if (!all)
                kit_fill(x + i * step, d->y, step, 7 * d->scale, KIT_BACK);
            kit_text(x + i * step, d->y, d->scale, color, one);
#endif
        }
    /* The drawing loop already knows the text length. Keep the same
     * bounded cache without a formatted copy on every clock tick. */
    size_t copied = length < (int)sizeof(d->shown) ? (size_t)length : sizeof(d->shown) - 1;
    memcpy(d->shown, text, copied);
    d->shown[copied] = 0;
}

/* ---- Setting numbers: left and right choose, up and down change ---- */

struct field {
    int value, first, last, width;      /* width in digits, 0 is a day of the week */
    const char *after;
};

static inline void field_number(const struct field *f, bool active, int x, int y, int scale)
{
    char text[16];
    snprintf(text, sizeof(text), "%0*d", f->width, f->value);
    kit_text(x, y, scale, active ? KIT_ACTIVE : KIT_TEXT, text);
}

static inline void field_arrows(int center, int y, int scale)
{
    for (int row = 0; row < 10; row++) {
        kit_fill(center - row, y - 28 + row, 2 * row + 1, 1, KIT_ACTIVE);
        kit_fill(center - row, y + 7 * scale + 27 - row, 2 * row + 1, 1, KIT_ACTIVE);
    }
}

static inline void field_draw(const struct field *f, bool active, int x, int y, int scale)
{
    field_number(f, active, x, y, scale);
    if (active)
        field_arrows(x + (f->width * 6 * scale - scale) / 2, y, scale);
    kit_text(x + f->width * 6 * scale, y, scale, KIT_QUIET, f->after);
}

static void fields_draw(const struct field *f, int count, int at, int y, int scale)
{
    int step = 6 * scale, all = 0, x;
    for (int i = 0; i < count; i++)
        all += (f[i].width + (int)strlen(f[i].after)) * step;
    x = (KIT_W - all + scale) / 2;
    kit_fill(0, y - 34, KIT_W, 9 * scale + 68, KIT_BACK);
    for (int i = 0; i < count; i++) {
        field_draw(&f[i], i == at, x, y, scale);
        x += (f[i].width + (int)strlen(f[i].after)) * step;
    }
}

/* Date/time editors: only one number changes, or the highlight moves.
 * Their fixed-width numeric fields and separators occupy disjoint cells. */
static void fields_redraw(const struct field *f, int count, int at, int was)
{
    const int y = 190, scale = 9, step = 6 * scale;
    int all = 0;
    for (int i = 0; i < count; i++)
        all += (f[i].width + (int)strlen(f[i].after)) * step;
    int x = (KIT_W - all + scale) / 2;
    for (int i = 0; i < count; i++) {
        int width = (f[i].width + (int)strlen(f[i].after)) * step;
        if (i == was || i == at) {
            int digits = f[i].width * step;
            /* A move only recolors the same digits. Clear their cells
             * when an edit can leave old strokes behind. */
            if (was == at)
                kit_fill(x, y, digits, 7 * scale, KIT_BACK);
            field_number(&f[i], i == at, x, y, scale);
            if (was != at) {
                int center = x + (digits - scale) / 2;
                if (i == was) {
                    kit_fill(center - 9, y - 28, 19, 10, KIT_BACK);
                    kit_fill(center - 9, y + 7 * scale + 18, 19, 10, KIT_BACK);
                } else
                    field_arrows(center, y, scale);
            }
        }
        x += width;
    }
}

/* True if the event was for the fields. */
static bool fields_event(struct field *f, int count, int *at, struct kit_event e)
{
    if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
        return false;
    if (e.code == KIT_LEFT || e.code == KIT_RIGHT) {
        *at = (*at + (e.code == KIT_LEFT ? count - 1 : 1)) % count;
        return true;
    }
    if (e.code != KIT_UP && e.code != KIT_DOWN)
        return false;
    struct field *now = &f[*at];
    int size = now->last - now->first + 1, by = e.code == KIT_UP ? 1 : size - 1;
    now->value = now->first + (now->value - now->first + by) % size;
    return true;
}

static void fields_move(struct field *f, int count, int *at, struct kit_event e)
{
    int was = *at;
    /* A date from the clock can be beyond the editor's supported year.
     * Keep full repaint if its initial number might exceed its cell. */
    bool fixed = f[0].value <= f[0].last;
    if (fields_event(f, count, at, e) && fixed)
        fields_redraw(f, count, *at, was);
    else
        fields_draw(f, count, *at, 190, 9);
}

/* A question with numbers. False: B. */
static bool ask_numbers(const char *title, const char *note, struct field *f, int count)
{
    int at = 0;
    kit_page(title);
    kit_status(note);
    kit_help("A SAVE   B CANCEL   DPAD CHANGE");
    fields_draw(f, count, at, 190, 9);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) {
            quit = true;
            return false;
        }
        if (e.type == KIT_PRESS && e.code == KIT_A)
            return true;
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return false;
        fields_move(f, count, &at, e);
    }
}

/* ---- Ringing while the clock is open ---- */

static void ring_here(enum ring what, int64_t when)
{
    char text[32], at[16];
    time_t t = when;
    struct tm tm;
    localtime_r(&t, &tm);
    clock_text(&data, at, sizeof(at), tm.tm_hour, tm.tm_min);
    kit_light();
    kit_page(what == RING_ALARM ? "ALARM" : "TIMER");
    if (what == RING_ALARM)
        kit_text_center(DIGITS_Y, data.twelve ? 12 : 16, KIT_ACTIVE, at);
    else {
        kit_text_center(DIGITS_Y, 12, KIT_ACTIVE, "DONE");
        snprintf(text, sizeof(text), kit_word("AT %s"), at);
        kit_text_center(DIGITS_Y + 140, 3, KIT_TEXT, text);
    }
    kit_help(what == RING_ALARM ? "A STOP   X SNOOZE 9 MINUTES" : "A STOP");
    if (!sound)
        sound = sound_start(data.sound, what == RING_TIMER);
    int64_t end = kit_now() + (what == RING_ALARM ? 300000 : 120000);
    bool later = false, answered = false;
    while (!answered && kit_now() < end) {
        struct kit_event e = kit_wait_press((int)(end - kit_now()));
        if (e.type == KIT_QUIT) {
            quit = answered = true;
        } else if (e.type == KIT_PRESS && (e.code == KIT_A || e.code == KIT_B || e.code == KIT_START))
            answered = true;
        else if (e.type == KIT_PRESS && e.code == KIT_X && what == RING_ALARM)
            answered = later = true;
    }
    sound_stop(sound);
    sound = 0;
    if (what == RING_ALARM && (later || (!answered && data.snoozes < SNOOZES))) {
        data.snoozes = later ? 0 : data.snoozes + 1;
        data.snooze = clock_now() + SNOOZE;
    } else {
        data.snoozes = 0;
        if (!answered)
            clock_miss(&data, what, when);
    }
    save();
}

/* Every page waits through this. True: draw the page again. */
static bool page_wait(int limit, struct kit_event *event)
{
    unsigned long before = saved_as;
    /* A question may have taken the note that something is due. */
    *event = clock_next(&data) ? kit_wait_press(limit) : (struct kit_event){ KIT_TIME, 0 };
    if (event->type == KIT_QUIT) {
        quit = true;
        return false;
    }
    /* due_now may already have loaded the change during this wait. */
    bool again = saved_elsewhere() || before != saved_as;
    if (!clock_next(&data)) {
        int64_t when;
        int misses = data.misses;
        enum ring what = clock_take(&data, &when);
        if (what)
            ring_here(what, when);
        else if (misses != data.misses || clock_next(&data))
            save();
        event->type = KIT_TIME;
        return true;
    }
    return again;
}

/* L1 and R1 turn the page, B leaves. */
static bool turn(struct kit_event e, enum page *page)
{
    if (e.type != KIT_PRESS)
        return false;
    if (e.code == KIT_B || e.code == KIT_MENU)
        quit = true;
    else if (e.code == KIT_L1)
        *page = (*page + PAGES - 1) % PAGES;
    else if (e.code == KIT_R1)
        *page = (*page + 1) % PAGES;
    else
        return false;
    return true;
}

static void head(enum page page)
{
    kit_page("");
    /* Measure each translated label once. Keep room on both sides of the
     * selection, even when the last page is the one in front. */
    int width[PAGES], total = 0;
    for (int i = 0; i < PAGES; i++) {
        width[i] = kit_text_width(names[i], 1);
        total += width[i];
    }
    int room = KIT_W - 2 * 66;
    int scale = 3 * total + 24 * (PAGES - 1) <= room ? 3 : 2;
    int gap = (room - scale * total) / (PAGES - 1);
    if (scale == 3 && gap > 36)
        gap = 36;
    int x = 66;
    for (int i = 0; i < PAGES; i++) {
        int w = width[i] * scale;
        if (i == (int)page)
            kit_fill(x - 10, 18, w + 18, 46, KIT_PANEL);
        kit_text(x, scale == 3 ? 26 : 31, scale, i == (int)page ? KIT_TEXT : KIT_QUIET, names[i]);
        x += w + gap;
    }
}

/* ---- Clock ---- */

static bool set_time(time_t when)
{
    struct timespec now = { .tv_sec = when };
    if (clock_settime(CLOCK_REALTIME, &now))
        return false;
    struct tm utc;
    gmtime_r(&when, &utc);
    struct rtc_time chip = { utc.tm_sec, utc.tm_min, utc.tm_hour, utc.tm_mday, utc.tm_mon, utc.tm_year, 0, 0, 0 };
    int fd = open("/dev/rtc0", O_RDWR | O_CLOEXEC);
    bool ok = fd >= 0 && !ioctl(fd, RTC_SET_TIME, &chip);
    if (fd >= 0)
        close(fd);
    return ok;
}

static void ask_time(void)
{
    time_t now = clock_now();
    struct tm tm;
    localtime_r(&now, &tm);
    int year = tm.tm_year + 1900;
    struct field f[] = { { year < 2026 ? 2026 : year, 2026, 2099, 4, "-" }, { tm.tm_mon + 1, 1, 12, 2, "-" },
                         { tm.tm_mday, 1, 31, 2, "" } };
    if (!ask_numbers("DATE", "YEAR, MONTH, DAY", f, 3))
        return;
    now = clock_now();
    localtime_r(&now, &tm);
    struct field t[] = { { tm.tm_hour, 0, 23, 2, ":" }, { tm.tm_min, 0, 59, 2, "" } };
    if (!ask_numbers("TIME", "HOURS FROM 00 TO 23", t, 2))
        return;
    struct tm wanted = { .tm_year = f[0].value - 1900, .tm_mon = f[1].value - 1, .tm_mday = f[2].value,
                         .tm_hour = t[0].value, .tm_min = t[1].value, .tm_isdst = -1 };
    time_t when = mktime(&wanted);
    if (wanted.tm_mday != f[2].value) {
        kit_message("NO SUCH DAY", "That month doesn't have that day. Nothing was changed.");
        return;
    }
    if (!set_time(when))
        kit_message("NOT SAVED", "The clock didn't save the time. It may be wrong after a restart.");
    clock_alarms_again(&data);
    save();
}

static void ask_zone(void)
{
    const char *part[16], *city[COUNT(zones)];
    int parts = 0, cities = 0, at[COUNT(zones)];
    for (int i = 0; i < COUNT(zones); i++)
        if (!parts || strcmp(part[parts - 1], zones[i].part))
            part[parts++] = zones[i].part;
    int p = kit_choose("WHERE ARE YOU?", part, parts);
    if (p < 0)
        return;
    for (int i = 0; i < COUNT(zones); i++)
        if (!strcmp(zones[i].part, part[p])) {
            at[cities] = i;
            city[cities++] = zones[i].city;
        }
    int c = cities == 1 ? 0 : kit_choose("A CITY IN YOUR TIME ZONE", city, cities);
    if (c < 0)
        return;
    snprintf(data.zone, sizeof(data.zone), "%s", zones[at[c]].zone);
    clock_zone(data.zone);
    clock_alarms_again(&data);
    save();
}

static void clock_menu(void)
{
    static const char *const sounds[] = { "SOUND: BELL", "SOUND: BEEP", "SOUND: VIBRATION ONLY" };
    int kind = data.sound >= 0 && data.sound < SOUNDS ? data.sound : 0;
    const char *items[] = { "CITY", "DATE AND TIME", data.twelve ? "24-HOUR CLOCK: OFF" : "24-HOUR CLOCK: ON",
                            sounds[kind] };
    switch (kit_choose("CHANGE", items, COUNT(items))) {
    case 0: ask_zone(); break;
    case 1: ask_time(); break;
    case 2: data.twelve = !data.twelve; save(); break;
    case 3: {
        data.sound = (kind + 1) % SOUNDS;
        save();
        kit_status("SOUND PREVIEW");
        pid_t heard = sound_start(data.sound, false);
        kit_wait_press(2500);
        sound_stop(heard);
        break;
    }
    }
}

static const char *zone_city(void)
{
    if (!strcmp(data.zone, "UTC"))
        return data.zone;
    for (int i = 0; i < COUNT(zones); i++)
        if (!strcmp(zones[i].zone, data.zone))
            return zones[i].city;
    return data.zone;
}

static void when_text(char *out, int size, int64_t when)
{
    char at[16];
    time_t t = when;
    struct tm tm;
    localtime_r(&t, &tm);
    clock_text(&data, at, sizeof(at), tm.tm_hour, tm.tm_min);
    snprintf(out, size, "%s %s", day_names[tm.tm_wday], at);
}

/* A tick only changes the digits. A new alarm opens the page again. */
static void clock_status(bool freshly_cleared)
{
    char text[96] = "", at[24];
    int64_t alarm = data.snooze;
    for (int i = 0; i < data.alarms; i++)
        if (data.alarm[i].on && (!alarm || data.alarm[i].due < alarm))
            alarm = data.alarm[i].due;
    if (data.misses) {
        when_text(at, sizeof(at), data.missed[data.misses - 1].when);
        snprintf(text, sizeof(text), kit_word("MISSED: %s, %s   Y OK"),
                 data.missed[data.misses - 1].what == RING_ALARM ? "ALARM" : "TIMER", at);
    } else if (alarm) {
        when_text(at, sizeof(at), alarm);
        snprintf(text, sizeof(text), kit_word("NEXT ALARM: %s"), at);
    }
    /* The first page is already blank here; later dismissals must erase
     * any old status even when the new text is empty. */
    if (!freshly_cleared || *text)
        kit_status(text);
}

static void clock_page(enum page *page)
{
    struct digits time_digits = { .y = CENTER_DIGITS_Y(data.twelve ? 9 : 13), .scale = data.twelve ? 9 : 13 };
    int day = -1;
    bool hidden = false;        /* only the time, until any button */
    head(CLOCK);
    kit_help("A CHANGE   X HIDE   L1 R1 ALARM, TIMER   B BACK");
    clock_status(true);
    while (!quit) {
        struct timespec now;
        clock_gettime(CLOCK_REALTIME, &now);
        struct tm tm;
        localtime_r(&now.tv_sec, &tm);
        char text[96], at[24];
        clock_text(&data, at, sizeof(at), tm.tm_hour, tm.tm_min);
        if (data.twelve)
            snprintf(text, sizeof(text), "%.*s:%02d%s", (int)strcspn(at, " "), at, tm.tm_sec, strchr(at, ' '));
        else
            snprintf(text, sizeof(text), "%s:%02d", at, tm.tm_sec);
        digits_draw(&time_digits, text, KIT_TEXT);
        if (!hidden && day != tm.tm_mday) {
            static const char *const days[] = { "SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY",
                "SATURDAY" };
            if (day != -1)
                kit_fill(0, 300 + BODY_Y, KIT_W, 80, KIT_BACK);
            day = tm.tm_mday;
            snprintf(text, sizeof(text), "%s, %s %d", days[tm.tm_wday], month_names[tm.tm_mon], tm.tm_mday);
            kit_text_center(306 + BODY_Y, 3, KIT_TEXT, text);
            snprintf(text, sizeof(text), kit_word("%s TIME"), zone_city());
            kit_text_center(348 + BODY_Y, 2, KIT_QUIET, text);
        }
        struct kit_event e;
        clock_gettime(CLOCK_REALTIME, &now);
        if (page_wait(1001 - (int)(now.tv_nsec / 1000000), &e))
            return;             /* something rang: its screen is gone, draw all again */
        if (hidden) {
            if (e.type == KIT_PRESS)
                return;         /* the press only brings the page back */
            continue;
        }
        if (turn(e, page))
            return;
        if (e.type == KIT_PRESS && e.code == KIT_X) {
            hidden = true;
            kit_fill(0, 0, KIT_W, KIT_H, KIT_BACK);
            time_digits.shown[0] = 0;
        }
        if (e.type == KIT_PRESS && e.code == KIT_A) {
            clock_menu();
            return;
        }
        if (e.type == KIT_PRESS && e.code == KIT_Y && data.misses) {
            data.misses = 0;
            save();
            clock_status(false);
        }
    }
}

/* ---- Alarms ---- */

static const char *alarm_label(void *unused, int row)
{
    static char text[64];
    (void)unused;
    if (row == data.alarms)
        return data.alarms == ALARMS ? NULL : "NEW ALARM";
    const struct alarm *a = &data.alarm[row];
    char at[16];
    clock_text(&data, at, sizeof(at), a->hour, a->minute);
    int n = snprintf(text, sizeof(text), "%-8s  ", at);
    if (!a->days)
        snprintf(text + n, sizeof(text) - n, "%s", kit_word("ONCE"));
    else if (a->days == 127)
        snprintf(text + n, sizeof(text) - n, "%s", kit_word("EVERY DAY"));
    else if (a->days == 0x3e)
        snprintf(text + n, sizeof(text) - n, "%s", kit_word("WEEKDAYS"));
    else if (a->days == 0x41)
        snprintf(text + n, sizeof(text) - n, "%s", kit_word("WEEKEND"));
    else
        for (int i = 1; i < 8; i++)
            if (a->days & 1 << i % 7)
                n += snprintf(text + n, sizeof(text) - n, "%.2s ", day_names[i % 7]);
    return text;
}

static const char *alarm_value(void *unused, int row)
{
    (void)unused;
    return row == data.alarms ? NULL : data.alarm[row].on ? "ON" : "OFF";
}

/* 1 saved, 0 left, -1 delete */
static int alarm_edit(struct alarm *alarm, bool fresh)
{
    struct field f[] = { { alarm->hour, 0, 23, 2, ":" }, { alarm->minute, 0, 59, 2, "" } };
    int days = alarm->days, at = 0;
    kit_page(fresh ? "NEW ALARM" : "ALARM");
    kit_help(fresh ? "A SAVE   B CANCEL   DPAD CHANGE" : "A SAVE   B CANCEL   Y DELETE");
    for (;;) {
        fields_draw(f, 2, at < 2 ? at : -1, 130 + BODY_Y, 12);
        for (int i = 0; i < 7; i++) {
            int day = (i + 1) % 7, x = 64 + (KIT_W - 720) / 2 + i * 86;
            bool on = days & 1 << day;
            kit_fill(x - 4, 296 + BODY_Y, 82, 52, at == i + 2 ? KIT_ACTIVE : KIT_BACK);
            kit_fill(x, 300 + BODY_Y, 74, 44, on ? KIT_GOOD : KIT_PANEL);
            kit_text(x + 10, 309 + BODY_Y, 3, on ? KIT_BACK : KIT_QUIET, day_names[day]);
        }
        kit_status(at < 2 ? days ? "RINGS ON THE DAYS IN GREEN" : "RINGS ONCE. PRESS RIGHT TO CHOOSE DAYS"
                          : "UP OR DOWN TURNS A DAY ON OR OFF");
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT) {
            quit = true;
            return 0;
        }
        if (e.type == KIT_PRESS && e.code == KIT_A) {
            *alarm = (struct alarm){ true, f[0].value, f[1].value, days, 0 };
            alarm->due = clock_alarm_next(alarm, clock_now());
            return 1;
        }
        if (e.type == KIT_PRESS && e.code == KIT_B)
            return 0;
        if (e.type == KIT_PRESS && e.code == KIT_Y && !fresh &&
            kit_confirm("DELETE", "Delete this alarm?", "DELETE", "KEEP"))
            return -1;
        if (e.code == KIT_LEFT || e.code == KIT_RIGHT)
            at = (at + (e.code == KIT_LEFT ? 8 : 1)) % 9;
        else if (at < 2)
            fields_event(f, 2, &at, e);
        else if (e.type == KIT_PRESS && (e.code == KIT_UP || e.code == KIT_DOWN))
            days ^= 1 << (at - 1) % 7;
    }
}

static void alarm_page(enum page *page)
{
    static int row;
    struct kit_list list = { .count = data.alarms + (data.alarms < ALARMS), .selected = row,
                             .label = alarm_label, .value = alarm_value, .y = 90, .rows = 7 };
    if (list.selected >= list.count)
        list.selected = list.count - 1;
    head(ALARM);
    kit_list_draw(&list);
    kit_status(clock_wakes() ? "RINGS WITH LID CLOSED"
                             : "RINGS WITH LID CLOSED, NOT WHEN TURNED OFF");
    while (!quit) {
        row = list.selected;
        bool fresh = row == data.alarms;
        kit_help(fresh ? "A NEW   L1 R1 CLOCK, TIMER   B BACK" : "A ON, OFF   X CHANGE   B BACK");
        struct kit_event e;
        if (page_wait(-1, &e) || turn(e, page))
            return;
        if (kit_list_event(&list, e) || e.type != KIT_PRESS)
            continue;
        if (fresh ? e.code == KIT_A || e.code == KIT_X : e.code == KIT_X) {
            struct alarm alarm = fresh ? (struct alarm){ .hour = 7 } : data.alarm[row];
            int answer = alarm_edit(&alarm, fresh);
            if (answer > 0) {
                data.alarm[row] = alarm;
                data.alarms += fresh;
            } else if (answer < 0) {
                memmove(&data.alarm[row], &data.alarm[row + 1], sizeof(alarm) * (data.alarms - row - 1));
                data.alarms--;
            }
            if (answer)
                save();
            return;
        }
        if (e.code == KIT_A) {
            struct alarm *a = &data.alarm[row];
            a->on = !a->on;
            a->due = a->on ? clock_alarm_next(a, clock_now()) : 0;
            kit_list_row(&list, row);
            save();
        }
    }
}

/* ---- Timer ---- */

static void timer_page(enum page *page)
{
    head(TIMER);
    if (data.timer == TIMER_IDLE) {
        static int at = 1;
        struct field f[] = { { data.length / 3600 % 24, 0, 23, 2, ":" }, { data.length / 60 % 60, 0, 59, 2, ":" },
                             { data.length % 60, 0, 59, 2, "" } };
        kit_status("HOURS, MINUTES, SECONDS");
        kit_help("A START   DPAD CHANGE   B BACK");
        while (!quit) {
            fields_draw(f, 3, at, CENTER_DIGITS_Y(12), 12);
            struct kit_event e;
            if (page_wait(-1, &e) || turn(e, page))
                return;
            int length = f[0].value * 3600 + f[1].value * 60 + f[2].value;
            if (e.type == KIT_PRESS && (e.code == KIT_A || e.code == KIT_START) && length) {
                data.length = length;
                clock_timer_start(&data, length * 1000LL);
                save();
                return;
            }
            fields_event(f, 3, &at, e);
        }
        return;
    }
    struct digits left_digits = { .y = CENTER_DIGITS_Y(12), .scale = 12 };
    bool runs = data.timer == TIMER_RUNS;
    kit_help(runs ? "A PAUSE   X 1 MORE MINUTE   Y END   B BACK" : "A RESUME   X 1 MORE MINUTE   Y END   B BACK");
    char text[48], at[24];
    if (runs) {
        when_text(at, sizeof(at), data.end);
        snprintf(text, sizeof(text), kit_word("RINGS %s"), at);
        kit_status("ALSO RINGS DURING GAMES");
    } else
        snprintf(text, sizeof(text), "%s", kit_word("PAUSED"));
    kit_text_center(CENTER_DIGITS_Y(12) + 140, 3, KIT_QUIET, text);
    while (!quit) {
        int64_t ms = clock_timer_left(&data), s = ms > 0 ? (ms + 999) / 1000 : 0;
        snprintf(text, sizeof(text), "%02d:%02d:%02d", (int)(s / 3600), (int)(s / 60 % 60), (int)(s % 60));
        digits_draw(&left_digits, text, runs ? KIT_ACTIVE : KIT_QUIET);
        struct kit_event e;
        if (page_wait(runs ? (int)((ms - 1) % 1000) + 2 : -1, &e) || turn(e, page))
            return;
        if (e.type != KIT_PRESS)
            continue;
        ms = clock_timer_left(&data);
        if (e.code == KIT_A) {
            if (runs) {
                data.timer = TIMER_PAUSED;
                data.left = ms > 1 ? ms : 1;
            } else
                clock_timer_start(&data, ms);
        } else if (e.code == KIT_X) {
            if (runs)
                clock_timer_start(&data, ms + 60000);
            else
                data.left = ms + 60000;
        } else if (e.code == KIT_Y)
            data.timer = TIMER_IDLE;
        else
            continue;
        save();
        return;
    }
}

/* ---- Stopwatch: only times, so it runs while nothing does ---- */

#define LAPS 99
static struct { int64_t start, before; int laps; int64_t lap[LAPS]; } watch;

static const char *watch_path(void)
{
    static char path[256];
    const char *run = getenv("KIT_RUN");
    snprintf(path, sizeof(path), "%s/clock-stopwatch", run ? run : "/run/bird");
    return path;
}

static void watch_load(void)
{
    struct stat st;
    int fd = open(watch_path(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0 && errno == ENOENT)
        return;
    if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode))
        exit(1);
    if (read(fd, &watch, sizeof(watch)) != sizeof(watch) || watch.laps < 0 || watch.laps > LAPS)
        memset(&watch, 0, sizeof(watch));
    close(fd);
}

static void watch_save(void)
{
    int fd = bird_output(watch_path(), 0, 0600);
    bool ok = fd >= 0 && write(fd, &watch, sizeof(watch)) == sizeof(watch);
    if (fd >= 0 && close(fd))
        ok = false;
    if (!ok)
        kit_message("STOPWATCH", "NOT SAVED");
}

static int64_t watch_ms(void)
{
    return watch.before + (watch.start ? clock_boot_ms() - watch.start : 0);
}

static void watch_text(char *out, int size, int64_t ms, bool fine)
{
    int n = ms >= 3600000 ? snprintf(out, size, "%d:%02d:%02d", (int)(ms / 3600000), (int)(ms / 60000 % 60),
                                     (int)(ms / 1000 % 60))
                          : snprintf(out, size, "%02d:%02d", (int)(ms / 60000), (int)(ms / 1000 % 60));
    if (fine)
        snprintf(out + n, size - n, ".%02d", (int)(ms / 10 % 100));
    else
        snprintf(out + n, size - n, ".%d", (int)(ms / 100 % 10));
}

static const char *lap_label(void *unused, int row)
{
    static char text[16];
    (void)unused;
    snprintf(text, sizeof(text), kit_word("LAP %d"), watch.laps - row);
    return text;
}

static const char *lap_value(void *unused, int row)
{
    static char text[24];
    int i = watch.laps - 1 - row;
    (void)unused;
    watch_text(text, sizeof(text), watch.lap[i] - (i ? watch.lap[i - 1] : 0), true);
    return text;
}

static void stopwatch_page(enum page *page)
{
    static bool loaded;
    if (!loaded) {
        watch_load();
        loaded = true;
    }
    struct digits time_digits = { .y = CENTER_DIGITS_Y(12), .scale = 12 };
    struct kit_list list = { .count = watch.laps, .label = lap_label, .value = lap_value, .y = 294 + BODY_Y, .rows = 3 };
    bool runs = watch.start;
    head(STOPWATCH);
    kit_help(runs ? "A STOP   X LAP   B BACK (KEEPS RUNNING)" : watch_ms() ? "A RESUME   Y RESET   L1 R1 TIMER, CLOCK   B BACK"
                                                                         : "A START   L1 R1 TIMER, CLOCK   B BACK");
    if (list.count)
        kit_list_draw(&list);
    while (!quit) {
        int64_t ms = watch_ms();
        char text[24];
        watch_text(text, sizeof(text), ms, !runs);
        digits_draw(&time_digits, text, runs ? KIT_ACTIVE : KIT_TEXT);
        struct kit_event e;
        if (page_wait(runs ? 101 - (int)(ms % 100) : -1, &e) || turn(e, page))
            return;
        if (list.count && kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_A) {
            watch.before = watch_ms();
            watch.start = watch.start ? 0 : clock_boot_ms();
        } else if (e.code == KIT_X && runs && watch.laps < LAPS)
            watch.lap[watch.laps++] = watch_ms();
        else if (e.code == KIT_Y && !runs && ms)
            memset(&watch, 0, sizeof(watch));
        else
            continue;
        watch_save();
        return;
    }
}

/* ---- Calendar ---- */

/* One month, months counted from January 1970. */
static void month_draw(int month, const struct tm *today)
{
    struct tm first = { .tm_year = 70 + month / 12, .tm_mon = month % 12, .tm_mday = 1, .tm_hour = 12 };
    struct tm last = { .tm_year = first.tm_year, .tm_mon = first.tm_mon + 1, .tm_hour = 12 };
    mktime(&first);
    mktime(&last);              /* day 0 of the next month */
    char text[32];
    kit_page("CALENDAR");
    snprintf(text, sizeof(text), "%s %d", month_names[first.tm_mon], 1900 + first.tm_year);
    kit_text_center(70 + BODY_Y, 3, KIT_TEXT, text);
    const int cell_w = (KIT_W - 90) / 7;
    for (int i = 0; i < 7; i++) {
        const char *day = day_names[(i + data.monday) % 7];
        int offset = KIT_W == 720 ? 27 : (cell_w - kit_text_width(day, 2)) / 2;
        kit_text(45 + i * cell_w + offset, 116 + BODY_Y, 2, KIT_QUIET, day);
    }
    int start = (first.tm_wday + 7 - data.monday) % 7;
    for (int day = 1; day <= last.tm_mday; day++) {
        int cell = start + day - 1, x = 45 + cell % 7 * cell_w, y = 144 + BODY_Y + cell / 7 * 44;
        bool now = day == today->tm_mday && first.tm_mon == today->tm_mon && first.tm_year == today->tm_year;
        if (now)
            kit_fill(x + (cell_w - 62) / 2, y, 62, 38, KIT_ACTIVE);
        /* Days have only one or two decimal digits. Avoid formatting each cell. */
        if (day < 10) {
            text[0] = '0' + day;
            text[1] = '\0';
        } else {
            text[0] = '0' + day / 10;
            text[1] = '0' + day % 10;
            text[2] = '\0';
        }
        kit_text(x + cell_w / 2 - kit_text_width(text, 3) / 2, y + 6, 3, now ? KIT_BACK : KIT_TEXT, text);
    }
    kit_help("DPADV YEAR   DPADH MONTH   A TODAY   Y WEEK   B BACK");
}

static void calendar(void)
{
    int month = 0, step;
    bool follow = true;         /* shows this month, also when another one begins */
    while (!quit) {
        time_t t = time(NULL);
        struct tm today;
        localtime_r(&t, &today);
        if (follow)
            month = (today.tm_year - 70) * 12 + today.tm_mon;
        month = month < 0 ? 0 : month > 130 * 12 - 1 ? 130 * 12 - 1 : month;   /* 1970 to 2099 */
        month_draw(month, &today);
        struct kit_event e;
        /* Without a press, look once a minute whether it is another day. */
        int day = today.tm_yday;
        do {
            if (page_wait(60000, &e))
                break;          /* something rang, or the clock was changed */
            t = time(NULL);
            localtime_r(&t, &today);
        } while (!quit && e.type == KIT_TIME && today.tm_yday == day);
        if (e.type != KIT_PRESS && e.type != KIT_REPEAT)
            continue;
        step = e.code == KIT_LEFT || e.code == KIT_L1 ? -1 : e.code == KIT_RIGHT || e.code == KIT_R1 ? 1 :
               e.code == KIT_UP ? 12 : e.code == KIT_DOWN ? -12 : 0;
        if (step) {
            month += step;
            follow = false;
        } else if (e.code == KIT_A)
            follow = true;
        else if (e.code == KIT_B || e.code == KIT_MENU)
            quit = true;
        else if (e.code == KIT_Y) {
            data.monday = !data.monday;
            save();
        }
    }
}

int main(int argc, char **argv)
{
    const char *word = argc > 1 ? argv[1] : "clock";
    if (!strcmp(word, "ring"))
        return ring_away(argc > 2 ? argv[2] : NULL);
    enum page page = !strcmp(word, "alarm") ? ALARM : !strcmp(word, "timer") ? TIMER :
                     !strcmp(word, "stopwatch") ? STOPWATCH : CLOCK;
    clock_load(&data);
    saved_as = clock_saved_as();
    if (!kit_open(0)) {
        fputs("clock: no panel or no buttons\n", stderr);
        return 1;
    }
    due_arm();
    if (!strcmp(word, "calendar"))
        calendar();
    while (!quit)
        (page == CLOCK ? clock_page : page == ALARM ? alarm_page : page == TIMER ? timer_page
                                                                 : stopwatch_page)(&page);
    sound_stop(sound);
    kit_close();
    return 0;
}
