/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Playtime and screen time (docs/PLAYTIME.md). Runs only when someone asks:
 * it reads the journal the base writes, keeps its own totals and exits.
 *
 *   bird-playtime report           totals as tab-separated lines
 *   bird-playtime history day|week|month
 *                                  what was played, newest period first
 *   bird-playtime year YYYY        a year in review, as tab-separated lines
 *   bird-playtime left             seconds left today; exit 10 when time is up
 *
 * With PLAYTIME_LIBRARY the screen (screen.c) and the base's limit program
 * include this file for the same counting.
 *
 * The journal and the limit are the base's files on the card (Bird/state).
 * The totals are this app's own, in its home on ext4 (docs/APPS.md).
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "../kit/bird-write.h"

#define STATE "/storage/bird-data/Bird/state"
#define HOME_DIR "/storage/.config/bird-apps/playtime"
#define ROMS "/storage/roms/"
#define TIME_UP 10
#define PLAUSIBLE 1767225600LL          /* 2026-01-01: below this the clock is wrong */
#define LATEST 4102444800LL             /* 2100-01-01: from here on it is damage */
#define MOST (100 * 366 * 86400LL)      /* so is any count of more seconds than this */
#define MOST_BYTES (32 << 20)           /* years of play are under 1 MB */
#define KEEP_BOOTS 128
#define TRIM_BYTES (32 * 1024)

#define PUSH(v, x) do { \
    if ((v).n == (v).cap) { \
        (v).cap = (v).cap ? (v).cap * 2 : 16; \
        (v).at = realloc((v).at, (v).cap * sizeof(*(v).at)); \
        if (!(v).at) cannot_count(); \
    } \
    (v).at[(v).n++] = (x); \
} while (0)

struct day { int date; long screen, play; };
/* path: the game's address, with "@id " in front for anyone but the first
 * person of the handheld. first and last: when a start was, 0 unknown. */
struct title { char *path; long total, sessions; long long last, first; };
struct title_day { int date; long seconds; char *path; };
struct boot { char id[9]; };

static struct {
    struct { struct day *at; size_t n, cap; } days;
    struct { struct title *at; size_t n, cap; } titles;
    struct { struct title_day *at; size_t n, cap; } title_days;
    struct { struct boot *at; size_t n, cap; } folded;
    bool damaged;               /* a part of the file was not understood */
} totals;

struct event { char type; char boot[9]; long up; long long epoch; char *rest; };
static struct { struct event *at; size_t n, cap; bool damaged; } events;

struct span { long from, to; };
struct spans { struct span *at; size_t n, cap; };

static const char *state_dir, *home_dir;
static char current_boot[9];
/* Set where a game is about to start, for the limit: count the screen time,
 * read no history and write nothing. */
static bool read_only;
/* Whose history is shown, and whose starts the journal marks with "u": "" is
 * the first person of the handheld. */
static char person[17];
static long now_up;
static long long now_epoch;

#ifdef PLAYTIME_SCREEN
static int reading_lock = -1;
#endif

/* A bad history must never be mistaken for an empty one. Let other readers
 * proceed while the person at the screen reads the message. */
static _Noreturn void cannot_count(void)
{
#ifdef PLAYTIME_SCREEN
    if (reading_lock >= 0)
        close(reading_lock);
    kit_message("PLAYTIME", "Couldn't open it.");
    kit_close();
    exit(0);
#else
    exit(1);
#endif
}

static const char *file_path(const char *name)
{
    /* Only the totals and their lock are the app's own. */
    const char *dir = !strncmp(name, "playtime", 8) ? home_dir : state_dir;
    static char path[4][512];
    static int i;
    i = (i + 1) % 4;
    snprintf(path[i], sizeof(path[i]), "%s/%s", dir, name);
    return path[i];
}

static FILE *read_optional(const char *path)
{
#ifdef PLAYTIME_SCREEN
    FILE *f = bird_read(path);
    if (!f && errno != ENOENT)
        cannot_count();
    return f;
#else
    return fopen(path, "r");
#endif
}

static void finish_read(FILE *f)
{
#ifdef PLAYTIME_SCREEN
    bool failed = ferror(f);
    if (fclose(f) || failed)
        cannot_count();
#else
    fclose(f);
#endif
}

