/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What was played when, from the totals playtime.c counts: periods, the games
 * in them and a year in review. Included after that file. */

/* The game's address if this record is the shown person's, else NULL. */
static const char *mine(const char *key)
{
    size_t n = strlen(person);
    if (*key != '@')
        return n ? NULL : key;
    return n && !strncmp(key + 1, person, n) && key[n + 1] == ' ' ? key + n + 2 : NULL;
}

/* Days counted from 1970, so that dates can be added to and compared. Noon
 * UTC of a calendar date: no time zone or summer time gets in the way. */
static long day_number(int date)
{
    struct tm tm = { .tm_year = date / 10000 - 1900, .tm_mon = date / 100 % 100 - 1,
                     .tm_mday = date % 100, .tm_hour = 12 };
    return timegm(&tm) / 86400;
}

/* Unix day zero was a Thursday. The positive remainder preserves the
 * UTC calendar weekday even for a signed day number. */
static int day_weekday(long number)
{
    return (int)((number % 7 + 11) % 7);
}

static struct tm day_tm(long number)
{
    time_t t = number * 86400 + 43200;
    struct tm tm;
    gmtime_r(&t, &tm);
    return tm;
}

static int number_date(long number)
{
    struct tm tm = day_tm(number);
    return (tm.tm_year + 1900) * 10000 + (tm.tm_mon + 1) * 100 + tm.tm_mday;
}

/* Weeks start on Monday. */
enum by { BY_DAY, BY_WEEK, BY_MONTH, BYS };

static int period_start(int date, enum by by)
{
    if (by == BY_DAY)
        return date;
    if (by == BY_MONTH)
        return date / 100 * 100 + 1;
    long number = day_number(date);
    return number_date(number - (day_weekday(number) + 6) % 7);
}

/* The last date of the period. For a month, no date of it is larger. */
static int period_end(int start, enum by by)
{
    if (by == BY_DAY)
        return start;
    if (by == BY_MONTH)
        return start + 30;
    return number_date(day_number(start) + 6);
}

/* ---- Periods with something played, newest first ---- */

struct past { int start; long play, screen; };
static struct { struct past *at; size_t n, cap; } past;

static int newest_first(const void *a, const void *b)
{
    return ((const struct past *)b)->start - ((const struct past *)a)->start;
}

static struct past *past_of(int start)
{
    for (size_t i = past.n; i--;)
        if (past.at[i].start == start)
            return &past.at[i];
    return NULL;
}

/* The completed list is sorted newest first, so a screen-only day can
 * find its period without walking the entire history. */
static struct past *sorted_past_of(int start)
{
    size_t lo = 0, hi = past.n;
    if (hi == 2) {
        if (past.at[1].start == start)
            return &past.at[1];
        return past.at[0].start == start ? past.at : NULL;
    }
    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        int date = past.at[mid].start;
        if (date == start)
            return &past.at[mid];
        if (date > start)
            lo = mid + 1;
        else
            hi = mid;
    }
    return NULL;
}

static void build_past(enum by by)
{
    past.n = 0;
    int last_date = 0, newest = 0;
    struct past *p = NULL;
    for (size_t i = 0; i < totals.title_days.n; i++) {
        const struct title_day *d = &totals.title_days.at[i];
        if (!mine(d->path))
            continue;
        /* Adjacent games on the same day share both conversion and lookup.
         * The cached pointer is used only before a new row can move it. */
        if (!p || d->date != last_date) {
            last_date = d->date;
            int start = period_start(d->date, by);
            p = start > newest ? NULL : past_of(start);
            if (!p) {
                PUSH(past, ((struct past){ start, 0, 0 }));
                p = &past.at[past.n - 1];
                if (start > newest)
                    newest = start;
            }
        }
        p->play += d->seconds;
    }
    if (past.n)
        qsort(past.at, past.n, sizeof(*past.at), newest_first);
    /* The screen is the handheld's, whoever held it. */
    for (size_t i = 0; i < totals.days.n; i++) {
        const struct day *d = &totals.days.at[i];
        struct past *p = d->date ? sorted_past_of(period_start(d->date, by)) : NULL;
        if (p)
            p->screen += d->screen;
    }
}

/* ---- The games of a range of dates, the longest played first ---- */

