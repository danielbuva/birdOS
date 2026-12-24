/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The playtime screens (docs/PLAYTIME.md): "time" shows what was played,
 * "limits" sets the gentle limits. Built with the app kit. */
#define PLAYTIME_LIBRARY
#include "playtime.c"
#include "bird-kit.h"
#include "code.h"

static void duration(char *out, size_t size, long seconds)
{
    long minutes = seconds / 60;
    if (minutes >= 60)
        snprintf(out, size, "%ldH %02ldM", minutes / 60, minutes % 60);
    else
        snprintf(out, size, "%ldM", minutes);
}

/* ---- What was played ---- */

enum view { GAMES, SYSTEMS, DAYS, VIEWS };
enum period { ALL, WEEK, TODAY, PERIODS };

struct row { char label[96]; char value[40]; long seconds, sessions; long long last; int date; };
static struct { struct row *at; size_t n, cap; } rows;

static const char *row_label(void *data, int i) { (void)data; return rows.at[i].label; }
static const char *row_value(void *data, int i) { (void)data; return rows.at[i].value; }

static long title_seconds(const struct title *t, enum period period)
{
    bool clock = now_epoch >= PLAUSIBLE;
    if (period == ALL)
        return t->total;
    if (!clock)
        return 0;
    int today = date_of(now_epoch, NULL), from = period == TODAY ? today : days_before(now_epoch, 6);
    long sum = 0;
    for (size_t i = 0; i < totals.title_days.n; i++) {
        const struct title_day *d = &totals.title_days.at[i];
        if (d->date >= from && d->date <= today && !strcmp(d->path, t->path))
            sum += d->seconds;
    }
    return sum;
}

static int by_seconds(const void *a, const void *b)
{
    long x = ((const struct row *)a)->seconds, y = ((const struct row *)b)->seconds;
    return x < y ? 1 : x > y ? -1 : 0;
}

static int by_date(const void *a, const void *b)
{
    return ((const struct row *)b)->date - ((const struct row *)a)->date;
}

static void add_system(const char *name, long seconds, long sessions)
{
    for (size_t i = 0; i < rows.n; i++)
        if (!strcmp(rows.at[i].label, name)) {
            rows.at[i].seconds += seconds;
            rows.at[i].sessions += sessions;
            return;
        }
    struct row r = { .seconds = seconds, .sessions = sessions };
    snprintf(r.label, sizeof(r.label), "%s", name);
    PUSH(rows, r);
}

static void build(enum view view, enum period period)
{
    rows.n = 0;
    if (view == DAYS) {
        for (size_t i = 0; i < totals.days.n; i++) {
            const struct day *d = &totals.days.at[i];
            if (!d->date)
                continue;
            struct row r = { .date = d->date };
            char play[16], screen[16];
            duration(play, sizeof(play), d->play);
            duration(screen, sizeof(screen), d->screen);
            snprintf(r.label, sizeof(r.label), "%02d.%02d", d->date % 100, d->date / 100 % 100);
            snprintf(r.value, sizeof(r.value), "%s / %s", play, screen);
            PUSH(rows, r);
        }
        if (rows.n)
            qsort(rows.at, rows.n, sizeof(*rows.at), by_date);
        return;
    }
    for (size_t i = 0; i < totals.titles.n; i++) {
        const struct title *t = &totals.titles.at[i];
        long seconds = title_seconds(t, period);
        if (period != ALL && !seconds)
            continue;
        const char *path = t->path + sizeof(ROMS) - 1;
        if (view == SYSTEMS) {
            char system[32];
            snprintf(system, sizeof(system), "%.*s", (int)strcspn(path, "/"), path);
            add_system(system, seconds, t->sessions);
            continue;
        }
        struct row r = { .seconds = seconds, .sessions = t->sessions, .last = t->last };
        const char *name = strrchr(path, '/');
        name = name ? name + 1 : path;
        const char *dot = strrchr(name, '.');
        snprintf(r.label, sizeof(r.label), "%.*s", dot ? (int)(dot - name) : (int)strlen(name), name);
        PUSH(rows, r);
    }
    for (size_t i = 0; i < rows.n; i++)
        duration(rows.at[i].value, sizeof(rows.at[i].value), rows.at[i].seconds);
    if (rows.n)
        qsort(rows.at, rows.n, sizeof(*rows.at), by_seconds);
}

