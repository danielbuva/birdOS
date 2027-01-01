/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * The playtime screens (docs/PLAYTIME.md): "time" shows what was played, when,
 * and a year in review; "limits" sets the gentle limits. Built with the app kit. */
#define _GNU_SOURCE
#define PLAYTIME_LIBRARY
#define PLAYTIME_SCREEN
#include "bird-lock.h"
#include "bird-kit-layout.h"
#include "bird-read.h"
static size_t *title_slot(const char *path);
#include "playtime.c"
#include "code.h"
#include "past.h"
#include "cover.h"
#include "png.h"

#define MEDIA "/storage/media"

/* A long history can have two lines per title. Keep their positions during
 * the count, so the next line doesn't have to scan every earlier title.
 * Indices survive a move of the array. Zero means the slot is unused. */
static size_t *positions, room;

static size_t *find_slot(const char *path)
{
    size_t i = art_hash(path) & (room - 1);
    while (positions[i] && strcmp(totals.titles.at[positions[i] - 1].path, path))
        i = (i + 1) & (room - 1);
    return &positions[i];
}

static size_t *title_slot(const char *path)
{
    if (totals.titles.n < 32)
        return NULL;
    if (totals.titles.n >= room / 2) {
        size_t capacity = 128;
        while (totals.titles.n >= capacity / 2)
            capacity *= 2;
        size_t *more = calloc(capacity, sizeof(*more));
        if (!more)
            return NULL;                /* use the ordinary search */
        free(positions);
        positions = more;
        room = capacity;
        for (size_t i = 0; i < totals.titles.n; i++)
            *find_slot(totals.titles.at[i].path) = i + 1;
    }
    return find_slot(path);
}

static void duration(char *out, size_t size, long seconds)
{
    long minutes = seconds / 60;
    if (minutes >= 60)
        snprintf(out, size, "%ldH %02ldM", minutes / 60, minutes % 60);
    else
        snprintf(out, size, "%ldM", minutes);
}

/* ---- What was played ---- */

enum view { GAMES, SYSTEMS, HISTORY, YEAR, VIEWS };
enum period { ALL, WEEK, TODAY, PERIODS };

/* Systems and periods have their own labels. The list of games already has
 * everything it needs in played, including the order to draw them in. */
struct row { char label[96]; long seconds; };
struct rows { struct row *at; size_t n, cap; };
/* The main list, and the list of one period opened from it. */
static struct rows rows, inside;

static int by_seconds(const void *a, const void *b)
{
    long x = ((const struct row *)a)->seconds, y = ((const struct row *)b)->seconds;
    return x < y ? 1 : x > y ? -1 : 0;
}

/* A game's file without its folder and ending. */
static void game_name(char *out, size_t size, const char *path)
{
    const char *name = strrchr(path, '/');
    name = name ? name + 1 : path;
    const char *dot = strrchr(name, '.');
    snprintf(out, size, "%.*s", dot ? (int)(dot - name) : (int)strlen(name), name);
}

/* Format only the seven visible rows. NULL data selects the games. */
static const char *row_label(void *data, int i)
{
    static char name[96];
    if (data)
        return ((struct rows *)data)->at[i].label;
    game_name(name, sizeof(name), played.at[i].path);
    return name;
}

static const char *row_value(void *data, int i)
{
    static char value[40];
    duration(value, sizeof(value), data ? ((struct rows *)data)->at[i].seconds : played.at[i].seconds);
    return value;
}

static const struct kit_list empty_list = { .label = row_label, .value = row_value, .rows = 7, .scale = 2 };

static void list_rows(struct kit_list *list, struct rows *of)
{
    list->data = of;
    list->count = of ? of->n : played.n;
}

static const char *const month_names[] = { "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG",
                                           "SEP", "OCT", "NOV", "DEC" };

/* English writes the month first; the translations put the day first. */
static bool month_first(void)
{
    return !strcmp(kit_word("WEEK OF %d %s %d"), "WEEK OF %d %s %d");
}