static char *slurp(const char *path, size_t *size)
{
    FILE *f = read_optional(path);
    char *text = NULL;
    size_t n = 0, cap = 0, got;
    if (!f) {
        if (errno == ENOENT)
            return NULL;
        perror(path);
        exit(1);
    }
    do {
        if (n > MOST_BYTES) {
            fprintf(stderr, "%s: too large\n", path);
            fclose(f);
            cannot_count();
        }
        if (cap - n < 4096) {
            cap = cap * 2 + 8192;
            if (!(text = realloc(text, cap)))
                cannot_count();
        }
        got = fread(text + n, 1, cap - n - 1, f);
        n += got;
    } while (got);
    if (ferror(f)) {
        /* A card that cannot be read must not be taken for an empty one. */
        perror(path);
        free(text);
        fclose(f);
        cannot_count();
    }
    fclose(f);
    text[n] = 0;
    *size = n;
    return text;
}

static struct day *day_of(int date)
{
    for (size_t i = totals.days.n; i--;)
        if (totals.days.at[i].date == date)
            return &totals.days.at[i];
    PUSH(totals.days, ((struct day){ date, 0, 0 }));
    return &totals.days.at[totals.days.n - 1];
}

static char *title_path(const char *path)
{
    char *copy = strdup(path);
    if (!copy)
        cannot_count();
    return copy;
}

static struct title *title_of(const char *path)
{
#ifdef PLAYTIME_SCREEN
    size_t *slot = title_slot(path);
    if (slot) {
        if (*slot)
            return &totals.titles.at[*slot - 1];
        *slot = totals.titles.n + 1;
    } else
#endif
    {
        for (size_t i = 0; i < totals.titles.n; i++)
            if (!strcmp(totals.titles.at[i].path, path))
                return &totals.titles.at[i];
    }
    PUSH(totals.titles, ((struct title){ title_path(path), 0, 0, 0, 0 }));
    return &totals.titles.at[totals.titles.n - 1];
}

static void add_title_day(int date, const char *path, long seconds)
{
    for (size_t i = totals.title_days.n; i--;) {
        struct title_day *d = &totals.title_days.at[i];
        if (d->date == date && !strcmp(d->path, path)) {
            d->seconds += seconds;
            return;
        }
    }
    PUSH(totals.title_days, ((struct title_day){ date, seconds, title_path(path) }));
}

static bool folded(const char *boot)
{
    for (size_t i = 0; i < totals.folded.n; i++)
        if (!strcmp(totals.folded.at[i].id, boot))
            return true;
    return false;
}

/* A date the totals can hold: 0, or a day of a believable clock. */
static bool good_date(long date)
{
    return !date || (date >= 20251231 && date <= 21000101 && date / 100 % 100 >= 1 &&
                     date / 100 % 100 <= 12 && date % 100 >= 1 && date % 100 <= 31);
}

/* The address of a game, with or without "@id " in front. */
static bool good_path(const char *path)
{
    if (*path == '@') {
        size_t n = strspn(path + 1, "abcdefghijklmnopqrstuvwxyz0123456789");
        if (!n || n >= sizeof(person) || path[n + 1] != ' ')
            return false;
        path += n + 2;
    }
    if (strncmp(path, ROMS, sizeof(ROMS) - 1) || !path[sizeof(ROMS) - 1])
        return false;
    for (; *path; path++)       /* no file name on the card has one of these */
        if ((unsigned char)*path < 32)
            return false;
    return true;
}

static bool mixed;              /* the lines of games and days are not in the order of days */

static int by_day_and_path(const void *a, const void *b)
{
    const struct title_day *x = *(struct title_day *const *)a, *y = *(struct title_day *const *)b;
    int order = x->date != y->date ? (x->date < y->date ? -1 : 1) : strcmp(x->path, y->path);
    return order ? order : (x > y) - (x < y);
}

/* What is there twice counts once, the first time. A clock that was once ahead mixes
 * the days for good, so this must not look at every line for every other one. */
static void drop_repeated(void)
{
    size_t n = totals.title_days.n, kept = 0;
    struct title_day **sorted = malloc(n * sizeof(*sorted));
    if (!sorted)
        cannot_count();
    for (size_t i = 0; i < n; i++)
        sorted[i] = &totals.title_days.at[i];
    qsort(sorted, n, sizeof(*sorted), by_day_and_path);
    for (size_t i = 1, first = 0; i < n; i++)
        if (sorted[i]->date != sorted[first]->date || strcmp(sorted[i]->path, sorted[first]->path))
            first = i;
        else
            sorted[i]->seconds = -1;
    free(sorted);
    for (size_t i = 0; i < n; i++)
        if (totals.title_days.at[i].seconds >= 0)
            totals.title_days.at[kept++] = totals.title_days.at[i];
        else
            free(totals.title_days.at[i].path);
    if (kept < n)
        totals.damaged = true;
    totals.title_days.n = kept;
}

