/* SPDX-License-Identifier: GPL-3.0-or-later */
/* What bird-carry asks and says, on the app kit's screen (docs/SAVE_CARRY.md). Only
 * bird-carry.c includes it. */
#ifndef BIRD_CARRY_SCREEN_H
#define BIRD_CARRY_SCREEN_H

#include "bird-kit.h"

static const struct { const char *core, *name; } names[] = {
    { "gambatte", "Gambatte" },     { "mgba", "mGBA" },         { "arq_gba", "arqGBA" },         { "gearsystem", "Gearsystem" },
    { "genesis_plus_gx", "Genesis Plus GX" },                   { "picodrive", "PicoDrive" },
    { "fbneo", "FBNeo" },           { "mame2003_plus", "MAME 2003-Plus" },
};

static const char *name_of(const char *core)
{
    for (size_t i = 0; i < sizeof(names) / sizeof(*names); i++)
        if (!strcmp(names[i].core, core))
            return names[i].name;
    return core;
}

static bool open_screen(void)
{
    static bool is_open;
    return is_open || (is_open = kit_open(0));
}

static void card_trouble(void)
{
    if (open_screen())
        kit_message("NOT NOW", "The card is full or could not be written. Your saves are as they were. "
                    "Make room on it, then start the game again.");
}

static void busy(void)
{
    if (!open_screen())
        return;
    kit_page("SAVES");
    kit_status("SAVING THE LAST GAME");
    kit_show();
}

static const char *labels[2];
static char dates[2][32];
static const char *label(void *data, int row) { (void)data; return labels[row]; }
static const char *value(void *data, int row) { (void)data; return *dates[row] ? dates[row] : NULL; }

static void date(char text[32], const struct side *s)
{
    struct tm t;
    text[0] = 0;
    if (s->save.file.when.tv_sec > 0 && localtime_r(&s->save.file.when.tv_sec, &t))
        strftime(text, 32, "%Y-%m-%d %H:%M", &t);
}

static enum answer ask(enum question q, const struct side *old, const struct side *new)
{
    char text[400];
    struct kit_list list = { .count = 2, .label = label, .value = value, .y = 270 };
    if (!open_screen())
        return BACK;
    dates[0][0] = dates[1][0] = 0;
    kit_page(q == BOTH || q == EITHER ? "WHICH SAVE DO YOU WANT?" : q == CANNOT || q == UNSURE ? "YOUR SAVE WON'T COME ALONG" : q == FIRST_THERE ? "ONE STEP FIRST" : q == POSITIONS ? "SAVED POSITIONS STAY BEHIND" : "BRING YOUR SAVE ALONG?");
    if (q == BOTH || q == EITHER) {
        snprintf(text, sizeof(text), q == EITHER ? kit_word("This game now runs with %s. %s has another save of it. "
                 "The one you don't pick is kept.") : kit_word("This game now runs with %s. It ran with %s last, and both have a save. "
                 "The one you don't pick is kept."), name_of(new->core), name_of(old->core));
        labels[0] = name_of(old->core);
        labels[1] = name_of(new->core);
        date(dates[0], old);
        date(dates[1], new);
        /* Nobody knows which is the last one played: the newer is only lit. */
        list.selected = q == EITHER && newer(new->save.file.when, old->save.file.when);
    } else if (q == ONLY_OLD) {
        snprintf(text, sizeof(text), kit_word("This game now runs with %s. Your save was made with %s and stays there too."),
                 name_of(new->core), name_of(old->core));
        labels[0] = "BRING IT ALONG";
        labels[1] = "START WITHOUT IT";
        date(dates[0], old);
    } else if (q == FIRST_THERE) {
        snprintf(text, sizeof(text), kit_word("The newest save is only in a saved position of %s. To bring it along, switch "
                 "back, start the game once, leave it, and switch again."), name_of(old->core));
        labels[0] = "START WITHOUT IT";
        labels[1] = "BACK TO THE MENU";
    } else if (q == POSITIONS) {
        snprintf(text, sizeof(text), kit_word("Saved positions made with %s don't work in %s. They stay there, and "
                 "come back when you switch back."), name_of(old->core), name_of(new->core));
        labels[0] = "START THE GAME";
        labels[1] = "BACK TO THE MENU";
    } else {
        snprintf(text, sizeof(text), q == UNSURE ? kit_word("There are several saves of this game from %s, and it is not "
                 "clear which is the last. They stay there.") : kit_word("Your save was made with %s, and %s can't use it. It stays there, and "
                 "comes back when you switch back."), name_of(old->core), name_of(new->core));
        labels[0] = "START THE GAME";
        labels[1] = "BACK TO THE MENU";
    }
    int y = kit_text_wrap(32, 84, KIT_W - 64, 2, KIT_TEXT, text) + 14;
    /* mGBA's saved positions do come along to arqGBA (bring_positions). */
    if (q != POSITIONS && strcmp(new->core, "arq_gba"))
        kit_text_wrap(32, y, KIT_W - 64, 2, KIT_QUIET, old->cart && q <= EITHER ?
                  "Saved positions and what is on the backup cartridge do not come along." :
                  "Saved positions stay with the emulator that made them.");
    kit_help("A CHOOSE   B BACK TO THE MENU");
    kit_list_draw(&list);
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_QUIT || (e.type == KIT_PRESS && e.code == KIT_B))
            return BACK;
        if (e.type == KIT_PRESS && e.code == KIT_A)
            return q >= CANNOT ? (list.selected ? BACK : START) : list.selected ? START : BRING;
        kit_list_event(&list, e);
    }
}

#endif