static void date_text(char *out, size_t size, long long when)
{
    if (when < PLAUSIBLE) {
        snprintf(out, size, "UNKNOWN");
        return;
    }
    int date = date_of(when, NULL);
    const char *month = kit_word(month_names[date / 100 % 100 - 1]);
    if (month_first())
        snprintf(out, size, "%s %d, %d", month, date % 100, date / 10000);
    else
        snprintf(out, size, "%d %s %d", date % 100, month, date / 10000);
}

static void period_text(char *out, size_t size, int start, enum by by)
{
    static const char *const days[] = { "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT" };
    const char *month = kit_word(month_names[start / 100 % 100 - 1]);
    if (by == BY_MONTH)
        snprintf(out, size, "%s %d", month, start / 10000);
    else if (by == BY_WEEK && month_first())
        snprintf(out, size, "WEEK OF %s %d, %d", month, start % 100, start / 10000);
    else if (by == BY_WEEK)
        snprintf(out, size, kit_word("WEEK OF %d %s %d"), start % 100, month, start / 10000);
    else if (month_first())
        snprintf(out, size, "%s, %s %d, %d", days[day_weekday(day_number(start))], month, start % 100,
                 start / 10000);
    else
        snprintf(out, size, "%s %d %s %d", kit_word(days[day_weekday(day_number(start))]), start % 100,
                 month, start / 10000);
}

static void system_rows(struct rows *to)
{
    to->n = 0;
    for (size_t i = 0; i < played.n; i++) {
        const struct played *p = &played.at[i];
        struct row r = { .seconds = p->seconds };
        system_of(r.label, sizeof(r.label), p->path);
        size_t j = 0;
        while (j < to->n && strcmp(to->at[j].label, r.label))
            j++;
        if (j == to->n)
            PUSH(*to, r);
        else
            to->at[j].seconds += p->seconds;
    }
    if (to->n)
        qsort(to->at, to->n, sizeof(*to->at), by_seconds);
}

/* Games or systems over all time, the last 7 days or today. All time comes from
 * the game's totals, which also hold what was played without a clock. */
static void build_totals(bool systems, enum period period)
{
    if (period != ALL) {
        if (now_epoch >= PLAUSIBLE) {
            int today = date_of(now_epoch, NULL);
            build_played(period == TODAY ? today : days_before(now_epoch, 6), today);
        } else
            played.n = 0;
    } else {
        played.n = 0;
        for (size_t i = 0; i < totals.titles.n; i++) {
            const char *path = mine(totals.titles.at[i].path);
            if (path)
                PUSH(played, ((struct played){ path, totals.titles.at[i].total }));
        }
        if (played.n)
            qsort(played.at, played.n, sizeof(*played.at), longest_first);
    }
    if (systems)
        system_rows(&rows);
}

static void build_history(enum by by)
{
    rows.n = 0;
    build_past(by);
    for (size_t i = 0; i < past.n; i++) {
        struct row r = { .seconds = past.at[i].play };
        /* Preserve the original history label's 48-byte formatting limit. */
        period_text(r.label, 48, past.at[i].start, by);
        PUSH(rows, r);
    }
}

/* ---- One game ---- */

struct facts { int x, y, step; };

static void fact(struct facts *at, const char *name, const char *value)
{
    int column = kit_text_width(name, 2) + 6;
    int x = at->x + (column > 156 ? column : 156);
    kit_text(at->x, at->y, 2, KIT_QUIET, name);
    kit_text_cut(x, at->y, KIT_W - (KIT_NARROW ? 16 : 30) - x, 2, KIT_TEXT, value);
    at->y += at->step;
}