/* One line of the totals. False: it is not one. A line that is there twice
 * counts once: days come in order, so only an earlier one has to be looked for. */
static bool load_line(const char *line)
{
    static int newest[2];
    int at = 0;
    long date, a, b;
    long long last;
    struct boot boot;
    if (!totals.days.n)
        newest[0] = 0;
    if (!totals.title_days.n)
        newest[1] = 0;
    if (sscanf(line, "b %8s%n", boot.id, &at) == 1) {
        if (at != 10 || line[at] || strspn(boot.id, "0123456789abcdef") != 8)
            return false;
        PUSH(totals.folded, boot);
    } else if (sscanf(line, "d %ld %ld %ld", &date, &a, &b) == 3) {
        if (!good_date(date) || a < 0 || a > MOST || b < 0 || b > MOST)
            return false;
        for (size_t i = totals.days.n; i-- && date <= newest[0];)
            if (totals.days.at[i].date == date)
                return false;
        PUSH(totals.days, ((struct day){ date, a, b }));
        if (date > newest[0])
            newest[0] = date;
    } else if (sscanf(line, "t %ld %ld %lld %n", &a, &b, &last, &at) == 3 && at) {
        if (!good_path(line + at) || a < 0 || a > MOST || b < 0 || b > MOST)
            return false;
        struct title *t = title_of(line + at);
        bool known = !last || (last >= PLAUSIBLE && last < LATEST);
        t->total = a;
        t->sessions = b;
        t->last = known ? last : 0;
        return known;
    } else if (sscanf(line, "p %ld %ld %n", &date, &a, &at) == 2 && at) {
        if (!date || !good_date(date) || !good_path(line + at) || a < 0 || a > MOST)
            return false;
        if (date < newest[1])
            mixed = true;
        for (size_t i = totals.title_days.n; i-- && totals.title_days.at[i].date == date;)
            if (!strcmp(totals.title_days.at[i].path, line + at))
                return false;
        PUSH(totals.title_days, ((struct title_day){ date, a, title_path(line + at) }));
        if (date > newest[1])
            newest[1] = date;
    } else if (sscanf(line, "f %lld %n", &last, &at) == 1 && at) {
        if (!good_path(line + at) || last < PLAUSIBLE || last >= LATEST)
            return false;
        title_of(line + at)->first = last;
    } else
        return false;
    return true;
}

/* A damaged file still gives every line that is whole. */
static void load_totals(void)
{
    static const char head[] = "bird-playtime 1\n";
    size_t size = 0;
    char *text = slurp(file_path("playtime-totals"), &size), *line = text, *end;
    totals.damaged = mixed = false;
    if (!text)
        return;
    if (!strncmp(text, head, sizeof(head) - 1))
        line += sizeof(head) - 1;
    else if (!strncmp(text, head, 14) && text[14 + strspn(text + 14, "0123456789")] == '\n') {
        fputs("bird-playtime: unknown totals file, leaving it alone\n", stderr);
        free(text);
        cannot_count();
    } else
        totals.damaged = true;
    for (; (end = memchr(line, '\n', text + size - line)); line = end + 1) {
        *end = 0;
        /* The limit needs the days only, so a long history costs a start nothing. */
        if (read_only && *line != 'b' && *line != 'd')
            continue;
        if (line + strlen(line) != end || !load_line(line))
            totals.damaged = true;
    }
    if (line != text + size)
        totals.damaged = true;
    if (mixed)
        drop_repeated();
    free(text);
}

/* YYYYMMDD in local time, and the first second of the next day. */
static int date_of(long long epoch, long long *next)
{
    time_t t = epoch;
    struct tm tm;
    localtime_r(&t, &tm);
    int date = (tm.tm_year + 1900) * 10000 + (tm.tm_mon + 1) * 100 + tm.tm_mday;
    if (next) {
        tm.tm_mday++;
        tm.tm_hour = tm.tm_min = tm.tm_sec = 0;
        tm.tm_isdst = -1;
        *next = mktime(&tm);
    }
    return date;
}

