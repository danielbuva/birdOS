/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * What the battery journal says (README.md). The handheld can't measure the
 * current it draws, so everything here comes from the gauge's whole percents
 * and the clock, and an estimate is given as a range. */
#ifndef BIRD_BATTERY_HISTORY_H
#define BIRD_BATTERY_HISTORY_H

#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../kit/bird-read.h"
#include "../kit/bird-write.h"

#define PLAUSIBLE 1700000000LL
#define LAST_EPOCH 4102444800LL /* 2100: a later one is damage */
#define LONGEST_UP (LAST_EPOCH / 2)
#define LONGEST_STEP 3600       /* one percent never lasts this long awake */
#define RECENT_SECONDS (6 * 3600)
#define ENOUGH_PERCENT 5
#define ENOUGH_SECONDS 1200
#define GAUGE_DOUBT 2           /* percent: a whole step may be missing at each end */
#define MAX_TITLES 128

struct mark { char type, boot[9], state; int percent; long up; long long epoch; };
struct play { char boot[9]; bool named; long from, to; char *path; };
struct use { long seconds; int percent; };
struct title_use { const char *path; struct use use; };

struct history {
    struct mark *marks;
    size_t count;
    struct play *plays;
    size_t play_count;
    struct use games, menu, asleep;     /* the recent ones, then all sleep */
    struct title_use titles[MAX_TITLES];
    int title_count;
};

static inline void *history_more(void *at, size_t count, size_t size)
{
    if (count && (count < 64 || (count & (count - 1))))
        return at;
    at = realloc(at, (count ? count * 2 : 64) * size);
    if (!at)
        exit(1);
    return at;
}

static inline FILE *history_open(const char *path, long limit);

/* A new card has no journals. An unreadable one needs the app error screen. */
static inline FILE *history_file(const char *path, off_t *size)
{
    FILE *f = bird_read_size(path, size);
    if (!f && errno != ENOENT)
        exit(1);
    return f;
}

/* "<type> <boot> <uptime> <epoch> <percent> <d|c>". A torn line is skipped. */
static inline void history_marks(struct history *h, const char *path, long limit)
{
    char line[256];
    FILE *f = history_open(path, limit);
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        struct mark m = {0};
        if (line[0] == '\n' || !strchr(line, '\n') ||
            sscanf(line, "%c %8s %ld %lld %d %c", &m.type, m.boot, &m.up, &m.epoch, &m.percent, &m.state) != 6 ||
            !strchr("asw", m.type) || strlen(m.boot) != 8 || m.up < 0 || m.up > LONGEST_UP || m.percent < 0 || m.percent > 100 ||
            (m.state != 'c' && m.state != 'd'))
            continue;
        if (m.epoch < 0 || m.epoch > LAST_EPOCH)
            m.epoch = 0;        /* as before the clock was set */
        h->marks = history_more(h->marks, h->count, sizeof(m));
        h->marks[h->count++] = m;
    }
    if (ferror(f))
        exit(1);
    fclose(f);
}

/* Games and ports from the playtime journal: "g" with an address, then "e". */
static inline void history_plays(struct history *h, const char *path)
{
    static const char roms[] = "/storage/roms/";
    char line[1024];
    bool open = false;
    if (h->count < 2)           /* No interval to match to a game. */
        return;
    FILE *f = history_file(path, NULL);
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        char boot[9], type = line[0];
        if (type != 'g' && type != 'e')
            continue;
        long up;
        long long epoch;
        int at = 0;
        char *end = strchr(line, '\n');
        if (!end)
            continue;
        *end = 0;
        if (sscanf(line, "%c %8s %ld %lld%n", &type, boot, &up, &epoch, &at) != 4)
            continue;
        if (open) { /* also a start that never saw its end */
            struct play *p = &h->plays[h->play_count - 1];
            if (!strcmp(p->boot, boot))
                p->to = up;
            open = false;
        }
        if (type != 'g' || line[at] != ' ' || strncmp(line + at + 1, roms, sizeof(roms) - 1))
            continue;
        h->plays = history_more(h->plays, h->play_count, sizeof(*h->plays));
        struct play *p = &h->plays[h->play_count++];
        memcpy(p->boot, boot, sizeof(boot));
        p->from = up;
        p->to = -1; /* still running, or cut off: until the boot's last mark */
        p->named = false;
        p->path = strdup(line + at + 1);
        if (!p->path)
            exit(1);
        open = true;
    }
    if (ferror(f))
        exit(1);
    fclose(f);
}

static inline struct play *history_game(struct history *h, const char *boot, long up, size_t *end)
{
    /* An earlier point in this boot cannot match a later start or another boot.
     * Keep a session that ended before this point. It may match the next one. */
    while (*end) {
        struct play *p = &h->plays[*end - 1];
        if (p->from <= up && !strcmp(p->boot, boot)) {
            if (p->to < 0 || up <= p->to)
                return p;
            /* Keep the newest candidate's index for the next interval,
             * but only older plays can match this one. */
            for (size_t i = *end - 1; i--;) {
                p = &h->plays[i];
                if (p->from <= up && (p->to < 0 || up <= p->to) && !strcmp(p->boot, boot))
                    return p;
            }
            return NULL;
        }
        (*end)--;
    }
    return NULL;
}