/* The picture, when the scraper has one, and everything about the game. */
static void details(const char *path)
{
    const struct title *t = record_of(path);
    char name[96], text[32];
    int w = 0, h = 0, x = 50, y = 84;
    if (!t)
        return;
    uint32_t *pixels = cover(path, &w, &h);
    kit_page("GAME");
    if (pixels) {
        /* Older cards can have the full 288 pixels even on a narrow screen. */
        int left = KIT_NARROW ? 16 : 40;
        int box = KIT_NARROW && w <= (int)ART_NARROW_WIDTH ? ART_NARROW_WIDTH : ART_WIDTH;
        int start = left + (box - w) / 2;
        uint32_t *to = kit_rows(y, h) + start;
        for (int row = 0; row < h; row++)
            memcpy(to + row * KIT_W, pixels + row * w, w * sizeof(*pixels));
        kit_changed(start, y, w, h);
        free(pixels);
        x = left + box + (KIT_NARROW ? 16 : 22);
    }
    game_name(name, sizeof(name), path);
    y = kit_text_wrap(x, y, KIT_W - (KIT_NARROW ? 16 : 30) - x, 2, KIT_ACTIVE, name) + 6;
    struct facts at = { x, y, 30 };
    /* Leave all eight rows above the two-line help, even with a long name. */
    if (KIT_NARROW && y + 7 * at.step + 22 > KIT_H - 54)
        at.step = (KIT_H - 54 - y - 22) / 7;
    system_of(text, sizeof(text), path);
    fact(&at, "SYSTEM", text);
    duration(text, sizeof(text), t->total);
    fact(&at, "PLAYED", text);
    snprintf(text, sizeof(text), "%ld", t->sessions);
    fact(&at, "TIMES PLAYED", text);
    duration(text, sizeof(text), t->sessions ? t->total / t->sessions : 0);
    fact(&at, "ON AVERAGE", text);
    date_text(text, sizeof(text), t->first);
    fact(&at, "FIRST", text);
    date_text(text, sizeof(text), t->last);
    fact(&at, "LAST", text);
    if (now_epoch >= PLAUSIBLE) {
        long year = 0, month = 0;
        int today = date_of(now_epoch, NULL), from = days_before(now_epoch, 29);
        for (size_t i = 0; i < totals.title_days.n; i++) {
            const struct title_day *d = &totals.title_days.at[i];
            const char *own = mine(d->path);
            if (!own || strcmp(own, path))
                continue;
            if (d->date / 10000 == today / 10000)
                year += d->seconds;
            if (d->date >= from && d->date <= today)
                month += d->seconds;
        }
        duration(text, sizeof(text), year);
        fact(&at, "THIS YEAR", text);
        duration(text, sizeof(text), month);
        fact(&at, "LAST 30 DAYS", text);
    }
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_A)))
            return;
    }
}

/* ---- One day, week or month ---- */

static void draw_period(struct kit_list *list, const char *title, long play, long screen,
                        bool systems)
{
    char status[128], a[16], b[16];
    duration(a, sizeof(a), play);
    duration(b, sizeof(b), screen);
    snprintf(status, sizeof(status), kit_word("PLAYED %s, SCREEN %s"), a, b);
    kit_page(title);
    kit_status(status);
    kit_help(systems ? "X GAMES   B BACK" : "A DETAILS   X SYSTEMS   B BACK");
    list_rows(list, systems ? &inside : NULL);
    kit_list_draw(list);
}

static void show_period(const struct past *p, enum by by)
{
    struct kit_list list = empty_list;
    char title[48];
    bool systems = false;
    int end = period_end(p->start, by);
    long play = p->play, screen = p->screen;
    period_text(title, sizeof(title), p->start, by);
    build_played(p->start, end);
    draw_period(&list, title, play, screen, systems);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return;
        if (kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS)
            continue;
        if (e.code == KIT_X) {
            systems = !systems;
            if (systems)
                system_rows(&inside);
            list.selected = list.top = 0;
        } else if (e.code == KIT_A && !systems && played.n)
            details(played.at[list.selected].path);
        else
            continue;
        draw_period(&list, title, play, screen, systems);
    }
}

/* ---- The year ---- */

static void centered(int middle, int y, int scale, uint32_t color, const char *text)
{
    kit_text(middle - (kit_text_width(text, scale) - scale) / 2, y, scale, color, text);
}