static int __attribute__((unused)) days_before(long long epoch, int days)
{
    return date_of(epoch - days * 86400LL, NULL);
}

/* Spread one stretch of a boot over the days it touched. Date 0 means the
 * clock was never believable in that boot. */
static void account(long from, long to, bool clock, long long offset, const char *title, bool screen)
{
    while (from < to) {
        int date = 0;
        long end = to;
        if (clock) {
            long long next;
            date = date_of(offset + from, &next);
            if (next > offset + from && next - offset < to)
                end = next - offset;
        }
        long seconds = end - from;
        if (screen)
            day_of(date)->screen += seconds;
        else {
            day_of(date)->play += seconds;
            title_of(title)->total += seconds;
            if (date)
                add_title_day(date, title, seconds);
        }
        from = end;
    }
}

/* [from, to) without the time asleep. Sleeps are in order. */
static void awake(long from, long to, const struct spans *sleeps, bool clock, long long offset,
                  const char *title, bool screen)
{
    for (size_t i = 0; i < sleeps->n && from < to; i++) {
        const struct span *s = &sleeps->at[i];
        if (s->to <= from)
            continue;
        if (s->from >= to)
            break;
        account(from, s->from, clock, offset, title, screen);
        from = s->to;
    }
    account(from, to, clock, offset, title, screen);
}

/* One boot, from its events in the order written. `live` is the running boot:
 * whatever is still open lasts until now. A boot that just stopped, from a
 * crash or an empty battery, lasts until its last line. */
static void add_boot(const char *id, bool live)
{
    struct spans sleeps = {0};
    long last = 0, asleep = -1;
    bool clock = false;
    long long offset = 0;
    for (size_t i = 0; i < events.n; i++) {
        struct event *e = &events.at[i];
        if (strcmp(e->boot, id))
            continue;
        if (e->up > last)
            last = e->up;
        /* The latest believable clock dates the whole boot, so setting a
         * wrong clock also repairs what was recorded before. */
        if (e->epoch >= PLAUSIBLE && e->epoch < LATEST) {
            clock = true;
            offset = e->epoch - e->up;
        }
        if (e->type == 's' && asleep < 0)
            asleep = e->up;
        else if (e->type == 'w' && asleep >= 0) {
            PUSH(sleeps, ((struct span){ asleep, e->up }));
            asleep = -1;
        }
    }
    if (live) {
        if (now_up > last)
            last = now_up;
        if (now_epoch >= PLAUSIBLE) {
            clock = true;
            offset = now_epoch - now_up;
        }
    }
    if (asleep >= 0)
        PUSH(sleeps, ((struct span){ asleep, last }));

    awake(0, last, &sleeps, clock, offset, NULL, true);

    const struct event *open = NULL;
    /* "u" names who the next start is, when it is not the first person. */
    const char *next = "", *who = "";
    for (size_t i = 0; i <= events.n; i++) {
        const struct event *e = i < events.n ? &events.at[i] : NULL;
        if (e && !strcmp(e->boot, id) && e->type == 'u') {
            next = e->rest;
            continue;
        }
        if (e && (strcmp(e->boot, id) || (e->type != 'g' && e->type != 'e')))
            continue;
        if (open) {
            /* A start with no end before the next one: it ended no later. */
            long end = e ? e->up : last;
            if (good_path(open->rest) && *open->rest != '@') {
                char key[1100];
                snprintf(key, sizeof(key), "%s%s%s%s", *who ? "@" : "", who, *who ? " " : "",
                         open->rest);
                struct title *t = title_of(key);
                t->sessions++;
                if (clock) {
                    long long start = offset + open->up;
                    if (start > t->last)
                        t->last = start;
                    if (!t->first || start < t->first)
                        t->first = start;
                }
                awake(open->up, end, &sleeps, clock, offset, key, false);
            }
            open = NULL;
        }
        if (e && e->type == 'g') {
            if (*e->rest) {
                open = e;
                who = next;
            }
            next = "";
        }
    }
    free(sleeps.at);
}

/* "<type> <boot> <uptime> <epoch>[ <address>]". Anything else is skipped, and
 * so is a last line that a power cut left without its end. */
