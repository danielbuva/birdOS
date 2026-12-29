/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Screen colors (apps/screen): a damaged file of settings, and changes on a card
 * that fails, under any buttons. */
#include "fingers.h"
#define main screen_main
#include "../../../apps/screen/screen.c"
#undef main

#define CHOICE "/storage/.config/bird-apps/screen/screen"

static int choosing(void *data)
{
    presses_left = 25;
    return screen_main();
}

static bool good(const char *text, size_t n)
{
    int v[SETTINGS], used = 0;
    return !memchr(text, 0, n) && sscanf(text, "night=%d when=%d style=%d vision=%d dim=%d %n", v, v + 1, v + 2, v + 3, v + 4, &used) == SETTINGS &&
           used == (int)n;
}

static void one_case(void)
{
    static const char text[] = "night=1\nwhen=1\nstyle=3\nvision=2\ndim=1\n";
    static const char registers[4096];
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now = 0;
    uint8_t *bytes = damaged(text, sizeof(text) - 1, how, &size);
    card_put(CHOICE, bytes, size);
    card_put("/run/bird/registers", registers, sizeof(registers));
    setenv("BIRD_SCREEN_REGS", card_path("/run/bird/registers"), 1);
    setenv("HOME", "/storage/.config/bird-apps/screen", 1);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(20);
        card.on = card.fault != POWER_CUT && chance(2);
        if (chance(2)) {
            card.fault = READ_FAILS + chance(2);
            card.at = 1, card.only = "/screen/screen";
        }
    }
    doing("%s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    in_child(choosing, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(CHOICE, &now);
    if (!after || ((now != size || memcmp(after, bytes, size)) && !good(after, now)))
        bad("half a file: %s", after ? after : "none");
    if (after && card.only && (now != size || memcmp(after, bytes, size)))
        bad("a file that could not be read was written over");
    free(after);
    free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
