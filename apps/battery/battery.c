/* SPDX-License-Identifier: GPL-2.0-or-later
 * Battery history: what is left, the last day, and what each game uses (README.md).
 * It reads the journals when it is opened and nothing runs otherwise. */
#include <time.h>
#include "../kit/bird-kit.h"
#include "history.h"

#define TRIM_BYTES (256 * 1024)
#define DAY 86400

enum { NOW, LAST_DAY, GAMES, PAGES };
static struct history history;
static struct kit_list list;
static int order[MAX_TITLES], listed;
static int percent = -1;
static bool cable;
static long long epoch;

static const char *env_or(const char *name, const char *value)
{
    const char *set = getenv(name);
    return set ? set : value;
}

static void read_sys(void)
{
    char path[512], text[32];
    const char *dir = env_or("BIRD_BATTERY_SYS", "/sys/class/power_supply/battery");
    FILE *f;
    snprintf(path, sizeof(path), "%s/capacity", dir);
    percent = -1;
    if ((f = bird_read(path))) {
        if (fgets(text, sizeof(text), f))
            percent = atoi(text);
        fclose(f);
    }
    snprintf(path, sizeof(path), "%s/status", dir);
    cable = false;
    if ((f = bird_read(path))) {
        cable = fgets(text, sizeof(text), f) && strncmp(text, "Discharging", 11);
        if (ferror(f))
            percent = -1;
        fclose(f);
    } else if (errno != ENOENT)
        percent = -1;
}

static void load(void)
{
    char path[512];
    const char *dir = env_or("BIRD_BATTERY_STATE", "/storage/bird-data/Bird/state");
    const char *set = getenv("BIRD_BATTERY_EPOCH");
    snprintf(path, sizeof(path), "%s/battery-log", dir);
    history_marks(&history, path, TRIM_BYTES);
    snprintf(path, sizeof(path), "%s/play-log", dir);
    history_plays(&history, path);
    history_sum(&history);
    epoch = set ? atoll(set) : (long long)time(NULL);
}

/* Totals are complete. Only the graph uses individual marks now. Keep the
 * preceding mark too, since a bar can cross the left edge of the graph. */
static void keep_day(void)
{
    size_t skip = 0;
    while (skip < history.count && (epoch < PLAUSIBLE || history.marks[skip].epoch < epoch - DAY - 60))
        skip++;
    if (skip && skip < history.count)
        skip--;
    if (!skip)
        return;
    history.count -= skip;
    if (!history.count) {
        free(history.marks);
        history.marks = NULL;
        return;
    }
    size_t bytes = history.count * sizeof(*history.marks);
    memmove(history.marks, history.marks + skip, bytes);
    struct mark *smaller = realloc(history.marks, bytes);
    if (smaller)
        history.marks = smaller;
}

static const char *title_name(const char *path, char *out, size_t size)
{
    const char *name = strrchr(path, '/');
    snprintf(out, size, "%s", name ? name + 1 : path);
    char *dot = strrchr(out, '.');
    if (dot && dot != out)
        *dot = 0;
    return out;
}

static const char *game_label(void *data, int row)
{
    static char name[128];
    (void)data;
    return title_name(history.titles[order[row]].path, name, sizeof(name));
}

/* What a full charge of this game lasts, to the half hour. */
static const char *game_value(void *data, int row)
{
    static char text[32];
    struct use use = history.titles[order[row]].use;
    (void)data;
    history_half_hours(text, sizeof(text), (long)((long long)use.seconds * 100 / use.percent));
    return text;
}

/* The games with enough measured, the thirstiest first. */
static void list_games(void)
{
    listed = 0;
    for (int i = 0; i < history.title_count; i++) {
        struct use use = history.titles[i].use;
        if (!history_enough(use))
            continue;
        int at = listed++;
        while (at && (long long)history.titles[order[at - 1]].use.percent * use.seconds <
                         (long long)use.percent * history.titles[order[at - 1]].use.seconds) {
            order[at] = order[at - 1];
            at--;
        }
        order[at] = i;
    }
    list = (struct kit_list){.count = listed, .label = game_label, .value = game_value, .scale = 2};
}

static void line(int y, const char *name, const char *text)
{
    kit_text(50, y + (KIT_H-480)/2, 2, KIT_QUIET, name);
    kit_text(50, y + 28 + (KIT_H-480)/2, 3, KIT_TEXT, text);
}

static void draw_now(void)
{
    char text[64];
    if (percent < 0) {
        kit_text_center(200, 3, KIT_TEXT, "CAN'T READ THE BATTERY");
        return;
    }
    snprintf(text, sizeof(text), "%d%%%s", percent, cable ? kit_word(" PLUGGED IN") : "");
    line(82, "NOW", text);
    history_range(text, sizeof(text), history.games, percent);
    line(152, "PLAY TIME LEFT", text);
    history_range(text, sizeof(text), history.menu, percent);
    line(222, "TIME LEFT IN MENU AND APPS", text);
    if (history.asleep.seconds >= 3600) {
        int lost = history.asleep.percent < 0 ? 0 : history.asleep.percent;
        snprintf(text, sizeof(text), kit_word("%d%% IN %ld H"), lost, history.asleep.seconds / 3600);
    } else {
        snprintf(text, sizeof(text), "NOT ENOUGH DATA YET");
    }
    line(292, "USED IN SLEEP MODE", text);
    kit_text_wrap(50, (KIT_W < 720 ? 354 : 364) + (KIT_H-480)/2, KIT_W - 80, 2, KIT_QUIET,
                  "ESTIMATED FROM HOW FAST THE BATTERY DRAINED RECENTLY. THIS HANDHELD CAN'T MEASURE ITS POWER USE.");
}