static char *load_journal(size_t *size, char **lines)
{
    char *text = slurp(file_path("play-log"), size);
    if (!text)
        return NULL;
    /* Events borrow their text until the running boot has been counted. Only
     * a trim needs the original line endings as well as the split lines. */
    *lines = text;
    if (!read_only && *size >= TRIM_BYTES) {
        *lines = malloc(*size + 1);
        if (!*lines) {
            free(text);
            cannot_count();
        }
        memcpy(*lines, text, *size + 1);
    }
    events.damaged = false;
    char *line = *lines, *stop = line + *size;
    for (char *end; (end = memchr(line, '\n', stop - line)); line = end + 1) {
        struct event e = {0};
        int at = 0;
        *end = 0;
        /* A block that never reached the card reads as zeros. */
        if (line + strlen(line) != end) {
            events.damaged = true;
            continue;
        }
        /* Builds 25 and 26 wrote a fraction for the game that a start went straight into. */
        if ((sscanf(line, "%c %8s %ld %lld%n", &e.type, e.boot, &e.up, &e.epoch, &at) != 4 &&
             sscanf(line, "%c %8s %ld.%*2d %lld%n", &e.type, e.boot, &e.up, &e.epoch, &at) != 4) ||
            !strchr("geswaqu", e.type) || line[1] != ' ' || strspn(e.boot, "0123456789abcdef") != 8 ||
            e.up < 0 || e.up > 366 * 86400L)
            continue;
        e.rest = line + at + (line[at] == ' ');
        /* Someone else's name would not be found again in the totals. */
        if (e.type == 'u' && (!*e.rest || strlen(e.rest) >= sizeof(person) ||
                              e.rest[strspn(e.rest, "abcdefghijklmnopqrstuvwxyz0123456789")]))
            e.rest = "";
        PUSH(events, e);
    }
    if (memchr(line, 0, stop - line))
        events.damaged = true;
    return text;
}

static bool store(const char *name, const char *text, size_t size)
{
    char tmp[512];
    snprintf(tmp, sizeof(tmp), "%s.new", file_path(name));
    FILE *f = fopen(tmp, "w");
    if (!f)
        return false;
    bool ok = fwrite(text, 1, size, f) == size && !fflush(f) && !fsync(fileno(f));
    ok = !fclose(f) && ok;
    if (ok && !rename(tmp, file_path(name)))
        return true;
    unlink(tmp);
    return false;
}

/* The last boots, and any that the journal still has: forgotten, it would be
 * counted again. */
static bool still_needed(size_t i)
{
    bool needed = totals.folded.n - i <= KEEP_BOOTS;
    for (size_t k = 0; !needed && k < events.n; k++)
        needed = !strcmp(events.at[k].boot, totals.folded.at[i].id);
    return needed;
}

static bool save_totals(void)
{
    char *text = NULL;
    size_t size = 0;
    FILE *f = open_memstream(&text, &size);
    if (!f)
        return false;
    fputs("bird-playtime 1\n", f);
    for (size_t i = 0; i < totals.folded.n; i++)
        if (still_needed(i))
            fprintf(f, "b %s\n", totals.folded.at[i].id);
    for (size_t i = 0; i < totals.days.n; i++) {
        struct day *d = &totals.days.at[i];
        fprintf(f, "d %d %ld %ld\n", d->date, d->screen, d->play);
    }
    for (size_t i = 0; i < totals.titles.n; i++) {
        struct title *t = &totals.titles.at[i];
        fprintf(f, "t %ld %ld %lld %s\n", t->total, t->sessions, t->last, t->path);
        if (t->first)
            fprintf(f, "f %lld %s\n", t->first, t->path);
    }
    for (size_t i = 0; i < totals.title_days.n; i++) {
        struct title_day *d = &totals.title_days.at[i];
        fprintf(f, "p %d %ld %s\n", d->date, d->seconds, d->path);
    }
    bool ok = !fclose(f) && (!totals.damaged || bird_keep_damaged(file_path("playtime-totals"))) &&
              store("playtime-totals", text, size);
    free(text);
    return ok;
}

/* Boots are folded in the journal's order: all up to the last one that is known
 * count already, also when damage took a name from the totals. It is known by its
 * name or, with damage, by a start that is a game's last start in the totals. */