static void draw_time(struct kit_list *list, enum view view, enum period period)
{
    static const char *const titles[] = { "PLAYTIME / GAMES", "PLAYTIME / SYSTEMS", "PLAYTIME / DAYS" };
    static const char *const periods[] = { "ALL TIME", "LAST 7 DAYS", "TODAY" };
    char status[64], play[16], screen[16];
    int today = now_epoch >= PLAUSIBLE ? date_of(now_epoch, NULL) : 0;
    struct day *d = day_of(today);
    duration(play, sizeof(play), today ? d->play : 0);
    duration(screen, sizeof(screen), today ? d->screen : 0);
    kit_page(titles[view]);
    if (view == DAYS)
        snprintf(status, sizeof(status), "PLAYED / SCREEN ON");
    else
        snprintf(status, sizeof(status), kit_word("%s. TODAY %s, SCREEN %s"), periods[period], play, screen);
    kit_status(status);
    kit_help(view == DAYS ? "L1 R1 VIEW   B BACK" : "A DETAILS   X PERIOD   L1 R1 VIEW   B BACK");
    list->count = rows.n;
    if (list->selected >= list->count)
        list->selected = list->top = 0;
    if (rows.n)
        kit_list_draw(list);
    else
        kit_text_center(200, 3, KIT_QUIET, "NOTHING PLAYED YET");
}

static void details(const struct row *r)
{
    char text[200], total[16], average[16], when[24] = "UNKNOWN";
    duration(total, sizeof(total), r->seconds);
    duration(average, sizeof(average), r->sessions ? r->seconds / r->sessions : 0);
    if (r->last >= PLAUSIBLE) {
        time_t t = r->last;
        struct tm tm;
        localtime_r(&t, &tm);
        strftime(when, sizeof(when), "%d.%m.%Y", &tm);
    }
    snprintf(text, sizeof(text), kit_word("PLAYED %s. TIMES PLAYED: %ld. AVERAGE: %s. LAST PLAYED: %s."),
             total, r->sessions, average, when);
    kit_message(r->label, text);
}

static void show_time(void)
{
    struct kit_list list = { .label = row_label, .value = row_value, .rows = 7, .scale = 2 };
    enum view view = GAMES;
    enum period period = ALL;
    build(view, period);
    draw_time(&list, view, period);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return;
        if (rows.n && kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_L1)
            view = (view + VIEWS - 1) % VIEWS;
        else if (e.code == KIT_R1)
            view = (view + 1) % VIEWS;
        else if (e.code == KIT_X && view != DAYS)
            period = (period + 1) % PERIODS;
        else {
            if (e.code == KIT_A && view == GAMES && rows.n) {
                /* The card shows all of a game, whatever period is listed. */
                struct row r = rows.at[list.selected];
                if (period == ALL)
                    details(&r);
            }
            continue;
        }
        list.selected = list.top = 0;
        build(view, period);
        draw_time(&list, view, period);
    }
}

/* ---- Limits ---- */

enum setting { DAILY, BEDTIME, MORNING, AT_LIMIT, CODE, USED, SETTINGS };

static const int daily_choices[] = { 0, 30, 45, 60, 90, 120, 180, 240 };
static struct limits set;

static int clock_text(int minutes) { return minutes / 60 * 100 + minutes % 60; }

/* No limit, no file: the base then does nothing at all. */
static bool save_limits(void)
{
    char text[128];
    if (!set.daily && set.bedtime < 0 && !*set.code) {
        unlink(file_path("play-limit"));
        return true;
    }
    int n = snprintf(text, sizeof(text), "daily=%d\n", set.daily);
    if (set.bedtime >= 0)
        n += snprintf(text + n, sizeof(text) - n, "bedtime=%04d\n", clock_text(set.bedtime));
    n += snprintf(text + n, sizeof(text) - n, "morning=%04d\nsleep=%d\ncode=%s\n",
                  clock_text(set.morning), set.sleep, set.code);
    return store("play-limit", text, n);
}

static const char *setting_label(void *data, int i)
{
    static const char *const names[] = { "SCREEN TIME A DAY", "BEDTIME", "UNTIL", "AT THE LIMIT",
                                         "CODE", "USED TODAY" };
    (void)data;
    return names[i];
}

