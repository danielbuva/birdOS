/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Keep the same reader open, as the screen limit watcher does. */
#define PLAYTIME_LIBRARY
#include "playtime.c"
#include <assert.h>

int main(void)
{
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