static size_t folded_already(void)
{
    long long offset = 0;
    for (size_t i = events.n; i--;) {
        const struct event *e = &events.at[i];
        if (i + 1 == events.n || strcmp(e->boot, e[1].boot))
            offset = 0;
        if (!offset && e->epoch >= PLAUSIBLE && e->epoch < LATEST)
            offset = e->epoch - e->up;
        if (!strcmp(e->boot, current_boot))
            continue;
        if (folded(e->boot))
            return i + 1;
        for (size_t k = 0; totals.damaged && e->type == 'g' && offset && k < totals.titles.n; k++) {
            const struct title *t = &totals.titles.at[k];
            if (t->last == offset + e->up &&
                !strcmp(*t->path == '@' ? strchr(t->path, ' ') + 1 : t->path, e->rest))
                return i + 1;
        }
    }
    return 0;
}

/* Count the finished boots the totals don't hold yet. */
static bool add_finished(void)
{
    bool added = false;
    size_t old = folded_already();
    for (size_t i = 0; i < events.n; i++) {
        const char *id = events.at[i].boot;
        if (!strcmp(id, current_boot) || folded(id))
            continue;
        if (i >= old)
            add_boot(id, false);
        struct boot boot;
        memcpy(boot.id, id, sizeof(boot.id));
        PUSH(totals.folded, boot);
        added = true;
    }
    return added;
}

/* Bring over what was written to the old journal after we read it. A writer that
 * opened it before the swap may write late, so wait until nobody has it open for
 * writing: only then is a read lease given. Without leases, wait the whole time. */
static void late_lines(int old, off_t from)
{
    char late[4096];
    signal(SIGIO, SIG_IGN); /* a lease may ask for itself back */
    for (int tries = 100; tries--; usleep(2000))
        if (!fcntl(old, F_SETLEASE, F_RDLCK)) {
            fcntl(old, F_SETLEASE, F_UNLCK);
            break;
        }
    int now = open(file_path("play-log"), O_WRONLY | O_APPEND | O_CLOEXEC);
    ssize_t n;
    while (now >= 0 && (n = pread(old, late, sizeof(late), from)) > 0) {
        if (write(now, late, n) != n) {
            perror("bird-playtime: play-log");
            break;
        }
        from += n;
    }
    if (now >= 0)
        close(now);
}

/* Move finished boots into the totals. The totals remember which boots they
 * hold, so a power cut between the two writes cannot count one twice. */
