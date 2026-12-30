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
        kit_message("COULD NOT START GAME", "The card is full or could not be written. Your saves are as they were. "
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
    kit_page(q == BOTH || q == EITHER ? "WHICH SAVE DO YOU WANT?" : q == CANNOT || q == UNSURE ? "YOUR SAVE CAN'T BE TRANSFERRED" : q == FIRST_THERE ? "ONE MORE STEP IS NEEDED" : q == POSITIONS ? "SAVE STATES CAN'T BE TRANSFERRED" : "TRANSFER YOUR SAVE?");
    if (q == BOTH || q == EITHER) {
        snprintf(text, sizeof(text), q == EITHER ? kit_word("This game now uses %s. %s has a different save for it. The save you don't choose is kept.") : kit_word("This game now uses %s. It used %s last, and both have a save. The save you don't choose is kept."), name_of(new->core), name_of(old->core));
        labels[0] = name_of(old->core);
        labels[1] = name_of(new->core);
        date(dates[0], old);
        date(dates[1], new);
        /* Nobody knows which is the last one played: the newer is only lit. */
        list.selected = q == EITHER && newer(new->save.file.when, old->save.file.when);
    } else if (q == ONLY_OLD) {
        snprintf(text, sizeof(text), kit_word("This game now uses %s. Your save was made with %s, and a copy stays there."),
                 name_of(new->core), name_of(old->core));
        labels[0] = "TRANSFER SAVE";
        labels[1] = "START WITHOUT SAVE";
        date(dates[0], old);
    } else if (q == FIRST_THERE) {
        snprintf(text, sizeof(text), kit_word("Your newest save is only in a %s save state. To transfer it, switch back, start the game, quit it, and switch again."), name_of(old->core));
        labels[0] = "START WITHOUT SAVE";
        labels[1] = "BACK TO THE MENU";
    } else if (q == POSITIONS) {
        snprintf(text, sizeof(text), kit_word("Save states from %s don't work in %s. They're kept, and you can use them again if you switch back."), name_of(old->core), name_of(new->core));
        labels[0] = "START THE GAME";
        labels[1] = "BACK TO THE MENU";
    } else {
        snprintf(text, sizeof(text), q == UNSURE ? kit_word("This game has several saves from %s, and it's unclear which is the newest. They stay where they are.") : kit_word("Your save was made with %s, and %s can't use it. It's kept, and you can use it again if you switch back."), name_of(old->core), name_of(new->core));
        labels[0] = "START THE GAME";
        labels[1] = "BACK TO THE MENU";
    }
    int y = kit_text_wrap(32, 84, KIT_W - 64, 2, KIT_TEXT, text) + 14;
    /* mGBA's saved positions do come along to arqGBA (bring_positions). */
    if (q != POSITIONS && strcmp(new->core, "arq_gba"))
        kit_text_wrap(32, y, KIT_W - 64, 2, KIT_QUIET, old->cart && q <= EITHER ?
                  "Save states and backup cartridge data aren't transferred." :
                  "Save states only work with the emulator that created them.");
    kit_help("A SELECT   B BACK TO THE MENU");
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