static inline void history_add(struct use *use, long seconds, int percent)
{
    use->seconds += seconds;
    use->percent += percent;
}

/* Newest first, so the estimates follow how the handheld is used now. */
static inline void history_sum(struct history *h)
{
    size_t end = h->play_count;
    const char *boot = NULL;
    long last = 0;
    struct play *previous_play = NULL;
    int previous_title = 0;
    for (size_t i = h->count; i-- > 1;) {
        const struct mark *from = &h->marks[i - 1], *to = &h->marks[i];
        long seconds = to->up - from->up;
        int lost = from->percent - to->percent;
        if (strcmp(from->boot, to->boot) || seconds <= 0 || from->state != 'd' || to->state != 'd')
            continue;
        if (from->type == 's') {
            if (to->type == 'w')
                history_add(&h->asleep, seconds, lost);
            continue;
        }
        if (seconds > LONGEST_STEP)
            continue;
        long up = from->up + seconds / 2;
        if (boot && (up > last || strcmp(from->boot, boot)))
            end = h->play_count;
        boot = from->boot;
        last = up;
        struct play *p = history_game(h, boot, up, &end);
        struct use *recent = p ? &h->games : &h->menu;
        if (recent->seconds < RECENT_SECONDS)
            history_add(recent, seconds, lost);
        if (!p)
            continue;
        /* Adjacent gauge intervals commonly belong to the same play.
         * The play array and title indices stay fixed while summing.
         * Retain its resolved index (including the full-table result),
         * without keeping a second index or another path allocation. */
        if (p != previous_play) {
            int t = 0;
            while (t < h->title_count && strcmp(h->titles[t].path, p->path))
                t++;
            if (t == h->title_count && t < MAX_TITLES) {
                h->titles[h->title_count++].path = p->path;
                p->named = true;
            }
            previous_play = p;
            previous_title = t;
        }
        if (previous_title < MAX_TITLES)
            history_add(&h->titles[previous_title].use, seconds, lost);
    }
    /* Only one name per game belongs to the list. No page uses the sessions. */
    for (size_t i = 0; i < h->play_count; i++)
        if (!h->plays[i].named)
            free(h->plays[i].path);
    free(h->plays);
    h->plays = NULL;
    h->play_count = 0;
}

static inline bool history_enough(struct use use)
{
    return use.percent >= ENOUGH_PERCENT && use.seconds >= ENOUGH_SECONDS;
}

/* Seconds that `percent` of charge lasts at this rate: the least and the most. */
static inline void history_lasts(struct use use, int percent, long *low, long *high)
{
    *low = (long)((long long)use.seconds * percent / (use.percent + GAUGE_DOUBT));
    *high = (long)((long long)use.seconds * percent / (use.percent - GAUGE_DOUBT));
}

/* "3 H", "2 H 30 TO 3 H 30" and the like, in half hours. */
static inline void history_half_hours(char *out, size_t size, long seconds)
{
    long halves = (seconds + 900) / 1800;
    if (halves < 2)
        snprintf(out, size, "%s", kit_word(halves ? "30 MIN" : "UNDER 30 MIN"));
    else
        snprintf(out, size, halves % 2 ? "%ld H 30" : "%ld H", halves / 2);
}

static inline void history_range(char *out, size_t size, struct use use, int percent)
{
    char low[24], high[24];
    long least, most;
    if (!history_enough(use)) {
        snprintf(out, size, "NOT ENOUGH DATA YET");
        return;
    }
    history_lasts(use, percent, &least, &most);
    history_half_hours(low, sizeof(low), least);
    history_half_hours(high, sizeof(high), most);
    if (strcmp(low, high))
        snprintf(out, size, kit_word("%s TO %s"), low, high);
    else
        snprintf(out, size, kit_word("ABOUT %s"), low);
}

/* Keeps the newer half of a journal that has grown too long. A mark appended
 * during these few calls is lost, which costs one step of the graph. */
static inline FILE *history_open(const char *path, long limit)
{
    char temp[560];
    off_t size;
    FILE *f = history_file(path, &size), *out;
    if (!f || size <= limit)
        return f;
    if (fseek(f, -limit / 2, SEEK_END)) {
        fclose(f);
        return history_file(path, NULL);
    }
    for (int c; (c = fgetc(f)) != EOF && c != '\n';)
        ;
    snprintf(temp, sizeof(temp), "%s.new", path);
    /* A full card must not take the screen away: the journal stays as it
     * was, is read whole and is trimmed another time. */
    if ((out = bird_create(temp))) {
        char block[4096];
        size_t n;
        bool ok = fputc('\n', out) == '\n';
        while (ok && (n = fread(block, 1, sizeof(block), f)))
            ok = fwrite(block, 1, n, out) == n;
        /* On the card before it takes the old one's place. */
        ok = !ferror(f) && ok && !fflush(out) && !fsync(fileno(out));
        ok = !fclose(out) && ok;
        if (!ok || rename(temp, path))
            remove(temp);
    }
    fclose(f);
    return history_file(path, NULL);
}

#endif
