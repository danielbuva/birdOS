/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Which buttons do what beside a game (apps/shortcuts), with its file damaged or
 * on a card that fails, under any buttons. */
#include "fingers.h"
#define main shortcuts_main
#include "../../../apps/shortcuts/shortcuts.c"
#undef main

#define CHOICE "/storage/bird-data/Bird/state/shortcuts"

static int choosing(void *data)
{
    presses_left = 25;
    return shortcuts_main();
}

/* What the reader takes: the hold button is there and every line is known. */
static bool good(const char *text, size_t n)
{
    char copy[600], *rest = copy, *line;
    bool hold = false;
    if (n >= sizeof(copy) || memchr(text, 0, n))
        return false;
    memcpy(copy, text, n);
    copy[n] = 0;
    while ((line = strsep(&rest, "\n"))) {
        char what[16], pad[8], more;
        int a = 0;
        if (!*line && !rest)
            break;
        if (sscanf(line, "%15s %7s %c", what, pad, &more) != 2)
            return false;
        while (a < ACTIONS && strcmp(what, action[a].word))
            a++;
        hold |= !a;
        if (a == ACTIONS)
            return false;
    }
    return hold;
}

static void one_case(void)
{
    static const char text[] = "hold r3\nsave r1\nload l1\nmenu x\nfps y\nfast-held r2\nrewind l2\n";
    enum damage how = chance(2) ? chance(DAMAGES) : INTACT;
    size_t size, now = 0;
    uint8_t *bytes = damaged(text, sizeof(text) - 1, how, &size);
    card_put(CHOICE, bytes, size);
    if (how == INTACT) {
        card.fault = READ_FAILS + chance(POWER_CUT);
        card.at = 1 + (int)chance(20);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    if (card.fault && card.fault < WRITE_FAILS)
        card.only = "/shortcuts", card.at = 1 + (int)chance(3);
    bool unread = card.fault && card.fault < WRITE_FAILS && card.at == 1;
    doing("%s, fault %d at call %d%s", damage_names[how], card.fault, card.at, card.on ? " and on" : "");
    in_child(choosing, NULL);
    card.fault = NO_FAULT;
    char *after = card_get(CHOICE, &now);
    bool same = after && now == size && !memcmp(after, bytes, size);
    if (unread && !same)
        bad("a file that could not be read was changed");
    if (!same && !good((char *)bytes, size) && !card_is(CHOICE ".damaged", bytes, size))
        bad("no copy of the damaged file");
    if (!same && after && !good(after, now))
        bad("half a file: %s", after);
    free(after);
    free(bytes);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