struct played { const char *path; long seconds; };
static struct { struct played *at; size_t n, cap; } played;

static int longest_first(const void *a, const void *b)
{
    const struct played *x = a, *y = b;
    if (x->seconds != y->seconds)
        return x->seconds < y->seconds ? 1 : -1;
    return strcmp(x->path, y->path);
}

static void build_played(int from, int to)
{
    played.n = 0;
    for (size_t i = 0; i < totals.title_days.n; i++) {
        const struct title_day *d = &totals.title_days.at[i];
        const char *path = mine(d->path);
        if (!path || d->date < from || d->date > to)
            continue;
        size_t j = 0;
        while (j < played.n && strcmp(played.at[j].path, path))
            j++;
        if (j == played.n)
            PUSH(played, ((struct played){ path, 0 }));
        played.at[j].seconds += d->seconds;
    }
    if (played.n)
        qsort(played.at, played.n, sizeof(*played.at), longest_first);
}

/* The record of one of the shown person's games. */
static const struct title *record_of(const char *path)
{
    for (size_t i = 0; i < totals.titles.n; i++) {
        const char *own = mine(totals.titles.at[i].path);
        if (own && !strcmp(own, path))
            return &totals.titles.at[i];
    }
    return NULL;
}

static void system_of(char *out, size_t size, const char *path)
{
    path += sizeof(ROMS) - 1;
    snprintf(out, size, "%.*s", (int)strcspn(path, "/"), path);
}

/* ---- A year ---- */

struct year {
    long play, month[12], system_seconds;
    int games, days, new_games, streak;
    char system[32];
};

static int by_number(const void *a, const void *b)
{
    long x = *(const long *)a, y = *(const long *)b;
    return x < y ? -1 : x > y;
}

/* Also leaves the year's games in `played`, the longest first. */
static struct year year_stats(int which)
{
    struct year y = {0};
    struct { long *at; size_t n, cap; } dates = {0};
    build_played(which * 10000, which * 10000 + 9999);
    y.games = played.n;
    for (size_t i = 0; i < totals.title_days.n; i++) {
        const struct title_day *d = &totals.title_days.at[i];
        if (d->date / 10000 != which || !mine(d->path))
            continue;
        y.play += d->seconds;
        y.month[d->date / 100 % 100 - 1] += d->seconds;
        PUSH(dates, day_number(d->date));
    }
    if (dates.n)
        qsort(dates.at, dates.n, sizeof(*dates.at), by_number);
    for (size_t i = 0, run = 0; i < dates.n; i++) {
        if (i && dates.at[i] == dates.at[i - 1])
            continue;
        run = i && dates.at[i] == dates.at[i - 1] + 1 ? run + 1 : 1;
        y.days++;
        if ((int)run > y.streak)
            y.streak = run;
    }
    free(dates.at);
    struct { char name[32]; long seconds; } systems[64] = {0};
    for (size_t i = 0; i < played.n; i++) {
        const struct title *t = record_of(played.at[i].path);
        if (t && t->first && date_of(t->first, NULL) / 10000 == which)
            y.new_games++;
        char name[32];
        system_of(name, sizeof(name), played.at[i].path);
        int s = 0;
        while (s < 63 && *systems[s].name && strcmp(systems[s].name, name))
            s++;
        snprintf(systems[s].name, sizeof(systems[s].name), "%s", name);
        systems[s].seconds += played.at[i].seconds;
        if (systems[s].seconds > y.system_seconds) {
            y.system_seconds = systems[s].seconds;
            snprintf(y.system, sizeof(y.system), "%s", name);
        }
    }
    return y;
}

/* The years with something played, newest first. Returns how many. */
static int __attribute__((unused)) years(int *out, int room)
{
    int n = 0;
    for (size_t i = 0; i < totals.title_days.n; i++) {
        int which = totals.title_days.at[i].date / 10000, at = 0;
        if (!mine(totals.title_days.at[i].path))
            continue;
        while (at < n && out[at] > which)
            at++;
        if ((at < n && out[at] == which) || at == room)
            continue;
        if (n < room)
            n++;
        memmove(out + at + 1, out + at, (n - at - 1) * sizeof(*out));
        out[at] = which;
    }
    return n;
}