/* A game's picture made to fit a box, each pixel the mean of what it covers. */
static void thumbnail(const char *path, int x, int y)
{
    enum { box_w = 200, box_h = 132 };
    int w = 0, h = 0;
    uint32_t *from = cover(path, &w, &h);
    if (!from) {
        char system[32];
        system_of(system, sizeof(system), path);
        kit_fill(x + 30, y, box_w - 60, box_h, KIT_PANEL);
        if (KIT_NARROW && kit_text_width(system, 2) > box_w)
            kit_text_cut(x, y + box_h / 2 - 9, box_w, 2, KIT_QUIET, system);
        else
            centered(x + box_w / 2, y + box_h / 2 - 9, 2, KIT_QUIET, system);
        return;
    }
    int to_w = box_w, to_h = h * box_w / w;
    if (to_h > box_h)
        to_h = box_h, to_w = w * box_h / h;
    if (to_w < 1) to_w = 1;
    if (to_h < 1) to_h = 1;
    x += (box_w - to_w) / 2;
    y += (box_h - to_h) / 2;
    uint32_t *to = kit_rows(y, to_h) + x;
    /* Every row uses the same source columns. Reuse their boundaries. */
    uint16_t edge[box_w + 1];
    for (int i = 0; i <= to_w; i++)
        edge[i] = i * w / to_w;
    for (int j = 0; j < to_h; j++) {
        int y0 = j * h / to_h, y1 = (j + 1) * h / to_h;
        if (y1 == y0) y1++;
        for (int i = 0; i < to_w; i++) {
            int x0 = edge[i], x1 = edge[i + 1];
            if (x1 == x0) x1++;
            if (x1 == x0 + 1 && y1 == y0 + 1) {
                to[j * KIT_W + i] = from[y0 * w + x0];
                continue;
            }
            unsigned red = 0, green = 0, blue = 0, n = 0;
            for (int v = y0; v < y1; v++)
                for (int u = x0; u < x1; u++, n++) {
                    uint32_t c = from[v * w + u];
                    red += c >> 16 & 255, green += c >> 8 & 255, blue += c & 255;
                }
            to[j * KIT_W + i] = red / n << 16 | green / n << 8 | blue / n;
        }
    }
    kit_changed(x, y, to_w, to_h);
    free(from);
}

/* The chosen person's name, once the handheld has names (Bird/players/names,
 * lines of "ID<TAB>NAME<TAB>KIND"). Without that file it is "". */
static char name_of_person[32];

static void read_name(void)
{
    char line[128], path[512];
    const char *id = *person ? person : "1";
    snprintf(path, sizeof(path), "%s/../players/names", state_dir);
    FILE *f = read_optional(path);
    if (!f)
        return;
    while (fgets(line, sizeof(line), f)) {
        char *tab = strchr(line, '\t');
        if (!tab || (size_t)(tab - line) != strlen(id) || strncmp(line, id, tab - line))
            continue;
        snprintf(name_of_person, sizeof(name_of_person), "%.*s", (int)strcspn(tab + 1, "\t\n"),
                 tab + 1);
        break;
    }
    finish_read(f);
    if (!*name_of_person)
        snprintf(name_of_person, sizeof(name_of_person), "PLAYER %s", id);
}

