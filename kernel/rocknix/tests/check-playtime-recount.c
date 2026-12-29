/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Keep the same reader open, as the screen limit watcher does. */
#define PLAYTIME_LIBRARY
#include "playtime.c"
#include <assert.h>

int main(void)
{
    struct title_day rows[] = { {20261222, 20, title_path("One")}, {20261221, 10, title_path("Two")},
                                {20261222, 25, title_path("One")} };
    struct title_day *first = &rows[0], *second = &rows[2];
    assert(by_day_and_path(&first, &first) == 0);
    assert(by_day_and_path(&first, &second) < 0);
    assert(by_day_and_path(&second, &first) > 0);
    totals.title_days.at = rows;
    totals.title_days.n = 3;
    drop_repeated();
    assert(totals.damaged && totals.title_days.n == 2 && rows[0].seconds == 20 && rows[1].seconds == 10);
    free(rows[0].path);
    free(rows[1].path);
    memset(&totals, 0, sizeof(totals));

    read_now();
    for (int i = 0; i < 64; i++) {
        read_only = i % 2;
        collect();
        assert(!events.at && !events.n && !events.cap);
        assert(totals.days.n == 1 && totals.days.at[0].screen == 80 && totals.days.at[0].play == 80);
        /* The watcher skips past titles but still needs the open one. */
        assert(totals.titles.n == (read_only ? 1u : 2u));
        assert(totals.title_days.n == totals.titles.n);
        const struct title *game = &totals.titles.at[totals.titles.n - 1];
        assert(!strcmp(game->path, "/storage/roms/PSX/Other.chd") && game->total == 20);
        assert(!strcmp(game->path, totals.title_days.at[totals.title_days.n - 1].path));
    }
    forget_all();
    free(totals.days.at);
    free(totals.titles.at);
    free(totals.title_days.at);
    free(totals.folded.at);
    return 0;
}