static const char *setting_value(void *data, int i)
{
    static char text[SETTINGS][16];
    (void)data;
    switch (i) {
    case DAILY:
        if (!set.daily)
            return "OFF";
        duration(text[i], sizeof(text[i]), set.daily * 60L);
        break;
    case BEDTIME:
        if (set.bedtime < 0)
            return "OFF";
        snprintf(text[i], sizeof(text[i]), "%02d:%02d", set.bedtime / 60, set.bedtime % 60);
        break;
    case MORNING:
        snprintf(text[i], sizeof(text[i]), "%02d:%02d", set.morning / 60, set.morning % 60);
        break;
    case AT_LIMIT:
        return set.sleep ? "SLEEP" : "TELL ME";
    case CODE:
        return *set.code ? "SET" : "OFF";
    default:
        duration(text[i], sizeof(text[i]),
                 now_epoch >= PLAUSIBLE ? day_of(date_of(now_epoch, NULL))->screen : now_up);
    }
    return text[i];
}

static void change(int row, int step)
{
    int n = sizeof(daily_choices) / sizeof(*daily_choices), i = 0;
    switch (row) {
    case DAILY:
        while (i < n - 1 && daily_choices[i] < set.daily)
            i++;
        set.daily = daily_choices[(i + step + n) % n];
        break;
    case BEDTIME:
        /* Off, then 19:00 to 23:30 in half hours. */
        i = set.bedtime < 0 ? 0 : (set.bedtime - 19 * 60) / 30 + 1;
        i = i < 0 ? 0 : i > 10 ? 10 : i;
        i = (i + step + 11) % 11;
        set.bedtime = i ? 19 * 60 + (i - 1) * 30 : -1;
        break;
    case MORNING:
        i = (set.morning - 5 * 60) / 30;
        i = i < 0 ? 0 : i > 10 ? 10 : i;
        set.morning = 5 * 60 + (i + step + 11) % 11 * 30;
        break;
    case AT_LIMIT:
        set.sleep = !set.sleep;
        break;
    }
}

static void draw_limits(struct kit_list *list)
{
    kit_page("SCREEN LIMITS");
    kit_list_draw(list);
    kit_status("A GAME IS NEVER CLOSED. NO SAVE IS TOUCHED.");
    kit_help("LEFT RIGHT CHANGE   B BACK");
}

static void show_limits(void)
{
    struct kit_list list = { .count = SETTINGS, .label = setting_label, .value = setting_value };
    set = limits();
    if (set.morning < 0)
        set.morning = 7 * 60;
    if (!right_code("ENTER CODE", set.code))
        return;
    draw_limits(&list);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return;
        int step = e.code == KIT_LEFT ? -1 : e.code == KIT_RIGHT || e.code == KIT_A ? 1 : 0;
        if (e.code == KIT_UP || e.code == KIT_DOWN) {
            kit_list_event(&list, e);
            continue;
        }
        if (!step || list.selected == USED)
            continue;
        struct limits old = set;
        if (list.selected == CODE) {
            char first[CODE_LENGTH + 1], second[CODE_LENGTH + 1];
            if (*set.code)
                set.code[0] = 0;
            else if (read_code("NEW CODE", first) && read_code("NEW CODE AGAIN", second)) {
                if (!strcmp(first, second))
                    memcpy(set.code, first, sizeof(first));
                else
                    kit_message("NOT THE SAME", "NO CODE WAS SET.");
            }
        } else
            change(list.selected, step);
        if (!save_limits()) {
            set = old;
            kit_message("NOT SAVED", "THE CARD COULD NOT TAKE IT.");
        }
        draw_limits(&list);
    }
}

int main(int argc, char **argv)
{
    bool limit_screen = argc > 1 && !strcmp(argv[1], "limits");
    read_now();
    if (!kit_open(0)) {
        fputs("bird-playtime: no panel or no buttons\n", stderr);
        return 1;
    }
    kit_page(limit_screen ? "SCREEN LIMITS" : "PLAYTIME");
    kit_show();
    collect();
    if (limit_screen)
        show_limits();
    else
        show_time();
    kit_close();
    return 0;
}