/* The card of a year: what the screen shows and what is saved as a picture. */
static void draw_card(int which, bool so_far)
{
    static const char *const initials[] = { "J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D" };
    struct year y = year_stats(which);
    char text[96], value[32];
    long most = 1;
    snprintf(text, sizeof(text), "%s %d%s%s", *name_of_person ? name_of_person : kit_word("MY"), which,
             so_far ? " " : "", so_far ? kit_word("SO FAR") : "");
    kit_page(text);

    static const char *const words[] = { "PLAYED", "GAMES", "DAYS" };
    for (int i = 0; i < 3; i++) {
        if (!i)
            duration(value, sizeof(value), y.play);
        else
            snprintf(value, sizeof(value), "%d", i == 1 ? y.games : y.days);
        int middle = KIT_W / 2 + (i - 1) * 210;
        int scale = KIT_NARROW && kit_text_width(value, 4) - 4 > 200 ? 3 : 4;
        centered(middle, 80, scale, KIT_ACTIVE, value);
        centered(middle, 122, 2, KIT_QUIET, words[i]);
    }

    for (int i = 0; i < 3 && i < (int)played.n; i++) {
        int x = KIT_W / 2 + (i - 1) * 210 - 100;
        thumbnail(played.at[i].path, x, 148);
        game_name(value, sizeof(value), played.at[i].path);
        char *region = strstr(value, " ("); /* no room for it on the card */
        if (region && region != value)
            *region = 0;
        if (kit_text_width(value, 2) <= 200)
            centered(x + 100, 288, 2, KIT_TEXT, value);
        else
            kit_text_cut(x, 288, 200, 2, KIT_TEXT, value);
        duration(value, sizeof(value), played.at[i].seconds);
        centered(x + 100, 310, 2, KIT_QUIET, value);
    }

    snprintf(text, sizeof(text), kit_word("MOST PLAYED: %s.  %d NEW.  LONGEST STREAK: %d DAYS."), y.system,
             y.new_games, y.streak);
    int bottom = KIT_NARROW ? 400 : 408, chart = 46;
    if (KIT_NARROW && kit_text_width(text, 2) - 2 > KIT_W - 20) {
        kit_text_wrap(10, 334, KIT_W - 20, 2, KIT_TEXT, text);
        chart = 20;
    } else {
        centered(KIT_W / 2, 338, 2, KIT_TEXT, text);
    }

    for (int m = 0; m < 12; m++)
        if (y.month[m] > most)
            most = y.month[m];
    for (int m = 0; m < 12; m++) {
        int x = KIT_W / 2 - 276 + m * 46, tall = y.month[m] * chart / most;
        if (y.month[m] && tall < 3)
            tall = 3;
        kit_fill(x, bottom - tall, 36, tall ? tall : 1, tall == chart ? KIT_ACTIVE : tall ? KIT_TEXT : KIT_PANEL);
        centered(x + 18, bottom + 6, 2, KIT_QUIET, initials[m]);
    }
}

/* The card without the help line, twice as large, into the photos. */
static bool save_card(int which, bool so_far)
{
    const char *media = getenv("BIRD_MEDIA");
    char path[512];
    snprintf(path, sizeof(path), "%s/Photos", media ? media : MEDIA);
    mkdir(path, 0755);
    snprintf(path, sizeof(path), "%s/Photos/My year", media ? media : MEDIA);
    mkdir(path, 0755);
    /* A name may hold what a card's file names can't. */
    char who[sizeof(name_of_person)];
    snprintf(who, sizeof(who), "%s", *name_of_person ? name_of_person : "My");
    for (char *c = who; *c; c++)
        if ((unsigned char)*c < 32 || strchr("\"*/:<>?\\|", *c))
            *c = '-';
    snprintf(path, sizeof(path), "%s/Photos/My year/%s %d.png", media ? media : MEDIA, who, which);
    draw_card(which, so_far);
    return write_png(path, kit_rows(0, KIT_H), KIT_W, KIT_H, 2);
}

/* ---- The four views ---- */

/* X changes the period but leaves the title and button legend in place.
 * Clear the whole list band, including the gaps where tall glyphs can end.
 * Switching to or from the empty message uses the ordinary full page. */