/* The percent over the last 24 hours. Green: on the cable. Nothing where the
 * handheld was off or its clock unknown. */
static void draw_day(void)
{
    enum { LEFT = 72, TOP = 80 + (KIT_H-480)/2, WIDE = KIT_W - 144, HIGH = 300 };
    long long from = epoch - DAY;
    int shown = 0;
    for (int p = 0; p <= 100; p += 50) {
        char text[8];
        snprintf(text, sizeof(text), "%d", p);
        kit_text_right(LEFT - 10, TOP + HIGH - p * HIGH / 100 - 6, 2, KIT_QUIET, text);
        kit_fill(LEFT, TOP + HIGH - p * HIGH / 100, WIDE, 1, KIT_PANEL);
    }
    for (size_t i = 0; i < history.count; i++) {
        const struct mark *m = &history.marks[i], *next = i + 1 < history.count ? m + 1 : NULL;
        long long until = next && !strcmp(next->boot, m->boot) ? next->epoch : m->epoch + 60;
        if (epoch < PLAUSIBLE || m->epoch < PLAUSIBLE || until < from || m->epoch > epoch)
            continue;
        long long start = m->epoch < from ? from : m->epoch;
        if (until > epoch)
            until = epoch;
        int x = LEFT + (int)((start - from) * WIDE / DAY), end = LEFT + (int)((until - from) * WIDE / DAY);
        int height = m->percent * HIGH / 100;
        uint32_t colour = m->type == 's' ? KIT_PANEL : m->state == 'c' ? KIT_GOOD : KIT_ACTIVE;
        kit_fill(x, TOP + HIGH - height, end > x ? end - x : 1, height > 0 ? height : 1, colour);
        shown++;
    }
    kit_text(LEFT, TOP + HIGH + 8, 2, KIT_QUIET, "24 H AGO");
    kit_text_right(LEFT + WIDE, TOP + HIGH + 8, 2, KIT_QUIET, "NOW");
    if (!shown)
        kit_text_center(200, 3, KIT_TEXT, "NOTHING RECORDED YET");
}

static void draw(int page)
{
    static const char *const title[PAGES] = {"BATTERY", "LAST 24 HOURS", "A FULL CHARGE LASTS"};
    if (page == GAMES && !list.label)
        list_games();
    kit_page(title[page]);
    if (page == NOW)
        draw_now();
    else if (page == LAST_DAY)
        draw_day();
    else if (listed)
        kit_list_draw(&list);
    else
        kit_text_wrap(40, 160, KIT_W - 80, 3, KIT_TEXT, "GAMES APPEAR AFTER USING 5% OF THE BATTERY");
    kit_help("L1 R1 PAGES   B BACK");
}

int main(int argc, char **argv)
{
    load();
    read_sys();
    if (argc > 1 && !strcmp(argv[1], "report")) {
        printf("percent\t%d\t%s\n", percent, cable ? "cable" : "battery");
        printf("games\t%ld\t%d\n", history.games.seconds, history.games.percent);
        printf("menu\t%ld\t%d\n", history.menu.seconds, history.menu.percent);
        printf("asleep\t%ld\t%d\n", history.asleep.seconds, history.asleep.percent);
        for (int i = 0; i < history.title_count; i++)
            printf("title\t%ld\t%d\t%s\n", history.titles[i].use.seconds, history.titles[i].use.percent,
                   history.titles[i].path);
        return 0;
    }
    if (!kit_open(0))
        return 1;
    keep_day();
    int page = NOW;
    draw(page);
    for (;;) {
        /* The graph and game list are snapshots. Refresh an overdue gauge
         * on the next press instead of waking when nobody can see it. */
        struct kit_event e = kit_wait_press(page == NOW ? 60000 : -1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            break;
        if (e.type == KIT_PRESS && (e.code == KIT_R1 || e.code == KIT_RIGHT))
            page = (page + 1) % PAGES;
        else if (e.type == KIT_PRESS && (e.code == KIT_L1 || e.code == KIT_LEFT))
            page = (page + PAGES - 1) % PAGES;
        else if (e.type == KIT_TIME) {
            int was = percent;
            bool plugged = cable;
            read_sys();
            if (was == percent && plugged == cable)
                continue;
        } else {
            if (page == GAMES)
                kit_list_event(&list, e);
            continue;
        }
        if (page == NOW && e.type != KIT_TIME)
            read_sys();         /* back on the gauge: it was not being read */
        draw(page);
    }
    kit_close();
    return 0;
}
