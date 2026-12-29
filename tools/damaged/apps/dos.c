/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * A DOS game's ZIP of saves (tools/system/dos-save.h), damaged, on a card that
 * fails or is full, and with power cuts. */
#include "card.h"

extern unsigned dos_room;
int dos_plays(const char *path, unsigned changes, bool first, bool large);
int dos_holds(const void *now, size_t now_size, const void *first, size_t first_size, const void *damaged, size_t damaged_size);

#define FOLDER "/storage/roms/Saves/"
#define SAVE FOLDER "Game.pure.zip"
static unsigned changes;
static bool first_time, large;

static int plays(void *unused) { return dos_plays(card_path(SAVE), changes, first_time, large) ? 0 : 1; }

/* Some file holds these bytes, or goes on after them. */
static bool somewhere(const char *bytes, size_t n)
{
    static const char *const names[] = { SAVE, SAVE ".bird-1", SAVE ".bird-2" };
    bool found = false;
    for (int i = 0; i < 3 && !found; i++) {
        size_t size = 0;
        char *now = card_get(names[i], &size);
        found = now && (i ? size == n : size >= n) && !memcmp(now, bytes, n);
        free(now);
    }
    return found;
}

static void one_case(void)
{
    size_t whole = 0, size = 0, now_size = 0;
    card_put_folder(FOLDER);
    dos_room = 0;
    changes = 7, first_time = true, large = !chance(3);
    if (in_child(plays, NULL)) {
        bad("the first save failed");
        return;
    }
    char *first = card_get(SAVE, &whole);
    enum damage how = chance(3) ? chance(DAMAGES) : ONE_BIT;
    char *bytes = (char *)damaged(first, whole, how, &size);
    /* The table and the end are small: aim at them, too. */
    if (chance(2)) {
        size_t from = whole - chance(240);
        free(bytes);
        bytes = (char *)damaged(first, whole, how = ZERO_BLOCK, &size);
        memcpy(bytes, first, whole);
        for (size_t i = from; i < whole && i < from + 1 + chance(60); i++)
            bytes[i] = chance(3) ? 0 : (char)chance(256);
    }
    card_put(SAVE, bytes, size);
    if (!chance(3))
        dos_room = ~0u;         /* what is new goes behind the old end */
    if (!chance(3)) {
        card.fault = READ_FAILS + chance(5);
        card.at = 1 + (int)chance(30);
        card.on = card.fault != POWER_CUT && chance(2);
    }
    first_time = false;
    changes = 11 + chance(50);
    enum fault fault = card.fault;
    doing("%s%s, fault %d at call %d%s", damage_names[how], large ? ", large" : "", card.fault, card.at, card.on ? " and on" : "");
    int result = in_child(plays, NULL);
    card.fault = NO_FAULT;
    char *now = card_get(SAVE, &now_size);
    if (size && !(now && dos_holds(now, now_size, first, whole, bytes, size)) && !somewhere(bytes, size))
        bad("files of the damaged save are gone");
    if (result == 1 && !fault && size)
        bad("not saved, and nobody knows why");
    if (!result && fault == NO_FAULT) {
        /* The next start changes nothing, and another save works. */
        if (in_child(plays, NULL))
            bad("the save after it failed");
    }
    free(now), free(bytes), free(first);
}

int main(int argc, char **argv) { return run_cases(argc, argv); }