static void fold(const char *journal, size_t size)
{
    if (add_finished() && !save_totals())
        return;
    if (size < TRIM_BYTES || (events.damaged && !bird_keep_damaged(file_path("play-log"))))
        return;
    /* The journal is on another file system than the totals: their new name has to
     * be on the card before what they hold goes from the journal. */
    int folder = open(home_dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    bool safe = folder >= 0 && !fsync(folder);
    if (folder >= 0)
        close(folder);
    if (!safe)
        return;
    char *text = NULL;
    size_t length = 0;
    FILE *f = open_memstream(&text, &length);
    if (!f)
        return;
    size_t name = strlen(current_boot);
    for (const char *line = journal, *stop = line + size, *end; (end = memchr(line, '\n', stop - line)); line = end + 1)
        if (name && (size_t)(end - line) > name + 2 && line[1] == ' ' && !memcmp(line + 2, current_boot, name) &&
            line[name + 2] == ' ')
            fwrite(line, 1, end - line + 1, f);
    /* After a game this runs behind the menu, and a line may come meanwhile:
     * the next game's start, or a sleep. It went to the old file. */
    int old = open(file_path("play-log"), O_RDONLY | O_CLOEXEC);
    if (!fclose(f) && old >= 0 && store("play-log", text, length))
        late_lines(old, size);
    if (old >= 0)
        close(old);
    free(text);
}

static void read_now(void)
{
    const char *value;
    char text[64] = "";
    FILE *f;
    state_dir = (value = getenv("BIRD_PLAYTIME_STATE")) ? value : STATE;
    home_dir = (value = getenv("BIRD_HOME")) ? value : HOME_DIR;
    if ((value = getenv("BIRD_PLAYTIME_BOOT")))
        snprintf(current_boot, sizeof(current_boot), "%s", value);
    else if ((f = fopen("/proc/sys/kernel/random/boot_id", "r"))) {
        if (fgets(text, sizeof(text), f))
            snprintf(current_boot, sizeof(current_boot), "%.8s", text);
        fclose(f);
    }
    /* The person chosen now (Bird/state/player). No file, or 1: the first. */
    *person = 0;
    if ((f = read_optional(file_path("player")))) {
        if (fscanf(f, "%16[a-z0-9]", person) != 1 || !strcmp(person, "1"))
            *person = 0;
        finish_read(f);
    }
    struct timespec up = {0};
    clock_gettime(CLOCK_BOOTTIME, &up);
    now_up = (value = getenv("BIRD_PLAYTIME_UPTIME")) ? atol(value) : up.tv_sec;
    now_epoch = (value = getenv("BIRD_PLAYTIME_EPOCH")) ? atoll(value) : (long long)time(NULL);
}

/* Count again from the files, for a program that stays on for a while. */
static void forget_all(void)
{
    for (size_t i = 0; i < totals.titles.n; i++)
        free(totals.titles.at[i].path);
    for (size_t i = 0; i < totals.title_days.n; i++)
        free(totals.title_days.at[i].path);
    totals.days.n = totals.titles.n = totals.title_days.n = totals.folded.n = 0;
}

static bool collect(void)
{
    size_t size = 0;
    forget_all();
    /* Two readers at once would fold the same boot twice. */
    int lock = open(file_path("playtime.lock"), O_RDWR | O_CREAT | O_CLOEXEC, 0600);
#ifdef PLAYTIME_SCREEN
    if (!kit_lock(lock, "PLAYTIME")) {
        if (lock >= 0)
            close(lock);
        return false;
    }
    reading_lock = lock;
#else
    if (lock < 0 || flock(lock, LOCK_EX)) {
        perror("bird-playtime: lock");
        exit(1);
    }
#endif
    load_totals();
    char *lines = NULL, *journal = load_journal(&size, &lines);
    if (journal && read_only)
        add_finished();
    else if (journal)
        fold(journal, size);
    close(lock);
#ifdef PLAYTIME_SCREEN
    reading_lock = -1;
#endif
    /* The running boot is added in memory only. */
    if (*current_boot)
        add_boot(current_boot, true);
    free(events.at);
    events.at = NULL;
    events.n = events.cap = 0;
    if (lines != journal)
        free(lines);
    free(journal);
    return true;
}

/* code: up to four buttons of the app kit, none when 0. sleep: at the limit
 * the handheld sleeps instead of only saying so. */
struct limits { int daily, bedtime, morning, sleep; char code[8]; };

static int clock_value(const char *s)
{
    int v = atoi(s);
    return v >= 0 && v / 100 < 24 && v % 100 < 60 ? v / 100 * 60 + v % 100 : -1;
}

/* daily=MINUTES, bedtime=HHMM, morning=HHMM. Missing or 0 minutes: off. */
static struct limits limits(void)
{
    struct limits l = { 0, -1, 7 * 60, 0, "" };
    char line[64];
    FILE *f = read_optional(file_path("play-limit"));
    if (!f)
        return l;
    while (fgets(line, sizeof(line), f)) {
        if (!strncmp(line, "daily=", 6))
            l.daily = atoi(line + 6);
        else if (!strncmp(line, "bedtime=", 8))
            l.bedtime = clock_value(line + 8);
        else if (!strncmp(line, "morning=", 8))
            l.morning = clock_value(line + 8);
        else if (!strncmp(line, "sleep=", 6))
            l.sleep = atoi(line + 6);
        else if (!strncmp(line, "code=", 5))
            snprintf(l.code, sizeof(l.code), "%.*s", (int)strcspn(line + 5, "\n"), line + 5);
    }
    finish_read(f);
    return l;
}

/* Time someone allowed on top, for one day: "YYYYMMDD SECONDS UNTIL". UNTIL
 * lets a game be started during bedtime too. */
struct extra { long seconds; long long until; };

static struct extra extra(void)
{
    struct extra x = { 0, 0 };
    int date = 0;
    long seconds = 0;
    long long until = 0;
    FILE *f = read_optional(file_path("play-extra"));
    if (!f)
        return x;
    if (fscanf(f, "%d %ld %lld", &date, &seconds, &until) == 3 &&
        seconds >= 0 && seconds <= 7 * 86400 && until >= 0 && until < LATEST &&
        date == (now_epoch >= PLAUSIBLE ? date_of(now_epoch, NULL) : 0))
        x = (struct extra){ seconds, until };
    finish_read(f);
    return x;
}

/* Seconds until a limit is reached, 0 when it is, -1 without one. */
static long __attribute__((unused)) seconds_left(void)
{
    struct limits l = limits();
    long left = -1;
    bool clock = now_epoch >= PLAUSIBLE;
    if (l.daily > 0) {
        /* Without a clock only this boot can be told apart from before. */
        int today = clock ? date_of(now_epoch, NULL) : 0;
        long used = clock ? day_of(today)->screen : now_up;
        left = l.daily * 60L + extra().seconds - used;
        if (left < 0)
            left = 0;
    }
    if (l.bedtime >= 0 && l.morning >= 0 && l.bedtime != l.morning && clock) {
        time_t t = now_epoch;
        struct tm tm;
        localtime_r(&t, &tm);
        int now = tm.tm_hour * 60 + tm.tm_min;
        int until = (l.bedtime - now + 1440) % 1440;
        bool night = (now - l.bedtime + 1440) % 1440 < (l.morning - l.bedtime + 1440) % 1440;
        long bed = night ? 0 : until * 60L - tm.tm_sec;
        long long allowed = extra().until - now_epoch;
        if (allowed > bed && allowed <= 3600)
            bed = allowed;
        if (left < 0 || bed < left)
            left = bed;
    }
    return left;
}

#ifndef PLAYTIME_LIBRARY
#include "past.h"

static void report(void)
{
    bool clock = now_epoch >= PLAUSIBLE;
    int today = clock ? date_of(now_epoch, NULL) : 0;
    int week = clock ? days_before(now_epoch, 6) : 0;
    for (size_t i = 0; i < totals.days.n; i++) {
        struct day *d = &totals.days.at[i];
        printf("day\t%d\t%ld\t%ld\n", d->date, d->screen, d->play);
    }
    for (size_t i = 0; i < totals.titles.n; i++) {
        struct title *t = &totals.titles.at[i];
        const char *path = mine(t->path);
        if (!path)
            continue;
        long day = 0, seven = 0;
        for (size_t j = 0; clock && j < totals.title_days.n; j++) {
            struct title_day *d = &totals.title_days.at[j];
            if (strcmp(d->path, t->path) || d->date > today)
                continue;
            if (d->date == today)
                day += d->seconds;
            if (d->date >= week)
                seven += d->seconds;
        }
        const char *system = path + sizeof(ROMS) - 1;
        printf("game\t%ld\t%ld\t%ld\t%ld\t%lld\t%.*s\t%s\n", t->total, day, seven, t->sessions,
               t->last, (int)strcspn(system, "/"), system, path);
    }
}

static void history(enum by by)
{
    build_past(by);
    for (size_t i = 0; i < past.n; i++) {
        const struct past *p = &past.at[i];
        printf("period\t%d\t%ld\n", p->start, p->play);
        build_played(p->start, period_end(p->start, by));
        for (size_t j = 0; j < played.n; j++)
            printf("game\t%ld\t%s\n", played.at[j].seconds, played.at[j].path);
    }
}

static void year(int which)
{
    struct year y = year_stats(which);
    printf("year\t%d\t%ld\t%d\t%d\t%d\t%d\t%s\n", which, y.play, y.games, y.days, y.new_games,
           y.streak, y.system);
    for (int m = 0; m < 12; m++)
        printf("month\t%d\t%ld\n", m + 1, y.month[m]);
    for (size_t j = 0; j < played.n; j++)
        printf("game\t%ld\t%s\n", played.at[j].seconds, played.at[j].path);
}

int main(int argc, char **argv)
{
    static const char *const spans[] = { "day", "week", "month" };
    const char *verb = argc > 1 ? argv[1] : "";
    int by = 0, which = 0;
    while (argc == 3 && by < BYS && strcmp(argv[2], spans[by]))
        by++;
    if (argc == 3)
        which = atoi(argv[2]);
    bool ok = argc == 2 ? !strcmp(verb, "report") || !strcmp(verb, "left") :
              argc == 3 && ((!strcmp(verb, "history") && by < BYS) ||
                            (!strcmp(verb, "year") && which > 0));
    if (!ok) {
        fputs("usage: bird-playtime report|left|history day|week|month|year YYYY\n", stderr);
        return 2;
    }
    read_now();
    collect();
    if (!strcmp(verb, "report"))
        report();
    else if (!strcmp(verb, "history"))
        history(by);
    else if (!strcmp(verb, "year"))
        year(which);
    else {
        long left = seconds_left();
        printf("%ld\n", left);
        return left ? 0 : TIME_UP;
    }
    return fflush(stdout) ? 1 : 0;
}
#endif
