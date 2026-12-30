/* Offline achievement explanation, draw-only; no runtime SDK dependency. */
#ifndef BIRD_ACHIEVEMENTS_HELP_H
#define BIRD_ACHIEVEMENTS_HELP_H
#include "../kit/bird-kit.h"

static void what_counts(void)
{
    kit_page("ACHIEVEMENTS / HOW IT WORKS");
    int margin = KIT_NARROW ? 12 : 50, width = KIT_W - 2 * margin;
    int gap = KIT_NARROW ? 8 : 14;
    int y = kit_text_wrap(margin, KIT_NARROW ? 72 : 80, width, 2, KIT_TEXT,
        "Achievements you earn offline are saved on the card and sent the next time you're online.");
    y = kit_text_wrap(margin, y + gap, width, 2, KIT_TEXT,
        "Send them within 14 days. After that they still count, but they're dated the day you send them.");
    y = kit_text_wrap(margin, y + gap, width, 2, KIT_TEXT,
        "All achievements count as casual (softcore). Hardcore mode, leaderboards and play time don't work offline, because RetroAchievements can't check them without a connection.");
    y = kit_text_wrap(margin, y + gap, width, 2, KIT_TEXT,
        "Each game needs its achievement list first. Lists for recently played games download when you're online.");
    kit_text_wrap(margin, y + gap, width, 2, KIT_QUIET,
        "Not supported for DS games, games in the MAME folder, or .7z files.");
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || e.type == KIT_PRESS)
            return;
    }
}
#endif