static void draw_totals(struct kit_list *list, enum view view, enum period period, enum by by, bool same_view)
{
    static const char *const titles[] = { "PLAYTIME / GAMES", "PLAYTIME / SYSTEMS",
                                          "PLAYTIME / HISTORY" };
    static const char *const periods[] = { "ALL TIME", "LAST 7 DAYS", "TODAY" };
    static const char *const spans[] = { "BY DAY", "BY WEEK", "BY MONTH" };
    char status[128], play[16], screen[16];
    const char *line = status;
    int previous = list->count;
    list_rows(list, view == GAMES ? NULL : &rows);
    same_view = same_view && previous && list->count;
    if (same_view)
        kit_fill(0, list->y, KIT_W, list->rows * 32, KIT_BACK);
    else
        kit_page(titles[view]);
    if (view == HISTORY) {
        line = spans[by];
    } else {
        int today = now_epoch >= PLAUSIBLE ? date_of(now_epoch, NULL) : 0;
        struct day *d = day_of(today);
        duration(play, sizeof(play), today ? d->play : 0);
        duration(screen, sizeof(screen), today ? d->screen : 0);
        snprintf(status, sizeof(status), kit_word("%s. TODAY %s, SCREEN %s"), kit_word(periods[period]), play, screen);
    }
#if KIT_NARROW
    kit_status_margin(line, 12);
#else
    kit_status(line);
#endif
    if (!same_view)
        kit_help(view == GAMES ? "A DETAILS   X PERIOD   L1 R1 VIEW   B BACK" :
                 view == SYSTEMS ? "X PERIOD   L1 R1 VIEW   B BACK" :
                                   "A OPEN   X DAY WEEK MONTH   L1 R1 VIEW   B BACK");
    if (list->selected >= list->count)
        list->selected = list->top = 0;
    if (list->count)
        kit_list_draw(list);
    else
        kit_text_center(200, 3, KIT_QUIET, "NOTHING PLAYED YET");
}

static void draw_view(struct kit_list *list, enum view view, enum period period, enum by by,
                      int which, bool more_years)
{
    if (view == YEAR) {
        if (which) {
            draw_card(which, now_epoch >= PLAUSIBLE && date_of(now_epoch, NULL) / 10000 == which &&
                             date_of(now_epoch, NULL) % 10000 < 1231);
            kit_help(more_years ? "A SAVE   LEFT RIGHT YEAR   L1 R1 VIEW   B BACK" :
                               "A SAVE PICTURE   L1 R1 VIEW   B BACK");
        } else {
            kit_page("PLAYTIME / YEAR");
            kit_text_center(200, 3, KIT_QUIET, "NOTHING PLAYED YET");
            kit_help("L1 R1 VIEW   B BACK");
        }
        return;
    }
    draw_totals(list, view, period, by, false);
}

static void build(enum view view, enum period period, enum by by)
{
    if (view == HISTORY)
        build_history(by);
    else if (view != YEAR)
        build_totals(view == SYSTEMS, period);
}

static void show_time(void)
{
    struct kit_list list = empty_list;
    enum view view = GAMES;
    enum period period = ALL;
    enum by by = BY_DAY;
    int found[16], count = -1, at = 0;
    build(view, period, by);
    draw_view(&list, view, period, by, 0, false);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return;
        if (view != YEAR && kit_list_event(&list, e))
            continue;
        if (e.type != KIT_PRESS)
            continue;
        bool moved = true; /* the list starts at its top again */
        if (e.code == KIT_L1)
            view = (view + VIEWS - 1) % VIEWS;
        else if (e.code == KIT_R1)
            view = (view + 1) % VIEWS;
        else if (e.code == KIT_X && (view == GAMES || view == SYSTEMS))
            period = (period + 1) % PERIODS;
        else if (e.code == KIT_X && view == HISTORY)
            by = (by + 1) % BYS;
        else if (view == YEAR && e.code == KIT_LEFT && at + 1 < count)
            at++;
        else if (view == YEAR && e.code == KIT_RIGHT && at)
            at--;
        else if (e.code == KIT_A && view == GAMES && played.n) {
            details(played.at[list.selected].path);
            moved = false;
        } else if (e.code == KIT_A && view == HISTORY && rows.n) {
            /* The rows and the periods are in the same order. */
            show_period(&past.at[list.selected], by);
            moved = false;
        } else if (e.code == KIT_A && view == YEAR && count) {
            bool so_far = now_epoch >= PLAUSIBLE && date_of(now_epoch, NULL) / 10000 == found[at] &&
                          date_of(now_epoch, NULL) % 10000 < 1231;
            if (save_card(found[at], so_far))
                kit_message("SAVED", "IT'S IN PHOTOS UNDER MY YEAR. SEND IT WITH FILE SHARING.");
            else
                kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
            moved = false;
        } else
            continue;
        if (moved) {
            list.selected = list.top = 0;
            if (view == YEAR && count < 0) {
                count = years(found, 16);
                if (count)
                    read_name();
            }
            build(view, period, by);
            if (e.code == KIT_X) {
                draw_totals(&list, view, period, by, true);
                continue;
            }
        }
        draw_view(&list, view, period, by, count > 0 ? found[at] : 0, count > 1);
    }
}

/* ---- Limits ---- */

enum setting { DAILY, BEDTIME, MORNING, AT_LIMIT, CODE, USED, SETTINGS };

static const int daily_choices[] = { 0, 30, 45, 60, 90, 120, 180, 240 };
static struct limits set;

static int clock_text(int minutes) { return minutes / 60 * 100 + minutes % 60; }

static bool set_damaged;        /* the file holds more, or other things, than was understood */

static int limits_text(char *text, size_t size)
{
    int n = snprintf(text, size, "daily=%d\n", set.daily);
    if (set.bedtime >= 0)
        n += snprintf(text + n, size - n, "bedtime=%04d\n", clock_text(set.bedtime));
    return n + snprintf(text + n, size - n, "morning=%04d\nsleep=%d\ncode=%s\n",
                        clock_text(set.morning), set.sleep, set.code);
}

static bool other_text(void)
{
    char text[128], saved[129];
    FILE *f = read_optional(file_path("play-limit"));
    if (!f)
        return false;
    size_t n = fread(saved, 1, sizeof(saved), f);
    finish_read(f);
    return n && (n != (size_t)limits_text(text, sizeof(text)) || memcmp(saved, text, n));
}

/* No limit, no file: the base then does nothing at all. */
static bool save_limits(void)
{
    char text[128];
    if (set_damaged && !bird_keep_damaged(file_path("play-limit")))
        return false;
    set_damaged = false;
    if (!set.daily && set.bedtime < 0 && !*set.code) {
        unlink(file_path("play-limit"));
        return true;
    }
    return store("play-limit", text, limits_text(text, sizeof(text)));
}

static const char *setting_label(void *data, int i)
{
    static const char *const names[] = { "DAILY TIME LIMIT", "BEDTIME", "BEDTIME ENDS", "WHEN LIMIT REACHED",
                                         "SCREEN TIME CODE", "USED TODAY" };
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
        return set.sleep ? "SLEEP" : "REMIND ONLY";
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
    kit_page("SCREEN TIME LIMITS");
    kit_list_draw(list);
    kit_status("LIMITS NEVER CLOSE A GAME OR CHANGE SAVES.");
    kit_help("LEFT RIGHT CHANGE   B BACK");
}

static void show_limits(void)
{
    struct kit_list list = { .count = SETTINGS, .label = setting_label, .value = setting_value };
    set = limits();
    if (set.morning < 0)
        set.morning = 7 * 60;
    if (!is_code(set.code))
        *set.code = 0;
    set_damaged = other_text();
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
                    kit_message("CODES DON'T MATCH", "NO CODE WAS SET.");
            }
        } else
            change(list.selected, step);
        if (!save_limits()) {
            set = old;
            kit_message("NOT SAVED", "COULDN'T WRITE TO THE CARD.");
        }
        draw_limits(&list);
    }
}

int main(int argc, char **argv)
{
    bool limit_screen = argc > 1 && !strcmp(argv[1], "limits");
    if (!kit_open(0)) {
        fputs("bird-playtime: no panel or no buttons\n", stderr);
        return 1;
    }
    kit_page(limit_screen ? "SCREEN TIME LIMITS" : "PLAYTIME");
    kit_show();
    read_now();
    bool counted = collect();
    free(positions);
    positions = NULL;
    room = 0;
    if (counted) {
        if (limit_screen)
            show_limits();
        else
            show_time();
    }
    kit_close();
    return 0;
}
